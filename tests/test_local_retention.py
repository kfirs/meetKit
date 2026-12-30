"""Managed synthetic files only; no actual capture or hosted storage."""
import hashlib,io,os,tempfile,unittest,wave
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from backend.event_journal import Journal,CaptureContext,initialize_store
from backend.local_retention import LocalRetention,RetentionRejected,initialize_retention
from backend.capture_ready import CaptureReadyStore,CaptureGrant,CaptureRejected,initialize_capture_ready

def u():return str(uuid4())
def sha(b):return hashlib.sha256(b).hexdigest()

class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.db=self.base/"journal.db";self.root=self.base/"private"
        initialize_store(self.db);self.j=Journal(self.db);initialize_retention(self.j,self.root);initialize_capture_ready(self.j)
        self.ctx=CaptureContext(u(),u());self.mid=u();self.epoch=u();self.consent=u();self.media=u();self.seg=u();self.rev=0
        self.store=LocalRetention(self.j,self.ctx,self.root)
        buf=io.BytesIO()
        with wave.open(buf,"wb") as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(8000);f.writeframes(b"\0\0"*8000)
        self.original=buf.getvalue();self.stage=b"synthetic partial staging"
        self.push("meeting_created",{},0,ref=None);self.store.enroll(self.mid)
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        self.push("segment_opened",{"segment_id":self.seg,"media_id":self.media},2)
    def tearDown(self):self.tmp.cleanup()

    def push(self,typ,p,t,ref="consent"):
        event={"schema_version":1,"tenant_id":self.ctx.tenant_id,"meeting_id":self.mid,"event_id":u(),"sequence":self.rev+1,"expected_revision":self.rev,
               "type":typ,"capture_source_id":self.ctx.capture_source_id,"clock_epoch":self.epoch,"monotonic_start_ms":t,"monotonic_end_ms":t,
               "display_utc":"2026-01-01T12:00:00+00:00","consent_ref":self.consent if ref=="consent" else ref,"payload":p}
        self.j.append(self.ctx,event,self.rev,u());self.rev+=1

    def reserve(self,role,data):
        return self.store.reserve(self.mid,self.media,role,expected_bytes=len(data),expected_sha=sha(data))
    def write(self,role,data):self.store.write_synthetic(self.mid,self.media,role,data)
    def code(self,code,fn):
        with self.assertRaises(RetentionRejected) as e:fn()
        self.assertEqual(e.exception.code,code)
    def close(self):
        self.push("segment_closed",{"segment_id":self.seg,"media":{"media_id":self.media,"mime":"audio/wav","size_bytes":len(self.original),"sha256":sha(self.original),"validated":True,"duration_ms":1000}},1002)
    def seal(self):
        self.push("capture_sealed",{"capture_stopped":True},1003)
        v=self.j.project(self.ctx,self.mid);dest=u();scopes=("capture_audio","capture_manifest")
        g=CaptureGrant(self.ctx.tenant_id,self.mid,self.ctx.capture_source_id,self.rev,v["sealed_digest"],1,dest,scopes,(self.media,))
        self.push("postseal_transfer_authorized",{"sealed_revision":self.rev,"manifest_digest":g.sealed_digest,"destination_id":dest,"scopes":list(scopes),"approved":True},1004)
        return g

    def test_actual_original_stage_read_revoke_preserves_then_delete(self):
        stage=self.reserve("staging",self.stage);self.write("staging",self.stage)
        self.close();orig=self.reserve("original",self.original);self.write("original",self.original)
        g=self.seal();capture=CaptureReadyStore(self.j,self.ctx,self.store.resolve_original)
        capture.prepare_ready(g,owner_approved=True);self.assertEqual(capture.read_media(g,self.media),self.original)
        self.push("transfer_revoked",{},1005)
        self.assertTrue((self.root/orig.name).exists());self.assertTrue((self.root/stage.name).exists())
        with self.assertRaises(CaptureRejected):capture.read_media(g,self.media)
        self.code("meeting_unavailable",lambda:self.store.cleanup(self.mid))
        self.push("meeting_deleted",{},1006)
        self.assertEqual(self.store.status(self.mid),{"state":"pending","pending":2,"confirmed":0})
        self.code("meeting_unavailable",lambda:self.store.resolve_original(g,self.media))
        self.code("meeting_unavailable",lambda:self.reserve("staging",self.stage))
        self.assertEqual(self.store.cleanup(self.mid,limit=1),{"state":"pending","pending":1,"confirmed":1})
        restarted=LocalRetention(Journal(self.db),self.ctx,self.root)
        self.assertEqual(restarted.cleanup(self.mid),{"state":"confirmed","pending":0,"confirmed":2})
        self.assertFalse((self.root/orig.name).exists());self.assertFalse((self.root/stage.name).exists())
        self.assertEqual(restarted.cleanup(self.mid)["state"],"confirmed")
        with self.j.connect() as c:self.assertEqual(c.execute("SELECT count(*) FROM local_retention_objects").fetchone()[0],0)

    def test_intent_before_bytes_and_partial_crash_cleanup(self):
        s=self.reserve("staging",self.stage)
        # Simulate process death after durable reservation and partial file.
        (self.root/s.name).write_bytes(b"partial");(self.root/s.name).chmod(0o600)
        restarted=LocalRetention(Journal(self.db),self.ctx,self.root)
        self.code("reserved_bytes_unverified",lambda:restarted.write_synthetic(self.mid,self.media,"staging",self.stage))
        self.push("consent_revoked",{},3)
        self.assertEqual(restarted.status(self.mid)["pending"],1)
        self.assertEqual(restarted.cleanup(self.mid)["confirmed"],1);self.assertFalse((self.root/s.name).exists())

    def test_unlink_before_confirmation_restart_recovers_absent_slot(self):
        s=self.reserve("staging",self.stage);self.write("staging",self.stage);self.push("meeting_deleted",{},3)
        # Simulate crash after unlink but before SQLite confirmation.
        (self.root/s.name).unlink()
        self.assertEqual(self.store.status(self.mid)["pending"],1)
        restarted=LocalRetention(Journal(self.db),self.ctx,self.root)
        self.assertEqual(restarted.cleanup(self.mid)["state"],"confirmed")

    def test_symlink_hardlink_and_unknown_file_left_pending(self):
        s=self.reserve("staging",self.stage)
        external=self.base/"unrelated";external.write_bytes(b"other");external.chmod(0o600)
        os.symlink(external,self.root/s.name)
        self.push("meeting_deleted",{},3)
        self.assertEqual(self.store.cleanup(self.mid)["state"],"pending");self.assertTrue(external.exists());self.assertTrue((self.root/s.name).is_symlink())
        (self.root/s.name).unlink();os.link(external,self.root/s.name)
        self.assertEqual(self.store.cleanup(self.mid)["state"],"pending");self.assertTrue(external.exists())
        (self.root/s.name).unlink()
        self.assertEqual(self.store.cleanup(self.mid)["state"],"confirmed")

    def test_replacement_inode_stays_pending_and_wrong_root_fails(self):
        s=self.reserve("staging",self.stage);self.write("staging",self.stage)
        (self.root/s.name).rename(self.root/"unrelated-slot")
        (self.root/s.name).write_bytes(b"replacement");(self.root/s.name).chmod(0o600)
        self.push("meeting_deleted",{},3)
        self.assertEqual(self.store.cleanup(self.mid)["state"],"pending")
        self.assertTrue((self.root/"unrelated-slot").exists());self.assertTrue((self.root/s.name).exists())
        fake=self.base/"fake";fake.mkdir(mode=0o700)
        self.code("retention_root_identity_changed",lambda:LocalRetention(self.j,self.ctx,fake))

    def test_exact_scoping_and_no_unregistered_paths(self):
        self.code("closed_media_required",lambda:self.reserve("original",self.original))
        self.code("media_not_in_capture",lambda:self.store.reserve(self.mid,u(),"staging",expected_bytes=1,expected_sha=sha(b"x")))
        self.code("reservation_required",lambda:self.write("staging",self.stage))
        foreign=LocalRetention(self.j,CaptureContext(u(),u()),self.root)
        self.code("meeting_unavailable",lambda:foreign.enroll(self.mid))
        s=self.reserve("staging",self.stage);self.write("staging",self.stage)
        stray=self.root/"unmanaged";stray.write_bytes(b"not managed");stray.chmod(0o600)
        self.push("meeting_deleted",{},3);self.store.cleanup(self.mid)
        self.assertTrue(stray.exists());self.assertFalse((self.root/s.name).exists())

    def test_fsync_failure_leaves_pending_after_unlink(self):
        s=self.reserve("staging",self.stage);self.write("staging",self.stage);self.push("meeting_deleted",{},3)
        with patch("backend.local_retention.os.fsync",side_effect=OSError("synthetic")):
            self.assertEqual(self.store.cleanup(self.mid)["state"],"pending")
        self.assertFalse((self.root/s.name).exists())
        self.assertEqual(self.store.cleanup(self.mid)["state"],"confirmed")

    def test_missing_schema_and_trigger_fail_closed(self):
        p=self.base/"other.db";initialize_store(p)
        self.code("retention_schema_missing",lambda:LocalRetention(Journal(p),self.ctx,self.root))
        self.reserve("staging",self.stage);self.write("staging",self.stage);self.push("meeting_deleted",{},3)
        with self.j.connect() as c:c.execute("DROP TRIGGER local_retention_capture_deleted")
        self.code("retention_schema_missing",lambda:self.store.cleanup(self.mid))

if __name__=="__main__":unittest.main()
