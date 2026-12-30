---
type: Capability
title: "Isolated Android capture qualification lab"
description: "Manual consented synthetic audio-only foreground service test; separate APK, no external delivery."
---
# Overview
The experiment under experiments/android-capture-lab compiles the canonical capture lifecycle and actual MediaRecorder AAC/MediaCodec validator into a separately labeled Android package. Not registered in the product app. Activity manual start/resume; notification offers only Pause/Finish. No network, photos, agent invocation, boot or automatic start; retained private capture only. V3 is a distinct diagnostic package so v2 local data stays untouched. Bounded allowlisted local last-stopped diagnostic receipt separates observed journal state and presentation outcome without raw data, identifiers or detailed exception strings.

# Boundaries and evidence
Production/device qualification not established. Permission/notification/wake, input silencing, stop latency, lock-screen, process kill, AAC validation, 45-minute sustained resource test, actual retention and accessibility require the synthetic manual matrix. Source and local host verification are not actual microphone or screen-off recording evidence. Delivered own-config silence and errors latch per recorder generation; drain before validation and final dispatch cutoff, no stale generation wake/resume.

# Open these files
- `experiments/android-capture-lab/README.md`
- `experiments/android-capture-lab/AndroidManifest.xml`
- `experiments/android-capture-lab/src/com/inpersonmeetkit/app/CaptureLabService.java`
- `experiments/android-capture-lab/src/com/inpersonmeetkit/app/CaptureLabRecorder.java`
- `experiments/android-capture-lab/src/com/inpersonmeetkit/app/CaptureLabValidator.java`
- `experiments/android-capture-lab/tests/CaptureLabDispatchTest.java`

# Related
[Canonical capture lifecycle](canonical-capture-lifecycle.md), [Sealed AAC PCM](sealed-aac-pcm.md).

V4 storage check is a separate side-by-side package. It resolves only the trusted Context parent alias and still rejects symlinked media children. Explicit no-mic self-test must pass before this lab allows Start; no consent or recording from the probe. Host real ancestor alias reproduced the old guard failure and corrected path succeeds, actual device alias and storage proof pending.

V5 corrects recorder callback unregistration ordering observed during v4 device test: stop attempt, unregister while native handle valid, release always, drain before validation. Actual unregister failure remains a hold, no suppressed uncertainty. Emulator-only synthetic journey available; physical v5 unverified.

One-shot branch-scoped hosted KVM qualification workflow builds only this isolated experiment from exact source, accepts virtual silence only, requires explicit lab consent, no device data/secrets or raw artifacts. It reports bounded PASS/HOLD and exact build digest; runner runtime not yet verified.
