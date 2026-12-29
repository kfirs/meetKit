"""Matched local loopback journey benchmark; synthetic audio + fixture report only.

Run from each candidate checkout with the same arguments and runtime. No
external data, model calls or notification transport. A separate process
per run isolates API startup, which is excluded from measured intervals.
"""
import hashlib, io, json, os, socket, subprocess, sys, tempfile, time, wave
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4
import httpx
from backend.worker import process_one

def hash_bytes(data): return hashlib.sha256(data).hexdigest()
def audio(seconds):
    out=io.BytesIO()
    with wave.open(out,"wb") as w:
        w.setparams((1,2,16000,0,"NONE",""))
        w.writeframes(b"\0\0"*16000*seconds)
    return out.getvalue()

def run(seconds, count):
    records=[]
    with tempfile.TemporaryDirectory() as tmp,socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
        url=f"http://127.0.0.1:{port}"
        w="fixture-writer";r="fixture-reader"
        env=dict(os.environ,MEETKIT_STORE=tmp,MEETKIT_READER_GRANTS=str(Path(tmp)/"reader-grants.json"),
                 MEETKIT_WRITER_SHA256=hash_bytes(w.encode()),MEETKIT_DEFAULT_AGENT_SHA256=hash_bytes(r.encode()),
                 MEETKIT_NOTIFY_EMAIL="")
        server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.api:app","--host","127.0.0.1","--port",str(port),"--no-access-log"],
                                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env)
        original=dict(os.environ)
        try:
            os.environ.update(env)
            for _ in range(100):
                try:
                    if httpx.get(url+"/health",timeout=.2,trust_env=False).status_code==200: break
                except httpx.HTTPError: time.sleep(.05)
            else: raise RuntimeError("server start failed")
            data=audio(seconds)
            W={"Authorization":"Bearer "+w}; R={"Authorization":"Bearer "+r}
            with httpx.Client(base_url=url,timeout=30,trust_env=False) as c:
                for i in range(count+1):
                    mid,iid=uuid4(),uuid4();now=datetime.now(timezone.utc)
                    doc={"meeting_id":str(mid),"title":"Benchmark fixture","started_at":now.isoformat(),
                         "ended_at":(now+timedelta(seconds=seconds+1)).isoformat(),"consent":True,
                         "items":[{"id":str(iid),"kind":"audio","captured_at":now.isoformat(),"filename":"test.wav","mime":"audio/wav","sha256":hash_bytes(data),"size_bytes":len(data)}]}
                    path="/v1/meetings/"+str(mid);obj=path+"/items/"+str(iid)
                    rec={"audio_bytes":len(data),"seconds":seconds};start=time.perf_counter()
                    def measure(name,action,status):
                        t=time.perf_counter();resp=action();rec[name+"_ms"]=(time.perf_counter()-t)*1000
                        assert resp.status_code==status,(name,resp.status_code,resp.text)
                        return resp
                    measure("create",lambda:c.post("/v1/meetings",json=doc,headers=W),201)
                    measure("partial",lambda:c.put(obj,headers={**W,"Content-Type":"audio/wav"},content=data[:len(data)//2]),422)
                    measure("upload",lambda:c.put(obj,headers={**W,"Content-Type":"audio/wav"},content=data),200)
                    retry=measure("duplicate",lambda:c.put(obj,headers={**W,"Content-Type":"audio/wav"},content=data),200)
                    assert retry.json()["idempotent"]
                    measure("complete",lambda:c.post(path+"/complete",headers=W),200)
                    t=time.perf_counter()
                    assert process_one(mid,lambda *_:[],lambda *_:"",lambda _:{"overview":"Fixture","actions":[],"decisions":[],"open_questions":[],"uncertainty":[]})
                    rec["fixture_processing_ms"]=(time.perf_counter()-t)*1000
                    report=measure("report",lambda:c.get(path+"/report",headers=R),200)
                    assert report.json()["summary"]["overview"]=="Fixture"
                    measure("delete",lambda:c.delete(path,headers=W),200)
                    assert c.get(path,headers=R).status_code==403
                    rec["journey_ms"]=(time.perf_counter()-start)*1000
                    if i: records.append(rec) # one cold-start/warmup journey excluded
        finally:
            os.environ.clear();os.environ.update(original);server.terminate();server.wait(timeout=10)
    return records
if __name__=="__main__":
    print(json.dumps({"small":run(1,3),"large":run(600,3)},indent=2))
