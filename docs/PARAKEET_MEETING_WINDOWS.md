# Inert Parakeet long-PCM reconciliation

This is a local source candidate, not model selection, release qualification,
native Android wiring, capture proof, durable result storage or agent sharing.
It is separate from the 30-second single-window candidate and existing Hebrew
path. No normal caller is registered.

## Exact input and result boundaries

- Input is externally verified 16 kHz mono float32 normalized PCM, 1 frame to
  15 minutes, with independently supplied SHA-256 of all little-endian raw
  float bits. This is **not** an original AAC file digest or proof that the
  caller selected a verified recording. Each fresh sample is consumed once,
  validated and hashed; a 30s window, 5s adjacent overlap and 25s stride,
  final partial window, exact EOF. No synthetic padding, VAD, actual gap
  reconstruction, or discarded input. A real capture Pause gap must remain
  explicit in a separately qualified original timeline, not invented silence.
- Bounded PCM arrays, 36 windows, total raw tokens <=147456, raw token UTF-8
  bytes <=2 MiB; per-window source/engine ownership and strict validation use
  the prior single-window contract. All resources closed and arrays cleared;
  fence checks around reads/inference/close/result. Synchronous native calls
  cannot be forcibly interrupted by this wrapper; a late return is denied
  after cancellation. Close failures, missing/extra/invalid input, wrong
  digest, invalid native text/token/timestamps hold entire result.
- Exact native token concatenation (trim at outer edges) must equal native
  text. Starts are raw seconds in source window projected by exact offset,
  not independently accurate word starts/ends. No confidence, speaker,
  inferred speech or language routing. Each immutable window records PCM SHA,
  raw text/token/start digest and count. Overall provenance SHA binds schema,
  full PCM digest, exact window evidence, token identities, corroborating
  starts and ordered alternatives. No durable or owner authority is conferred.

## Two versioned policies

Strict v1: both sets of overlap tokens must agree in count and exact order,
within 160.001ms on starts; preserve one exact observation with both source
indices and starts. An empty overlap is accepted only when the actual overlap
is digital zero; no acoustic VAD claim. Any disagreement holds entire output.

Explicit review-only draft v2: preserve exact disagreeing raw fragments in
ordered `UNRESOLVED_OVERLAP` typed parts, both alternatives including an empty
one, no selected winner. Stable token fragments remain readable between
seams; a fragment at an edge may end mid-word. No fabricated ellipses, guessed
join, chosen text or silent deletion. If possible recover a unique longest
consecutive mutually unique equal-token timestamp-aligned center anchor
(at least three tokens, >=240ms span, lexical token start; 65,536 pair work
cap); neither a tie nor ambiguous repeated token is guessed. Both conflicting
edges remain separately visible. If no qualifying anchor, retain whole seam.
Ordered `DisplayPart` objects carry exact stable text or explicit alternatives
and overlap source range. Multiple unresolved parts can refer to the same
conservative 5-second overlap interval. `Result.text` is null when any seam is
unresolved; this deliberately avoids a flat transcript that omits conflicts.
`wholeMeetingConsensus` means all overlaps agree under this contract only; not
transcription truth, complete speech, a durable result, or sharing authority.
No automatic sharing of any draft; review/choose/reprocess and separately
qualified current selection/consent required in future. No such UI/share path
is registered here.

## Actual host evaluation (synthetic only)

A Windows x86_64 CPU4 local Sherpa 2.0.4 Parakeet int8 model processed existing
synthetic utterances assembled into fixed clean 2/15-minute, noisy AAC 5-minute,
and 2-minute with 7s pauses timelines (all 16k PCM). Exact 58 native windows,
54 overlaps, every raw tokenizer/timestamp shape valid. Java host replay
independently checked exact original float PCM SHA and every native-input
window's int16 bytes, then reconciled actual native output. Every raw token
index is represented by a stable observation, its corroborating observation,
or exact unresolved alternative. No audio or native model binaries stored
in source. Strict 0/4 complete; 3/54 whole overlap seams agreed. Review draft
4/4 returned with explicit uncertainty (51 unresolved seam positions, 89
unresolved fragments). Per-row stable raw evidence:

| timeline | stable/raw token observations | unresolved seams | stable utterance errors/words* |
|---|---:|---:|---:|
| clean 2min | 609/681 | 3/4 | 5/140 |
| noisy AAC 5min | 1536/1783 | 10/11 | 12/331 |
| clean 15min | 4662/5498 | 34/35 | 20/888 |
| pause 2min | 455/562 | 4/4 | 1/117 |

*Only utterances wholly outside every unresolved overlap, using raw native
starts and known synthetic clip intervals, not independent word alignment.
Stable/raw evidence includes duplicate context and is not speech completeness
or accuracy. 38/1476 edits (2.57%) for that restricted subset; independent
short-clip baseline 21/3284 edits (0.64%) on all utterances. No whole-meeting WER
claimed for unresolved drafts. Native decode wall ratio ~0.035–0.047 on this
host only; no mobile runtime or peak-memory/thermal evidence.

The fixed overlap policy is too brittle for a release. Next qualification:
pause-preferred bounded adaptive cuts while still proving complete PCM
coverage, real VAD error/noise behavior, native bridge and resource bounds,
explicit human review of seam alternatives and correct original capture/pause
mapping, multi-speaker English held-out critical terms, ARM64 Android 16KiB,
durable selected result/agent consent. No automatic model switching.
