"""Isolated synthetic capture-only tests, no recording, model or notification."""
import hashlib,json,sqlite3,tempfile,unittest,wave
from dataclasses import replace
from pathlib import Path
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from PIL import Image
from backend.event_journal import Journal,CaptureContext,initialize_store,JournalError
from backend.capture_ready import CaptureGrant,CaptureReadyStore,CaptureRejected,initialize_capture_ready,MAX_CHUNK

def u():return str(uuid4())

class CaptureReadyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.db=self.root/"journal.db";initialize_store(self.db);self.j=Journal(self.db);initialize_capture_ready(self.j)
        self.ctx=CaptureContext(u(),u());self.mid=u();self.epoch=u();self.consent=u();self.dest=u();self.rev=0
        self.audio=u();self.photo=u();self.note=u();self.excluded=u()
        wav=self.root/"synthetic.wav";png=self.root/"synthetic.png"
        with wave.open(str(wav),"wb") as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(8000);f.writeframes(b"\0\0"*8000)
        Image.new("RGB",(3,3),"blue").save(png)
        self.paths={self.audio:wav,self.photo:png}
        self.calls=[]
        self.push("meeting_created",{"title":"DO NOT SHARE TITLE"},0,ref=None)
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        sid=u();self.push("segment_opened",{"segment_id":sid,"media_id":self.audio},2)
        self.push("segment_closed",{"segment_id":sid,"media":self.media(self.audio,"audio/wav",1000)},1002)
        ph=u();self.push("photo_requested",{"photo_id":ph,"media_id":self.photo},1003)
        self.push("photo_saved",{"photo_id":ph,"media":self.media(self.photo,"image/png")},1004)
        self.push("note_added",{"item_id":self.note,"text":"Selected synthetic note"},1005)
        self.push("note_added",{"item_id":self.excluded,"text":"EXCLUDED PRIVATE TEXT"},1006)
        self.push("capture_sealed",{"capture_stopped":True},1007)
        self.seal=self.j.project(self.ctx,self.mid)["sealed_digest"];self.sealrev=self.rev
        self.s=CaptureReadyStore(self.j,self.ctx,self.resolve)

    def tearDown(self):self.tmp.cleanup()

    def push(self,typ,payload,t,ref="consent"):
        ev={"schema_version":1,"tenant_id":self.ctx.tenant_id,"meeting_id":self.mid,"event_id":u(),"sequence":self.rev+1,
            "expected_revision":self.rev,"type":typ,"capture_source_id":self.ctx.capture_source_id,"clock_epoch":self.epoch,
            "monotonic_start_ms":t,"monotonic_end_ms":t,"display_utc":"2026-01-01T12:00:00+00:00",
            "consent_ref":self.consent if ref=="consent" else ref,"payload":payload}
        self.j.append(self.ctx,ev,self.rev,u());self.rev+=1

    def media(self,iid,mime,duration=None):
        raw=self.paths[iid].read_bytes();obj={"media_id":iid,"mime":mime,"size_bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"validated":True}
        if duration is not None:obj["duration_ms"]=duration
        return obj

    def grant(self,items=None,scopes=None):
        scopes=tuple(sorted(scopes or ("capture_manifest","capture_audio","capture_photo","capture_note")))
        return CaptureGrant(self.ctx.tenant_id,self.mid,self.ctx.capture_source_id,self.sealrev,self.seal,1,self.dest,scopes,tuple(sorted(items or (self.audio,self.photo,self.note))))

    def auth(self,items=None,scopes=None):
        g=self.grant(items,scopes)
        self.push("postseal_transfer_authorized",{"sealed_revision":self.sealrev,"manifest_digest":self.seal,"destination_id":self.dest,"scopes":list(g.scopes),"approved":True},1008)
        return g

    def resolve(self,g,iid):
        self.calls.append(iid);return self.paths[iid]

    def code(self,code,fn):
        with self.assertRaises(CaptureRejected) as e:fn()
        self.assertEqual(e.exception.code,code)

    def counts(self):
        with self.j.connect() as c:return tuple(c.execute("SELECT count(*) FROM "+table).fetchone()[0] for table in ("capture_ready_jobs","capture_ready_outbox"))

    def test_capture_only_owner_approval_and_bounded_read_resume(self):
        g=self.auth();self.code("explicit_artifact_approval_required",lambda:self.s.prepare_ready(g,owner_approved=False))
        self.assertEqual(self.calls,[]);self.code("capture_not_ready",lambda:self.s.read_manifest(g))
        r=self.s.prepare_ready(g,owner_approved=True);self.assertEqual(r.delivery,"disabled")
        self.assertEqual(self.counts(),(1,1));manifest=json.loads(self.s.read_manifest(g))
        self.assertEqual(manifest["timing_note"],"capture clock only; no decoded replay or inferred speech")
        self.assertNotIn("transcript",g.wire())
        self.assertEqual([x["item_id"] for x in manifest["items"]],[self.audio,self.photo,self.note])
        self.assertNotIn("EXCLUDED PRIVATE TEXT",str(manifest));self.assertNotIn("DO NOT SHARE TITLE",str(manifest))
        raw=self.paths[self.audio].read_bytes()
        self.assertEqual(self.s.read_media(g,self.audio,0,10)+self.s.read_media(g,self.audio,10,MAX_CHUNK),raw)
        self.code("invalid_range",lambda:self.s.read_media(g,self.audio,0,MAX_CHUNK+1))
        self.code("artifact_scope_denied",lambda:self.s.read_media(g,self.note))
        self.code("artifact_scope_denied",lambda:self.s.read_media(g,self.excluded))
        restarted=CaptureReadyStore(Journal(self.db),self.ctx,self.resolve)
        self.assertEqual(restarted.prepare_ready(g,owner_approved=True),r)
        self.assertEqual(restarted.read_media(g,self.photo),self.paths[self.photo].read_bytes())
        with self.j.connect() as c:
            row=c.execute("SELECT * FROM capture_ready_outbox").fetchone();self.assertEqual(set(row.keys()),{"tenant_id","meeting_id","job_key","event_id","event_type","schema_version","state"});self.assertEqual((row["event_type"],row["schema_version"],row["state"]),("capture.ready",1,"disabled"))

    def test_no_raw_permission_from_legacy_or_mixed_scopes(self):
        self.code("capture_scope_required",lambda:self.grant(scopes=["report"]))
        with self.assertRaises(JournalError):self.push("postseal_transfer_authorized",{"sealed_revision":self.sealrev,"manifest_digest":self.seal,"destination_id":self.dest,"scopes":["report","capture_manifest"],"approved":True},1008)
        g=self.grant();self.code("seal_or_transfer_changed",lambda:self.s.prepare_ready(g,owner_approved=True));self.assertEqual(self.calls,[])
        g=self.auth(items=[self.audio],scopes=["capture_manifest","capture_photo"])
        self.code("artifact_scope_denied",lambda:self.s.prepare_ready(g,owner_approved=True));self.assertEqual(self.calls,[])

    def test_foreign_widening_and_seal_fence(self):
        g=self.auth(items=[self.audio]);self.code("scope_denied",lambda:self.s.prepare_ready(replace(g,tenant_id=u()),owner_approved=True))
        self.code("seal_or_transfer_changed",lambda:self.s.prepare_ready(replace(g,sealed_digest="a"*64),owner_approved=True))
        self.s.prepare_ready(g,owner_approved=True)
        wider=replace(g,item_ids=tuple(sorted((self.audio,self.photo))))
        self.code("capture_allowlist_conflict",lambda:self.s.prepare_ready(wider,owner_approved=True))
        self.code("capture_allowlist_conflict",lambda:self.s.read_manifest(wider))
        self.code("artifact_scope_denied",lambda:self.s.read_media(g,self.photo))

    def test_invalid_media_no_ready_and_replacement_rejected(self):
        g=self.auth();self.paths[self.photo].write_bytes(b"bad")
        self.code("media_size_mismatch",lambda:self.s.prepare_ready(g,owner_approved=True));self.assertEqual(self.counts(),(0,0))

    def test_declared_and_hash_matching_wrong_format_denied(self):
        self.mid=u();self.rev=0;self.paths[self.photo].write_bytes(b"not an image")
        self.push("meeting_created",{},0,ref=None)
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        ph=u();self.push("photo_requested",{"photo_id":ph,"media_id":self.photo},2)
        self.push("photo_saved",{"photo_id":ph,"media":self.media(self.photo,"image/png")},3)
        self.push("capture_sealed",{"capture_stopped":True},4)
        self.seal=self.j.project(self.ctx,self.mid)["sealed_digest"];self.sealrev=self.rev
        g=self.auth(items=[self.photo],scopes=["capture_manifest","capture_photo"])
        self.code("media_unverified",lambda:self.s.prepare_ready(g,owner_approved=True));self.assertEqual(self.counts(),(0,0))

    def test_direct_capture_delete_purges_ready_metadata(self):
        g=self.auth();self.s.prepare_ready(g,owner_approved=True)
        self.push("consent_revoked",{},1010)
        self.assertEqual(self.counts(),(0,0));self.code("meeting_unavailable",lambda:self.s.read_media(g,self.audio))
        # Resolver storage/blob deletion remains a separate future integration.
        self.assertTrue(self.paths[self.audio].exists())

    def test_post_ready_mutated_media_does_not_read(self):
        g=self.auth();self.s.prepare_ready(g,owner_approved=True)
        data=self.paths[self.audio].read_bytes();self.paths[self.audio].write_bytes(data[:-1]+b"x")
        self.code("media_changed",lambda:self.s.read_media(g,self.audio));self.code("media_changed",lambda:self.s.read_manifest(g))

    def test_revoke_and_delete_purge_metadata_not_local_capture(self):
        g=self.auth();self.s.prepare_ready(g,owner_approved=True);self.push("transfer_revoked",{},1009)
        self.assertEqual(self.counts(),(0,0));self.code("seal_or_transfer_changed",lambda:self.s.read_manifest(g))
        self.assertEqual(self.j.project(self.ctx,self.mid)["sealed_digest"],self.seal);self.assertTrue(self.paths[self.audio].exists())
        self.push("meeting_deleted",{},1010);self.code("meeting_unavailable",lambda:self.s.read_manifest(g))

    def test_concurrent_duplicate_ready_one_receipt(self):
        g=self.auth();bar=Barrier(2)
        def ready():bar.wait();return self.s.prepare_ready(g,owner_approved=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=pool.submit(ready),pool.submit(ready);self.assertEqual(a.result(),b.result())
        self.assertEqual(self.counts(),(1,1))

    def test_revoke_during_verification_no_ready(self):
        g=self.auth();first=True
        def resolving(g,iid):
            nonlocal first
            if first:first=False;self.push("transfer_revoked",{},1010)
            return self.paths[iid]
        other=CaptureReadyStore(self.j,self.ctx,resolving)
        self.code("seal_or_transfer_changed",lambda:other.prepare_ready(g,owner_approved=True));self.assertEqual(self.counts(),(0,0))

    def test_outbox_failure_rolls_back(self):
        g=self.auth()
        with self.j.connect() as c:c.execute("CREATE TRIGGER inject_failure BEFORE INSERT ON capture_ready_outbox BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        self.code("capture_ready_transaction_failed",lambda:self.s.prepare_ready(g,owner_approved=True));self.assertEqual(self.counts(),(0,0))
        with self.j.connect() as c:c.execute("DROP TRIGGER inject_failure")
        self.assertEqual(self.s.prepare_ready(g,owner_approved=True).delivery,"disabled")

    def test_schema_explicit_and_missing_trigger_denies(self):
        p=self.root/"no-extension.db";initialize_store(p)
        self.code("capture_ready_schema_missing",lambda:CaptureReadyStore(Journal(p),self.ctx,self.resolve))
        g=self.auth();self.s.prepare_ready(g,owner_approved=True)
        with self.j.connect() as c:c.execute("DROP TRIGGER capture_ready_transfer_revoked")
        self.code("capture_ready_schema_missing",lambda:self.s.read_manifest(g))

if __name__=="__main__":unittest.main()
