---
type: Capability
title: "Local Android meeting capture and review (v3 beta)"
description: "Explicit capture consent, local microphone lifecycle, retained evidence and selected meeting history; no active transcript or agent connection."
---
# Overview

MainActivity uses the existing private recorder, explicit visible consent, Android foreground microphone service, durable selected meeting journal, pause/break/resume and finish/recovery. Local history/playback, settings and export are distinct from transfer. Prior v3 baseline Android app tree `30a7cbc0893c9cffe9510fbf75c7c20de1f70651` had a successful historical synthetic emulator lifecycle and animation run. This follow-up changes the initial capture form; new runtime qualification is pending; physical hardware and other outstanding gates remain unqualified.

# Invariants

- Initial capture follow-up: one explicitly consented **Agree & start meeting** button with adjacent all-participants agreement copy, no prechecked/retained consent; deliberate fresh tap after OS permission grants. The app validates the exact visible foreground action and retains existing service/journal gesture checks. Default local editable title is `Meeting-YYYY-MM-DD-HH-mm`; blank/visually blank invalid, including combining-mark-only names; normal visible Hebrew letters with niqqud remain valid. No verified initiating-agent title integration exists; names/Intent extras never establish authority. A new idle draft gets a new local date/time title.
- Keep automatic upload a separate default-OFF switch with an exact verified destination shown before opt-in; collapsed Meeting info is display-only. No silent share or permission restoration.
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
- `android/app/src/main/java/com/inpersonmeetkit/app/MeetingStartSetup.java`
- `android/tests/MeetingStartSetupTest.java`
- `android/tests/test_compact_start_source.py`
- `android/tests/LegacyRecorderSafetyTest.java`
- `android/tests/test_legacy_capture_safety_source.py`
