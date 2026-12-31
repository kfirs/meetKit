---
type: Capability
title: "Local Android meeting capture and review (v3 beta)"
description: "Explicit capture consent, local microphone lifecycle, retained evidence and selected meeting history; no active transcript or agent connection."
---
# Overview

MainActivity uses the existing private recorder, explicit visible consent, Android foreground microphone service, durable selected meeting journal, pause/break/resume and finish/recovery. Local history/playback, settings and export are distinct from transfer. Historical delivered V3 app tree `30a7cbc0893c9cffe9510fbf75c7c20de1f70651` matches exact v3 source; the lifecycle hardening source change below is not qualified by that earlier receipt. A historical synthetic emulator capture run passed the lifecycle and animation checks; physical hardware and other outstanding gates remain unqualified.

# Invariants

- Never automatically start or resume capture from a remote action or process restart. Stop/release capture before sealing. No invented microphone state, transcript or agent review.
- Keep unverified tail and uncertain mutable camera sources private; do not represent them as stable completed media. The existing explicit local-only recovery/export uses selected records.
- Agent preferences are names/languages only, not verified authorization. Send to agent is disabled; no active models or backend route. Existing private HTTPS upload client needs owner-configured origin/credential and separate opt-in; no default or live qualification.
- This baseline does not mount server routes, enable provider access, trigger hosted jobs or deliver a release APK. See [validation](../../docs/VALIDATION.md) for the exact prior emulator receipt/limitations.

- Source hardening: initial visible owner Start uses ordinary service dispatch, then accepted gesture and explicit microphone FGS type promotion before native admission. Rejected/expired/recovery/duplicate starts must not open the mic. Pause/Finish verification may hold a best-effort partial CPU wake lock for at most 330 seconds after physical release; no weakening of full AAC validation, immutable seal, notification-loss or input-interruption handling. Progress stays nonterminal. See [native reliability follow-up](../../docs/NATIVE_CAPTURE_RELIABILITY.md) for measured gates still outstanding.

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

- `android/app/src/main/AndroidManifest.xml`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyAacValidator.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyInputSignals.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/FinishUiOutcome.java`
- `android/tests/test_capture_lifecycle_hardening_source.py`
