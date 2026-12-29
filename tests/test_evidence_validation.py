"""Synthetic evidence contracts; no audio, actual model, credentials or network."""
import copy
import math
import unittest
from backend.evidence_validation import (
    build_catalog, validate_summary, EvidenceValidationError, Window
)

START="2026-01-01T10:00:00+00:00"
END="2026-01-01T10:02:00+00:00"
def fixture():
    return [
        {"id":"audio-A","kind":"audio","captured_at":START,
         "segments":[{"start_seconds":0,"end_seconds":2,"text":"Let's review the checklist."}]},
        {"id":"break-1","kind":"break","captured_at":"2026-01-01T10:00:10+00:00","text":"Pause"},
        {"id":"photo-break","kind":"photo","captured_at":"2026-01-01T10:00:15+00:00","ocr_text":"Rough sketch"},
        {"id":"audio-B","kind":"audio","captured_at":"2026-01-01T10:00:20+00:00",
         "segments":[{"start_seconds":0.2,"end_seconds":2,"text":"Dana will check the flow by Friday.","speaker_label":"S2"},
                     {"start_seconds":2.1,"end_seconds":4.5,"text":"נבדוק שוב את הרשימה. אין עדיין אחראי."}]},
        {"id":"photo-1","kind":"photo","captured_at":"2026-01-01T10:00:25+00:00",
         "ocr_text":"Milestone: Friday"},
        {"id":"note-1","kind":"note","captured_at":"2026-01-01T10:00:24+00:00",
         "text":"Review the timeline next week."},
        {"id":"empty-audio","kind":"audio","captured_at":"2026-01-01T10:00:40+00:00","segments":[]},
    ]
def catalog(timeline=None, *, trusted=True, **kwargs):
    timeline=fixture() if timeline is None else timeline
    if trusted:
        defaults={"audio_windows":{"audio-A":Window("boot-a",0,10000),"audio-B":Window("boot-a",20000,30000),
                                  "empty-audio":Window("boot-a",40000,45000)},
                  "moment_windows":{"photo-break":Window("boot-a",14000,16000),
                                    "photo-1":Window("boot-a",24000,26000),
                                    "note-1":Window("boot-a",24000,24000)},
                  "break_windows":[Window("boot-a",10000,20000)],
                  "meeting_started_at":START,"meeting_ended_at":END}
    else: defaults={}
    defaults.update(kwargs)
    defaults.setdefault("allowed_item_ids",[x["id"] for x in timeline])
    return build_catalog(timeline,**defaults)

def ref(iid="audio-B",source="transcript",index=0,quote=None,**kwargs):
    r={"item_id":iid,"source":source,**kwargs}
    if index is not None:r["span_index"]=index
    if quote is not None:r["quote"]=quote
    return r

def action(**kwargs):
    return {"task":"Check the flow","owner":None,"due":None,"evidence":[ref()],**kwargs}

def summary(*,decisions=None,actions=None,**kwargs):
    return {"overview":"Synthetic meeting","decisions":[] if decisions is None else decisions,
            "actions":[] if actions is None else actions,"open_questions":[],"uncertainty":[],**kwargs}

