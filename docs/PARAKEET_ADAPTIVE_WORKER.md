# Inert adaptive PCM review-draft worker

This separately versioned source-only path composes the reviewed bounded
energy proposal and fixed overlap reconciliation. No default caller,
recorder, normal app binding, native Android adapter, model selection,
durable result, real recording, network or agent handoff is changed. An
explicit compiled-in WindowStrategy is supplied only by a future qualified
caller. The existing fixed strict and fixed review-draft entry points remain;
host regression verifies an earlier actual native-output receipt is byte
identical. The energy implementation is separate from the worker and does
not claim VAD/silence, language confidence, or speech accuracy.

## Coverage, bounded work and provenance

- Own one exact verified 16k mono PCM source (1 frame to 15 minutes).
  Read each original sample once, validate finite normalized value, hash
  every original float32 little-endian bit in order, exact count and EOF.
  Expected digest from an independently qualified source; not AAC hash or
  substitute for original writer/seal/owner/selection proof.
- Fill at most 30s PCM look-ahead; pass a disposable validated copy to
  strategy, clear even if it throws or mutates. Strategy proposes preferred
  integer offsets (advance >=20s, overlap 400ms–5s, end within available);
  explicit fixed fallback must be exact 25s advance and 30s end. Final
  partial window uses all remaining PCM, no further proposal. Bad geometry,
  unexpected data, digest, native text/timestamps, close or fence hold
  entire output. No silent fallback on strategy failure.
- Decode chosen prefix. Keep the **entire** buffer from proposed next
  start through already-read position, including any not-yet-decoded
  read-ahead beyond previous endpoint. Consume only new samples to fill
  next window. Decoded union covers [0, count], positive advance, no
  hidden trim, dropped samples, synthetic padding or triple overlap.
  Check actual overlap = previous decoded end minus new start; do not
  treat retained read-ahead as overlap. Exact digital-zero empty-overlap
  check applies only to true shared PCM. Both-empty nonzero overlap remains
  explicit unresolved, not speech absence.
- Adaptive max 45 windows and 184320 raw token observations at 15min,
  bounded 2 MiB raw token UTF-8; fixed previous 36/147456 bounds unchanged.
  Buffer/copy are bounded per window; underlying native resource/working
  set, thermal/time, model loading and interruption still unqualified.
  Fences surround read, proposal, synchronous engine, closure, digest and
  return. Can't forcibly interrupt synchronous native work; held late
  output, clean owned resources. No partial verified result.
- Schema parakeet-pcm-adaptive-unresolved-v1 binds explicit strategy
  version plus exact original hash, each decoded window start/count/PCM/
  raw-output hash, read-through, next-start and cut kind (preferred,
  fixed, final), each raw token and corroborating or unresolved
  alternatives. Fixed schema/digest unchanged. No production selection
  authority in geometry or result.

## Review-only output (not shareable authority)

Use ordered typed DisplayPart objects: readable exact stable token fragments
plus prominent unresolved overlap parts with both exact alternatives, source
interval and finite reason. Partial overlap may have unique center agreement
and unresolved edges. No guessed winner, missing fragment, invented word
ends, speaker or confidence. Unresolved part can be empty on either/both
sides; user must see uncertainty rather than it being hidden in a flat text.
The adaptive result's reviewOnly flag is true even with every seam agreeing;
flat consensus text is null on unresolved seams. Native corroboration is
not verified speech truth/completeness. A future UI may allow explicit
review/correction/selection and separately qualified current consented
agent handoff, never automatic unresolved sharing. No such caller is
registered here.

## Evidence (host only)

- 259 adaptive host checks; exact deterministic nonrepeating source samples
  reconstructed value-by-index in every decode; independent whole and each
  window digest incl retained unrecognized read-ahead. Exact 45-window
  15min bound; mixed preferred/fixed/final, actual digital-zero overlap
  with nonzero retained read-ahead, review-only even if overlap agrees,
  malformed cut/version, immutable selection/alternatives, mutated/failed
  proposal copy cleared, short/extra/digest/close failure, cancellation
  during synchronous engine and during proposal, no returned late result.
- Prior fixed 151 and energy 15 checks pass. Prior clean two-minute fixed
  native-output Java replay byte-identical after change
  SHA256 b9a41ac0bfe252258d085d3352d389d63b1628a161a7d25af4270014c20f4086.
- Actual Sherpa 2.0.4 Windows x86_64 CPU4 native inference on two exact
  synthetic PCM 2min controls (clean and continuous low room noise).
  Separate Java adaptive worker host replay verifies exact original PCM,
  byte digest of all 5 native-input windows per meeting, exact geometry
  and read-ahead receipts, all raw token identities accounted. Clean:
  2/4 seams agree, 575/577 raw observations stable, 2 retained conflicting
  observations. Low continuous background noise: 0/4 agree, 577/579
  stable, 2 retained conflicting observations and empty unresolved overlaps.
  Both produce explicit typed drafts, neither flat complete/verified
  transcript. This is native Python plus exact Java replay double, not
  an Android native Java bridge or physical real meeting. Counts include
  repeat context; not WER or proof of speech completeness.
- Exact API35 compile-only 139 Java inputs using unchanged generated R,
  142 portable source checks, wiki validator and three wiki tests.
  No APK, installation, live device, hosted job, signer, activation,
  model assets or audio in source patch.

Prior five-input actual native diagnostic comparison favored energy
candidate due far smaller conflicting fragments, not strict whole-meeting
consensus. Next: actual native Android/ARM64 bridge, source/witness and
durable model qualification, real reviewed language/meeting quality and
bounded resource measurement, explicit local UI and selected-agent consent.
