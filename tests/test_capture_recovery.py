"""File-backed synthetic pending recovery, actual control ACK/ready/result stores."""
import json
import sqlite3
import unittest
import test_capture_only_journey as journey

from backend.capture_recovery import RecoverableCaptureHandoffCoordinator, initialize_capture_recovery
from backend.capture_handoff import CaptureHandoffRejected, Phase, ReturnKind
from backend.capture_returns import CaptureReturnStore
from backend.control_protocol import CaptureState
from backend.control_store import DurableControlStore
from backend.event_journal import Journal


class RecoveryTests(journey.CaptureOnlyJourneyTests):
    # Reuse independent infrastructure/fixture builders, not rerun its
    # unrelated test methods as recovery cases.
    test_agent_origin_full_artifacts_external_return_followup_and_delete=None
    test_owner_manual_route_and_new_meeting_does_not_replace_prior_result=None
    test_actual_sqlite_return_failure_not_ready_exact_retry=None
    test_missing_verified_original_never_exposes_doorbell=None
    test_revoke_mid_chunk_prevents_resume_and_return=None

    def setUp(self):
        super().setUp();initialize_capture_recovery(self.journal)
        self.clock_epoch=journey.uid()
        self.coord=RecoverableCaptureHandoffCoordinator(self.control,self.route_db,self.journal,media_path=self.resolve_media,clock=lambda:self.clock,clock_epoch=self.clock_epoch)
        self.routes=self.coord.routing;self.extra=[]
        for cfg in (self.agent_config,self.other_config):
            self.coord.configure_capture_capability(self.owner,cfg.config_id,scopes=journey.CAPTURE_SCOPES,capability_confirmed=True)

    def tearDown(self):
        for c in self.extra:c.close()
        super().tearDown()

    def restart(self,*,epoch=None,control_restart=False):
        control=self.control
        if control_restart:
            conn=sqlite3.connect(self.root/"control.db",check_same_thread=False);self.extra.append(conn)
            control=DurableControlStore(conn,recover_existing=True,clock=lambda:self.clock,wall_clock=lambda:self.wall)
        route=sqlite3.connect(self.root/"routing.db");self.extra.append(route)
        return RecoverableCaptureHandoffCoordinator(control,route,Journal(self.journal_path),media_path=self.resolve_media,clock=lambda:self.clock,clock_epoch=epoch or self.clock_epoch),control

    def recovery(self,c,d,agent=None,**changes):
        args={"owner_reauthenticated":True,"agent_reauthenticated":True,"owner_confirmed":True,"capability_confirmed":True};args.update(changes)
        return c.recover_pending(self.owner,self.device,agent or self.other,d.correlation_id,**args)

    def test_file_backed_ack_before_restart_does_not_fabricate_ack(self):
        d=self.ready(agent_origin=False)
        h=self.coord.resolve_doorbell(self.other,d.correlation_id,sealed_revision=d.sealed_revision)
        args={"sealed_revision":d.sealed_revision,"sealed_digest":h.sealed_digest}
        self.coord.acknowledge(self.other,d.correlation_id,**args)
        fresh,_=self.restart();self.clock+=10
        self.deny("explicit_capture_reauthentication_required",lambda:self.recovery(fresh,d,agent_reauthenticated=False))
        self.deny("capture_recovery_identity_changed",lambda:self.recovery(fresh,d,self.agent))
        state=self.recovery(fresh,d)
        self.assertEqual(state.doorbell,d);self.assertEqual(state.phase,Phase.READY);self.assertFalse(state.acknowledged);self.assertFalse(state.claimed)
        self.assertEqual(self.coord.status(self.owner,d.correlation_id).phase,Phase.BLOCKED)
        self.deny("capture_ack_required",lambda:fresh.claim(self.other,d.correlation_id,**args))
        fresh.acknowledge(self.other,d.correlation_id,**args);fresh.claim(self.other,d.correlation_id,**args)
        self.assertEqual(fresh.read_media(self.other,d.correlation_id,item_id=self.audio,offset=0,limit=10,**args),self.wav[:10])

    def narrow_pending(self,scopes,items):
        self.assemble(agent_origin=False)
        return self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.other_config.config_id,scopes=scopes,item_ids=items,owner_approved=True)

    def test_recovery_preserves_existing_equal_or_broader_configuration_ceiling(self):
        narrow=("capture_manifest","capture_note")
        d=self.narrow_pending(narrow,(self.note,))
        fresh,_=self.restart()
        original=fresh.configure_capture_capability(self.owner,self.other_config.config_id,scopes=journey.CAPTURE_SCOPES,capability_confirmed=True)
        state=self.recovery(fresh,d)
        self.assertEqual(state.doorbell,d)
        self.assertEqual(fresh._capabilities[(self.owner.owner_id,self.other_config.config_id)],original)
        h=fresh.resolve_doorbell(self.other,d.correlation_id,sealed_revision=d.sealed_revision)
        self.assertEqual(h.scopes,narrow)
        self.new_meeting();d2=self.narrow_pending(narrow,(self.note,))
        equal,_=self.restart()
        exact=equal.configure_capture_capability(self.owner,self.other_config.config_id,scopes=narrow,capability_confirmed=True)
        self.recovery(equal,d2)
        self.assertEqual(equal._capabilities[(self.owner.owner_id,self.other_config.config_id)],exact)

    def test_two_disjoint_pending_meetings_recover_in_same_runtime_without_global_widening(self):
        note=self.note
        d1=self.narrow_pending(("capture_manifest","capture_note"),(note,))
        self.new_meeting();audio=self.audio
        d2=self.narrow_pending(("capture_audio","capture_manifest"),(audio,))
        fresh,_=self.restart()
        self.recovery(fresh,d1);self.recovery(fresh,d2)
        self.assertNotIn((self.owner.owner_id,self.other_config.config_id),fresh._capabilities)
        for d,iid,scopes in ((d1,note,("capture_manifest","capture_note")),(d2,audio,("capture_audio","capture_manifest"))):
            hand=fresh.resolve_doorbell(self.other,d.correlation_id,sealed_revision=d.sealed_revision)
            self.assertEqual(hand.scopes,scopes)
            args={"sealed_revision":d.sealed_revision,"sealed_digest":hand.sealed_digest}
            fresh.acknowledge(self.other,d.correlation_id,**args);fresh.claim(self.other,d.correlation_id,**args)
            manifest=json.loads(fresh.read_manifest(self.other,d.correlation_id,**args))
            self.assertEqual([x["item_id"] for x in manifest["items"]],[iid])
        # Recovery admission cannot authorize an unrelated ordinary session.
        self.assertIsNone(fresh._capture_capability_for_route(self.owner,journey.uid(),self.other_config.config_id))

    def test_recovery_cannot_exceed_existing_configuration_ceiling(self):
        d=self.narrow_pending(("capture_audio","capture_manifest"),(self.audio,))
        fresh,_=self.restart()
        ordinary=fresh.configure_capture_capability(self.owner,self.other_config.config_id,scopes=("capture_manifest","capture_note"),capability_confirmed=True)
        self.deny("capture_capability_or_route_unavailable",lambda:self.recovery(fresh,d))
        self.assertEqual(fresh._capabilities[(self.owner.owner_id,self.other_config.config_id)],ordinary)
        self.assertEqual(fresh._recovery_capabilities,{})
        self.deny("capture_handoff_not_found",lambda:fresh.status(self.owner,d.correlation_id))

    def test_agent_origin_requires_current_device_proof_after_control_restart(self):
        d=self.ready()
        fresh,control=self.restart(control_restart=True);self.clock+=10
        self.deny("current_sealed_observation_required",lambda:self.recovery(fresh,d,self.agent))
        control.observe_local(self.device,state=CaptureState.SEALED,meeting_id=self.mid,revision=4)
        state=self.recovery(fresh,d,self.agent)
        self.assertEqual(state.doorbell,d);self.assertFalse(state.acknowledged)

    def test_expiry_and_clock_epoch_never_extend_window(self):
        d=self.ready(agent_origin=False)
        bad,_=self.restart(epoch=journey.uid())
        self.deny("capture_recovery_expired_or_clock_changed",lambda:self.recovery(bad,d))
        self.clock-=1
        rollback,_=self.restart()
        self.deny("capture_recovery_expired_or_clock_changed",lambda:self.recovery(rollback,d))
        self.clock+=900
        fresh,_=self.restart();self.assertEqual(self.recovery(fresh,d).phase,Phase.READY)
        self.clock+=1
        self.assertEqual(fresh.status(self.owner,d.correlation_id).phase,Phase.TIMED_OUT)
        next_process,_=self.restart()
        self.deny("capture_recovery_expired_or_clock_changed",lambda:self.recovery(next_process,d))

    def test_claim_intent_and_interrupted_confirmation_stay_blocked(self):
        d=self.ready(agent_origin=False);args=self.claim(d,self.other)
        update=self.result(ReturnKind.PARTIAL,1,(self.audio,),"Confirmed partial")
        self.submit(d,self.other,args,update)
        final=self.result(ReturnKind.COMPLETE,2,self.selected,"Unconfirmed")
        with self.journal.connect() as c:c.execute("CREATE TRIGGER recovery_fail_confirm BEFORE INSERT ON capture_return_confirmations BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        self.deny("returned_result_persistence_failed",lambda:self.submit(d,self.other,args,final))
        fresh,_=self.restart()
        self.deny("capture_reconciliation_required",lambda:self.recovery(fresh,d))
        self.assertEqual([r.payload for r in CaptureReturnStore(Journal(self.journal_path)).owner_results(self.owner,self.mid)],[update.payload])

    def test_checkpoint_failure_never_exposes_session_or_reconstructs(self):
        self.assemble(agent_origin=False)
        with self.journal.connect() as c:c.execute("CREATE TRIGGER inject_checkpoint_failure BEFORE INSERT ON capture_pending_recovery BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        self.deny("capture_recovery_checkpoint_failed",lambda:self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.other_config.config_id,scopes=journey.CAPTURE_SCOPES,item_ids=self.selected,owner_approved=True))
        with self.journal.connect() as c:
            event=c.execute("SELECT event_id FROM capture_ready_outbox").fetchone()[0]
            self.assertEqual(c.execute("SELECT count(*) FROM capture_pending_recovery").fetchone()[0],0)
        self.deny("capture_handoff_not_found",lambda:self.coord.status(self.owner,event))
        fresh,_=self.restart();self.deny("capture_recovery_not_found",lambda:fresh.recover_pending(self.owner,self.device,self.other,event,owner_reauthenticated=True,agent_reauthenticated=True,owner_confirmed=True,capability_confirmed=True))

    def test_claim_without_any_result_blocks_replay(self):
        d=self.ready(agent_origin=False);self.claim(d,self.other)
        fresh,_=self.restart();self.deny("capture_reconciliation_required",lambda:self.recovery(fresh,d))

    def test_missing_original_route_change_and_terminal_delete(self):
        d=self.ready(agent_origin=False)
        fresh,_=self.restart();self.routes.set_availability(self.owner,self.other_config.config_id,available=False)
        self.deny("capture_capability_or_route_unavailable",lambda:self.recovery(fresh,d))
        self.routes.set_availability(self.owner,self.other_config.config_id,available=True)
        slot=next(s for s in self.slots if s.media_id==self.audio and s.role=="original")
        (self.root/"managed"/slot.name).unlink()
        self.deny("capture_artifact_access_unavailable",lambda:self.recovery(fresh,d))
        self.push("meeting_deleted",{},80020)
        self.deny("capture_recovery_not_found",lambda:self.recovery(fresh,d))
        with self.journal.connect() as c:self.assertEqual(c.execute("SELECT count(*) FROM capture_pending_recovery").fetchone()[0],0)

if __name__=="__main__":unittest.main()
