"""Host-only design evaluator. No runtime, signature, model, or app authority.

The independent release reviewer must verify all aggregate counts against
the exact frozen input/reference/output manifests and actual device evidence.
This function only checks the proposed bounded receipt shape and arithmetic.
"""
import hashlib
import json
import re

SCHEMA = "voice-quality-receipt-draft-v2"
POLICY = "he-en-meeting-quality-draft-v2"
MAX_JSON_BYTES = 64 * 1024
BINDINGS = {
    "language", "model_sha", "runtime_sha", "execution_sha", "pack_sha",
    "source_tree_sha256", "package_sha", "abi", "output_mode", "protocol_sha",
    "smoke_manifest_sha", "human_suite_manifest_sha", "reference_manifest_sha",
    "development_disjoint_receipt_sha", "scorer_sha", "normalization_sha",
    "device_protocol_sha"
}
MODES = {"continuous-start-only", "adaptive-review-draft"}
SHA = re.compile(r"[0-9a-f]{64}\Z")


def need(condition, code):
    if not condition:
        raise ValueError(code)


def fields(value, exact, code):
    need(type(value) is dict and set(value) == set(exact), code)


def integer(v, low, high, code):
    need(type(v) is int and low <= v <= high, code)
    return v


def digest(v, code):
    need(type(v) is str and SHA.fullmatch(v) is not None, code)
    return v


def canonical_bytes(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True, allow_nan=False).encode("ascii")
    need(len(encoded) <= MAX_JSON_BYTES, "receipt_size")
    return encoded


def strict_load(data):
    need(type(data) is bytes and len(data) <= MAX_JSON_BYTES, "receipt_size")
    def unique(pairs):
        out = {}
        for k, v in pairs:
            need(k not in out, "duplicate_field")
            out[k] = v
        return out
    def bad(_):
        raise ValueError("nonfinite_number")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=bad, parse_float=bad)


def binding(b):
    fields(b, BINDINGS, "binding_fields")
    need(b["language"] in ("he", "en"), "explicit_language")
    need(b["abi"] == "arm64-v8a", "abi")
    need(b["output_mode"] in MODES, "output_mode")
    for k in BINDINGS - {"language", "abi", "output_mode"}:
        digest(b[k], "binding_digest")


def bools(obj, names, code):
    for k in names:
        need(type(obj[k]) is bool and obj[k], code)


def smoke(s):
    fields(s, {"speech_cases", "exact_cases", "reference_words",
               "critical_total", "critical_correct", "silence_cases",
               "silence_empty", "invalid_shapes", "original_pcm_conserved",
               "cancel_denied", "negative_language_denied", "evidence_sha"},
           "smoke_fields")
    n = integer(s["speech_cases"], 1, 100, "smoke_cases")
    need(integer(s["exact_cases"], 0, n, "smoke_exact") == n, "smoke_exact")
    integer(s["reference_words"], 20, 10000, "smoke_words")
    critical = integer(s["critical_total"], 4, 10000, "smoke_critical")
    need(integer(s["critical_correct"], 0, critical, "smoke_critical") == critical,
         "smoke_critical")
    silence = integer(s["silence_cases"], 2, 100, "smoke_silence")
    need(integer(s["silence_empty"], 0, silence, "smoke_silence") == silence,
         "smoke_silence")
    need(integer(s["invalid_shapes"], 0, 100, "smoke_shape") == 0, "smoke_shape")
    bools(s, ("original_pcm_conserved", "cancel_denied", "negative_language_denied"),
          "smoke_safety")
    digest(s["evidence_sha"], "evidence_sha")


