# Synthetic selected-finished Hebrew AAC lab (next wave, not product)

This is a separate permissionless Android package `com.inpersonmeetkit.asrselectedtest`. It accepts only pinned synthetic scenario IDs/hashes, not arbitrary files or actual recorded meetings. There is no microphone, camera, Internet permission, upload, external agent, account, provider or background service. The current product remains unchanged and its offline transcript capability remains unavailable until separately designed and qualified.

Prior actual native x86 file-only Hebrew WAV experiment successfully transcribed one 15.924375-second Noa synthetic clip (24 reference words/96 chars, zero edits in both repeated runs, second process reuses imported pack). Public run: https://github.com/kfirs/meetKit/actions/runs/52632627103. That was functional runtime evidence, not real speech evidence. This next experiment extends the pipeline to actual AAC extractor/decoder, streaming resampler/typed local recognizer, current selection and immutable private synthetic result. Precise selected-version keys include owner/meeting/source manifest, ordered item ID/hash/size, model and decoder version. No raw transcript or media is emitted by the runner.

## Fixed inputs and provenance

- Exact historical reviewed V5.1 source `7f7ebf03ab52b85793911acd12ece3414c829c9c`, eight unchanged pinned product core blob compilation inputs only. No product binding or runtime enablement.
- Official Sherpa v2.0.4 AAR, API35 platform/ECJ 3.39.0, Kotlin 1.7.20 exact artifacts and sizes; downloads only during bounded explicit setup, SHA-verified prior to use. Model revision `6c07526ebfdfc71d12ed4ce6aaebe32774a2613a` (72,316,960 model bytes) exact four hashes. No model/AAR/APK/key checked in.
- Licensed offline Noa/ReNikud synthetic speech, not any person’s recording. Five exact bundled AAC/invalid fixtures, source manifest and attribution under `assets`, `model-manifest.json` and `fixtures/generated/manifest.json`. Two long clips (~127.8s total) are repetitions of the same authored phrase, not broad speech diversity. Host FFmpeg decoded frame counts predeclared: short254976, long-a1019904, long-b1026048, silence80896; each allowed ±1024 AAC frames (padding/priming) only. No invented pause/wall clock duration.

## Actual pass requirements

Fresh disposable API35 x86_64 emulated phone, pinned official SDK/image/runtime, host loopback-only kernel network namespace, no physical audio/video devices, no app mic/Internet permission, sole exact guest UID/identity, ephemeral debug signer, actual visible 48dp exact app-owned button actions, no ADB preference/consent bypass. Guest virtual topology/radio state is reported diagnostically; this is external-egress isolation, not a claim of complete guest/local-service isolation. Explicit model pack verification and explicit selected scenario action:

1. Short voiced AAC yields nonempty transcript, exact selected key and bounded decoded frames; numeric WER/CER/literal critical-term matches only. Actual process cold reopen must return identical private version/text/frames.
2. Long distinct selected synthetic scenario begins, actual user-like cancel, then explicit reopen proves no READY version. Actual retry completes both distinct AAC segments, each nonempty and exact order/key/frame counts.
3. Silence yields exactly empty text with correct key and frames; malformed exact fixture fails closed and has no READY version.
4. Every terminal phase and cleanup receipt required exactly once in order. Outer isolated guest teardown always applies even if installation is uncertain, no raw logs/artifacts/public APK.

`observed_ms` is UI-tap to parsed receipt time including polling, not isolated native latency. Word/character edits and literal critical matches are informational, no real-human quality threshold. ARM64 Samsung, sustained real meetings, mixed English, diarization, speaker attribution, product authority and official Android store release are not qualified. No agent or external transfer.

`compile-only.sh` requires a separate exact V5.1 checkout and previously acquired pinned SDK ZIP/AAR/ECJ/Kotlin files with explicit paths. It produces no APK and no model execution. `build-x86.sh` rechecks all staged assets and dependencies, private ephemeral debug key/permissionless APK; `ci-selected-aac-once.sh` is the dedicated guarded 25-minute host runner, only on exact approved parent, branch/ref/path/repo and nonforced push. No recurring trigger, persistent credential or uploaded artifact. Actual run pending independent review and explicit one-shot authorization.

Author source check: full real official-AAR / API35 typed compile 64 classes (existing ECJ LocalHebrewModelPack warning only). Pure host: 235 packet timeline, 54 PCM, 15 UI operation/receipt, 3 exact key parity, 23 domain, 13 private version assertions, 25 Python collector/guard/receipt groups. No actual AAC JNI or emulator execution claimed by compile or parser tests.
