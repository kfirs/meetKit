import copy
import json
import unittest
import uuid
from normal_finish_oracle import *

class Tests(unittest.TestCase):
    def setUp(self):
        self.meeting=str(uuid.uuid4());self.inst=str(uuid.uuid4());self.ids=[str(uuid.uuid4()) for _ in range(4)]
        self.prefix="files/meetings/"+self.meeting
        self.rows=[];self.media={}
        for i in (0,3):
            id=self.ids[i];data=b"synthetic-"+bytes([i])*500
            self.rows.append(dict(id=id,filename=id+".m4a",sha256=sha(data),size_bytes=len(data),decoded_frames=44100,sample_rate=44100,channels=1))
            self.media[self.prefix+"/"+id+".m4a"]=data
        self.manifest=dict(meeting_id=self.meeting,title="Synthetic product capture A",state="finished",consent=True,automatic_upload=False,delivery="local",
            items=[dict(kind="audio",id=self.ids[0],filename=self.rows[0]["filename"],sha256=self.rows[0]["sha256"],size_bytes=self.rows[0]["size_bytes"],mime="audio/mp4"),
                   dict(kind="break",id=self.ids[1],text="Pause"),dict(kind="break",id=self.ids[2],text="Resume"),
                   dict(kind="audio",id=self.ids[3],filename=self.rows[1]["filename"],sha256=self.rows[1]["sha256"],size_bytes=self.rows[1]["size_bytes"],mime="audio/mp4")])
        self.counts={r["id"]:(r["sha256"],r["size_bytes"],44100) for r in self.rows}
        self.owner=dict(schema_version=1,mode="NONE",meeting="",abandoned=[])
        self.extra=[];self.witness_extra=[];self.witness_edit=lambda w:None;self.boundary=True;self.owner_kind='provisioned';self.owner_pref=b'<map><string name="active"></string></map>'
        self.seal()
    def seal(self):
        body=[DOMAIN,self.inst,self.meeting]
        for row in self.rows:
            body += [str(row[key]) for key in ("id","filename","sha256","size_bytes","decoded_frames","sample_rate","channels")]
        self.manifest["audio_completion_v1"]=dict(schema_version=1,domain=DOMAIN,installation_id=self.inst,meeting_id=self.meeting,ordered_audio=self.rows,audio_seal_sha256=sha(("\n".join(body)+"\n").encode()))
    def fixture(self):
        raw=json.dumps(self.manifest).encode()
        witness=dict(schema=1,installation=self.inst,meeting=self.meeting,manifest_sha256=sha(raw),audio_seal_sha256=self.manifest.get("audio_completion_v1",{}).get("audio_seal_sha256"))
        self.witness_edit(witness)
        data=dict(self.media)
        data.update({self.prefix+"/meeting.json":raw,INSTALL:self.inst.encode(),OWNER:json.dumps(self.owner).encode(),PREF:self.owner_pref,WITNESS_DIR+"/"+self.meeting+".json":json.dumps(witness).encode()})
        def read(path,limit):
            if path not in data:raise Hold("MISSING_FILE")
            assert len(data[path])<=limit
            return data[path]
        def inv(path):
            return {"files":["meetings"]+(["capture-owner-v1.json"] if self.owner_kind=="provisioned" else []),"shared_prefs":["state.xml"],"files/meetings":[self.meeting],self.prefix:["meeting.json"]+[r["filename"] for r in self.rows]+self.extra,WITNESS_DIR:[self.meeting+".json"]+self.witness_extra}[path]
        return inspect(read,inv,lambda:self.boundary,self.meeting,self.inst.encode(),self.counts,self.owner_kind)
    def test_positive_and_cold(self):
        first=self.fixture();self.assertTrue(cold_identical(first,self.fixture()))
    def test_missing_receipt(self):
        del self.manifest["audio_completion_v1"]
        with self.assertRaisesRegex(Hold,"RECEIPT_SCOPE"):self.fixture()
    def test_wrong_manifest_digest(self):
        self.witness_edit=lambda w:w.update(manifest_sha256="0"*64)
        with self.assertRaisesRegex(Hold,"WITNESS_BINDING"):self.fixture()
    def test_wrong_seal(self):
        self.manifest["audio_completion_v1"]["audio_seal_sha256"]="0"*64
        with self.assertRaisesRegex(Hold,"RECEIPT_DIGEST"):self.fixture()
    def test_order_changed(self):
        self.rows.reverse()
        with self.assertRaisesRegex(Hold,"RECEIPT_ROW"):self.fixture()
    def test_changed_media(self):
        path=next(iter(self.media));self.media[path]=b"x"*len(self.media[path])
        with self.assertRaisesRegex(Hold,"AUDIO_DIGEST"):self.fixture()
    def test_frame_mismatch(self):
        digest,size,frames=self.counts[self.ids[0]];self.counts[self.ids[0]]=(digest,size,frames+3073)
        with self.assertRaisesRegex(Hold,"DECODE_FRAME_MISMATCH"):self.fixture()
    def test_same_id_replaced_bytes_and_rebuilt_witness(self):
        row=self.rows[0];path=self.prefix+"/"+row["filename"]
        changed=b"x"*len(self.media[path]);self.media[path]=changed
        row["sha256"]=sha(changed);self.manifest["items"][0]["sha256"]=row["sha256"]
        self.seal()
        with self.assertRaisesRegex(Hold,"DECODE_SOURCE_CHANGED"):self.fixture()
    def test_same_id_replaced_byte_length_and_rebuilt_witness(self):
        row=self.rows[0];path=self.prefix+"/"+row["filename"]
        changed=self.media[path]+b"extra";self.media[path]=changed
        row["sha256"]=sha(changed);row["size_bytes"]=len(changed)
        self.manifest["items"][0].update(sha256=row["sha256"],size_bytes=row["size_bytes"])
        self.seal()
        with self.assertRaisesRegex(Hold,"DECODE_SOURCE_CHANGED"):self.fixture()
    def test_duplicate_directory(self):
        self.extra.append(self.rows[0]["filename"])
        with self.assertRaisesRegex(Hold,"PRIVATE_INVENTORY"):self.fixture()
    def test_pending_manifest(self):
        self.extra.append("meeting.json.new")
        with self.assertRaisesRegex(Hold,"PRIVATE_INVENTORY"):self.fixture()
    def test_pending_witness(self):
        self.witness_extra.append("pending-bad.tmp")
        with self.assertRaisesRegex(Hold,"WITNESS_INVENTORY"):self.fixture()
    def test_owner(self):
        self.owner.update(mode="LEGACY",meeting=self.meeting)
        with self.assertRaisesRegex(Hold,"OWNER_STILL_ACTIVE"):self.fixture()
    def test_auto_upload(self):
        self.manifest["automatic_upload"]=True
        with self.assertRaisesRegex(Hold,"MANIFEST_TERMINAL"):self.fixture()
    def test_interruption(self):
        self.manifest["recovery_required"]=True
        with self.assertRaisesRegex(Hold,"MANIFEST_TERMINAL"):self.fixture()
    def test_bool_not_int(self):
        self.rows[0]["decoded_frames"]=True
        with self.assertRaisesRegex(Hold,"RECEIPT_ROW"):self.fixture()
    def test_duplicate_json(self):
        with self.assertRaisesRegex(Hold,"JSON_DUPLICATE"):strict(b'{"x":1,"x":2}',50)
    def test_legacy_owner(self):
        self.owner_kind="legacy_preference"
        self.assertTrue(cold_identical(self.fixture(),self.fixture()))
    def test_legacy_owner_active(self):
        self.owner_kind="legacy_preference";self.owner_pref=b'<map><string name="active">not-empty</string></map>'
        with self.assertRaisesRegex(Hold,"OWNER_STILL_ACTIVE"):self.fixture()
    def test_legacy_owner_duplicate(self):
        self.owner_kind="legacy_preference";self.owner_pref=b'<map><string name="active"/><string name="active"/></map>'
        with self.assertRaisesRegex(Hold,"OWNER_STILL_ACTIVE"):self.fixture()
    def test_boundary(self):
        self.boundary=False
        with self.assertRaisesRegex(Hold,"BOUNDARY"):self.fixture()
    def test_cold_change(self):
        first=self.fixture();self.manifest["ended_at"]="different"
        with self.assertRaisesRegex(Hold,"COLD_CHANGED"):cold_identical(first,self.fixture())

if __name__=="__main__":unittest.main()