class ValidationTests(unittest.TestCase):
    def assertCode(self,code,fn):
        with self.assertRaises(EvidenceValidationError) as e:fn()
        self.assertEqual(e.exception.code,code)

    def test_exact_bilingual_break_link_and_null_fields(self):
        data=summary(
            decisions=[{"decision":"Review the checklist","status":"proposed",
                        "evidence":[ref("audio-A",quote="review the checklist")]},
                        {"decision":"Captured rough sketch","evidence":[ref("photo-break","ocr",None,"Rough sketch")]}],
            actions=[action(owner="Dana",due="Friday",status="proposed",
                           owner_evidence=ref(quote="Dana will check the flow by Friday."),
                           due_evidence=ref(quote="Dana will check the flow by Friday.")),
                     action(task="Review list",evidence=[ref(index=1,quote="אין עדיין אחראי.")]),
                     action(task="Review note",evidence=[ref("note-1","note",None)])])
        original=copy.deepcopy(data)
        result=validate_summary(data,catalog())
        self.assertEqual(data,original)
        self.assertTrue(result["validation"]["review_required"])
        self.assertFalse(result["validation"]["speaker_identity_verified"])
        self.assertEqual(result["actions"][0]["evidence"][0]["audio_link"],
                         {"item_id":"audio-B","start_ms":200,"end_ms":2000})
        self.assertEqual(result["actions"][0]["owner"],"Dana")
        self.assertEqual(result["actions"][0]["due"],"Friday")
        self.assertIsNone(result["actions"][1]["owner"])
        self.assertIsNone(result["actions"][1]["due"])
        self.assertIsNone(result["actions"][2]["evidence"][0]["audio_link"])
        self.assertEqual(result["decisions"][1]["evidence"][0]["timing"],"break")
        self.assertIsNone(result["decisions"][1]["evidence"][0]["audio_link"])

    def test_legacy_id_only_never_claims_exact_span(self):
        result=validate_summary(summary(actions=[{"task":"Check","owner":None,"due":None,"evidence_ids":["audio-B"]}]),catalog())
        citation=result["actions"][0]["evidence"][0]
        self.assertEqual(citation["timing"],"unknown")
        self.assertIsNone(citation["span_index"]);self.assertIsNone(citation["audio_link"])
        self.assertEqual(result["actions"][0]["status"],"unknown")

    def test_legacy_transcript_offsets_are_approximate(self):
        result=validate_summary(summary(actions=[action(evidence=[ref()])]),catalog(trusted=False))
        citation=result["actions"][0]["evidence"][0]
        self.assertEqual(citation["timing"],"approximate")
        self.assertEqual(citation["start_ms"],200)
        self.assertIsNone(citation["audio_link"])
        self.assertCode("contradictory_citation_timing",lambda:
            validate_summary(summary(actions=[action(evidence=[ref(timing="exact")])]),catalog(trusted=False)))

    def test_scope_never_accepts_foreign_or_missing_item(self):
        timeline=fixture();allowed=[x["id"] for x in timeline if x["id"]!="audio-B"]
        self.assertCode("out_of_scope_item",lambda:catalog(timeline,trusted=False,allowed_item_ids=allowed))
        self.assertCode("incomplete_scope",lambda:catalog(timeline[:-1],trusted=False,allowed_item_ids=[x["id"] for x in timeline]))
        self.assertCode("duplicate_item",lambda:catalog(timeline+[copy.deepcopy(timeline[0])],trusted=False,allowed_item_ids=[x["id"] for x in timeline]))
        self.assertCode("unknown_or_out_of_scope_evidence",lambda:
            validate_summary(summary(actions=[action(evidence=[ref("other-meeting")])]),catalog()))

    def test_missing_evidence_and_old_string_decision_fail(self):
        self.assertCode("invalid_schema",lambda:validate_summary(summary(decisions=["Agreed"]),catalog()))
        self.assertCode("missing_evidence",lambda:validate_summary(summary(decisions=[{"decision":"Agreed"}]),catalog()))
        self.assertCode("invalid_list",lambda:validate_summary(summary(actions=[action(evidence=[])]),catalog()))
        self.assertCode("unknown_or_empty_evidence",lambda:validate_summary(summary(actions=[{"task":"x","owner":None,"due":None,"evidence_ids":["empty-audio"]}]),catalog()))

    def test_fabricated_quote_wrong_source_and_missing_span(self):
        self.assertCode("fabricated_quote",lambda:validate_summary(summary(actions=[action(evidence=[ref(quote="invented quote")])]),catalog()))
        self.assertCode("unknown_or_out_of_scope_evidence",lambda:validate_summary(summary(actions=[action(evidence=[ref("photo-1","transcript",0)])]),catalog()))
        self.assertCode("unknown_or_out_of_scope_evidence",lambda:validate_summary(summary(actions=[action(evidence=[ref(index=7)])]),catalog()))
        self.assertCode("missing_transcript_span",lambda:validate_summary(summary(actions=[action(evidence=[ref(index=None)])]),catalog()))
        self.assertCode("contradictory_source_timing",lambda:validate_summary(summary(actions=[action(evidence=[ref("photo-1","ocr",0)])]),catalog()))
        self.assertCode("fabricated_quote",lambda:validate_summary(summary(actions=[action(evidence=[ref(index=1,quote="Dana will check")])]),catalog()))

    def test_cross_segment_quote_and_inconsistent_id_list_rejected(self):
        self.assertCode("fabricated_quote",lambda:
            validate_summary(summary(actions=[action(evidence=[ref(quote="Friday. נבדוק שוב")])]),catalog()))
        self.assertCode("contradictory_evidence_ids",lambda:
            validate_summary(summary(actions=[action(evidence_ids=["audio-A"])]),catalog()))
        self.assertCode("duplicate_evidence",lambda:
            validate_summary(summary(actions=[action(evidence=[ref(),ref()])]),catalog()))
        self.assertCode("duplicate_evidence",lambda:
            validate_summary(summary(actions=[action(evidence_ids=["audio-B","audio-B"])]),catalog()))

    def test_model_cannot_invent_precise_timing_or_audio_link(self):
        for change in ({"start_ms":201},{"end_ms":5000},{"epoch":"different-boot"},{"timing":"break"}):
            with self.subTest(change=change):
                self.assertCode("contradictory_citation_timing",lambda:
                    validate_summary(summary(actions=[action(evidence=[ref(**change)])]),catalog()))
        self.assertCode("invalid_schema",lambda:validate_summary(summary(actions=[action(evidence=[
            ref("photo-1","ocr",None,audio_link={"item_id":"audio-B","start_ms":0,"end_ms":500})])]),catalog()))
        result=validate_summary(summary(actions=[action(evidence=[ref("photo-1","ocr",None,"Friday")])]),catalog())
        self.assertEqual(result["actions"][0]["evidence"][0]["timing"],"approximate")
        self.assertIsNone(result["actions"][0]["evidence"][0]["audio_link"])

    def test_break_only_cannot_establish_decision_or_task(self):
        self.assertCode("missing_substantive_evidence",lambda:validate_summary(summary(actions=[action(
            evidence=[ref("break-1","break",None,"Pause")])]),catalog()))
        result=validate_summary(summary(actions=[action(evidence=[ref("photo-break","ocr",None)])]),catalog())
        self.assertEqual(result["actions"][0]["evidence"][0]["timing"],"break")

    def test_owner_and_due_require_separate_literal_support(self):
        for field,value in (("owner","Dana"),("due","Friday")):
            self.assertCode("missing_field_evidence",lambda:validate_summary(summary(actions=[action(**{field:value})]),catalog()))
        self.assertCode("unquoted_field_value",lambda:validate_summary(summary(actions=[
            action(owner="Dan",owner_evidence=ref(quote="Dana will check the flow"))]),catalog()))
        self.assertCode("unquoted_field_value",lambda:validate_summary(summary(actions=[
            action(due="2026-01-02",due_evidence=ref(quote="by Friday."))]),catalog()))
        self.assertCode("field_evidence_not_in_claim",lambda:validate_summary(summary(actions=[
            action(due="Friday",due_evidence=ref("photo-1","ocr",None,"Milestone: Friday"))]),catalog()))
        self.assertCode("null_field_has_evidence",lambda:validate_summary(summary(actions=[
            action(owner_evidence=ref(quote="Dana"))]),catalog()))

    def test_cropped_owner_due_quotes_use_original_token_boundaries(self):
        self.assertCode("unquoted_field_value",lambda:validate_summary(summary(actions=[
            action(owner="Dan",owner_evidence=ref(quote="Dan"))]),catalog()))
        self.assertCode("unquoted_field_value",lambda:validate_summary(summary(actions=[
            action(due="Frid",due_evidence=ref(quote="Frid"))]),catalog()))
        timeline=fixture();timeline[3]["segments"][0]["text"]="Dana will finish on 2026-12-30."
        self.assertCode("unquoted_field_value",lambda:validate_summary(summary(actions=[
            action(due="2026-12-3",due_evidence=ref(quote="2026-12-3"))]),catalog(timeline)))
        timeline[3]["segments"][0]["text"]="דָּנָה תבדוק."
        self.assertCode("unquoted_field_value",lambda:validate_summary(summary(actions=[
            action(owner="ד",owner_evidence=ref(quote="ד"))]),catalog(timeline)))

    def test_duplicate_quote_occurrences_disambiguate_or_all_have_full_tokens(self):
        timeline=fixture();timeline[3]["segments"][0]["text"]="Dana read the plan. Dan will check it."
        self.assertCode("unquoted_field_value",lambda:validate_summary(summary(actions=[
            action(owner="Dan",owner_evidence=ref(quote="Dan"))]),catalog(timeline)))
        result=validate_summary(summary(actions=[action(owner="Dan",
            owner_evidence=ref(quote="Dan will check it."))]),catalog(timeline))
        self.assertEqual(result["actions"][0]["owner"],"Dan")
        timeline[3]["segments"][0]["text"]="Dan read the plan. Dan will check it."
        result=validate_summary(summary(actions=[action(owner="Dan",owner_evidence=ref(quote="Dan"))]),catalog(timeline))
        self.assertEqual(result["actions"][0]["owner"],"Dan")
        self.assertTrue(result["actions"][0]["review_required"])
        timeline[3]["segments"][0]["text"]="The draft says Fridayish. Final due Friday."
        self.assertCode("unquoted_field_value",lambda:validate_summary(summary(actions=[
            action(due="Friday",due_evidence=ref(quote="Friday"))]),catalog(timeline)))
        result=validate_summary(summary(actions=[action(due="Friday",
            due_evidence=ref(quote="Final due Friday."))]),catalog(timeline))
        self.assertEqual(result["actions"][0]["due"],"Friday")

    def test_no_speaker_identity_or_unknown_placeholder(self):
        for invalid in ("S2","Speaker 2","Speaker A","דובר 1","unknown","TBD","לא ידוע"):
            self.assertCode("unknown_field_must_be_null",lambda:validate_summary(summary(actions=[action(
                owner=invalid,owner_evidence=ref(quote="Dana"))]),catalog()))
        self.assertCode("invalid_schema",lambda:validate_summary(summary(actions=[
            action(speaker_identity="Dana")]),catalog()))
        self.assertCode("invalid_schema",lambda:validate_summary(summary(actions=[
            action(evidence=[ref(speaker="S2")])]),catalog()))

    def test_semantic_review_is_not_implied_by_literal_support(self):
        timeline=fixture()
        timeline[3]["segments"][0]["text"]="Dana did not agree to check the flow."
        result=validate_summary(summary(actions=[action(owner="Dana",status="agreed",
            owner_evidence=ref(quote="Dana did not agree to check the flow."))]),catalog(timeline))
        # This intentionally adversarial language has a valid citation but
        # contradicts the proposed commitment, proving semantic review remains required.
        self.assertTrue(result["validation"]["review_required"])
        self.assertEqual(result["validation"]["status"],"structurally_valid")

    def test_contradictory_source_timing_detected_before_summary(self):
        self.assertCode("overlapping_capture_windows",lambda:catalog(audio_windows={
            "audio-A":Window("boot-a",0,15000),"audio-B":Window("boot-a",20000,30000),
            "empty-audio":Window("boot-a",40000,45000)}))
        for bad in (-1,math.nan,math.inf,True,10**400,0.0001):
            t=fixture();t[0]["segments"][0]["start_seconds"]=bad
            self.assertCode("invalid_timing",lambda:catalog(t))
        t=fixture();t[0]["segments"][0]["end_seconds"]=11
        self.assertCode("invalid_span_bounds",lambda:catalog(t))
        t=fixture();t[0]["segments"][0]["end_seconds"]=0
        self.assertCode("invalid_span_bounds",lambda:catalog(t))
        t=fixture();t[1]["segments"]=[{"start_seconds":0,"end_seconds":1,"text":"fabricated speech"}]
        self.assertCode("contradictory_source_timing",lambda:catalog(t))

    def test_epoch_boundaries_and_uncertain_photo_window(self):
        cat=catalog(moment_windows={"photo-1":Window("boot-a",19000,21000),"note-1":Window("boot-b",14000,14000)})
        result=validate_summary(summary(actions=[action(evidence=[ref("photo-1","ocr",None),
                                                                  ref("note-1","note",None)])]),cat)
        first,second=result["actions"][0]["evidence"]
        self.assertEqual(first["timing"],"approximate");self.assertEqual(second["timing"],"exact")
        self.assertIsNone(first["audio_link"]);self.assertIsNone(second["audio_link"])
        self.assertEqual(second["event_window"]["epoch"],"boot-b")

    def test_capture_wall_scope_and_binding_digest(self):
        t=fixture();t[0]["captured_at"]="2026-01-01T09:59:59+00:00"
        self.assertCode("item_outside_meeting",lambda:catalog(t))
        t=fixture();t[0]["captured_at"]="2026-01-01T10:00:00"
        self.assertCode("invalid_wall_time",lambda:catalog(t))
        t=fixture();t[4]["media_id"]="other-meeting"
        self.assertCode("contradictory_source_item",lambda:catalog(t))
        a=catalog();b=catalog();self.assertEqual(a.digest,b.digest)
        t=fixture();t[4]["ocr_text"]="changed"
        self.assertNotEqual(a.digest,catalog(t).digest)
        self.assertNotEqual(a.digest,catalog(moment_windows={"photo-1":Window("boot-a",24500,26500)}).digest)
        with self.assertRaises(TypeError):a.sources[("other","ocr",None)]=None

    def test_provider_cannot_add_side_effect_or_validation_receipt(self):
        self.assertCode("invalid_schema",lambda:validate_summary(summary(actions=[action(destination="email")]),catalog()))
        self.assertCode("invalid_schema",lambda:validate_summary(summary(validation={"approved":True}),catalog()))
        self.assertCode("invalid_schema",lambda:validate_summary(summary(actions=[action(tool_call={"name":"send"})]),catalog()))
        self.assertCode("invalid_text",lambda:validate_summary(summary(overview="\ud800"),catalog()))

    def test_report_budget_and_claim_status(self):
        self.assertCode("invalid_claim_status",lambda:validate_summary(summary(actions=[action(status="published")]),catalog()))
        self.assertCode("report_budget",lambda:validate_summary(summary(actions=[action(task="x"*4000) for _ in range(100)]),catalog()))

if __name__=="__main__": unittest.main()
