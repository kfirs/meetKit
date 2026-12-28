"""Synthetic end-to-end transport: real HTTP server + real MCP stdio adapter.
Speech and summary adapters are test fixtures, not LLM accuracy certification."""
import asyncio, hashlib, io, json, os, secrets, socket, subprocess, sys, tempfile, time, unittest, wave
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4
import httpx
from PIL import Image, ImageDraw
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from backend.worker import process_one

def fixture_media():
    audio=io.BytesIO()
    with wave.open(audio,"wb") as w:
        w.setparams((1,2,16000,0,"NONE","not compressed"))
        w.writeframes(b"\0\0"*16000*600) # 10 minutes, ~19MB, synthetic silence
    image=Image.new("RGB",(1000,600),"white")
    ImageDraw.Draw(image).text((40,50),"SAMPLE ONLY\nMilestone: Friday\nReview: Dana",fill="black")
    photo=io.BytesIO(); image.save(photo,"PNG")
    return audio.getvalue(),photo.getvalue()

class Handoff(unittest.TestCase):
    def test_http_and_mcp(self):
        writer=secrets.token_urlsafe(32); reader=secrets.token_urlsafe(32); other=secrets.token_urlsafe(32)
        mid,other_mid,aid,pid,nid,bid=map(lambda _:uuid4(),range(6))
        with tempfile.TemporaryDirectory() as d, socket.socket() as sock:
            sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]; sock.close()
            base=f"http://127.0.0.1:{port}"
            env=dict(os.environ,MEETKIT_STORE=d,MEETKIT_WRITER_SHA256=hashlib.sha256(writer.encode()).hexdigest(),
                     MEETKIT_READER_TOKEN=reader,MEETKIT_DEFAULT_AGENT_SHA256=hashlib.sha256(reader.encode()).hexdigest(),MEETKIT_API_URL=base,NO_PROXY="127.0.0.1,localhost",no_proxy="127.0.0.1,localhost")
            grants={hashlib.sha256(other.encode()).hexdigest():[str(other_mid)]}
            Path(d,"reader-grants.json").write_text(json.dumps(grants))
            with subprocess.Popen([sys.executable,"-m","uvicorn","backend.api:app","--host","127.0.0.1","--port",str(port),"--no-access-log"],
                                  env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as server:
                try:
                    for _ in range(80):
                        try:
                            if httpx.get(base+"/health",timeout=.3,trust_env=False).status_code==200: break
                        except httpx.HTTPError: time.sleep(.1)
                    else: self.fail("server failed to start")
                    with httpx.Client(base_url=base,timeout=30,trust_env=False) as c:
                        W={"Authorization":"Bearer "+writer}; R={"Authorization":"Bearer "+reader}; O={"Authorization":"Bearer "+other}
                        a,p=fixture_media()
                        now=datetime.now(timezone.utc); end=now+timedelta(minutes=12)
                        def item(i,k,b,m,filename): return {"id":str(i),"kind":k,"captured_at":now.isoformat(),"mime":m,"filename":filename,
                            "size_bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}
                        doc={"meeting_id":str(mid),"title":"Synthetic handoff","started_at":now.isoformat(),"ended_at":end.isoformat(),"consent":True,
                             "items":[item(aid,"audio",a,"audio/wav","test.wav"),item(pid,"photo",p,"image/png","whiteboard.png"),
                                      {"id":str(nid),"kind":"note","captured_at":now.isoformat(),"text":"Synthetic note"},
                                      {"id":str(bid),"kind":"break","captured_at":(now+timedelta(minutes=5)).isoformat(),"text":"Paused"}]}
                        path=f"/v1/meetings/{mid}"
                        self.assertEqual(c.post("/v1/meetings",json=doc).status_code,401)
                        self.assertEqual(c.post("/v1/meetings",headers=R,json=doc).status_code,403)
                        self.assertEqual(c.post("/v1/meetings",headers=W,json={**doc,"consent":False}).status_code,422)
                        self.assertEqual(c.post("/v1/meetings",headers=W,json=doc).status_code,201)
                        self.assertEqual(c.post("/v1/meetings",headers=W,json=doc).status_code,200)
                        self.assertEqual(c.post("/v1/meetings",headers=W,json={**doc,"title":"Conflict"}).status_code,409)
                        self.assertEqual(c.get(path,headers=R).status_code,403)
                        self.assertEqual(c.get(path,headers=O).status_code,403)
                        self.assertEqual(c.post(path+"/complete",headers=W).status_code,409)
                        pa=path+f"/items/{aid}"; pp=path+f"/items/{pid}"
                        self.assertEqual(c.put(pp,headers={**W,"Content-Type":"image/png"},content=p[:-1]).status_code,422)
                        self.assertEqual(c.put(pp,headers={**W,"Content-Type":"image/png"},content=p+b"x").status_code,413)
                        self.assertEqual(c.put(pp,headers={**W,"Content-Type":"image/png"},content=b"x"*len(p)).status_code,422)
                        self.assertEqual(c.put(pp,headers={**W,"Content-Type":"audio/wav"},content=p).status_code,415)
                        self.assertEqual(c.put(pa,headers={**W,"Content-Type":"audio/wav"},content=a).status_code,200)
                        self.assertEqual(c.put(pp,headers={**W,"Content-Type":"image/png"},content=p).status_code,200)
                        self.assertTrue(c.put(pp,headers={**W,"Content-Type":"image/png"},content=p).json()["idempotent"])
                        self.assertEqual(c.post(path+"/complete",headers=W).json()["state"],"queued")
                        self.assertEqual(c.post(path+"/complete",headers=W).json()["state"],"queued")
                        self.assertEqual(c.get(path+"/report",headers=R).status_code,409)
                        # Run processor using deterministic evidence fixture; no external calls.
                        original_env=dict(os.environ)
                        try:
                            os.environ.update(env)
                            self.assertTrue(process_one(mid,
                                lambda *_:[{"start_seconds":0,"end_seconds":5,"text":"Synthetic speech"}],
                                lambda *_:"Synthetic whiteboard: Friday deadline",
                                lambda _:{ "overview":"Synthetic summary","actions":[],"decisions":[],"open_questions":[],"uncertainty":[]}))
                        finally:
                            os.environ.clear(); os.environ.update(original_env)
                        self.assertEqual(c.get(path,headers=R).json()["status"]["state"],"ready")
                        self.assertEqual(c.get(path+"/report",headers=R).json()["summary"]["overview"],"Synthetic summary")
                        self.assertEqual(c.get(pp,headers=R).content,p)
                        self.assertEqual(c.get(pp,headers=R).headers["Cache-Control"],"private, no-store")
                        self.assertEqual(c.get(pa,headers=O).status_code,403)
                        self.assertEqual(c.get(path,headers=W).status_code,403)
                        self.assertEqual(c.get(f"/v1/meetings/{other_mid}",headers=R).status_code,403)
                        async def mcp_check():
                            params=StdioServerParameters(command=sys.executable,args=["-m","backend.mcp_agent"],env=env)
                            async with stdio_client(params) as (r,w):
                                async with ClientSession(r,w) as session:
                                    await session.initialize()
                                    names={tool.name for tool in (await session.list_tools()).tools}
                                    self.assertEqual(names,{"get_meeting","get_report","get_photo"})
                                    result=await session.call_tool("get_report",{"meeting_id":str(mid)})
                                    self.assertFalse(result.isError)
                                    self.assertIn("Synthetic summary",str(result))
                                    image_result=await session.call_tool("get_photo",{"meeting_id":str(mid),"item_id":str(pid)})
                                    self.assertFalse(image_result.isError)
                                    self.assertTrue(any(x.type=="image" for x in image_result.content))
                                    not_photo=await session.call_tool("get_photo",{"meeting_id":str(mid),"item_id":str(aid)})
                                    self.assertTrue(not_photo.isError)
                                    denied=await session.call_tool("get_meeting",{"meeting_id":str(other_mid)})
                                    self.assertTrue(denied.isError)
                        asyncio.run(mcp_check())
                        self.assertEqual(c.delete(path,headers=R).status_code,403)
                        self.assertEqual(c.delete(path,headers=W).status_code,200)
                        self.assertEqual(c.get(path,headers=R).status_code,403)
                        print("PASS: 19.2 MB uploaded in private store; report and one image retrieved through authenticated HTTP and MCP; cross-meeting access denied; no email attachments.")
                finally:
                    server.terminate(); server.wait(timeout=10)
if __name__=="__main__": unittest.main()