def human(row, max_wer_percent, language):
    base = {"meeting_count", "speaker_count", "source_seconds", "scored_words",
            "reference_words", "excluded_reference_words", "edits", "decision_total", "decision_correct",
            "other_critical_total", "other_critical_correct", "evidence_sha"}
    # Hebrew CER is a required diagnostic, not a substitute for lexical WER.
    if language == "he":
        base |= {"scored_characters", "character_edits"}
    fields(row, base, "human_fields")
    integer(row["meeting_count"], 2, 100, "human_meetings")
    integer(row["speaker_count"], 4, 500, "human_speakers")
    integer(row["source_seconds"], 600, 360000, "human_duration")
    refs = integer(row["reference_words"], 500, 2_000_000, "human_reference")
    words = integer(row["scored_words"], 500, refs, "human_scored_words")
    excluded = row["excluded_reference_words"]
    fields(excluded, {"overlap_order_ambiguous", "boundary_alignment_unscorable",
                      "reference_annotation_unscorable"}, "human_exclusion_fields")
    excluded_total = sum(integer(v, 0, refs, "human_exclusion_count")
                         for v in excluded.values())
    need(words + excluded_total == refs, "human_exclusion_accounting")
    need(words*100 >= 60*refs, "human_reference_coverage")
    edits = integer(row["edits"], 0, 4*words, "human_edits")
    need(edits*100 <= max_wer_percent*words, "human_wer")
    decision = integer(row["decision_total"], 20, words, "human_decision_total")
    need(integer(row["decision_correct"], 0, decision, "human_decision") == decision,
         "human_decision")
    other = integer(row["other_critical_total"], 20, words-decision, "human_other_total")
    hits = integer(row["other_critical_correct"], 0, other, "human_other")
    need(hits*100 >= 95*other, "human_other")
    if language == "he":
        chars = integer(row["scored_characters"], words, 20_000_000, "human_cer")
        integer(row["character_edits"], 0, chars*4, "human_cer")
    digest(row["evidence_sha"], "evidence_sha")


def draft(row):
    fields(row, {"meeting_count", "source_seconds", "reference_words",
                 "reference_outside_unresolved_ranges", "source_frames",
                 "covered_unique_frames", "raw_observations", "accounted_raw_observations",
                 "total_seams", "unresolved_seams", "choice_bearing_seams",
                 "unresolved_fragments", "unresolved_ranges_visible",
                 "no_automatic_handoff", "review_only", "evidence_sha"}, "draft_fields")
    integer(row["meeting_count"], 2, 100, "draft_meetings")
    seconds = integer(row["source_seconds"], 1200, 360000, "draft_duration")
    words = integer(row["reference_words"], 500, 2_000_000, "draft_reference")
    outside = integer(row["reference_outside_unresolved_ranges"], 0, words,
                      "draft_reference_range")
    need(outside*100 >= 90*words, "draft_reference_range")
    frames = integer(row["source_frames"], seconds*16000, seconds*16000+15999,
                     "draft_frames")
    need(integer(row["covered_unique_frames"], 0, frames, "draft_coverage") == frames,
         "draft_coverage")
    observations = integer(row["raw_observations"], 1, 100_000_000, "draft_raw")
    need(integer(row["accounted_raw_observations"], 0, observations,
                 "draft_raw") == observations, "draft_raw")
    total = integer(row["total_seams"], 1, 100000, "draft_seams")
    unresolved = integer(row["unresolved_seams"], 0, total, "draft_unresolved")
    need(unresolved != 0 or outside == words, "draft_zero_unresolved_range")
    choice = integer(row["choice_bearing_seams"], 0, unresolved, "draft_choices")
    integer(row["unresolved_fragments"], unresolved, 2*unresolved, "draft_fragments")
    need(choice*60 <= seconds, "draft_review_burden")
    bools(row, ("unresolved_ranges_visible", "no_automatic_handoff", "review_only"),
          "draft_visibility")
    digest(row["evidence_sha"], "evidence_sha")


