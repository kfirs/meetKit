---
type: Capability
title: "Canonical capture lifecycle adapter"
description: "Disabled Android canonical store binding with trusted hardware ports, consent and stopped recovery."
---
# Overview

CanonicalCaptureLifecycle is an isolated, disabled native binding using the existing canonical journal and owner record. It does not register an Activity, agent start, microphone/camera, ASR, transport, or device workflow. Legacy app, demo and history projection remain unchanged.

# Boundaries and evidence

140 host assertions with synthetic hardware and local bytes; 33 canonical store, 49 ownership, 45 legacy store, 91 timeline regressions passed. Full Android API35 source compiled. Actual foreground-service hardware, camera grants, validator implementation, device crash and pause/lock/thermal/battery behavior remain unverified. No auto-resume or background start; preserve raw on uncertainty, no publication.

# Open these files
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalCaptureLifecycle.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalMeetingStore.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CaptureOwnership.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/NativeTimeline.java`
- `android/tests/CanonicalCaptureLifecycleTest.java`
- `android/CANONICAL_CAPTURE_LIFECYCLE.md`

# Related
[Native canonical timeline](native-canonical-timeline-adapter.md), [Capture](capture.md), [Sealed AAC PCM adapter](sealed-aac-pcm.md).
