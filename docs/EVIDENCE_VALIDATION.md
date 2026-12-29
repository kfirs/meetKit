# Proposed evidence validation interface (local isolated module)

This code is a **local-only foundation**, not wired into PR #1 or the backend foundation worker. The established capability cards therefore remain unchanged: no runtime behavior, deployment, actual notification or real model quality is claimed.

## Contract

`build_catalog(timeline, allowed_item_ids=..., audio_windows=..., moment_windows=..., break_windows=..., meeting_started_at=..., meeting_ended_at=...)` consumes the existing worker's v1 per-item timeline and the server's exact permitted item-ID projection from an immutable, authorized meeting revision.

- Supply every scoped item exactly once; reject foreign, missing and duplicate IDs, invalid known wall bounds, invalid source kinds and contradictory photo/media identity. Scope must never come from the model response.
- Transcript segment indexes are stable within an **item**; the text and quote are exact snippets of that source only. Source kinds are transcript, OCR, note, highlight, break. OCR is not transcribed speech and break-only content does not substantiate a decision or task.
- Optional trusted `Window(epoch, start_ms, end_ms)` values must come from the validated capture timeline, with audio already mapped to decoded duration/PTS. Audio/break windows within an epoch cannot overlap, spans must be nonnegative and within known duration, and moment intervals do not invent a single exact shutter time. Legacy v1 has no trusted duration/monotonic mapping: transcript offsets remain approximate, nonaudio timing unknown, and no exact replay link is produced. A photo or note, including one during a break, never automatically gains an audio link. Separate link inference and user correction remain future work.
- Provider-supplied timing must match canonical source metadata; audio links and speaker identities may not be supplied. An anonymous diarization label is not a participant identity. No new owner/deadline from who spoke.
- Returned catalog is immutable and includes a SHA-256 digest of the scoped item projection, trusted timing and source text for private provenance. Do not send the digest or content in public notifications.

`validate_summary(provider_json, catalog)` preserves the current report's five summary keys, requires structured decision/action claims with real evidence, bounds lists/text and output size, removes no contradictory claims silently, and emits canonical citations and a review receipt. Provider output may not supply the validation receipt, arbitrary fields, a destination, an executable tool/action, or a speaker identity.

Provider contract example (fictional):

```json
{
  "overview": "Planning conversation",
  "decisions": [
    {"decision":"Review the checklist","status":"proposed",
     "evidence":[{"item_id":"audio-A","source":"transcript","span_index":0,"quote":"review the checklist"}]}
  ],
  "actions": [
    {"task":"Check the flow","owner":"Dana","due":"Friday","status":"proposed",
     "evidence":[{"item_id":"audio-B","source":"transcript","span_index":0}],
     "owner_evidence":{"item_id":"audio-B","source":"transcript","span_index":0,"quote":"Dana will check the flow by Friday."},
     "due_evidence":{"item_id":"audio-B","source":"transcript","span_index":0,"quote":"Dana will check the flow by Friday."}},
    {"task":"Review the notes","owner":null,"due":null,
     "evidence_ids":["note-1"]}
  ],
  "open_questions": [],
  "uncertainty": []
}
```

Legacy `evidence_ids` alone remain accepted as **item-level, unquoted** citations, with no exact audio replay position. When both reference forms are supplied, their item sets must agree. Non-null owner and deadline each require a separate genuine quote from a source included in that action's evidence, containing the field value literally with token boundaries checked against the original trusted source (including Unicode combining marks), not the cropped model quote. If a quote occurs more than once and any exact occurrence lacks a full field token, choose a more specific quote; repeated unambiguous full-token quotes are accepted; unknown values remain explicit null. Do not infer normalized dates from relative dates, fabricate assignment, or expand identity labels.

## Qualification limit and integration gate

A structurally valid quote/reference **does not prove** that a summary paraphrase, negation, decision, assignee, deadline, or commitment actually follows from the source. For example, a genuine quote saying “Dana did not agree” contains the name Dana and can still be misinterpreted. The synthetic adversarial test explicitly preserves this distinction: every claim and the report require human review, status is the provider's proposal—not accepted fact—and actual speaker identity is always unverified. Overview, open-question and uncertainty text remains inert and requires review; this first validator is not a semantic verifier for those fields.

Future worker integration:
1. Reserve a bounded, versioned authorized projection from the validated sealed manifest/verified media timeline; compute catalog independently from raw provider output.
2. Prompt the selected provider for the strict structured contract, with source text treated as untrusted evidence. Enforce a byte limit and strict JSON parser at the provider boundary.
3. Invoke validation **before** writing the report/outbox. On a structural validation failure, record only a safe error code and no ready report/notification. Human inspection/retry remains controlled.
4. Display unknown owner/due and approximate/unlinked/break evidence honestly. Human review of actual semantic quality, critical decisions, action/owner/deadline, speaker labels, source accuracy and draft content remains mandatory before any work is sent externally. A new report or edit invalidates any previous approval.
5. Compare on independent bilingual fixtures against human-labelled evidence, including negation, hypothetical proposals, contradictory statements, crosstalk and uncertain capture times; separately test real ASR/OCR/model accuracy, complete coverage and provider safety. No automatic external action based solely on this receipt.

Local tests (19, including cropped owner/date and duplicate-quote ambiguity cases): `PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test_evidence_validation.py -v`. No remote models, user data, microphone, notifications, paid services, storage changes or deployment.
