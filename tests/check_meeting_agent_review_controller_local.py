"""Synthetic controller-process -> actual private in-process ASGI/SQLite/MCP.
No listener, device, real agent, or media. Test-only fixture.
"""
import argparse, asyncio, base64, json, selectors, subprocess, tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from mcp.shared.memory import create_connected_server_and_client_session
from backend.local_selected_transcript_enrollment import LocalEnrollmentStore, VerifiedAgent, create_local_enrollment_app, PREFIX
from backend.local_enrolled_agent_inbox import LocalEnrolledAgentInbox
from backend.selected_transcript_transport import PREFIX as TRANSPORT, canonical, digest

SUMMARY="Synthetic review: verify backup before release."
TEXT="Synthetic decision: verify the backup before release."
def fixed(i):return f"00000000-0000-4000-8000-{i:012d}"

def run(classes):
    checks=0;owner=fixed(1);principal="fixture:alpha";ot="O"*48;at="A"*48
    def yes(v):
        nonlocal checks
        assert v
        checks+=1
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);db=root/"owner.sqlite"
        store=LocalEnrollmentStore.initialize_unpaired(db,owner,ot,(VerifiedAgent(principal,at),),clock=lambda:1000)
        app=create_local_enrollment_app(store,enabled=True)
        p={"owner_id":owner,"agent_config_id":fixed(3),"agent_principal":principal}
        def post(c,prefix,op,body,token,status=200):
            resp=c.post(prefix+"/"+op,content=canonical(body),headers={"content-type":"application/json","idempotency-key":digest(body),"authorization":"Bearer "+token})
            yes(resp.status_code==status and resp.headers.get("cache-control")=="no-store")
            return resp.json() if status==200 else None
        def child(mode,grant):
            return subprocess.Popen(["java","-cp",classes,"com.inpersonmeetkit.app.MeetingAgentReviewControllerFixture",mode,fixed(20),p["agent_config_id"],principal,grant["enrollment_id"]],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
        def read(proc,want):
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                yes(bool(sel.select(15)))
            yes(proc.stdout.readline().strip()==want)
        def write(proc,msg):proc.stdin.write(msg+"\n");proc.stdin.flush()
        def finish(proc):
            try:yes(proc.wait(timeout=15)==0)
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
                for f in (proc.stdin,proc.stdout,proc.stderr):f.close()
        def result_message(value):
            yes(value["summary"]==SUMMARY and value["review_required"] is True)
            return "RESULT:"+base64.b64encode(value["summary"].encode()).decode()
        with TestClient(app,base_url="http://localhost",client=("127.0.0.1",50000)) as c:
            invite=post(c,PREFIX,"begin",{**p,"duration_seconds":3600},ot);g={**p,"enrollment_id":invite["enrollment_id"]}
            post(c,PREFIX,"accept",g,at);post(c,PREFIX,"confirm",g,ot)
            proc=child("ordinary",g)
            try:
                read(proc,"LOAD");yes(post(c,PREFIX,"agent-available",p,at)=={"requests":[],"more":False});write(proc,"READY")
                read(proc,"PREVIEW_VISIBLE");yes(post(c,PREFIX,"agent-available",p,at)=={"requests":[],"more":False});write(proc,"CONFIRM")
                read(proc,"SEND");yes(post(c,TRANSPORT,"pairing",p,ot)["state"]=="active")
                e={**p,"meeting_id":fixed(20),"seal_digest":"a"*64,"transcript_version_digest":"b"*64,
                   "schema":"meetmekit.selected-transcript-handoff.v1","scope":"transcript_only","language":"en","transcript":TEXT,"review_required":True}
                receipt=post(c,TRANSPORT,"prepare",e,ot)
                with (root/"receipt.json").open("xb") as f:f.write(canonical(receipt))
                write(proc,"PENDING");read(proc,"CHECK")
                inbox=LocalEnrolledAgentInbox(app,principal,at,enabled=True)
                async def review():
                    pending=await inbox.pending(p);yes(pending["requests"]==[receipt])
                    server=await inbox.bind_manual_run(p,receipt,explicit_manual_run=True)
                    async with create_connected_server_and_client_session(server) as session:
                        read_back=await session.call_tool("read_selected_transcript",{});yes(not read_back.isError and read_back.structuredContent=={"receipt":receipt,"selected":e})
                        returned=await session.call_tool("return_selected_insights",{"result_id":fixed(100),"summary":SUMMARY,"entries":[{"kind":"action_draft","text":"Verify backup status.","transcript_version_digest":"b"*64}]})
                        yes(not returned.isError)
                asyncio.run(review())
                actual=post(c,TRANSPORT,"result",receipt,ot);write(proc,result_message(actual));read(proc,"RESULT_VISIBLE")
                # Retire old UI on navigation; cold open uses fresh controller.
                write(proc,"REVOKE");read(proc,"RETIRED_CLEAR")
                finish(proc)
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
        cold=LocalEnrollmentStore(db,clock=lambda:1001)
        with TestClient(create_local_enrollment_app(cold,enabled=True),base_url="http://localhost",client=("127.0.0.1",50000)) as c:
            proc=child("ordinary-cold",g)
            try:
                read(proc,"LOAD");exact=json.loads((root/"receipt.json").read_bytes())
                fresh=post(c,TRANSPORT,"result",exact,ot);yes(fresh==actual);write(proc,result_message(fresh));read(proc,"COLD_VISIBLE")
                post(c,PREFIX,"cancel",g,ot);post(c,TRANSPORT,"result",exact,ot,403);write(proc,"REVOKE");read(proc,"RETIRED_CLEAR")
                finish(proc)
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
    print("MEETING_AGENT_REVIEW_CONTROLLER_LOCAL_PASS:"+str(checks))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--classes",required=True);run(p.parse_args().classes)
