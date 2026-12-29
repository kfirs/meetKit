"""Synthetic event records only; no actual capture, media bytes or network."""
import copy
import sqlite3
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from backend.event_journal import CaptureContext, Journal, JournalError, initialize_store

def u(): return str(uuid4())
def audio(mid,duration=1000):
    return {"media_id":mid,"mime":"audio/mp4","size_bytes":1000,"sha256":"a"*64,"validated":True,"duration_ms":duration}
def photo(mid):
    return {"media_id":mid,"mime":"image/jpeg","size_bytes":1000,"sha256":"b"*64,"validated":True}

class EventTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/"events.db"
        initialize_store(self.path)
        self.ctx=CaptureContext(u(),u());self.mid=u();self.epoch=u();self.consent=u();self.revision=0
        self.j=Journal(self.path)
    def tearDown(self):self.temp.cleanup()
    def assertCode(self,code,fn):
        with self.assertRaises(JournalError) as e:fn()
        self.assertEqual(e.exception.code,code)
    def event(self,typ,payload=None,t=0,*,end=None,epoch=None,rev=None,consent="current",refs=None,wall="2026-01-01T10:00:00+00:00",
              ctx=None,mid=None):
        rev=self.revision if rev is None else rev;ctx=ctx or self.ctx
        return {"schema_version":1,"tenant_id":ctx.tenant_id,"meeting_id":mid or self.mid,"event_id":u(),
                "sequence":rev+1,"expected_revision":rev,"type":typ,"capture_source_id":ctx.capture_source_id,
                "clock_epoch":epoch or self.epoch,"monotonic_start_ms":t,"monotonic_end_ms":t if end is None else end,
                "display_utc":wall,"consent_ref":self.consent if consent=="current" else consent,
                "payload":payload or {},"evidence_refs":refs or []}
    def push(self,typ,payload=None,t=0,**kwargs):
        event=self.event(typ,payload,t,**kwargs)
        receipt=self.j.append(self.ctx,event,self.revision,u())
        self.revision+=1;return receipt
    def project(self): return self.j.project(self.ctx,self.mid)
    def create(self): return self.push("meeting_created",{"title":"Synthetic fixture"},consent=None)
    def start(self):
        self.create()
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
    def open(self,t=10):
        sid,mid=u(),u();self.push("segment_opened",{"segment_id":sid,"media_id":mid},t);return sid,mid
    def close(self,sid,mid,t=1010,duration=900):
        self.push("segment_closed",{"segment_id":sid,"media":audio(mid,duration)},t)

    def test_explicit_schema_no_implicit_creation(self):
        missing=Path(self.temp.name)/"missing.db"
        self.assertCode("schema_not_initialized",lambda:Journal(missing))
        self.assertFalse(missing.exists())
        with self.assertRaises(FileExistsError):initialize_store(self.path)

    def test_complete_timeline_projection_and_break_time(self):
        self.start()
        sid,m1=self.open()
        self.assertEqual(self.project()["status"],"OPEN_MEDIA")
        self.assertFalse(self.project()["capture_indicator_verified"])
        self.close(sid,m1)
        self.push("capture_paused",{"microphone_released":True},1011)
        ph,pm=u(),u()
        self.push("photo_requested",{"photo_id":ph,"media_id":pm},1100)
        self.push("photo_saved",{"photo_id":ph,"media":photo(pm)},1150,end=1190,refs=[m1])
        self.push("note_added",{"item_id":u(),"text":"A note during break"},1200,refs=[pm])
        self.push("capture_resumed",{"foreground_confirmed":True},2011)
        s2,m2=self.open(2020);self.close(s2,m2,3020,1000)
        receipt=self.push("capture_sealed",{"capture_stopped":True},3021)
        view=self.project();manifest=view["sealed_manifest"]
        self.assertEqual(view["status"],"SEALED")
        self.assertEqual(view["active_duration_ms"],1900)
        self.assertEqual(view["known_break_duration_ms"],1000)
        self.assertTrue(view["break_duration_complete"])
        self.assertEqual(manifest["segments"][1]["active_start_ms"],900)
        self.assertEqual(manifest["photos"][0]["timing"],"break")
        self.assertIsNone(manifest["photos"][0]["audio_link"])
        self.assertEqual(manifest["notes"][0]["timing"],"break")
        self.assertEqual(manifest["sealed_revision"],receipt["revision"])
        self.assertEqual(len(manifest["events"]),self.revision)
        self.assertEqual(view,Journal(self.path).project(self.ctx,self.mid))

    def test_idempotent_retry_after_revision_advance_and_restart(self):
        ev=self.event("meeting_created",{"title":"Fixture"},consent=None);key=u()
        r=self.j.append(self.ctx,ev,0,key);self.revision=1
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},2)
        again=Journal(self.path).append(self.ctx,copy.deepcopy(ev),0,key)
        self.assertEqual(r,again)
        self.assertEqual(self.project()["revision"],2)
        changed={**ev,"payload":{"title":"Changed"}}
        self.assertCode("idempotency_conflict",lambda:self.j.append(self.ctx,changed,0,key))
        self.assertCode("duplicate_event_id",lambda:self.j.append(self.ctx,ev,0,u()))

    def test_revision_and_sequence_conflicts(self):
        self.create()
        ev=self.event("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        stale={**ev,"expected_revision":0,"sequence":1}
        self.assertCode("revision_conflict",lambda:self.j.append(self.ctx,stale,0,u()))
        self.assertCode("contradictory_revision",lambda:self.j.append(self.ctx,ev,0,u()))
        self.assertCode("contradictory_sequence",lambda:self.j.append(self.ctx,{**ev,"sequence":3},1,u()))

    def test_consent_outcome_and_identity_enforced(self):
        self.create()
        ev=self.event("segment_opened",{"segment_id":u(),"media_id":u()},1,consent=None)
        self.assertCode("consent_required",lambda:self.j.append(self.ctx,ev,1,u()))
        ev=self.event("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":False},1)
        self.assertCode("explicit_confirmation_required",lambda:self.j.append(self.ctx,ev,1,u()))
        ev=self.event("consent_confirmed",{"consent_id":u(),"participant_consent_confirmed":True},1)
        self.assertCode("consent_mismatch",lambda:self.j.append(self.ctx,ev,1,u()))
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        ev=self.event("segment_opened",{"segment_id":u(),"media_id":u()},2,consent=u())
        self.assertCode("consent_mismatch",lambda:self.j.append(self.ctx,ev,2,u()))

    def test_no_seal_open_segment_photo_or_empty(self):
        self.start()
        empty=self.event("capture_sealed",{"capture_stopped":True},2)
        self.assertCode("empty_capture",lambda:self.j.append(self.ctx,empty,self.revision,u()))
        sid,m=self.open()
        ev=self.event("capture_sealed",{"capture_stopped":True},20)
        self.assertCode("invalid_transition",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        ev=self.event("capture_paused",{"microphone_released":True},20)
        self.assertCode("invalid_transition",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        self.close(sid,m)
        ph,pm=u(),u();self.push("photo_requested",{"photo_id":ph,"media_id":pm},1011)
        ev=self.event("capture_sealed",{"capture_stopped":True},1020)
        self.assertCode("open_media",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        self.push("photo_canceled",{"photo_id":ph},1021)
        self.push("capture_sealed",{"capture_stopped":True},1022)
        self.assertEqual(self.project()["sealed_manifest"]["photos"],[])

    def test_descriptor_mismatch_and_duplicate_media_are_rejected(self):
        self.start();sid,m=self.open()
        def attempt(desc,s=sid,t=1010):return self.j.append(self.ctx,self.event("segment_closed",{"segment_id":s,"media":desc},t),self.revision,u())
        self.assertCode("media_identity_conflict",lambda:attempt(audio(u())))
        self.assertCode("media_identity_conflict",lambda:attempt(audio(m),u()))
        self.assertCode("invalid_media_duration",lambda:attempt(audio(m,2000)))
        self.assertCode("invalid_checksum",lambda:attempt({**audio(m),"sha256":"wrong"}))
        self.assertCode("invalid_media_type",lambda:attempt({**audio(m),"mime":"image/png"}))
        self.assertCode("explicit_confirmation_required",lambda:attempt({**audio(m),"validated":False}))
        self.close(sid,m)
        event=self.event("segment_opened",{"segment_id":u(),"media_id":m},1011)
        self.assertCode("duplicate_item",lambda:self.j.append(self.ctx,event,self.revision,u()))
        self.assertEqual(self.project()["active_duration_ms"],900)

    def test_epoch_reset_interruption_and_explicit_discard(self):
        self.start();sid,closed=self.open();self.close(sid,closed)
        _,open_media=self.open(1020)
        ph,photo_media=u(),u();self.push("photo_requested",{"photo_id":ph,"media_id":photo_media},1030)
        new_epoch=u()
        ev=self.event("segment_closed",{"segment_id":u(),"media":audio(open_media)},2,epoch=new_epoch)
        self.assertCode("clock_epoch_conflict",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        old_epoch=self.epoch
        self.push("interrupted",{"reason":"process_restart"},2,epoch=new_epoch);self.epoch=new_epoch
        self.assertEqual(set(self.project()["interrupted_media_ids"]),{open_media,photo_media})
        self.assertEqual(self.project()["active_duration_ms"],900)
        ev=self.event("recovery_accepted",{"discarded_media_ids":[open_media],"acknowledge_incomplete":True},3)
        self.assertCode("unresolved_interruption",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        ev=self.event("interrupted",{"reason":"process_restart"},4,epoch=old_epoch)
        self.assertCode("clock_epoch_conflict",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        # A second restart while awaiting explicit recovery preserves pending discards.
        self.epoch=u();self.push("interrupted",{"reason":"process_restart"},1)
        self.push("recovery_accepted",{"discarded_media_ids":[open_media,photo_media],"acknowledge_incomplete":True},2)
        self.push("capture_sealed",{"capture_stopped":True},3)
        manifest=self.project()["sealed_manifest"]
        self.assertEqual({x["media_id"] for x in manifest["segments"]},{closed})
        self.assertEqual(manifest["photos"],[])
        self.assertEqual(set(manifest["discarded_media_ids"]),{open_media,photo_media})
        self.assertTrue(manifest["recovered"])

    def test_recovery_acceptance_is_not_permission_for_new_capture(self):
        self.start();sid,closed=self.open();self.close(sid,closed)
        _,incomplete=self.open(1020);self.epoch=u()
        self.push("interrupted",{"reason":"process_restart"},1)
        self.push("recovery_accepted",{"discarded_media_ids":[incomplete],"acknowledge_incomplete":True},2)
        self.assertEqual(self.project()["status"],"RECOVERY_READY")
        ev=self.event("segment_opened",{"segment_id":u(),"media_id":u()},3)
        self.assertCode("invalid_transition",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        ev=self.event("photo_requested",{"photo_id":u(),"media_id":u()},3)
        self.assertCode("invalid_transition",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        ev=self.event("capture_resumed",{"foreground_confirmed":False},3)
        self.assertCode("explicit_confirmation_required",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        self.push("capture_resumed",{"foreground_confirmed":True},3)
        sid,new_media=self.open(4);self.close(sid,new_media,1004,1000)
        self.push("capture_sealed",{"capture_stopped":True},1005)
        manifest=self.project()["sealed_manifest"]
        self.assertEqual({x["media_id"] for x in manifest["segments"]},{closed,new_media})
        self.assertTrue(manifest["recovered"])

    def test_break_reboot_does_not_invent_elapsed_duration(self):
        self.start();sid,m=self.open();self.close(sid,m)
        self.push("capture_paused",{"microphone_released":True},1011)
        self.epoch=u();self.push("interrupted",{"reason":"process_restart"},3)
        self.assertFalse(self.project()["break_duration_complete"])
        self.push("recovery_accepted",{"discarded_media_ids":[],"acknowledge_incomplete":True},4)
        self.push("capture_sealed",{"capture_stopped":True},5)
        manifest=self.project()["sealed_manifest"]
        self.assertFalse(manifest["break_duration_complete"])
        self.assertIsNone(manifest["breaks"][0]["duration_ms"])
        self.assertEqual(manifest["known_break_duration_ms"],0)

    def test_monotonic_order_and_wall_display_are_distinct(self):
        self.start();sid,m=self.open()
        ev=self.event("segment_closed",{"segment_id":sid,"media":audio(m)},9)
        self.assertCode("clock_order_conflict",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        # Backwards wall clock is allowed; monotonic duration remains source.
        self.push("segment_closed",{"segment_id":sid,"media":audio(m)},1010,wall="2025-12-31T23:00:00+00:00")
        self.assertEqual(self.project()["active_duration_ms"],1000)
        ev=self.event("note_added",{"item_id":u(),"text":"fixture"},1011,wall="2026-01-01T10:00:00")
        self.assertCode("invalid_wall_time",lambda:self.j.append(self.ctx,ev,self.revision,u()))

    def test_uncertain_photo_crossing_pause_is_not_exact(self):
        self.start();sid,m=self.open()
        ph,pm=u(),u();self.push("photo_requested",{"photo_id":ph,"media_id":pm},1000)
        self.close(sid,m,1010)
        self.push("capture_paused",{"microphone_released":True},1011)
        self.push("capture_resumed",{"foreground_confirmed":True},2011)
        self.push("photo_saved",{"photo_id":ph,"media":photo(pm)},1002,end=2100)
        self.assertEqual(self.project()["photos"][0]["timing"],"approximate")
        self.assertIsNone(self.project()["photos"][0]["audio_link"])

    def test_sealed_manifest_and_exact_transfer_intent_immutable(self):
        self.start();dest=u();selected=["selected_photo","report"]
        self.push("sharing_selected",{"mode":"selected_agent","destination_id":dest,"scopes":selected},2)
        sid,m=self.open();self.close(sid,m);self.push("capture_sealed",{"capture_stopped":True},1020)
        view=self.project();manifest=view["sealed_manifest"]
        payload={"sealed_revision":manifest["sealed_revision"],"manifest_digest":view["sealed_digest"],
                 "destination_id":dest,"scopes":selected,"approved":True}
        for change in ({"manifest_digest":"c"*64},{"sealed_revision":1},{"destination_id":u()},{"scopes":["report","transcript"]}):
            ev=self.event("transfer_authorized",{**payload,**change},1021)
            self.assertCode("transfer_intent_conflict",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        # Post-seal authorization/control is not capture clock time; a reboot
        # cannot invent a capture interval or prevent explicit authorization.
        transfer_epoch=u()
        self.push("transfer_authorized",payload,1,epoch=transfer_epoch)
        self.assertEqual(self.project()["clock_epoch"],self.epoch)
        self.assertEqual(self.project()["transfer_state"],"authorized")
        self.assertEqual(self.project()["sealed_manifest"],manifest)
        self.push("transfer_revoked",{},0,epoch=u())
        self.assertEqual(self.project()["transfer_state"],"revoked")
        ev=self.event("transfer_authorized",payload,1023)
        self.assertCode("transfer_not_allowed",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        self.assertEqual(self.project()["sealed_manifest"],manifest)
        self.assertEqual(self.project()["transfer_generation"],2)

    def test_local_only_default_no_transfer_no_postseal_capture(self):
        self.start();sid,m=self.open();self.close(sid,m);self.push("capture_sealed",{"capture_stopped":True},1020)
        view=self.project();self.assertEqual(view["sealed_manifest"]["sharing"],{"mode":"local_only"})
        ev=self.event("transfer_authorized",{"sealed_revision":self.revision,"manifest_digest":view["sealed_digest"],
            "destination_id":u(),"scopes":["report"],"approved":True},1021)
        self.assertCode("transfer_not_allowed",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        ev=self.event("note_added",{"item_id":u(),"text":"after seal"},1021)
        self.assertCode("invalid_transition",lambda:self.j.append(self.ctx,ev,self.revision,u()))

    def test_local_only_postseal_send_requires_explicit_exact_approval(self):
        for explicit_local in (False,True):
            with self.subTest(explicit_local=explicit_local):
                if explicit_local:self.mid=u();self.revision=0;self.consent=u()
                self.start()
                if explicit_local:self.push("sharing_selected",{"mode":"local_only"},2)
                sid,m=self.open();self.close(sid,m);self.push("capture_sealed",{"capture_stopped":True},1020)
                view=self.project();manifest=view["sealed_manifest"];dest=u()
                self.assertEqual(view["transfer_state"],"local_only")
                self.assertIsNone(view["delivery_selection"])
                payload={"sealed_revision":self.revision,"manifest_digest":view["sealed_digest"],
                         "destination_id":dest,"scopes":["report"],"approved":True}
                for change,code in (({"approved":False},"explicit_confirmation_required"),
                                    ({"manifest_digest":"d"*64},"transfer_intent_conflict"),
                                    ({"sealed_revision":1},"transfer_intent_conflict")):
                    ev=self.event("postseal_transfer_authorized",{**payload,**change},1021)
                    self.assertCode(code,lambda:self.j.append(self.ctx,ev,self.revision,u()))
                ev=self.event("postseal_transfer_authorized",payload,1021);key=u()
                receipt=self.j.append(self.ctx,ev,self.revision,key);self.revision+=1
                self.assertEqual(receipt,self.j.append(self.ctx,ev,self.revision-1,key))
                sent=self.project()
                self.assertEqual(sent["transfer_state"],"authorized")
                self.assertEqual(sent["delivery_selection"]["selection"],"postseal")
                self.assertEqual(sent["delivery_selection"]["destination_id"],dest)
                self.assertEqual(sent["sealed_manifest"],manifest)
                self.assertEqual(sent["sealed_digest"],view["sealed_digest"])
                for typ in ("postseal_transfer_authorized","transfer_authorized"):
                    retry=self.event(typ,{**payload,"destination_id":u(),"scopes":["report","transcript"]},1022)
                    self.assertCode("transfer_not_allowed",lambda:self.j.append(self.ctx,retry,self.revision,u()))
                self.push("transfer_revoked",{},1023)
                rev=self.event("postseal_transfer_authorized",payload,1024)
                self.assertCode("transfer_not_allowed",lambda:self.j.append(self.ctx,rev,self.revision,u()))
                self.assertEqual(self.project()["sealed_manifest"],manifest)

    def test_postseal_send_cannot_retarget_preselected_agent_or_revoked(self):
        self.start();dest=u()
        self.push("sharing_selected",{"mode":"selected_agent","destination_id":dest,"scopes":["report"]},2)
        sid,m=self.open();self.close(sid,m);self.push("capture_sealed",{"capture_stopped":True},1020)
        view=self.project();payload={"sealed_revision":self.revision,"manifest_digest":view["sealed_digest"],
                                    "destination_id":u(),"scopes":["report"],"approved":True}
        ev=self.event("postseal_transfer_authorized",payload,1021)
        self.assertCode("transfer_not_allowed",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        self.push("transfer_authorized",{**payload,"destination_id":dest},1022)
        self.assertEqual(self.project()["delivery_selection"]["selection"],"preseal")

    def test_evidence_scope_and_tenant_device_isolation(self):
        self.start();sid,m=self.open()
        ev=self.event("note_added",{"item_id":u(),"text":"pending ref"},11,refs=[m])
        self.assertCode("unresolved_evidence",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        self.close(sid,m)
        self.push("note_added",{"item_id":u(),"text":"verified ref"},1011,refs=[m])
        other=CaptureContext(u(),u());wrong_device=CaptureContext(self.ctx.tenant_id,u())
        self.assertCode("not_found",lambda:self.j.project(other,self.mid))
        self.assertCode("not_found",lambda:self.j.project(wrong_device,self.mid))
        ev=self.event("meeting_created",{"title":"other tenant same meeting UUID"},ctx=other,rev=0,consent=None)
        self.assertCode("scope_denied",lambda:self.j.append(self.ctx,ev,0,u()))
        self.j.append(other,ev,0,u())
        self.assertEqual(self.j.project(other,self.mid)["title"],"other tenant same meeting UUID")
        self.assertEqual(self.project()["title"],"Synthetic fixture")

    def test_two_writers_same_revision_and_duplicate_receipts(self):
        self.start()
        e1=self.event("note_added",{"item_id":u(),"text":"one"},2)
        e2=self.event("note_added",{"item_id":u(),"text":"two"},2)
        def apply(e,key):
            try:return Journal(self.path).append(self.ctx,e,e["expected_revision"],key)
            except JournalError as ex:return ex.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda e:apply(e,u()),[e1,e2]))
        self.assertEqual(sum(isinstance(r,dict) for r in results),1)
        self.assertIn("revision_conflict",results)
        self.revision+=1
        ev=self.event("bookmark_added",{"item_id":u(),"label":"retry"},3);key=u()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:apply(ev,key),range(2)))
        self.assertEqual(results[0],results[1])
        self.assertEqual(self.project()["revision"],self.revision+1)

    def test_transaction_rolls_back_event_on_revision_write_failure(self):
        self.start()
        ev=self.event("note_added",{"item_id":u(),"text":"rollback"},2);key=u()
        # Explicit test-only fault trigger after event insertion, before revision update.
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TRIGGER fault BEFORE UPDATE ON meetings WHEN NEW.revision=3 BEGIN SELECT RAISE(ABORT,'synthetic fault'); END;")
        with self.assertRaises(sqlite3.IntegrityError):self.j.append(self.ctx,ev,self.revision,key)
        self.assertEqual(self.project()["revision"],self.revision)
        self.assertEqual(self.project()["notes"],[])
        with sqlite3.connect(self.path) as c:c.execute("DROP TRIGGER fault")
        r=self.j.append(self.ctx,ev,self.revision,key)
        self.assertEqual(r["revision"],3)
        self.assertEqual(len(self.project()["notes"]),1)

    def test_process_death_during_append_recovers_transaction_and_receipt(self):
        self.start()
        ev=self.event("note_added",{"item_id":u(),"text":"synthetic interrupted append"},2);key=u()
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TRIGGER crash BEFORE UPDATE ON meetings WHEN NEW.revision=3 BEGIN SELECT kill_worker(); END;")
        script="""
import json,os
from backend import event_journal as j
original=j._Connection.__enter__
def wrapped(self):
    c=original(self)
    c.create_function("kill_worker",0,lambda:os._exit(73))
    return c
j._Connection.__enter__=wrapped
ctx=j.CaptureContext(os.environ["TID"],os.environ["SID"])
j.Journal(os.environ["DB"]).append(ctx,json.loads(os.environ["EV"]),2,os.environ["KEY"])
"""
        result=subprocess.run([sys.executable,"-c",script],env={**os.environ,"DB":str(self.path),
            "TID":self.ctx.tenant_id,"SID":self.ctx.capture_source_id,"EV":json.dumps(ev),"KEY":key},
            timeout=10)
        self.assertEqual(result.returncode,73)
        restarted=Journal(self.path)
        self.assertEqual(restarted.project(self.ctx,self.mid)["revision"],2)
        self.assertEqual(restarted.project(self.ctx,self.mid)["notes"],[])
        with sqlite3.connect(self.path) as c:c.execute("DROP TRIGGER crash")
        receipt=restarted.append(self.ctx,ev,2,key)
        self.assertEqual(receipt,restarted.append(self.ctx,ev,2,key))
        self.assertEqual(restarted.project(self.ctx,self.mid)["revision"],3)

    def test_terminal_purge_tombstone_and_old_receipt_denial(self):
        self.start()
        ev=self.event("note_added",{"item_id":u(),"text":"Synthetic private text"},2);oldkey=u()
        self.j.append(self.ctx,ev,self.revision,oldkey);self.revision+=1
        deletion=self.event("meeting_deleted",{},3);key=u()
        receipt=self.j.append(self.ctx,deletion,self.revision,key)
        self.assertEqual(receipt,Journal(self.path).append(self.ctx,deletion,self.revision,key))
        self.assertCode("meeting_deleted",lambda:self.project())
        self.assertCode("meeting_deleted",lambda:self.j.append(self.ctx,ev,self.revision-1,oldkey))
        create=self.event("meeting_created",{"title":"new"},rev=0,consent=None)
        self.assertCode("meeting_deleted",lambda:self.j.append(self.ctx,create,0,u()))
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT deleted,revision FROM meetings").fetchone(),(1,receipt["revision"]))

    def test_capture_consent_revocation_purges_pending_capture(self):
        self.start();self.open()
        revocation=self.event("consent_revoked",{},0,epoch=u());key=u()
        self.j.append(self.ctx,revocation,self.revision,key)
        self.assertCode("meeting_deleted",lambda:self.project())

    def test_quarantine_corrupted_journal_snapshot(self):
        self.start()
        with sqlite3.connect(self.path) as c:
            c.execute("UPDATE events SET envelope='{}' WHERE sequence=1")
        self.assertCode("journal_corrupt",lambda:self.project())
        note=self.event("note_added",{"item_id":u(),"text":"blocked"},2)
        self.assertCode("journal_corrupt",lambda:self.j.append(self.ctx,note,self.revision,u()))
        # Authorized terminal purge doesn't need to read corrupt raw events.
        ev=self.event("meeting_deleted",{},3,consent=None)
        self.j.append(self.ctx,ev,self.revision,u())
        self.assertCode("meeting_deleted",lambda:self.project())
        with sqlite3.connect(self.path) as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM events").fetchone()[0],0)

    def test_unknown_or_untyped_payload_rejected(self):
        self.start()
        ev=self.event("note_added",{"item_id":u(),"text":"fixture","tool_call":"do something"},2)
        self.assertCode("invalid_schema",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        ev=self.event("note_added",{"item_id":"bad","text":"fixture"},2)
        self.assertCode("invalid_uuid",lambda:self.j.append(self.ctx,ev,self.revision,u()))
        ev=self.event("capture_requested",{},2)
        self.assertCode("unknown_event",lambda:self.j.append(self.ctx,ev,self.revision,u()))

if __name__=="__main__": unittest.main()
