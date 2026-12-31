# Per-language voice quality receipt R2 repository gate (not activated)

Reviewed exact MeetKit PR #44 head
`0441b07cfead76b36da99bfa045511f1ddcd85fb`, tree
`86ef6c0223461d03b4cab6028ffcb7eded3f5f90`. This is a **standalone
host-only proposal**. No repository or app files, current approval v1,
model descriptors, runtime, production authorization, hosted workflows,
or deployment changed.

## Why a separate receipt

Exact source:
- `VoiceModelCatalog.java` blob 99274d3cbbda3a404bd987e30e69302ec94c399b:
  Hebrew and English Zipformer2 are CANDIDATE; no Parakeet catalog entry.
- `LocalTranscriptLab.java` blob 50e5929afc703813ab45a67b7a96664bc21d10d0:
  Hebrew legacy source exact four model pins match catalog.
- `EnglishModelCandidate.java` blob 6eb1e860e495138ceac8c04486964fe8d43ab416:
  English four pins match catalog; release notice/license roles incomplete.
- `ParakeetModelCandidate.java` blob fbbcc5fc7f42cd2c3097caab7862f6a1360b1c9f:
  one-complete-window, no-segmentation, 30s config. Its descriptor cannot
  attest full meeting adaptive processing; separate composed execution
  identity must include actual geometry and review-only result schema.
- `VoiceModelReleaseApproval.java` blob d3f4696cdbacb67c7a383eb83bcca6eccec13a46:
  v1 detached approval binds scope/descriptor/key/time and signature,
  not a quality receipt. Do not change or reinterpret v1. Future v2
  proposal: existing release authority verifies detached approval with
  an additional exact quality-receipt digest and current scope/descriptor;
  do not introduce a second signer/key or let metric passage issue a grant.
  No v2 signature verifier implemented here.

## Bound identity and evidence

A reviewed expected binding is obtained independently, not from a candidate
receipt or result. Each digest is exact SHA-256 of canonical bytes with a
specified domain/version. `model_sha` is registry descriptor digest,
`runtime_sha` runtime identity digest, `execution_sha` canonical composition
of adapter code/config, model mode, sample/flush policy, preprocessing
identity (identity unless separately qualified), fixed/adaptive geometry
strategy and exact output/provenance/review schema; `pack_sha` actual
canonical pack/asset inventory and native ABI pins. `source_tree_sha256`
is exact canonical full source-input manifest SHA-256 (not Git SHA-1);
`package_sha` exact independently identified installed artifact hash,
not self-asserted runtime metadata or an APK embedded self-hash. Separate
language he/en, ABI arm64-v8a, output mode continuous-start-only or
adaptive-review-draft; no inference or mixed/fallback language.

`protocol_sha`, smoke/human/reference manifest digests, normalization/scorer
digest, development-disjoint receipt digest, device protocol digest and
independent protocol evidence are pre-frozen exact values from a
trusted independent reviewer. R2 separately requires externally authenticated
**expected reviewer receipt SHA-256 and expected reviewed body SHA-256**.
The independent reviewer first authenticates exact input/output evidence and
the canonical metric body with the `independent_review_receipt_sha` field
omitted, then produces a detached review record referencing that body digest.
The caller independently authenticates that review record and supplies
both exact values to assess(); the assembled receipt refers to that review
record. This staged body identity avoids a hash cycle. Neither digest is
trusted from the candidate receipt itself: changed review, missing expected
digest or changed metric body holds even when all arithmetic passes.
A future existing detached approval v2 authenticates the completed receipt
digest; this design checks neither signature nor actual review identity. Every reported metric must be reproduced
from the bound manifest, sources, raw results and scoring code; evaluate
unseen licensed/consented data, no source text/audio goes into receipt,
no synthetic substitution for real human quality. Independence,
licenses, disjointness, speaker counts, model/runtime execution,
artifact authenticity and actual device proofs require separate
verification. A receipt cannot establish any of them by self-report.
Use bounded JSON with exact keys, duplicate rejection; canonical sorted
ASCII JSON, integers for counts, booleans exact, no floats, SHA-256.
This draft's canonicalizer is a host design example, not the final
cross-language encoding or verifier. Canonical receipt SHA proposal
becomes the authenticated signed artifact in future approval v2 only
after independent review of byte format, schema and actual evidence.

