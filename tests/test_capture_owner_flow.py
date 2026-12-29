"""Explicit owner HTTP selection + actual MCP agent + durable history."""
import asyncio
from dataclasses import asdict
from mcp.shared.memory import create_connected_server_and_client_session
import test_capture_transcript as fixture
from backend.capture_transport import OWNER_PREFIX,PREFIX
from backend.capture_delivery_client import DeliveryPlan,LocalCaptureDeliveryClient,ReturnIntent,DeliveryDenied
from backend.capture_handoff import Doorbell,ReturnKind,ReturnUpdate,FailureCode
from backend.capture_returns import InsightsPayload,InsightEntry

class OwnerFlowTests(fixture.TranscriptTests):
    test_explicit_selected_transcript_photo_and_result_after_restart=None
    test_stale_payload_and_wrong_source_denied=None
    test_stale_client_digest_revocation_replay_and_deletion=None
    def owner_api(self,method,path,who="owner",body=None,expected=200,client=None):
        r=self.req(method,OWNER_PREFIX.removeprefix(PREFIX)+path,who,body,expected,client=client)
        if expected==200:
            x=r.json();self.assertEqual(x["contract"],"meetkit-owner-v1");self.assertFalse(x["hosted_identity_verified"])
            self.assertEqual(x["external_delivery"],"disabled")
            return x
    def request_body(self,r,config=None,photo=True,notes=True):
        v=self.journal.project(self.ctx,self.mid)
        return {"config_id":config or self.cfg.config_id,"expected_revision":v["revision"],"transcript":asdict(r),
                "photo_ids":[self.photo] if photo else [],"note_ids":[self.note] if notes else [],
                "confirmed":True,"finish_command_id":self.source_finish}
    def prepare(self,b):
        path="/meetings/"+self.mid+"/prepare-transcript"
        x=self.owner_api("POST",path,body=b)
        d=Doorbell(**x["doorbell"]);plan=DeliveryPlan(d,b["transcript"]["sealed_digest"],
            tuple(x["scopes"]),tuple(x["item_ids"]),fixture.TranscriptRef(**x["transcript"]))
        return path,x,d,plan
    def complete(self,plan):
        result=InsightsPayload("Synthetic agent result",(InsightEntry("observation","Selected transcript.",(plan.transcript.version_id,)),))
        return ReturnIntent(plan,ReturnUpdate(1,ReturnKind.COMPLETE,plan.item_ids,fixture.fixture.journey.uid(),result.digest,None,result))

    def test_explicit_owner_selects_default_send_result_and_exact_history(self):
        p,r=self.source();self.import_ref(p,r,enabled=True,owner_confirmed=True)
        # Existing selected route initially ordinary owner default. New default
        # is explicit settings choice, not a route mutation or grant.
        self.owner_api("POST","/settings/default",body={"config_id":self.cfg.config_id,
            "expected_config_id":self.other_config.config_id,"confirmed":True})
        b=self.request_body(r,notes=False);path="/meetings/"+self.mid+"/prepare-transcript"
        self.owner_api("POST",path,"foreign_owner",b,403)
        self.owner_api("POST",path,"agent",b,403)
        self.owner_api("POST",path,body={**b,"confirmed":False},expected=403)
        self.owner_api("POST",path,body={**b,"finish_command_id":fixture.fixture.journey.uid()},expected=403)
        self.owner_api("POST",path,body={**b,"photo_ids":[self.audio]},expected=403)
        self.owner_api("POST",path,body={**b,"transcript":{**b["transcript"],"payload_digest":"0"*64}},expected=403)
        self.owner_api("POST",path,body={**b,"expected_revision":b["expected_revision"]-1},expected=403)
        self.assertEqual(self.owner_api("GET","/meetings/"+self.mid+"/route")["selected_config_id"],self.other_config.config_id)
        path,first,d,plan=self.prepare(b)
        self.assertEqual(first,self.owner_api("POST",path,body=b))
        self.owner_api("POST",path,body={**b,"photo_ids":[]},expected=403)
        self.durable(d)
        async def run():
            async with create_connected_server_and_client_session(self.server(d,"transcript")) as c:
                u=LocalCaptureDeliveryClient(c,plan,enabled=True)
                cap=await u.receive_selected(owner_selected=True)
                self.assertEqual({e["item_id"] for e in cap.manifest["items"]},{r.version_id,self.photo})
                self.assertEqual([(a.item_id,a.content) for a in cap.originals],[(self.photo,self.png)])
                intent=self.complete(plan);receipt=await u.return_selected(intent,send_confirmed=True)
                self.assertEqual(await u.return_selected(intent,send_confirmed=True),receipt)
                return intent
        intent=asyncio.run(run())
        self.assertNotIn(self.audio,self.media_resolutions)
        status=self.owner_api("GET","/events/"+d.correlation_id)["status"]
        self.assertEqual(status["phase"],"complete")
        self.assertEqual(self.owner_api("GET","/history")["meetings"][0]["latest_result_revision"],1)
        result_path="/meetings/"+self.mid+"/results/1"
        result=self.owner_api("GET",result_path)["result"]
        self.assertEqual(result["result_id"],intent.update.result_id)
        self.assertEqual(result["payload"]["entries"][0]["evidence_ids"],[r.version_id])
        self.owner_api("POST","/events/"+d.correlation_id+"/cancel-transcript",
            body={"sealed_revision":r.sealed_revision,"sealed_digest":r.sealed_digest,"confirmed":True},expected=403)
        fresh=self.new_coordinator()
        with self.http(fresh) as c:
            self.assertEqual(self.owner_api("GET",result_path,client=c)["result"],result)
            # Existing durable result, but no fabricated claimed session restoration.
            self.owner_api("GET","/events/"+d.correlation_id,expected=403,client=c)

    def test_explicit_cancel_and_failed_callback_do_not_fabricate_result(self):
        p,r=self.source();self.import_ref(p,r,enabled=True,owner_confirmed=True)
        b=self.request_body(r,photo=False,notes=False);path,x,d,plan=self.prepare(b)
        cancel="/events/"+d.correlation_id+"/cancel-transcript"
        cb={"sealed_revision":r.sealed_revision,"sealed_digest":r.sealed_digest,"confirmed":True}
        self.owner_api("POST",cancel,"foreign_owner",cb,403)
        self.owner_api("POST",cancel,body={**cb,"sealed_digest":"0"*64},expected=403)
        self.owner_api("POST",cancel,body={**cb,"confirmed":False},expected=403)
        async def run():
            async with create_connected_server_and_client_session(self.server(d,"transcript")) as c:
                u=LocalCaptureDeliveryClient(c,plan,enabled=True)
                await u.receive_selected(owner_selected=True)
                first=self.owner_api("POST",cancel,body=cb)
                self.assertEqual(first["status"]["phase"],"blocked")
                self.assertEqual(first,self.owner_api("POST",cancel,body=cb))
                with self.assertRaises(DeliveryDenied):await u.return_selected(self.complete(plan),send_confirmed=True)
        asyncio.run(run())
        self.owner_api("POST",path,body=b,expected=403)
        self.assertIsNone(self.owner_api("GET","/history")["meetings"][0]["latest_result_revision"])
        self.new_meeting();p,r=self.source();self.import_ref(p,r,enabled=True,owner_confirmed=True)
        b=self.request_body(r,photo=False,notes=False);path,x,d,plan=self.prepare(b)
        async def fail():
            async with create_connected_server_and_client_session(self.server(d,"transcript")) as c:
                u=LocalCaptureDeliveryClient(c,plan,enabled=True)
                await u.receive_selected(owner_selected=True)
                f=ReturnIntent(plan,ReturnUpdate(1,ReturnKind.FAILED,(),failure_code=FailureCode.ANALYSIS_FAILED))
                first=await u.return_selected(f,send_confirmed=True)
                self.assertEqual(await u.return_selected(f,send_confirmed=True),first)
        asyncio.run(fail())
        self.assertEqual(self.owner_api("GET","/events/"+d.correlation_id)["status"]["phase"],"failed")
        self.owner_api("GET","/meetings/"+self.mid+"/results/1",expected=403)

    def test_initiating_agent_exact_finish_and_no_default_fallback(self):
        # Fresh coordinator capability is explicitly configured for the existing
        # verified initiator; ordinary default remains the other agent.
        self.coord=self.new_coordinator();self.routes=self.coord.routing;self.t.close();self.t=self.http(self.coord)
        self.coord.configure_capture_capability(self.owner,self.agent_config.config_id,
            scopes=("capture_manifest","capture_transcript"),capability_confirmed=True)
        p,r=self.source(agent_origin=True);self.import_ref(p,r,enabled=True,owner_confirmed=True)
        b=self.request_body(r,config=self.agent_config.config_id,photo=False,notes=False)
        path="/meetings/"+self.mid+"/prepare-transcript"
        self.owner_api("POST",path,body={**b,"config_id":self.other_config.config_id},expected=403)
        self.owner_api("POST",path,body={**b,"finish_command_id":None},expected=403)
        self.assertEqual(self.owner_api("GET","/meetings/"+self.mid+"/route")["action_label"],"Send back to agent")
        _,_,d,plan=self.prepare(b)
        async def run():
            async with create_connected_server_and_client_session(self.server(d,"other")) as c:
                with self.assertRaises(DeliveryDenied):await LocalCaptureDeliveryClient(c,plan,enabled=True).receive_selected(owner_selected=True)
            async with create_connected_server_and_client_session(self.server(d,"agent")) as c:
                u=LocalCaptureDeliveryClient(c,plan,enabled=True)
                cap=await u.receive_selected(owner_selected=True)
                self.assertEqual(cap.originals,())
                await u.return_selected(self.complete(plan),send_confirmed=True)
        asyncio.run(run())
        self.assertEqual(self.coord.owner_results(self.owner,self.mid)[0].agent_principal,self.agent.subject_id)

    def test_stale_journal_race_before_prepare_keeps_route_unmodified(self):
        from unittest.mock import patch
        p,r=self.source();self.import_ref(p,r,enabled=True,owner_confirmed=True)
        b=self.request_body(r,photo=False,notes=False)
        path="/meetings/"+self.mid+"/prepare-transcript"
        before=self.routes.view(self.owner,self.mid).route.selected_config_id
        original=self.coord._prepare
        def raced(*args,**kwargs):
            self.push("transfer_revoked",{},80020)
            return original(*args,**kwargs)
        with patch.object(self.coord,"_prepare",side_effect=raced):
            self.owner_api("POST",path,body=b,expected=403)
        self.assertEqual(self.routes.view(self.owner,self.mid).route.selected_config_id,before)
        view=self.journal.project(self.ctx,self.mid)
        self.assertEqual(view["transfer_state"],"revoked");self.assertIsNone(view["delivery_selection"])
        with self.journal.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM capture_ready_outbox").fetchone()[0],0)

    def test_stale_journal_cas_and_concurrent_route_preserved(self):
        from unittest.mock import patch
        p,r=self.source();self.import_ref(p,r,enabled=True,owner_confirmed=True)
        b=self.request_body(r,photo=False,notes=False)
        path="/meetings/"+self.mid+"/prepare-transcript"
        before=self.routes.view(self.owner,self.mid).route.selected_config_id
        actual=self.journal.append
        def race(ctx,event,revision,key):
            if event["type"]=="postseal_transfer_authorized":
                revoke=self.event("transfer_revoked",{},80020)
                actual(ctx,revoke,revision,fixture.fixture.journey.uid())
            return actual(ctx,event,revision,key)
        with patch.object(self.journal,"append",side_effect=race):
            self.owner_api("POST",path,body=b,expected=403)
        self.assertEqual(self.routes.view(self.owner,self.mid).route.selected_config_id,before)
        self.assertIsNone(self.journal.project(self.ctx,self.mid)["delivery_selection"])
        with self.journal.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM capture_ready_outbox").fetchone()[0],0)
        # Separate routing write after canonical authorization wins. Preserve
        # independent selection, block outbox, leave explicit reconciliation.
        self.new_meeting();p,r=self.source();self.import_ref(p,r,enabled=True,owner_confirmed=True)
        b=self.request_body(r,photo=False,notes=False)
        path="/meetings/"+self.mid+"/prepare-transcript"
        def route_race(ctx,event,revision,key):
            result=actual(ctx,event,revision,key)
            if event["type"]=="postseal_transfer_authorized":
                self.routes.select_agent(self.owner,self.mid,None)
            return result
        with patch.object(self.journal,"append",side_effect=route_race):
            self.owner_api("POST",path,body=b,expected=403)
        self.assertIsNone(self.routes.view(self.owner,self.mid).route.selected_config_id)
        self.assertEqual(self.journal.project(self.ctx,self.mid)["transfer_state"],"authorized")
        with self.journal.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM capture_ready_outbox").fetchone()[0],0)
