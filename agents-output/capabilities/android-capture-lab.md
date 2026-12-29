---
type: Capability
title: "Isolated Android capture qualification lab"
description: "Manual consented synthetic audio-only foreground service test; separate APK, no external delivery."
---
# Overview
The experiment under experiments/android-capture-lab compiles the canonical capture lifecycle and actual MediaRecorder AAC/MediaCodec validator into a separately labeled Android package. Not registered in the product app. Activity manual start/resume; notification offers only Pause/Finish. No network, photos, agent invocation, boot or automatic start; retained private capture only.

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