No raw audio, reference text, speaker names/identity inference, paths,
endpoint credentials, secrets, or externally accessible data. A receipt
is not a durable source/owner/permission/selection/agent consent or model
installation assertion.

## Proposed quantitative acceptance (freeze before new held-out data)

1. **Native smoke, each language/model/runtime separately.** Fixed
   >=20 reference words and >=4 critical literal phrases, exact known
   synthetic fixture result checked against prespecified output, all
   expected speech cases exact and two digital-zero/quiet noise controls
   empty; token-count/time shape, original PCM conservation, cancellation
   and wrong language admission denial. Smoke is a regression check, not
   accuracy. Held-out corpus and speaker tests cannot be substituted.
2. **Human clean and adverse strata independently.** Per language,
   at least 2 distinct meetings/4 anonymous reference speakers and
   >=500 scorable words in each stratum, >=600 seconds of source, and
   at least 60% of all normalized reference words scorable **in each
   stratum**. Account every excluded word exactly once using prespecified
   disjoint reason counts (overlap ordering ambiguous, boundary alignment
   unscorable, reference annotation unscorable); no generic "other" or
   post-output exclusions. The frozen reference manifest must record
   exact eligible/excluded identities and reasons before model inference,
   independent reviewer verifies those counts. 500 scorable of 100,000
   reference words cannot pass.
   Prefer independently licensed/consented representative accents
   and speech rates, including Israeli English, natural conversational
   Hebrew; distant tabletop, noise, interruptions and overlap adverse
   stratum. Freeze meetings, selected intervals and normalization
   before inference. Report all reference words vs scorable words;
   overlapping speech has no unique simple ordering. Use prespecified
   exclusive intervals with stable reference alignment, no selecting
   easy windows by hypothesis output. No whole WER if reference ordering
   ambiguous. Clean WER <=10%; adverse <=20%; at least 20 decision
   occurrences (complete negations, amounts, owners, deadlines and
   release conditions) with 100% exact meaning-bearing literal capture,
   and >=20 separate other critical occurrences >=95%. Freeze full
   phrase critical scoring (not a fragment like "don" from "don't"),
   disjoint critical occurrence lists; deterministic one-to-one
   alignment. Hebrew normalization and CER also frozen/reported (CER
   diagnostic not a substitute for lexical WER), no cross-language
   scoring fallback, no invented names or meaning.
3. **Adaptive review-draft usability.** Prespecify >=2 10–15-minute
   meetings, >=1200 combined source seconds and >=500 reference words.
   Exactly all original samples covered once in union; all raw model
   token observations accounted by stable, exact corroboration or
   unresolved alternative. Stable/raw ratio not speech recall.
   Every unresolved overlap including both-empty nonzero input is
   visible; never auto flatten or share. Report number of seams,
   unresolved seam positions, fragments, choice-bearing seams,
   source seconds and reference word ranges outside unresolved overlaps.
   Reference coverage denotes only the annotated word is outside an
   uncertainty *time range*, never that the model recognized it.
   Proposed independent holdout bounds: >=90% reference words outside
   uncertainty ranges, <=1 choice-bearing seam per minute; report
   unresolved count separately; if zero unresolved seams, all reference words must be outside unresolved ranges. Choice-bearing seam = unresolved raw
   alternative material requiring review (not automatically all
   empty-no-word disagreements). Reviewer must verify classification
   from actual typed evidence, not by counting "stable" tokens as
   correct or suppressing empty uncertainty. Review-only stays true
   even if every seam agrees. No automatic handoff under any outcome.
   Continuous mode has no overlap metric and must not masquerade as
   adaptive. Product result and separate explicit selected consenting
   agent transfer remain separate qualifications.
