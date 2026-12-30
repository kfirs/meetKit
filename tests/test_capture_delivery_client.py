"""Real local SDK client workflow; synthetic original bytes and durable receipts."""
import asyncio
from unittest.mock import patch
from mcp.shared.memory import create_connected_server_and_client_session

import test_capture_mcp as mcp
import test_capture_only_journey as journey
from backend.capture_delivery_client import DeliveryDenied, DeliveryPlan, LocalCaptureDeliveryClient, ReturnIntent
from backend.capture_handoff import ReturnUpdate, ReturnKind, FailureCode, CaptureHandoffRejected
from backend.capture_returns import InsightsPayload, InsightEntry


class ClientJourneyTests(mcp.MCPTests):
    test_concurrent_sessions_have_separate_proofs=None
    test_same_server_reconnect_requires_own_resolve=None
    test_sdk_full_agent_capture_return_retry=None
    test_sdk_explicit_binding_wrong_principal_disabled_and_errors_redacted=None
    test_sdk_revoke_and_expiry=None
    test_sdk_terminal_failure_exact_retry_only=None

    def plan(self,d,scopes=journey.CAPTURE_SCOPES,items=None):
        view=self.journal.project(self.ctx,self.mid)
        return DeliveryPlan(d,view["sealed_digest"],scopes,items or self.selected)

    def intent(self,p,kind=ReturnKind.COMPLETE):
        if kind is ReturnKind.FAILED:
            return ReturnIntent(p,ReturnUpdate(1,kind,(),failure_code=FailureCode.ANALYSIS_FAILED))
        result=InsightsPayload("Synthetic insight review only",(InsightEntry("observation","Selected content checked.",(self.note,)),))
        return ReturnIntent(p,ReturnUpdate(1,kind,p.item_ids,journey.uid(),result.digest,None,result))

    def durable(self,d):
        with self.journal.connect() as c:
            row=c.execute("SELECT event_id,state FROM capture_ready_outbox WHERE tenant_id=? AND meeting_id=?",
                          (self.tenant,self.mid)).fetchone()
            self.assertEqual(tuple(row),(d.correlation_id,"disabled"))

    def test_agent_origin_lost_callback_receipt_manual_same_retry(self):
        d=self.ready();p=self.plan(d);self.durable(d)
        intent=self.intent(p);s=self.server(d)
        async def run():
            async with create_connected_server_and_client_session(self.server(d,"other")) as wrong:
                with self.assertRaises(DeliveryDenied):
                    await LocalCaptureDeliveryClient(wrong,p,enabled=True).receive_selected(owner_selected=True)
            async with create_connected_server_and_client_session(s) as c:
                client=LocalCaptureDeliveryClient(c,p,enabled=True)
                with self.assertRaises(DeliveryDenied):await client.receive_selected()
                result=await client.receive_selected(owner_selected=True)
                self.assertEqual({i["item_id"] for i in result.manifest["items"]},set(self.selected))
                self.assertEqual({x.item_id:x.content for x in result.originals},{self.audio:self.wav,self.photo:self.png})
                with self.assertRaises(DeliveryDenied):await client.return_selected(intent)
                actual=c.call_tool
                async def lost(name,arguments):
                    answer=await actual(name,arguments=arguments)
                    if name=="return_capture_insights":raise TimeoutError("synthetic lost callback receipt")
                    return answer
                with patch.object(c,"call_tool",side_effect=lost):
                    with self.assertRaises(DeliveryDenied):await client.return_selected(intent,send_confirmed=True)
                stored=self.coord.owner_results(self.owner,self.mid)
                self.assertEqual(len(stored),1);self.assertTrue(stored[0].confirmed)
                self.assertEqual(stored[0].result_id,intent.update.result_id)
            # No renewed claim or media retrieval; explicit exact retry in a
            # freshly resolved SDK session, with same original result identity.
            before=len(self.media_resolutions)
            async with create_connected_server_and_client_session(s) as c:
                u=LocalCaptureDeliveryClient(c,p,enabled=True)
                with patch.object(c,"call_tool",wraps=c.call_tool) as calls:
                    r=await u.return_selected(intent,send_confirmed=True)
                self.assertEqual([x.args[0] for x in calls.call_args_list],["resolve_capture","return_capture_insights"])
                self.assertEqual(r["phase"],"complete")
                # Existing coordinator rechecks media fingerprints on return,
                # but no media payload tool call is made.
                self.assertGreaterEqual(len(self.media_resolutions),before)
                with self.assertRaises(DeliveryDenied):await u.return_selected(self.intent(p),send_confirmed=True)
        asyncio.run(run())
        self.assertEqual(len(self.coord.owner_results(self.owner,self.mid)),1)
        self.durable(d)
        # Canonical history survives a new coordinator; the prior claimed
        # handoff cannot be automatically replayed after coordinator restart.
        fresh=self.new_coordinator()
        self.assertEqual(fresh.owner_results(self.owner,self.mid)[0].result_id,intent.update.result_id)
        with self.assertRaises(CaptureHandoffRejected) as blocked:
            fresh.recover_pending(self.owner,self.device,self.agent,d.correlation_id,owner_reauthenticated=True,
                 agent_reauthenticated=True,owner_confirmed=True,capability_confirmed=True)
        self.assertEqual(blocked.exception.code,"capture_reconciliation_required")

    def test_owner_manual_narrow_selection_no_raw_audio_or_implicit_fallback(self):
        self.assemble(agent_origin=False)
        scopes=("capture_manifest","capture_note","capture_photo")
        selected=tuple(sorted((self.note,self.photo)))
        d=self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.other_config.config_id,
                scopes=scopes,item_ids=selected,owner_approved=True)
        p=self.plan(d,scopes,selected);self.durable(d)
        async def run():
            async with create_connected_server_and_client_session(self.server(d,"agent")) as wrong:
                with self.assertRaises(DeliveryDenied):
                    await LocalCaptureDeliveryClient(wrong,p,enabled=True).receive_selected(owner_selected=True)
            async with create_connected_server_and_client_session(self.server(d,"other")) as good:
                with self.assertRaises(DeliveryDenied):
                    await LocalCaptureDeliveryClient(good,self.plan(d),enabled=True).receive_selected(owner_selected=True)
                client=LocalCaptureDeliveryClient(good,p,enabled=True)
                capture=await client.receive_selected(owner_selected=True)
                self.assertEqual({i["item_id"] for i in capture.manifest["items"]},set(selected))
                self.assertEqual([(a.item_id,a.content) for a in capture.originals],[(self.photo,self.png)])
                self.assertNotIn(self.audio,self.media_resolutions)
                r=await client.return_selected(self.intent(p),send_confirmed=True)
                self.assertEqual(r["phase"],"complete")
        asyncio.run(run())
        self.assertEqual(self.coord.owner_results(self.owner,self.mid)[0].agent_principal,self.other.subject_id)

    def test_revoke_expiry_and_no_transcript_scope_fabrication(self):
        d=self.ready();p=self.plan(d)
        with self.assertRaises(DeliveryDenied):
            self.plan(d,("capture_manifest","transcript"))
        async def revoke():
            async with create_connected_server_and_client_session(self.server(d)) as c:
                client=LocalCaptureDeliveryClient(c,p,enabled=True)
                await client.receive_selected(owner_selected=True)
                self.coord.revoke_capture_consent(self.owner,self.mid)
                with self.assertRaises(DeliveryDenied):await client.return_selected(self.intent(p),send_confirmed=True)
        asyncio.run(revoke())
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
        self.new_meeting();d=self.ready(agent_origin=False);p=self.plan(d)
        async def expired():
            async with create_connected_server_and_client_session(self.server(d,"other")) as c:
                client=LocalCaptureDeliveryClient(c,p,enabled=True)
                self.clock+=901
                with self.assertRaises(DeliveryDenied):await client.receive_selected(owner_selected=True)
        asyncio.run(expired())

    def test_same_session_failure_exact_retry_but_fresh_failed_binding_denied(self):
        d=self.ready();p=self.plan(d);u=self.intent(p,ReturnKind.FAILED);s=self.server(d)
        async def run():
            async with create_connected_server_and_client_session(s) as c:
                client=LocalCaptureDeliveryClient(c,p,enabled=True)
                await client.receive_selected(owner_selected=True)
                r=await client.return_selected(u,send_confirmed=True)
                self.assertEqual(r["phase"],"failed")
                self.assertEqual(await client.return_selected(u,send_confirmed=True),r)
            async with create_connected_server_and_client_session(s) as c:
                with self.assertRaises(DeliveryDenied):
                    await LocalCaptureDeliveryClient(c,p,enabled=True).return_selected(u,send_confirmed=True)
        asyncio.run(run())

    def test_reject_malformed_receipt_and_no_unselected_reads(self):
        d=self.ready();p=self.plan(d)
        async def run():
            async with create_connected_server_and_client_session(self.server(d)) as c:
                client=LocalCaptureDeliveryClient(c,p,enabled=True)
                actual=c.call_tool
                called=[]
                async def wrong_manifest(name,arguments):
                    called.append(name)
                    result=await actual(name,arguments=arguments)
                    if name=="read_capture_manifest":
                        data=dict(result.structuredContent)
                        data["items"]=[*data["items"],{"item_id":self.hidden_photo,"kind":"photo"}]
                        return result.model_copy(update={"structuredContent":data})
                    return result
                with patch.object(c,"call_tool",side_effect=wrong_manifest):
                    with self.assertRaises(DeliveryDenied):await client.receive_selected(owner_selected=True)
                self.assertNotIn("read_capture_original",called)
                async def wrong_chunk(name,arguments):
                    result=await actual(name,arguments=arguments)
                    if name=="read_capture_original":
                        data=dict(result.structuredContent);data["offset"]+=1
                        return result.model_copy(update={"structuredContent":data})
                    return result
                with patch.object(c,"call_tool",side_effect=wrong_chunk):
                    with self.assertRaises(DeliveryDenied):await client.receive_selected(owner_selected=True)
                self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
                self.assertNotIn(self.hidden_photo,self.media_resolutions)
        asyncio.run(run())

    def test_stale_same_scopes_selection_never_ack_claim_manifest_or_callback(self):
        d=self.ready();correct=self.plan(d)
        # Same canonical seal, correlation and permitted scopes, but narrower
        # or disjoint stale local expected selection (all IDs valid UUIDs).
        narrow=self.plan(d,items=(self.note,))
        disjoint=self.plan(d,items=(self.hidden_note,))
        async def run():
            async with create_connected_server_and_client_session(self.server(d)) as c:
                for stale in (narrow,disjoint):
                    client=LocalCaptureDeliveryClient(c,stale,enabled=True)
                    with patch.object(c,"call_tool",wraps=c.call_tool) as calls:
                        with self.assertRaises(DeliveryDenied):await client.receive_selected(owner_selected=True)
                    self.assertEqual([x.args[0] for x in calls.call_args_list],["resolve_capture"])
                    self.assertFalse(self.coord.status(self.owner,d.correlation_id).acknowledged)
                    self.assertFalse(self.coord.status(self.owner,d.correlation_id).claimed)
                    failure=self.intent(stale,ReturnKind.FAILED)
                    with patch.object(c,"call_tool",wraps=c.call_tool) as calls:
                        with self.assertRaises(DeliveryDenied):await client.return_selected(failure,send_confirmed=True)
                    self.assertEqual([x.args[0] for x in calls.call_args_list],["resolve_capture"])
                self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
                good=LocalCaptureDeliveryClient(c,correct,enabled=True)
                h=await good.resolve()
                self.assertEqual(set(h),{"synthetic_only","doorbell","sealed_digest","scopes","selection_digest"})
                for item in self.selected:
                    self.assertNotIn(item,str(h))
                capture=await good.receive_selected(owner_selected=True)
                self.assertEqual({e["item_id"] for e in capture.manifest["items"]},set(correct.item_ids))
        asyncio.run(run())
