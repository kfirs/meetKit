"""Synthetic local owner/recipient route integration. No sockets or provider.
Run from repo root after compiling the three Java source/test files with
JDK 17+: python tests/check_meeting_agent_route_local.py --classes <dir>
"""
import argparse
import asyncio
import json
import subprocess
import tempfile
from pathlib import Path
from uuid import UUID
from fastapi.testclient import TestClient
from mcp.shared.memory import create_connected_server_and_client_session
from backend.local_selected_transcript_enrollment import LocalEnrollmentStore, VerifiedAgent, create_local_enrollment_app, PREFIX
from backend.local_enrolled_agent_inbox import LocalEnrolledAgentInbox
from backend.selected_transcript_transport import PREFIX as TRANSPORT, canonical, digest

def fixed(i): return f"00000000-0000-4000-8000-{i:012d}"

def run(classes):
    owner=fixed(1); alpha="fixture:alpha"; beta="fixture:beta"
    ot="O"*48; at="A"*48; bt="B"*48  # inert synthetic test-only credentials
    checks=0
    def yes(v):
        nonlocal checks
        assert v
        checks+=1
    with tempfile.TemporaryDirectory() as root:
        root=Path(root);path=root/"local.sqlite"
        store=LocalEnrollmentStore.initialize_unpaired(path,owner,ot,
            (VerifiedAgent(alpha,at),VerifiedAgent(beta,bt)),clock=lambda:1000)
        app=create_local_enrollment_app(store,enabled=True)
        def post(client,prefix,op,body,token,status=200):
            response=client.post(prefix+"/"+op,content=canonical(body),headers={
                "content-type":"application/json","idempotency-key":digest(body),"authorization":"Bearer "+token})
            yes(response.status_code==status and response.headers.get("cache-control")=="no-store")
            return response.json() if status==200 else None
        def pair(client,config,principal,token):
            p={"owner_id":owner,"agent_config_id":config,"agent_principal":principal}
            invitation=post(client,PREFIX,"begin",{**p,"duration_seconds":3600},ot)
            grant={**p,"enrollment_id":invitation["enrollment_id"]}
            post(client,PREFIX,"accept",grant,token);post(client,PREFIX,"confirm",grant,ot)
            return p,grant
        with TestClient(app,base_url="http://localhost",client=("127.0.0.1",50000)) as c:
            a,ga=pair(c,fixed(3),alpha,at);b,gb=pair(c,fixed(5),beta,bt)
            def decision(mode,meeting,seal,version):
                out=subprocess.check_output(["java","-cp",classes,"com.inpersonmeetkit.app.MeetingAgentRecipientRouteFixture",
                    mode,meeting,seal,version,ga["enrollment_id"],gb["enrollment_id"]],text=True,timeout=15).strip()
                return out.split(" ") if out!="HOLD" else None
            receipts=[]
            for mode,meeting,p,g,token,other,other_token in [
                ("ordinary-beta",fixed(20),b,gb,bt,a,at),("initiated-alpha",fixed(21),a,ga,at,b,bt)]:
                seal="a"*64;version="b"*64
                # A preview, wrong route for an initiated meeting, and opening
                # an agent inbox do not create any requests.
                yes(decision("ordinary-preview",meeting,seal,version) is None)
                yes(decision("initiated-beta",meeting,seal,version) is None)
                yes(post(c,PREFIX,"agent-available",p,token)=={"requests":[],"more":False})
                route=decision(mode,meeting,seal,version)
                yes(route==[p["agent_config_id"],p["agent_principal"],g["enrollment_id"]])
                # Actual server rechecks fresh pairing independently, never
                # trust synthetic Java route as credential/authorization.
                pairing=post(c,TRANSPORT,"pairing",p,ot)
                yes(pairing["state"]=="active")
                envelope={**p,"meeting_id":meeting,"seal_digest":seal,"transcript_version_digest":version,
                    "schema":"meetmekit.selected-transcript-handoff.v1","scope":"transcript_only","language":"en",
                    "transcript":"Synthetic decision: verify the backup before release.","review_required":True}
                receipt=post(c,TRANSPORT,"prepare",envelope,ot)
                yes(post(c,TRANSPORT,"prepare",envelope,ot)==receipt)
                yes(post(c,PREFIX,"agent-available",other,other_token)=={"requests":[],"more":False})
                inbox=LocalEnrolledAgentInbox(app,p["agent_principal"],token,enabled=True)
                async def review():
                    pending=await inbox.pending(p);yes(pending["requests"]==[receipt])
                    server=await inbox.bind_manual_run(p,receipt,explicit_manual_run=True)
                    async with create_connected_server_and_client_session(server) as session:
                        selected=await session.call_tool("read_selected_transcript",{})
                        yes(not selected.isError and selected.structuredContent=={"receipt":receipt,"selected":envelope})
                        reply=await session.call_tool("return_selected_insights",{
                            "result_id":fixed(100+int(UUID(meeting))%100),
                            "summary":"Synthetic review: verify backup before release.",
                            "entries":[{"kind":"action_draft","text":"Verify backup status.","transcript_version_digest":version}]})
                        yes(not reply.isError)
                asyncio.run(review())
                saved=post(c,TRANSPORT,"result",receipt,ot)
                yes(saved["summary"]=="Synthetic review: verify backup before release." and saved["review_required"] is True)
                # Synthetic owner receipt journal only, exclusive test file.
                receipt_path=root/(meeting+".json")
                with receipt_path.open("xb") as f:f.write(canonical(receipt))
                receipts.append((receipt_path,saved,p,g,token))
        # Fresh local store/client and receipt readback; no replay or resend.
        cold=LocalEnrollmentStore(path,clock=lambda:1001)
        with TestClient(create_local_enrollment_app(cold,enabled=True),base_url="http://localhost",client=("127.0.0.1",50000)) as c:
            for receipt_path,saved,p,g,token in receipts:
                receipt=json.loads(receipt_path.read_bytes())
                yes(post(c,TRANSPORT,"result",receipt,ot)==saved)
                post(c,PREFIX,"cancel",g,ot)
                post(c,TRANSPORT,"result",receipt,ot,403)
                post(c,TRANSPORT,"resolve",{"request_id":receipt["request_id"]},token,403)
        print("MEETING_AGENT_ROUTE_LOCAL_PASS:"+str(checks))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--classes",required=True)
    run(p.parse_args().classes)
