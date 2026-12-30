"""No actual recording, model/network, delivery or credentials; real file verification."""
import copy
import hashlib
import tempfile
import unittest
import wave
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from PIL import Image
from backend.event_journal import CaptureContext, Journal, initialize_store
from backend.sealed_processing import ProcessingBoundary, ProcessingGrant, ProcessingRejected, prepare_report, recheck_candidate


def u(): return str(uuid4())


class SealedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.dir=Path(self.tmp.name)
        self.path=self.dir/"journal.db";initialize_store(self.path)
        self.j=Journal(self.path);self.ctx=CaptureContext(u(),u());self.mid=u();self.epoch=u();self.consent=u()
        self.rev=0;self.route=u();self.audio=u();self.photo=u();self.note=u();self.secret_note=u()
        self.calls=[];self.paths={}
        file=self.dir/"synthetic.wav"
        with wave.open(str(file),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b"\0\0"*8000)
        pic=self.dir/"synthetic.png";Image.new("RGB",(3,3),"blue").save(pic)
        self.paths.update({self.audio:file,self.photo:pic})
        self.push("meeting_created",{"title":"Synthetic"},0,ref=None)
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        sid=u();self.push("segment_opened",{"segment_id":sid,"media_id":self.audio},2)
        self.push("segment_closed",{"segment_id":sid,"media":self.media(self.audio,"audio/wav",1000)},1002)
        self.push("capture_paused",{"microphone_released":True},1003)
        ph=u();self.push("photo_requested",{"photo_id":ph,"media_id":self.photo},1004)
        self.push("photo_saved",{"photo_id":ph,"media":self.media(self.photo,"image/png")},1005)
        self.push("note_added",{"item_id":self.note,"text":"Do not appoint Dana."},1006)
        self.push("note_added",{"item_id":self.secret_note,"text":"EXCLUDED_PRIVATE"},1007)
        self.push("capture_sealed",{"capture_stopped":True},1010)
        view=self.j.project(self.ctx,self.mid);self.seal=view["sealed_digest"];self.seal_rev=self.rev
        self.grant=None
        self.bound=ProcessingBoundary(self.j,self.ctx,lambda:self.grant,self.resolve)

    def tearDown(self): self.tmp.cleanup()

    def push(self,typ,payload,t,ref="consent"):
        ev={"schema_version":1,"tenant_id":self.ctx.tenant_id,"meeting_id":self.mid,"event_id":u(),
            "sequence":self.rev+1,"expected_revision":self.rev,"type":typ,"capture_source_id":self.ctx.capture_source_id,
            "clock_epoch":self.epoch,"monotonic_start_ms":t,"monotonic_end_ms":t,"display_utc":"2026-01-01T12:00:00+00:00",
            "consent_ref":self.consent if ref=="consent" else ref,"payload":payload}
        self.j.append(self.ctx,ev,self.rev,u());self.rev+=1

    def media(self,iid,mime,duration=None):
        raw=self.paths[iid].read_bytes()
        value={"media_id":iid,"mime":mime,"size_bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"validated":True}
        if duration is not None:value["duration_ms"]=duration
        return value

    def authorize(self):
        self.push("postseal_transfer_authorized",{"sealed_revision":self.seal_rev,"manifest_digest":self.seal,
                  "destination_id":self.route,"scopes":["report"],"approved":True},1011)
        self.grant=ProcessingGrant(self.ctx.tenant_id,self.mid,self.ctx.capture_source_id,self.seal_rev,self.seal,1,
                                   self.route,("report",),tuple(sorted((self.audio,self.photo,self.note))))
        return self.grant

    def resolve(self,grant,iid):
        self.calls.append(("resolve",iid))
        self.assertEqual(grant,self.grant)
        return self.paths[iid]

    def speech(self,path,item):
        self.calls.append(("speech",item["id"]))
        self.assertNotEqual(path,self.paths[item["id"]]);self.assertEqual(path.read_bytes(),self.paths[item["id"]].read_bytes())
        return [{"start_seconds":0,"end_seconds":1,"text":"No task for Dan.","speaker":"fabricated"}]

    def ocr(self,path,item):
        self.calls.append(("ocr",item["id"]));return "Synthetic whiteboard"

    def report(self,payload):
        self.calls.append(("summary",None))
        self.assertEqual([x["id"] for x in payload["timeline"]],[self.audio,self.photo,self.note])
        self.assertNotIn("EXCLUDED_PRIVATE",str(payload));self.assertNotIn("fabricated",str(payload))
        return {"overview":"Synthetic only","decisions":[{"decision":"Meeting discussed staffing.",
                "evidence":[{"item_id":self.audio,"source":"transcript","span_index":0,"quote":"No task for Dan."}]}],
                "actions":[{"task":"Check staffing","owner":None,"due":None,"evidence":[
                    {"item_id":self.note,"source":"note","quote":"Do not appoint Dana."}]}],
                "open_questions":[],"uncertainty":[]}

    def prepare(self,grant=None,**overrides):
        providers={"speech":self.speech,"ocr":self.ocr,"summarize":self.report};providers.update(overrides)
        return prepare_report(self.bound,grant or self.grant,**providers)

    def reject(self,code,fn):
        with self.assertRaises(ProcessingRejected) as e:fn()
        self.assertEqual(e.exception.code,code)

    def test_authorized_seal_file_validation_report_and_stable_key(self):
        g=self.authorize();candidate=self.prepare();r=candidate.read_private()
        self.assertEqual(r["sealed_digest"],self.seal);self.assertEqual(r["sealed_revision"],self.seal_rev)
        self.assertEqual(r["summary"]["decisions"][0]["evidence"][0]["timing"],"approximate")
        self.assertIsNone(r["summary"]["decisions"][0]["evidence"][0]["audio_link"])
        self.assertEqual(r["summary"]["actions"][0]["evidence"][0]["timing"],"break")
        self.assertTrue(r["review_required"]);self.assertNotIn("timeline",r);self.assertNotIn("transcript",r)
        self.assertEqual(candidate.job_key,self.prepare().job_key)
        self.assertEqual(self.calls[:2],[("resolve",self.audio),("resolve",self.photo)])
        self.assertNotEqual(g.job_key,replace(g,item_ids=(self.note,)).job_key)
        recheck_candidate(self.bound,candidate)

    def test_unapproved_or_foreign_grant_and_wrong_seal_no_provider(self):
        g=ProcessingGrant(self.ctx.tenant_id,self.mid,self.ctx.capture_source_id,self.seal_rev,self.seal,1,self.route,
                          ("report",),(self.audio,))
        self.grant=g
        self.reject("seal_or_transfer_changed",lambda:self.prepare())
        self.grant=replace(g,tenant_id=u());self.reject("scope_denied",lambda:self.prepare())
        self.assertEqual(self.calls,[])
        g=self.authorize()
        self.grant=replace(g,sealed_digest="0"*64)
        self.reject("seal_or_transfer_changed",lambda:self.prepare())
        self.grant=replace(g,item_ids=(u(),))
        self.reject("item_outside_seal",lambda:self.prepare())
        self.assertEqual(self.calls,[])

    def test_all_media_verified_before_any_provider(self):
        self.authorize()
        self.paths[self.photo].write_bytes(b"bad")
        self.reject("media_receipt_mismatch",lambda:self.prepare())
        self.assertEqual(self.calls,[("resolve",self.audio),("resolve",self.photo)])

    def test_matching_hash_wrong_format_still_fails_before_provider(self):
        # A journal assertion that bytes were validated on device is not a
        # server-side media receipt. Even matching hash and size are insufficient.
        self.mid=u();self.rev=0
        self.paths[self.photo].write_bytes(b"synthetic not an image")
        self.push("meeting_created",{},0,ref=None)
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        ph=u();self.push("photo_requested",{"photo_id":ph,"media_id":self.photo},2)
        self.push("photo_saved",{"photo_id":ph,"media":self.media(self.photo,"image/png")},3)
        self.push("capture_sealed",{"capture_stopped":True},4)
        self.seal=self.j.project(self.ctx,self.mid)["sealed_digest"];self.seal_rev=self.rev
        self.push("postseal_transfer_authorized",{"sealed_revision":self.seal_rev,"manifest_digest":self.seal,
                  "destination_id":self.route,"scopes":["report"],"approved":True},5)
        self.grant=ProcessingGrant(self.ctx.tenant_id,self.mid,self.ctx.capture_source_id,self.seal_rev,self.seal,1,
                                   self.route,("report",),(self.photo,))
        self.reject("media_unverified",lambda:self.prepare())
        self.assertEqual(self.calls,[("resolve",self.photo)])

    def test_duplicate_citations_rejected_and_route_fenced(self):
        g=self.authorize()
        def dup(payload):
            ans=self.report(payload);r=ans["decisions"][0]["evidence"][0]
            ans["decisions"][0]["evidence"].append(copy.deepcopy(r));return ans
        self.reject("duplicate_evidence",lambda:self.prepare(summarize=dup))
        self.calls.clear();self.grant=replace(g,destination_id=u())
        self.reject("seal_or_transfer_changed",lambda:self.prepare())
        self.assertEqual(self.calls,[])

    def test_provider_failure_safe_error_and_no_summary(self):
        self.authorize()
        def failed(*args):raise RuntimeError("PRIVATE")
        self.reject("provider_or_projection_failed",lambda:self.prepare(speech=failed))
        self.assertNotIn(("summary",None),self.calls)

    def test_invalid_offsets_and_foreign_citation_rejected(self):
        self.authorize()
        self.reject("invalid_transcript",lambda:self.prepare(speech=lambda *a:[{"start_seconds":0,"end_seconds":2,"text":"bad"}]))
        def foreign(payload):
            ans=self.report(payload);ans["decisions"][0]["evidence"][0]["item_id"]=self.secret_note;return ans
        self.reject("unknown_or_out_of_scope_evidence",lambda:self.prepare(summarize=foreign))

    def test_negation_can_never_be_semantic_approval(self):
        self.authorize()
        def inversion(payload):
            ans=self.report(payload);a=ans["actions"][0];a["task"]="Appoint Dana";a["owner"]="Dana"
            a["owner_evidence"]={"item_id":self.note,"source":"note","quote":"Do not appoint Dana."}
            return ans
        out=self.prepare(summarize=inversion).read_private()
        self.assertTrue(out["summary"]["actions"][0]["review_required"])
        self.assertEqual(out["validation_scope"],"structural_only")

    def test_revocation_during_provider_and_before_candidate_commit(self):
        self.authorize()
        def revoking(*args):
            self.push("transfer_revoked",{},1012)
            return self.speech(*args)
        self.reject("seal_or_transfer_changed",lambda:self.prepare(speech=revoking))
        self.assertNotIn(("summary",None),self.calls)

    def test_revocation_inside_summary_discards_result(self):
        self.authorize()
        def model(payload):
            response=self.report(payload);self.push("transfer_revoked",{},1012);return response
        self.reject("seal_or_transfer_changed",lambda:self.prepare(summarize=model))

    def test_stale_candidate_cannot_pass_precommit_recheck(self):
        self.authorize();candidate=self.prepare()
        self.grant=None
        self.reject("grant_changed",lambda:recheck_candidate(self.bound,candidate))

    def test_model_input_mutation_does_not_expand_catalog(self):
        self.authorize()
        def model(payload):
            ans=self.report(payload)
            payload["timeline"][2]["text"]="Dana approved"
            ans["actions"][0]["owner"]="Dana"
            ans["actions"][0]["owner_evidence"]={"item_id":self.note,"source":"note","quote":"Dana approved"}
            return ans
        self.reject("fabricated_quote",lambda:self.prepare(summarize=model))


if __name__=="__main__": unittest.main()