def device(row):
    fields(row, {"actual_android_arm64", "page_bytes", "cold_cases", "warm_cases",
                 "cold_full_900_cases", "warm_full_900_cases",
                 "peak_incremental_rss_mib", "p95_rtf_milli",
                 "duration_max_seconds", "raw_shape_valid", "cancel_late_held",
                 "seal_and_cold_reopen_verified", "evidence_sha"}, "device_fields")
    bools(row, ("actual_android_arm64", "raw_shape_valid", "cancel_late_held",
                "seal_and_cold_reopen_verified"), "device_evidence")
    need(integer(row["page_bytes"], 16384, 16384, "device_page") == 16384,
         "device_page")
    cold = integer(row["cold_cases"], 3, 100, "device_cold")
    warm = integer(row["warm_cases"], 3, 100, "device_warm")
    integer(row["cold_full_900_cases"], 3, cold, "device_cold_full")
    integer(row["warm_full_900_cases"], 3, warm, "device_warm_full")
    integer(row["peak_incremental_rss_mib"], 1, 350, "device_rss")
    integer(row["p95_rtf_milli"], 1, 500, "device_rtf")
    integer(row["duration_max_seconds"], 900, 900, "device_duration")
    digest(row["evidence_sha"], "evidence_sha")


def reviewed_body_sha(receipt):
    """Canonical receipt body without its own reviewer-digest field."""
    return hashlib.sha256(canonical_bytes({k: v for k, v in receipt.items()
                                            if k != "independent_review_receipt_sha"})).hexdigest()


def assess(receipt, expected_binding, expected_verified_review_sha=None,
           expected_reviewed_body_sha=None):
    """Only metrics arithmetic. Expected review must be independently authenticated.

    Review artifact is produced over exact canonical body excluding its own
    review digest. It is then authenticated externally and passed separately;
    never trust a receipt's own independently-reviewed assertion.
    """
    try:
        binding(expected_binding)
        fields(receipt, {"schema", "policy", "binding", "smoke", "clean", "adverse",
                         "draft", "device", "independent_review_receipt_sha"},
               "receipt_fields")
        canonical = canonical_bytes(receipt)
        need(receipt["schema"] == SCHEMA and receipt["policy"] == POLICY, "version")
        binding(receipt["binding"])
        need(receipt["binding"] == expected_binding, "binding_mismatch")
        expected_review = digest(expected_verified_review_sha, "expected_review_digest")
        actual_review = digest(receipt["independent_review_receipt_sha"], "independent_review_digest")
        need(actual_review == expected_review, "review_digest_mismatch")
        expected_body = digest(expected_reviewed_body_sha, "expected_reviewed_body_digest")
        need(reviewed_body_sha(receipt) == expected_body, "reviewed_body_mismatch")
        smoke(receipt["smoke"])
        human(receipt["clean"], 10, expected_binding["language"])
        human(receipt["adverse"], 20, expected_binding["language"])
        if expected_binding["output_mode"] == "adaptive-review-draft":
            draft(receipt["draft"])
        else:
            need(receipt["draft"] is None, "draft_mode_mismatch")
        device(receipt["device"])
        return {"state": "METRICS_PASS_ONLY", "receipt_sha256": hashlib.sha256(canonical).hexdigest()}
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as e:
        # Only finite internal codes, no untrusted traceback, meeting text or paths.
        reason = str(e)
        return {"state": "HOLD", "reason": reason if re.fullmatch(r"[a-z_]{1,64}", reason) else "malformed_receipt"}

def assess_bytes(receipt_bytes, expected_binding_bytes, expected_verified_review_sha,
                 expected_reviewed_body_sha):
    """Repository host interface: exact canonical bytes, externally reviewed digests.

    Expected binding bytes must come from the exact independently checked plugin
    descriptor/execution/pack/protocol, not the candidate receipt. No access to
    runtime, owner, installation, registry, signature or activation authority.
    """
    try:
        receipt = strict_load(receipt_bytes)
        expected = strict_load(expected_binding_bytes)
        need(receipt_bytes == canonical_bytes(receipt), "noncanonical_receipt")
        need(expected_binding_bytes == canonical_bytes(expected), "noncanonical_binding")
        return assess(receipt, expected, expected_verified_review_sha,
                      expected_reviewed_body_sha)
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError) as e:
        reason = str(e)
        return {"state": "HOLD", "reason": reason if re.fullmatch(r"[a-z_]{1,64}", reason)
                else "malformed_receipt"}
