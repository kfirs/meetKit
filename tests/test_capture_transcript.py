"""Synthetic native READY reference, actual MCP/ASGI read and result history."""
import asyncio
from mcp.shared.memory import create_connected_server_and_client_session
import test_capture_delivery_client as fixture
from backend import event_journal as j
from backend.capture_transcript import TranscriptRef, import_transcript_fixture, initialize_capture_transcripts, TranscriptDenied
from backend.capture_delivery_client import DeliveryPlan, LocalCaptureDeliveryClient, ReturnIntent, DeliveryDenied
from backend.capture_handoff import ReturnUpdate, ReturnKind, CaptureHandoffRejected
from backend.capture_returns import InsightsPayload, InsightEntry

class TranscriptTests(fixture.ClientJourneyTests):
    test_agent_origin_lost_callback_receipt_manual_same_retry=None
    test_owner_manual_narrow_selection_no_raw_audio_or_implicit_fallback=None
    test_revoke_expiry_and_no_transcript_scope_fabrication=None
    test_same_session_failure_exact_retry_but_fresh_failed_binding_denied=None
    test_reject_malformed_receipt_and_no_unselected_reads=None
    test_stale_same_scopes_selection_never_ack_claim_manifest_or_callback=None
    def setUp(self):
        super().setUp();initialize_capture_transcripts(self.journal)
        # independent configuration for explicit transcript-only scope
        self.cfg=self.routes.configure_agent(self.owner,principal_id="transcript-agent",display_name="Transcript agent")
        self.routes.set_availability(self.owner,self.cfg.config_id,available=True)
        from backend.control_protocol import Actor,Role
        import secrets
        from backend.control_transport import TestCredential
        self.actors["transcript"]=Actor(Role.AGENT,self.tenant,"transcript-agent")
        self.tokens["transcript"]=secrets.token_urlsafe(32)
        self.credentials+= (TestCredential(self.actors["transcript"],self.tokens["transcript"]),)
        self.scopes=("capture_manifest","capture_photo","capture_transcript")
        self.coord.configure_capture_capability(self.owner,self.cfg.config_id,scopes=self.scopes,capability_confirmed=True)
    def source(self,agent_origin=False):
        self.source_finish=self.assemble(agent_origin=agent_origin,auto_consent=False)
        v=self.journal.project(self.ctx,self.mid);m=v["sealed_manifest"];e=m["segments"][0]
        segment={k:e[k] for k in ("segment_id","media_id","sha256","size_bytes","duration_ms","active_start_ms")}
        segment.update(clock_epoch=e["epoch"],observed_clock_start_ms=e["start_ms"],observed_clock_end_ms=e["end_ms"],selected_pcm_start_sample=0,selected_pcm_end_sample=e["duration_ms"]*16)
        ident={"tenant_id":self.tenant,"meeting_id":self.mid,"capture_source_id":self.device_id,
               "sealed_revision":m["sealed_revision"],"sealed_digest":v["sealed_digest"],"fixture_kind":"host_test_only",
               "selected_original_media":[segment],"selected_pcm_samples":e["duration_ms"]*16,"contract":"fixture-native-transcript","model":{"family":"synthetic-fixture"}}
        p={"schema_version":1,"transcript_version_id":fixture.journey.uid(),"source_identity":ident,"request_key":j.digest(ident),
           "scope":"local_lab_only","quality":"unqualified","review_required":True,"content_state":"transcribed_unverified","text":"Synthetic transcript.","token_timing":"unavailable","unknown_token_starts":0,"tokens":[]}
        ref=TranscriptRef(p["transcript_version_id"],j.digest(p),m["sealed_revision"],v["sealed_digest"])
        return p,ref
    def import_ref(self,p,r,**kw):
        import_transcript_fixture(self.journal,self.owner,self.ctx,self.mid,r,resolve_verified_native=lambda _:p,**kw)
    def test_explicit_selected_transcript_photo_and_result_after_restart(self):
        p,r=self.source()
        with self.assertRaises(TranscriptDenied):self.import_ref(p,r)
        self.import_ref(p,r,enabled=True,owner_confirmed=True)
        ids=tuple(sorted((r.version_id,self.photo)))
        with self.assertRaises(CaptureHandoffRejected):
            self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.cfg.config_id,scopes=self.scopes,item_ids=ids,owner_approved=True)
        d=self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.cfg.config_id,scopes=self.scopes,item_ids=ids,owner_approved=True,transcript=r)
        plan=DeliveryPlan(d,r.sealed_digest,self.scopes,ids,r)
        async def run():
            async with create_connected_server_and_client_session(self.server(d,"other")) as wrong:
                with self.assertRaises(DeliveryDenied):await LocalCaptureDeliveryClient(wrong,plan,enabled=True).receive_selected(owner_selected=True)
            async with create_connected_server_and_client_session(self.server(d,"transcript")) as c:
                u=LocalCaptureDeliveryClient(c,plan,enabled=True)
                b=await u.receive_selected(owner_selected=True)
                self.assertEqual({i["item_id"] for i in b.manifest["items"]},set(ids))
                self.assertEqual([(a.item_id,a.content) for a in b.originals],[(self.photo,self.png)])
                self.assertNotIn(self.audio,self.media_resolutions)
                t=next(x for x in b.manifest["items"] if x["kind"]=="transcript")
                self.assertEqual(t["text"],p["text"]);self.assertEqual(t["payload_digest"],r.payload_digest)
                self.assertIn("derived transcript text is unqualified and review-required",b.manifest["timing_note"])
                self.assertIn("trusted fixture resolver",b.manifest["timing_note"])
                result=InsightsPayload("Synthetic result",(InsightEntry("observation","Transcript evidence.",(r.version_id,)),))
                update=ReturnIntent(plan,ReturnUpdate(1,ReturnKind.COMPLETE,ids,fixture.journey.uid(),result.digest,None,result))
                out=await u.return_selected(update,send_confirmed=True)
                self.assertEqual(out["phase"],"complete")
        asyncio.run(run())
        fresh=self.new_coordinator()
        self.assertEqual(fresh.owner_results(self.owner,self.mid)[0].payload.entries[0].evidence_ids,(r.version_id,))
    def test_stale_payload_and_wrong_source_denied(self):
        p,r=self.source()
        with self.assertRaises(TranscriptDenied):self.import_ref({**p,"text":"tampered"},r,enabled=True,owner_confirmed=True)
        self.import_ref(p,r,enabled=True,owner_confirmed=True)
        wrong=TranscriptRef(r.version_id,"0"*64,r.sealed_revision,r.sealed_digest)
        with self.assertRaises(CaptureHandoffRejected):
            self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.cfg.config_id,scopes=self.scopes,item_ids=(r.version_id,),owner_approved=True,transcript=wrong)

    def test_stale_client_digest_revocation_replay_and_deletion(self):
        p,r=self.source();self.import_ref(p,r,enabled=True,owner_confirmed=True)
        ids=(r.version_id,)
        d=self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.cfg.config_id,scopes=self.scopes,item_ids=ids,owner_approved=True,transcript=r)
        good=DeliveryPlan(d,r.sealed_digest,self.scopes,ids,r)
        stale=DeliveryPlan(d,r.sealed_digest,self.scopes,ids,TranscriptRef(r.version_id,"0"*64,r.sealed_revision,r.sealed_digest))
        async def run():
            async with create_connected_server_and_client_session(self.server(d,"transcript")) as c:
                with self.assertRaises(DeliveryDenied):await LocalCaptureDeliveryClient(c,stale,enabled=True).receive_selected(owner_selected=True)
                self.assertFalse(self.coord.status(self.owner,d.correlation_id).claimed)
                u=LocalCaptureDeliveryClient(c,good,enabled=True)
                b=await u.receive_selected(owner_selected=True);self.assertEqual(b.originals,())
                result=InsightsPayload("Synthetic only",())
                intent=ReturnIntent(good,ReturnUpdate(1,ReturnKind.COMPLETE,ids,fixture.journey.uid(),result.digest,None,result))
                receipt=await u.return_selected(intent,send_confirmed=True)
                self.assertEqual(await u.return_selected(intent,send_confirmed=True),receipt)
                self.coord.revoke_capture_consent(self.owner,self.mid)
                with self.assertRaises(DeliveryDenied):await u.return_selected(intent,send_confirmed=True)
        asyncio.run(run())
        self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        self.push("meeting_deleted",{},80020)
        with self.journal.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM capture_transcript_versions").fetchone()[0],0)
