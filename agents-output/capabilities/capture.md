---
type: Capability
title: "Local Android meeting capture and review (v3 beta)"
description: "Explicit capture consent, local microphone lifecycle, retained evidence and selected meeting history; no active transcript or agent connection."
---
# Overview

MainActivity uses the existing private recorder, explicit visible consent, Android foreground microphone service, durable selected meeting journal, pause/break/resume and finish/recovery. Local history/playback, settings and export are distinct from transfer. Android app tree `30a7cbc0893c9cffe9510fbf75c7c20de1f70651` matches exact v3 source. A historical synthetic emulator capture run passed the lifecycle and animation checks; physical hardware and other outstanding gates remain unqualified.

# Invariants

- Never automatically start or resume capture from a remote action or process restart. Stop/release capture before sealing. No invented microphone state, transcript or agent review.
- Keep unverified tail and uncertain mutable camera sources private; do not represent them as stable completed media. The existing explicit local-only recovery/export uses selected records.
- Agent preferences are names/languages only, not verified authorization. Send to agent is disabled; no active models or backend route. Existing private HTTPS upload client needs owner-configured origin/credential and separate opt-in; no default or live qualification.
- This baseline does not mount server routes, enable provider access, trigger hosted jobs or deliver a release APK. See [validation](../../docs/VALIDATION.md) for the exact prior emulator receipt/limitations.

# Open these files
- `android/app/src/main/java/com/inpersonmeetkit/app/MainActivity.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CaptureService.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/MeetingStore.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyRecorder.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/PhotoProvider.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/UploadJob.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/ProductPreferences.java`
- `android/tests/LegacyRecorderSafetyTest.java`
- `android/tests/test_legacy_capture_safety_source.py`

## Android platform/privacy candidate (Issue #15)

The proposed detail-only Android 13+ Back callback dynamically registers while the selected meeting detail is resumed and visible, and retires on close, selection changes or lifecycle exit. Home navigation retains system Back and Android 8–12 retain the existing legacy override. The manifest excludes app data from both legacy backup and Android 12+ cloud/device transfer using explicit domain rules; the existing allowBackup=false remains. Text editors request no personalized keyboard learning; sensitive credential fields also exclude autofill, and all remain non-saved. These are source/host-qualified only, not actual Samsung D2D, keyboard compliance or predictive-gesture runtime claims. See [platform privacy qualification](../../docs/PLATFORM_PRIVACY_PATCH.md).
