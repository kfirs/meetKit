import copy
import unittest
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
from voice_quality_receipt import *

H = "a"*64
K = "b"*64

def fixture(language="en", mode="adaptive-review-draft"):
    b = {key: H for key in BINDINGS}
    b.update(language=language, abi="arm64-v8a", output_mode=mode)
    s = dict(speech_cases=2, exact_cases=2, reference_words=24,
             critical_total=8, critical_correct=8, silence_cases=2, silence_empty=2,
             invalid_shapes=0, original_pcm_conserved=True, cancel_denied=True,
             negative_language_denied=True, evidence_sha=H)
    h = dict(meeting_count=2, speaker_count=4, source_seconds=600,
             scored_words=500, reference_words=750, excluded_reference_words=dict(overlap_order_ambiguous=250,boundary_alignment_unscorable=0,reference_annotation_unscorable=0), edits=50, decision_total=20,
             decision_correct=20, other_critical_total=20, other_critical_correct=19,
             evidence_sha=H)
    if language == "he":
        h.update(scored_characters=2000, character_edits=80)
    adverse = dict(h, edits=100)
    d = dict(meeting_count=2, source_seconds=1200, reference_words=1000,
             reference_outside_unresolved_ranges=900, source_frames=19_200_000,
             covered_unique_frames=19_200_000, raw_observations=2000,
             accounted_raw_observations=2000,total_seams=48, unresolved_seams=25,
             choice_bearing_seams=20, unresolved_fragments=30,
             unresolved_ranges_visible=True, no_automatic_handoff=True,
             review_only=True, evidence_sha=H)
    device = dict(actual_android_arm64=True, page_bytes=16384, cold_cases=3,
                  warm_cases=3, cold_full_900_cases=3, warm_full_900_cases=3, peak_incremental_rss_mib=350, p95_rtf_milli=500,
                  duration_max_seconds=900, raw_shape_valid=True,
                  cancel_late_held=True, seal_and_cold_reopen_verified=True,
                  evidence_sha=H)
    return b, dict(schema=SCHEMA, policy=POLICY, binding=dict(b), smoke=s,
                   clean=h, adverse=adverse, draft=d if mode=="adaptive-review-draft" else None,
                   device=device, independent_review_receipt_sha=H)

