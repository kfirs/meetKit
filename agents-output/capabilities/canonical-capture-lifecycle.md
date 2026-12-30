---
type: Capability
title: "Canonical capture lifecycle adapter"
description: "Disabled Android canonical store binding with trusted hardware ports, consent and stopped recovery."
---
# Overview

CanonicalCaptureLifecycle is an isolated, disabled native binding using the existing canonical journal and owner record. It does not register an Activity, agent start, microphone, ASR, transport, or device workflow. A separate unactivated companion source adapter supports owner-initiated notes, highlights and exactly one requested photo while live or paused (microphone stopped). The private staging provider is registered non-exported; no production or lab UI instantiates the companion. Legacy app, demo and history projection remain unchanged.

# Boundaries and evidence

Prior 140 host assertions plus paused-photo and staging regressions with synthetic hardware/local bytes; 33 canonical store, 49 ownership, 45 legacy store, 91 timeline regressions passed. Full Android API35 source compiled. Actual foreground-service hardware, camera grants, validator implementation, device crash and pause/lock/thermal/battery behavior remain unverified. No auto-resume or background start; preserve raw on uncertainty, no publication. The prospective companion now bounds stage inventory/space admission before journal mutation and again before copy, exposes selected journal-scoped metadata without paths, and permits explicit empty never-exposed cleanup only using same-process non-exposure proof. Exposed or ambiguous stages remain retained, with no inferred descriptor closure. SelectedMeetingCompanion is a private worker-only integration surface for journal-backed review and exact owner-confirmed cleanup (or read-only after restart); bounded orphan-stage counts have no cleanup action, legacy history is not migrated, and missing/unsafe journals fail closed. 45 synthetic selected-journal integration checks passed (including same UUID legacy/canonical namespace collision, exact photo and stale token rejection); hardware and user-facing route remain unqualified.

# Open these files
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalCaptureLifecycle.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalMeetingStore.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CaptureOwnership.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/NativeTimeline.java`
- `android/tests/CanonicalCaptureLifecycleTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/AndroidCanonicalCompanion.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalPhotoProvider.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalPhotoStaging.java`
- `android/tests/CanonicalPhotoStagingTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalStageReview.java`
- `android/tests/CanonicalPhotoInventoryTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/SelectedMeetingCompanion.java`
- `android/tests/SelectedMeetingCompanionTest.java`
- `android/CANONICAL_COMPANION.md`
- `android/CANONICAL_CAPTURE_LIFECYCLE.md`

# Related
[Native canonical timeline](native-canonical-timeline-adapter.md), [Capture](capture.md), [Sealed AAC PCM adapter](sealed-aac-pcm.md).