4. **Actual ARM64 Android resource/runtime qualification**, exact
   package+cert/source/model/runtime/config, 16KiB supported device,
   actual 44.1k AAC decoder/15m normal Finish witness, source hash,
   3+ cold/3+ warm **full 900-second** bounded runs (counts cannot exceed all runs), proposed measured incremental RSS
   <=350MiB and p95 real-time factor <=0.5, raw timestamp/shape,
   cancellation, late result held, original seal and cold revisit.
   No proof from x86, package alignment, compile or static files.
   Also require typed UI/lifecycle and actual release/owner/recipient
   integration, physical device and policy approval. Resource metrics
   measured from pinned protocol, not self-reported or inferred from
   logical working-memory caps. No app activation by this contract.

## Current evidence holds

Prior exact Hebrew x86 one-window test: 0/24 word edits, 8/8 critical,
not representative Hebrew human quality or ARM64 native.
English Parakeet actual single AMI distant 12m reference-exclusive crops:
364/1138 edits and 41/50 literal critical; common 442-word time-projected
subset fixed139/adaptive145 edits, all 27 adaptive seams unresolved,
234 alternative observations. No whole-meeting WER, 1507/1708
reference outside unresolved time ranges (88.2%, not correctness);
one meeting only. Zipformer2 1083/1138 crop edits,4/50 literal critical,
5/1 raw timestamp beyond actual window in fixed/adaptive; no exact
draft. Synthetic gain experiment marginal Parakeet, useful Zipformer
development only, not a new human holdout. Both quality HOLD.
See frozen benchmark receipts as independently supplied prior evidence;
these numbers are not rerun here. No new data/models.

## Host design tests

`python3 -m unittest -v test_quality_receipt.py` checks synthetic
schema/binding exactness, arithmetic threshold boundaries, invalid
denominators/booleans, held smoke-only designs, language/ABI/strategy
identity substitution, duplicate fields, impossible counts, missing
evidence, draft mode/visibility/raw/sample/review burden and device
separation, known historical AMI aggregate arithmetic HOLD.
R2 additionally tests external expected review digest, exact reviewed metric-body mutation, zero-seam reference inconsistency, disjoint exclusion arithmetic and per-stratum 60% coverage, and actual full-length cold/warm test counts. 20 tests pass.
Positive fixture counts are entirely invented for contract tests, not
data or authorization. Output `METRICS_PASS_ONLY`, never QUALIFIED,
APPROVED, or enabled. No trusted model approval or signing key supplied.

## R2 reconciliation

R1 exact archive SHA256 62d72d71afbffd8748aae4ed6eef224ba09a9663eddc674c610384bb42d303bf retained unchanged. R2 is a separate design archive (schema/policy v2), not a repository patch or approval-v1 change. Three independently found narrow design issues plus device count clarification corrected. No model/runtime or actual quality tests newly run.

## Repository implementation and exact boundaries

`android/tools/voice_quality_receipt.py` retains reviewed R2 arithmetic and schema identifiers. `assess_bytes` is the bounded canonical bytes API: independently supplied expected binding bytes must match exact canonical encoding, as must the receipt, and the two external authenticated review digests remain mandatory. Floats/non-finite values and duplicate fields are rejected. No raw content or path and no role-grant interface. A passing result remains `METRICS_PASS_ONLY`.

`VoiceModelQualityEvidence.expected` is an immutable, typed, inert bridge from an exact ASR registry descriptor to the same canonical expected binding. It checks exact descriptor and runtime digests, explicit Hebrew/English language, ARM64 ABI, PCM input and token-start output, continuous versus bounded-adaptive composition mode. The independently authenticated execution digest is still required for geometry/config/adapter/preprocessing/schema; this class cannot establish external evidence or actual execution. Callers must never populate expected values from candidate receipt. No current caller. Diarization does not use this lexical WER policy; separately designed DER/uncertainty metrics and independent device qualification are required. No signature/approval-V2 issuer or verification is added; v1 unchanged.

Host functional checks: repository R2 Python tests (23), pure-Java expected binding checks (12) compiled against exact untouched #44 registry source, and Java output canonical bytes accepted by Python's exact-byte metrics-only interface on a synthetic boundary fixture. Java host uses source/target8 on JDK21, not Android API qualification. Existing actual data evidence remains HOLD as described above. No new model/audio/runtime/native/device or network test; no release or activation. Candidate source requires independent review before integration.
