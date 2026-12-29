"""Capture-only end-to-end synthetic HTTP/SQLite fixture; no network/model/media."""
import json
import secrets
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.control_protocol import Actor, Role
from backend.control_store import DurableControlStore, setup_schema
from backend.control_transport import TestCredential as Credential, create_local_test_app
from backend.agent_routing import setup_routing_schema
from backend.event_journal import CaptureContext, DDL, Journal, _Connection
from backend.capture_ready import initialize_capture_ready
from backend.capture_returns import InsightEntry, InsightsPayload, CaptureReturnStore, ReturnRejected, initialize_capture_returns
from backend.capture_handoff import (
    CaptureHandoffCoordinator, CaptureHandoffRejected, FailureCode, Phase, ReturnKind, ReturnUpdate,
)


PREFIX="/local-test/control"
SCOPES=("capture_manifest","capture_note")


def u():return str(uuid4())


class SyntheticJournal(Journal):
    def __init__(self):
        self.location="file:capture-handoff-"+u()+"?mode=memory&cache=shared"
        self.anchor=sqlite3.connect(self.location,uri=True)
        self.anchor.executescript(DDL)
    def connect(self):
        c=sqlite3.connect(self.location,uri=True,isolation_level=None,timeout=5)
        c.row_factory=sqlite3.Row;c.execute("PRAGMA foreign_keys=ON")
        return _Connection(c)
    def close(self):self.anchor.close()


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tick=100.;self.wall=1000.
        tenant=u();foreign=u()
        self.owner=Actor(Role.OWNER,tenant,tenant)
        self.agent=Actor(Role.AGENT,tenant,"initiating-agent")
        self.default=Actor(Role.AGENT,tenant,"default-agent")
        self.device=Actor(Role.DEVICE,tenant,u())
        self.foreign=Actor(Role.OWNER,foreign,foreign)
        self.foreign_agent=Actor(Role.AGENT,foreign,"initiating-agent")
        self.actors={k:getattr(self,k) for k in ("owner","agent","default","device","foreign","foreign_agent")}
        self.tokens={k:secrets.token_urlsafe(32) for k in self.actors}
        self.control_conn=sqlite3.connect(":memory:",check_same_thread=False);setup_schema(self.control_conn)
        self.control=DurableControlStore(self.control_conn,clock=lambda:self.tick,wall_clock=lambda:self.wall)
        app=create_local_test_app(self.control,tuple(Credential(a,self.tokens[k]) for k,a in self.actors.items()))
        self.client=TestClient(app,base_url="http://localhost",client=("127.0.0.1",50000))
        self.routing_conn=sqlite3.connect(":memory:");setup_routing_schema(self.routing_conn)
        self.journal=SyntheticJournal();initialize_capture_ready(self.journal);initialize_capture_returns(self.journal)
        self.coord=CaptureHandoffCoordinator(self.control,self.routing_conn,self.journal,
                                             media_path=self.forbid_media,clock=lambda:self.tick)
        self.r=self.coord.routing
        self.agent_config=self.r.configure_agent(self.owner,principal_id=self.agent.subject_id,display_name="Initiator")
        self.r.set_availability(self.owner,self.agent_config.config_id,available=True)
        self.default_config=self.r.configure_agent(self.owner,principal_id=self.default.subject_id,display_name="Default")
        self.r.set_availability(self.owner,self.default_config.config_id,available=True)
        self.r.set_default(self.owner,self.default_config.config_id)
        self.coord.configure_capture_capability(self.owner,self.agent_config.config_id,scopes=SCOPES,capability_confirmed=True)
        self.mid=u();self.ctx=CaptureContext(tenant,self.device.subject_id);self.epoch=u();self.consent=u();self.rev=0
        self.note=u();self.excluded=u()
        self.ok("POST","/devices/register","device")
        offer=self.ok("POST","/pairings/offer","owner",{"device_id":self.device.subject_id,"agent_id":self.agent.subject_id})["offer"]
        self.grant=self.ok("POST","/pairings/"+offer["offer_id"]+"/accept","device",{
            "confirmed_agent_id":self.agent.subject_id,"visible_owner_confirmation":True})["grant"]["grant_id"]
    def tearDown(self):
        self.client.close();self.control_conn.close();self.routing_conn.close();self.journal.close()
    def forbid_media(self,*_):self.fail("note-only fixture must not read media bytes")
    def ok(self,method,path,actor,body=None):
        kwargs={} if body is None else {"json":body}
        response=self.client.request(method,PREFIX+path,headers={"Authorization":"Bearer "+self.tokens[actor]},**kwargs)
        self.assertEqual(response.status_code,200,response.text);return response.json()
    def command(self,action,meeting,rev,state,result_rev,visible):
        i=self.ok("POST","/grants/"+self.grant+"/intents","owner",{"action":action,"meeting_id":meeting,
                  "expected_revision":rev,"request_id":u()})["intent"]
        c=self.ok("POST","/intents/"+i["intent_id"]+"/issue","agent")["command"]
        path="/commands/"+c["command_id"];self.ok("POST",path+"/deliver","device")
        self.ok("POST",path+"/authorize","device",{"visible_owner_confirmation":visible,"consent_confirmed":visible})
        self.ok("POST",path+"/ack","device",{"state":state,"meeting_id":self.mid,"revision":result_rev,
                   "visible_owner_confirmation":visible,"consent_confirmed":visible})
        return c["command_id"]
    def start(self,agent=True):
        self.agent_origin=agent
        if agent:
            self.start_id=self.command("START_REQUEST",None,0,"RECORDING",1,True)
            route=self.coord.start_agent_route(self.owner,self.device,self.agent,start_command_id=self.start_id,capture_confirmed=True)
        else:
            route=self.coord.start_owner_route(self.owner,self.device,meeting_id=self.mid,capture_confirmed=True)
        self.push("meeting_created",{"title":"Synthetic fixture"},0,ref=None)
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        return route
    def event(self,kind,payload,t,ref="consent"):
        return {"schema_version":1,"tenant_id":self.ctx.tenant_id,"meeting_id":self.mid,"event_id":u(),
                "sequence":self.rev+1,"expected_revision":self.rev,"type":kind,"capture_source_id":self.ctx.capture_source_id,
                "clock_epoch":self.epoch,"monotonic_start_ms":t,"monotonic_end_ms":t,
                "display_utc":"2026-01-01T10:00:00+00:00","consent_ref":self.consent if ref=="consent" else ref,"payload":payload}
    def push(self,kind,payload,t,ref="consent"):
        receipt=self.journal.append(self.ctx,self.event(kind,payload,t,ref),self.rev,u());self.rev+=1;return receipt
    def consent_auto(self,config=None,scopes=SCOPES):
        config=config or self.agent_config
        ev=self.event("sharing_selected",{"mode":"selected_agent","destination_id":config.config_id,"scopes":list(scopes)},2)
        result=self.coord.confirm_auto_capture(self.owner,self.mid,config_id=config.config_id,scopes=scopes,
                                                 sharing_event=ev,idempotency_key=u(),consent_confirmed=True)
        self.rev+=1;return result
    def seal(self):
        self.push("note_added",{"item_id":self.note,"text":"Review the checklist."},3)
        self.push("note_added",{"item_id":self.excluded,"text":"EXCLUDED_FIXTURE"},4)
        self.finish_id=self.command("FINISH_REQUEST",self.mid,1,"SEALED",2,False) if self.agent_origin else None
        self.push("capture_sealed",{"capture_stopped":True},10)
    def auto_ready(self):
        route=self.start();self.assertEqual(route.selected_config_id,self.agent_config.config_id)
        self.consent_auto();self.seal()
        self.doorbell=self.coord.prepare_auto_capture(self.owner,self.mid,item_ids=(self.note,),owner_approved=True,
                                                       finish_command_id=self.finish_id)
        self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        return self.doorbell
    def handshake(self,agent=None):
        agent=agent or self.agent;d=self.doorbell
        self.hand=self.coord.resolve_doorbell(agent,d.correlation_id,sealed_revision=d.sealed_revision)
        return self.hand
    def args(self):
        return {"sealed_revision":self.hand.doorbell.sealed_revision,"sealed_digest":self.hand.sealed_digest}
    def claim(self,agent=None):
        agent=agent or self.agent;self.handshake(agent)
        self.coord.acknowledge(agent,self.doorbell.correlation_id,**self.args())
        return self.coord.claim(agent,self.doorbell.correlation_id,**self.args())
    def insight(self,text="Review the checklist",evidence=None):
        return InsightsPayload("External agent result fixture",(InsightEntry("action_draft",text,evidence or (self.note,)),))
    def update(self,kind=ReturnKind.COMPLETE,seq=1,payload=None,processed=None):
        payload=payload or self.insight()
        return ReturnUpdate(seq,kind,processed or (self.note,),u(),payload.digest,None,payload)
    def returned(self,update,agent=None):
        return self.coord.return_update(agent or self.agent,self.doorbell.correlation_id,update=update,**self.args())
    def denied(self,code,fn):
        with self.assertRaises(CaptureHandoffRejected) as err:fn()
        self.assertEqual(err.exception.code,code)
    def test_capture_ready_id_only_and_claimed_manifest_scope(self):
        d=self.auto_ready();self.assertEqual(d.event,"capture.ready")
        self.assertEqual(set(d.__dict__),{"event","correlation_id","meeting_id","sealed_revision"})
        self.assertEqual(self.coord.status(self.owner,d.correlation_id).phase,Phase.READY)
        self.handshake()
        self.denied("capture_ack_required",lambda:self.coord.claim(self.agent,d.correlation_id,**self.args()))
        self.denied("capture_claim_required",lambda:self.coord.read_manifest(self.agent,d.correlation_id,**self.args()))
        self.claim()
        raw=self.coord.read_manifest(self.agent,d.correlation_id,**self.args())
        manifest=json.loads(raw);self.assertEqual([i["item_id"] for i in manifest["items"]],[self.note])
        self.assertIn("Review the checklist.",raw.decode())
        self.assertNotIn("EXCLUDED_FIXTURE",raw.decode())
        with self.assertRaises(CaptureHandoffRejected):
            self.coord.read_media(self.agent,d.correlation_id,item_id=self.excluded,**self.args())
        self.assertEqual(self.journal.project(self.ctx,self.mid)["delivery_selection"]["destination_id"],self.agent_config.config_id)
        self.assertEqual(self.coord.status(self.owner,d.correlation_id).delivery,"disabled")
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
    def test_result_content_persisted_before_complete_and_owner_review_followup(self):
        self.auto_ready();self.claim()
        p=self.update(ReturnKind.PARTIAL,1)
        state=self.returned(p);self.assertEqual(state.phase,Phase.PARTIAL)
        complete=self.update(ReturnKind.COMPLETE,2,payload=self.insight("Final checklist"))
        done=self.returned(complete);self.assertEqual(done.phase,Phase.COMPLETE)
        self.assertEqual(done.latest_return.payload.entries[0].text,"Final checklist")
        history=self.coord.history(self.owner)
        self.assertEqual(history[0].result_status,"complete");self.assertEqual(history[0].latest_result_revision,2)
        records=self.coord.owner_results(self.owner,self.mid)
        self.assertEqual([x.result_revision for x in records],[1,2])
        self.assertEqual(records[-1].payload,complete.payload);self.assertFalse(records[-1].reviewed)
        args=dict(sealed_revision=self.hand.doorbell.sealed_revision,result_revision=2,result_id=complete.result_id,
                  result_digest=complete.result_digest)
        self.denied("exact_reviewed_result_required",lambda:self.coord.followup_binding(
            self.owner,self.doorbell.correlation_id,followup_confirmed=True,**args))
        self.coord.review_complete(self.owner,self.doorbell.correlation_id,review_confirmed=True,**args)
        self.r.set_default(self.owner,self.default_config.config_id)
        binding=self.coord.followup_binding(self.owner,self.doorbell.correlation_id,followup_confirmed=True,**args)
        self.assertEqual(binding.agent_principal,self.agent.subject_id);self.assertEqual(binding.result_revision,2)
        self.assertTrue(self.coord.owner_results(self.owner,self.mid)[-1].reviewed)
    def test_duplicate_or_conflicting_returns_and_scope(self):
        self.auto_ready();self.claim()
        partial=self.update(ReturnKind.PARTIAL,1)
        first=self.returned(partial);self.assertEqual(first,self.returned(partial))
        self.denied("capture_return_conflict",lambda:self.returned(self.update(ReturnKind.PARTIAL,1)))
        invalid=self.update(ReturnKind.COMPLETE,2,payload=self.insight(evidence=(self.excluded,)))
        self.denied("capture_return_scope_or_digest_mismatch",lambda:self.returned(invalid))
        self.denied("capture_return_order_invalid",lambda:self.returned(self.update(ReturnKind.COMPLETE,3)))
        final=self.update(ReturnKind.COMPLETE,2);self.returned(final)
        self.assertEqual(len(self.coord.owner_results(self.owner,self.mid)),2)
        self.assertEqual(self.coord.status(self.owner,self.doorbell.correlation_id).phase,Phase.COMPLETE)
    def test_failed_return_and_timeout_do_not_retarget(self):
        self.auto_ready();self.claim()
        failure=ReturnUpdate(1,ReturnKind.FAILED,(),failure_code=FailureCode.UNSUPPORTED)
        result=self.returned(failure);self.assertEqual(result.phase,Phase.FAILED)
        self.assertEqual(result,self.returned(failure))
        self.denied("capture_handoff_terminal",lambda:self.coord.read_manifest(self.agent,self.doorbell.correlation_id,**self.args()))
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
    def test_timeout_and_wrong_correlation(self):
        self.auto_ready();self.handshake()
        self.denied("capture_correlation_denied",lambda:self.coord.acknowledge(
            self.default,self.doorbell.correlation_id,**self.args()))
        wrong={**self.args(),"sealed_revision":self.hand.doorbell.sealed_revision+1}
        self.denied("capture_correlation_denied",lambda:self.coord.acknowledge(self.agent,self.doorbell.correlation_id,**wrong))
        self.tick+=900
        self.assertEqual(self.coord.status(self.owner,self.doorbell.correlation_id).phase,Phase.TIMED_OUT)
        self.denied("capture_handoff_terminal",lambda:self.coord.acknowledge(self.agent,self.doorbell.correlation_id,**self.args()))
    def test_revoked_return_denies_and_terminal_consent_delete_purges_history(self):
        self.auto_ready();self.claim();complete=self.update();self.returned(complete)
        self.coord.revoke_capture_consent(self.owner,self.mid)
        self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        self.assertEqual(self.coord.status(self.owner,self.doorbell.correlation_id).phase,Phase.BLOCKED)
        self.denied("capture_handoff_terminal",lambda:self.returned(complete))
        self.assertEqual(len(self.coord.owner_results(self.owner,self.mid)),1)  # prior local owner result
        self.push("consent_revoked",{},20)
        self.denied("canonical_capture_unavailable",lambda:self.coord.status(self.owner,self.doorbell.correlation_id))
        self.denied("capture_handoff_not_found",lambda:self.coord.status(self.owner,self.doorbell.correlation_id))
        self.assertEqual(self.coord.history(self.owner),())
        with self.journal.connect() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM capture_return_results").fetchone()[0],0)
    def test_other_owner_history_and_result_read_denied(self):
        self.auto_ready();self.claim();self.returned(self.update())
        self.assertEqual(self.coord.history(self.foreign),())
        with self.assertRaises(ReturnRejected):self.coord.owner_results(self.foreign,self.mid)
        with self.assertRaises(ReturnRejected):self.coord.owner_results(self.foreign_agent,self.mid)
        self.denied("capture_correlation_denied",lambda:self.coord.resolve_doorbell(
            self.foreign_agent,self.doorbell.correlation_id,sealed_revision=self.doorbell.sealed_revision))
    def test_owner_history_keeps_prior_result_when_new_meeting_created(self):
        self.auto_ready();self.claim();old_mid=self.mid;self.returned(self.update())
        self.mid=u();self.epoch=u();self.consent=u();self.rev=0;self.note=u();self.excluded=u()
        self.start(agent=False);self.seal()
        history={h.meeting_id:h for h in self.coord.history(self.owner)}
        self.assertEqual(history[old_mid].result_status,"complete")
        self.assertIsNone(history[self.mid].latest_result_revision)
        self.assertEqual(len(self.coord.owner_results(self.owner,old_mid)),1)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
    def test_manual_agent_origin_same_initiator_no_auto_fallback(self):
        self.start();self.seal()
        self.denied("initiating_destination_frozen",lambda:self.coord.prepare_manual_capture(
            self.owner,self.mid,config_id=self.default_config.config_id,scopes=SCOPES,
            item_ids=(self.note,),owner_approved=True,finish_command_id=self.finish_id))
        self.doorbell=self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.agent_config.config_id,
            scopes=SCOPES,item_ids=(self.note,),owner_approved=True,finish_command_id=self.finish_id)
        self.assertEqual(self.journal.project(self.ctx,self.mid)["delivery_selection"]["selection"],"postseal")
        self.claim();self.returned(self.update())
        self.assertEqual(self.coord.history(self.owner)[0].result_status,"complete")
    def test_owner_local_captured_manual_explicit_capability(self):
        route=self.start(agent=False);self.assertEqual(route.selected_config_id,self.default_config.config_id);self.seal()
        self.denied("capture_capability_or_route_unavailable",lambda:self.coord.prepare_manual_capture(
            self.owner,self.mid,config_id=self.default_config.config_id,scopes=SCOPES,
            item_ids=(self.note,),owner_approved=True))
        self.coord.configure_capture_capability(self.owner,self.default_config.config_id,scopes=SCOPES,capability_confirmed=True)
        self.doorbell=self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.default_config.config_id,
            scopes=SCOPES,item_ids=(self.note,),owner_approved=True)
        self.claim(self.default);self.returned(self.update(),self.default)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid)[0].agent_principal,self.default.subject_id)
    def test_result_commit_failure_not_insights_ready_and_exact_retry(self):
        self.auto_ready();self.claim();update=self.update()
        with patch.object(self.coord._returns,"confirm",side_effect=RuntimeError("synthetic write failure")):
            self.denied("returned_result_persistence_failed",lambda:self.returned(update))
        self.assertEqual(self.coord.status(self.owner,self.doorbell.correlation_id).phase,Phase.CLAIMED)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
        self.assertIsNone(self.coord.history(self.owner)[0].latest_result_revision)
        result=self.returned(update);self.assertEqual(result.phase,Phase.COMPLETE)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid)[0].payload,update.payload)
    def test_capture_scope_cannot_use_report_grant_and_no_auto_fallback(self):
        self.start();self.seal()
        self.denied("explicit_capture_scopes_required",lambda:self.coord.prepare_manual_capture(
            self.owner,self.mid,config_id=self.agent_config.config_id,scopes=("report",),
            item_ids=(self.note,),owner_approved=True,finish_command_id=self.finish_id))
        self.denied("explicit_preseal_capture_consent_required",lambda:self.coord.prepare_auto_capture(
            self.owner,self.mid,item_ids=(self.note,),owner_approved=True,finish_command_id=self.finish_id))
        self.assertEqual(self.journal.project(self.ctx,self.mid)["transfer_state"],"local_only")

    def test_revoke_before_result_rejects_without_saved_insights(self):
        self.auto_ready();self.claim();update=self.update()
        self.coord.revoke_capture_consent(self.owner,self.mid)
        self.denied("capture_handoff_terminal",lambda:self.returned(update))
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())

    def test_wrong_seal_digest_cannot_return(self):
        self.auto_ready();self.claim();update=self.update()
        self.denied("capture_correlation_denied",lambda:self.coord.return_update(
            self.agent,self.doorbell.correlation_id,sealed_revision=self.doorbell.sealed_revision,
            sealed_digest="f"*64,update=update))
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())

    def test_history_persists_when_return_store_reopened(self):
        self.auto_ready();self.claim();update=self.update();self.returned(update)
        fresh=CaptureReturnStore(self.journal)
        self.assertEqual(fresh.owner_results(self.owner,self.mid)[0].payload,update.payload)
        self.assertEqual(fresh.history(self.owner)[0].result_status,"complete")

    def test_timeout_during_persist_unconfirmed_is_hidden(self):
        self.auto_ready();self.claim();update=self.update()
        original=self.coord._returns.persist
        def expired(*a,**kw):
            stored=original(*a,**kw);self.tick+=10000;return stored
        with patch.object(self.coord._returns,"persist",side_effect=expired):
            self.denied("capture_handoff_terminal",lambda:self.returned(update))
        self.assertEqual(self.coord.status(self.owner,self.doorbell.correlation_id).phase,Phase.TIMED_OUT)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())

    def test_deadline_passes_inside_confirmation_before_linearization(self):
        self.auto_ready();self.claim();update=self.update()
        original=self.coord._returns.confirm
        def late(*args,authorize,**kwargs):
            def expire_then_check():
                self.tick+=10000
                authorize()
            return original(*args,authorize=expire_then_check,**kwargs)
        with patch.object(self.coord._returns,"confirm",side_effect=late):
            self.denied("capture_handoff_terminal",lambda:self.returned(update))
        self.assertEqual(self.coord.status(self.owner,self.doorbell.correlation_id).phase,Phase.TIMED_OUT)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())

    def test_authority_loss_after_confirmation_keeps_accepted_owner_history(self):
        self.auto_ready();self.claim();update=self.update()
        original=self.coord._returns.confirm
        def lose_route_after(*args,**kwargs):
            value=original(*args,**kwargs)
            self.r.set_availability(self.owner,self.agent_config.config_id,available=False)
            return value
        with patch.object(self.coord._returns,"confirm",side_effect=lose_route_after):
            self.assertEqual(self.returned(update).phase,Phase.COMPLETE)
        self.assertEqual(self.coord.status(self.owner,self.doorbell.correlation_id).phase,Phase.BLOCKED)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid)[0].payload,update.payload)
        self.assertEqual(self.coord.history(self.owner)[0].result_status,"complete")

    def test_terminal_deletion_denies_previously_complete_status(self):
        self.auto_ready();self.claim();self.returned(self.update())
        self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        self.push("meeting_deleted",{},20)
        self.denied("canonical_capture_unavailable",lambda:self.coord.status(self.owner,self.doorbell.correlation_id))
        self.denied("capture_handoff_not_found",lambda:self.coord.status(self.owner,self.doorbell.correlation_id))
        self.assertEqual(self.coord.history(self.owner),())

    def test_terminal_consent_revocation_denies_previously_complete_status(self):
        self.auto_ready();self.claim();self.returned(self.update())
        self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        self.push("consent_revoked",{},20)
        self.denied("canonical_capture_unavailable",lambda:self.coord.status(self.owner,self.doorbell.correlation_id))
        self.assertEqual(self.coord.history(self.owner),())

    def test_authority_loss_inside_confirmation_keeps_return_unconfirmed(self):
        self.auto_ready();self.claim();update=self.update()
        original=self.coord._returns.confirm
        def lose_route(*args,authorize,**kwargs):
            def check():
                self.r.set_availability(self.owner,self.agent_config.config_id,available=False)
                authorize()
            return original(*args,authorize=check,**kwargs)
        with patch.object(self.coord._returns,"confirm",side_effect=lose_route):
            self.denied("capture_capability_or_route_unavailable",lambda:self.returned(update))
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
        self.assertEqual(self.coord.status(self.owner,self.doorbell.correlation_id).phase,Phase.BLOCKED)

    def test_status_rechecks_tombstone_when_authority_changes_mid_read(self):
        self.auto_ready();self.claim();self.returned(self.update())
        self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        original=self.coord._live
        def delete_before_return(session):
            self.push("meeting_deleted",{},20)
            return original(session)
        with patch.object(self.coord,"_live",side_effect=delete_before_return):
            self.denied("canonical_capture_unavailable",lambda:self.coord.status(self.owner,self.doorbell.correlation_id))
        self.assertEqual(self.coord.history(self.owner),())


if __name__=="__main__":unittest.main(verbosity=2)