class ReceiptDesign(unittest.TestCase):
    def setUp(self):
        self.b, self.r = fixture()
    def assertHold(self, key, field, value, reason):
        r = copy.deepcopy(self.r)
        r[key][field] = value
        self.assertEqual(assess(r,self.b,H,reviewed_body_sha(r)), {"state":"HOLD","reason":reason})
    def test_exact_boundary_pass_is_not_authority(self):
        r=assess(self.r,self.b,H,reviewed_body_sha(self.r))
        self.assertEqual(r["state"],"METRICS_PASS_ONLY")
        self.assertEqual(len(r["receipt_sha256"]),64)
        self.assertEqual(r, assess(dict(reversed(list(self.r.items()))),self.b,H,reviewed_body_sha(self.r)))
    def test_hebrew_cer_diagnostic(self):
        b,r=fixture("he","continuous-start-only")
        self.assertEqual(assess(r,b,H,reviewed_body_sha(r))["state"],"METRICS_PASS_ONLY")
        del r["clean"]["character_edits"]
        self.assertEqual(assess(r,b,H,reviewed_body_sha(r))["reason"],"human_fields")
    def test_mode_not_substitutable(self):
        b,r=fixture("en","continuous-start-only")
        r["draft"]=self.r["draft"]
        self.assertEqual(assess(r,b,H,reviewed_body_sha(r))["reason"],"draft_mode_mismatch")
    def test_identity_substitution_every_binding(self):
        for field in BINDINGS - {"language","abi","output_mode"}:
            with self.subTest(field=field):
                self.assertHold("binding",field,K,"binding_mismatch")
        self.assertHold("binding","language","he","binding_mismatch")
        self.assertHold("binding","abi","x86_64","abi")
        self.assertHold("binding","output_mode","continuous-start-only","binding_mismatch")
    def test_smoke_not_quality(self):
        self.assertHold("clean","scored_words",24,"human_scored_words")
        self.assertHold("smoke","exact_cases",1,"smoke_exact")
        self.assertHold("smoke","silence_empty",1,"smoke_silence")
        self.assertHold("smoke","cancel_denied",False,"smoke_safety")
    def test_lexical_thresholds(self):
        self.assertHold("clean","edits",51,"human_wer")
        self.assertHold("adverse","edits",101,"human_wer")
        self.assertHold("adverse","decision_correct",19,"human_decision")
        self.assertHold("adverse","other_critical_correct",18,"human_other")
    def test_denominator_and_types(self):
        self.assertHold("clean","speaker_count",3,"human_speakers")
        self.assertHold("clean","meeting_count",1,"human_meetings")
        self.assertHold("clean","scored_words",True,"human_scored_words")
        self.assertHold("clean","decision_total",0,"human_decision_total")
        self.assertHold("clean","reference_words",499,"human_reference")
    def test_draft_not_auto_share(self):
        self.assertHold("draft","review_only",False,"draft_visibility")
        self.assertHold("draft","no_automatic_handoff",False,"draft_visibility")
        self.assertHold("draft","unresolved_ranges_visible",False,"draft_visibility")
    def test_draft_bounds(self):
        self.assertHold("draft","reference_outside_unresolved_ranges",899,"draft_reference_range")
        self.assertHold("draft","covered_unique_frames",19_199_999,"draft_coverage")
        self.assertHold("draft","accounted_raw_observations",1999,"draft_raw")
        self.assertHold("draft","choice_bearing_seams",21,"draft_review_burden")
        self.assertHold("draft","unresolved_fragments",24,"draft_fragments")
    def test_device_distinct(self):
        self.assertHold("device","actual_android_arm64",False,"device_evidence")
        self.assertHold("device","page_bytes",4096,"device_page")
        self.assertHold("device","peak_incremental_rss_mib",351,"device_rss")
        self.assertHold("device","p95_rtf_milli",501,"device_rtf")
        self.assertHold("device","cancel_late_held",False,"device_evidence")
    def test_missing_or_unknown_fields(self):
        del self.r["clean"]["evidence_sha"]
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"human_fields")
        _,r=fixture(); r["arbitrary_production_enable"]=True
        self.assertEqual(assess(r,self.b,H,reviewed_body_sha(r))["reason"],"receipt_fields")
    def test_duplicate_json(self):
        with self.assertRaisesRegex(ValueError,"duplicate_field"):
            strict_load(b'{"schema":"a","schema":"b"}')
        with self.assertRaisesRegex(ValueError,"nonfinite_number"):
            strict_load(b'{"x":NaN}')
    def test_known_ami_baseline_cannot_pass(self):
        # Actual historical aggregate projected only into the arithmetic gate;
        # other positive test fixture fields are synthetic, NOT data evidence.
        self.r["adverse"].update(reference_words=1708, scored_words=1138, excluded_reference_words=dict(overlap_order_ambiguous=570,boundary_alignment_unscorable=0,reference_annotation_unscorable=0), edits=364)
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"human_wer")
    def test_review_digest_must_match_external_verified_metadata(self):
        # Same shape and all metric thresholds, wrong review receipt.
        self.r["independent_review_receipt_sha"] = K
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"review_digest_mismatch")
        self.assertEqual(assess(self.r,self.b)["reason"],"expected_review_digest")
        self.assertEqual(assess(self.r,self.b,K,reviewed_body_sha(self.r))["state"],"METRICS_PASS_ONLY")
    def test_review_binds_exact_metric_body(self):
        original=reviewed_body_sha(self.r)
        self.assertEqual(assess(self.r,self.b,H)["reason"],"expected_reviewed_body_digest")
        self.r["clean"]["edits"]=0 # Still within all numerical thresholds.
        self.assertEqual(assess(self.r,self.b,H,original)["reason"],"reviewed_body_mismatch")
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["state"],"METRICS_PASS_ONLY")
    def test_no_unresolved_means_all_reference_outside_ranges(self):
        self.r["draft"].update(unresolved_seams=0, choice_bearing_seams=0,
                               unresolved_fragments=0)
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"draft_zero_unresolved_range")
        self.r["draft"]["reference_outside_unresolved_ranges"]=1000
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["state"],"METRICS_PASS_ONLY")
    def test_excluded_reference_accounting_and_coverage(self):
        self.r["clean"].update(reference_words=100000,
            excluded_reference_words=dict(overlap_order_ambiguous=99500,
                 boundary_alignment_unscorable=0,reference_annotation_unscorable=0))
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"human_reference_coverage")
        self.r["clean"].update(reference_words=800,
            excluded_reference_words=dict(overlap_order_ambiguous=200,
                 boundary_alignment_unscorable=50,reference_annotation_unscorable=50))
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["state"],"METRICS_PASS_ONLY")
        self.r["clean"]["excluded_reference_words"]["overlap_order_ambiguous"]=199
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"human_exclusion_accounting")
        self.r["clean"]["excluded_reference_words"]={"other":300}
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"human_exclusion_fields")
    def test_both_strata_exclusion_coverage(self):
        self.r["adverse"].update(reference_words=100000,
            excluded_reference_words=dict(overlap_order_ambiguous=99500,
                 boundary_alignment_unscorable=0,reference_annotation_unscorable=0))
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"human_reference_coverage")
    def test_full_length_device_repetitions(self):
        self.assertHold("device","cold_full_900_cases",2,"device_cold_full")
        self.assertHold("device","warm_full_900_cases",2,"device_warm_full")
        self.assertHold("device","cold_full_900_cases",4,"device_cold_full")
        self.assertHold("device","warm_full_900_cases",4,"device_warm_full")
    def test_schema_rollback(self):
        self.r["schema"]="voice-quality-receipt-v0"
        self.assertEqual(assess(self.r,self.b,H,reviewed_body_sha(self.r))["reason"],"version")


