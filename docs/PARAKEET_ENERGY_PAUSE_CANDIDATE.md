# Inert bounded energy cut candidate

Separate source-only follow-up to fixed 30s/5s overlap. This class is a
proposal for window geometry; it is not a VAD, speech/silence proof,
normal model selection, native engine, recording proof, result or UI.
No existing caller is changed or registered.

Given already validated exact 16k mono normalized full 30s PCM, examine
only final 10s as 500 non-overlapping 20ms frames. Compute finite RMS and
peak. Lower-tail 20th and upper-tail 75th percentiles bound threshold:
min(0.025, max(0.0015,p20*1.8), max(0.0015,p75*0.4)); peak limit
max(0.009,threshold*5). Latest contiguous candidate >=28 frames (560ms),
center 20-frame overlap (400ms) with >=4 frame guards (80ms) both sides.
If no candidate, fixed 5s overlap. Deterministic integer cut positions,
bounded input/work, cancellation checks, no mutation/removal of input.
Quiet speech or other sounds can be selected; this merely proposes cut
geometry and MUST NOT discard any original or inferred speech.

A future explicit adaptive worker must retain read-ahead PCM **beyond**
proposed end and next start, not just overlap. It must prove exact original
sample/hash/count and union coverage, 30s max, bounded min advance, no drops
or synthetic padding, and retain exact audio/writer/pause metadata. A full
15min source could require up to 45 windows with 20s minimum advance; the
prior 36-window fixed worker and its provenance schema remain unchanged.
Variable overlap requires new independently reviewed reconciliation and
provenance version, raw output bounds/memory, cancellation/selection tests
and actual Android ARM64 native runtime. Preserve explicit unresolved
alternatives (including both-empty nonzero-energy overlaps); never treat
energy as speech confidence or automatic sharing. Examining clip intervals
alone cannot prove real speech was absent.

## Controlled synthetic native diagnostics

Actual local Windows x86_64 CPU4 Sherpa 2.0.4 Parakeet inference using actual
Java candidate geometry on the same three fixed native PCM controls and
two newly constructed continuous deterministic room-noise controls (RMS
0.006 and 0.015 added independently across entire 2min original clean
timeline, including gaps). Compare fixed30 raw overlap rule on exactly
same PCM, not a Java variable-overlap product worker. Every planned PCM
window hashed/union checked; all native raw shape valid; strict whole
meeting consensus still 0/5 both strategies. Conflicting raw observations
are all left+right observations in unmatched overlaps before any draft
anchor salvage; both-empty nonzero overlaps remain unresolved even with
zero conflicting raw tokens. These are not word errors or proof speech
recognized. Source remains inert.

| timeline | fixed-30 agreed seams | energy-30 agreed seams | fixed raw conflict observations | energy raw conflict observations |
|---|---:|---:|---:|---:|
| clean 2min | 1/4 | 2/4 | 154 | 2 |
| noisy AAC 5min | 1/11 | 1/10 | 467 | 7 |
| pause 2min | 0/4 | 3/4 | 203 | 2 |
| continuous low noise 2min | 1/4 | 0/4 | 154 | 2 |
| continuous mid noise 2min | 1/4 | 0/4 | 153 | 3 |

Energy detector chose 26/26 candidate seams; only 2 are entirely outside
known synthetic utterance clip intervals (the clips also contain
leading/trailing silence; actual word-time ground truth unavailable).
This suggests much less conflicting material to review, not a qualified
speech detector. No complete transcript WER for unresolved output. Prior
strict/typed draft fixed overlap and experimental 60s evidence remains
separate: longer windows reduced joins but yielded 0/9 exact matches with
larger host process peak memory; no production cap expansion recommended.

Next: differential native human-reviewed synthetic/consented corpus
qualification later, exact source/pause mapping, adaptive worker with all
raw conflicts visible, no silent choice, actual native ARM64 performance,
and independent review before any release.

Follow-on source stage: [adaptive worker](PARAKEET_ADAPTIVE_WORKER.md) now
implements the bounded read-ahead and geometry contract as a separately
versioned review-only path, without normal registration or Android runtime
qualification. The earlier diagnostic evidence above remains historical.