class CanonicalRepositoryInterface(unittest.TestCase):
    def test_bytes_pass_and_exact_identity(self):
        b,r=fixture("he","continuous-start-only")
        rb,bb=canonical_bytes(r),canonical_bytes(b)
        got=assess_bytes(rb,bb,H,reviewed_body_sha(r))
        self.assertEqual(got, {"state":"METRICS_PASS_ONLY","receipt_sha256":hashlib.sha256(rb).hexdigest()})
        self.assertEqual(assess_bytes(rb+b"\n",bb,H,reviewed_body_sha(r))["reason"],"noncanonical_receipt")
        self.assertEqual(assess_bytes(rb,bb+b"\n",H,reviewed_body_sha(r))["reason"],"noncanonical_binding")
        self.assertEqual(assess_bytes(rb,bb,None,reviewed_body_sha(r))["state"],"HOLD")
        self.assertEqual(assess_bytes(rb,bb,H,None)["state"],"HOLD")
    def test_descriptor_execution_runtime_package_epoch_bindings(self):
        b,r=fixture()
        for k in ("model_sha","runtime_sha","execution_sha","pack_sha","source_tree_sha256","package_sha",
                  "protocol_sha","device_protocol_sha","reference_manifest_sha"):
            other=dict(b);other[k]=K
            self.assertEqual(assess_bytes(canonical_bytes(r),canonical_bytes(other),H,reviewed_body_sha(r))["reason"],"binding_mismatch")
    def test_non_integer_and_oversize(self):
        self.assertEqual(assess_bytes(b'{"schema":1.0}',b"{}",H,H)["state"],"HOLD")
        self.assertEqual(assess_bytes(b" "*65537,b"{}",H,H)["state"],"HOLD")

if __name__ == "__main__":
    unittest.main()
