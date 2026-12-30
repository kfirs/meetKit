---
type: Capability
title: "Consented Android meeting capture"
description: "Deliberately record microphone audio, photos and notes into an app-private session."
---

# Overview

Actual product navigation organizes existing explicit-consent capture, previous local meetings and separate private server/agent settings; unavailable canonical owner and verified agent returns are explicitly labeled. Settings stores explicitly saved display-name and language preferences on device, separate from server setup; an explicit bounded native choice dialog changes only the current draft until Save confirmation; history action eligibility is unavailable without verified agent auth. Selected finished legacy history opens a dedicated details panel with 10-entry evidence pages, saved/missing/unverified media metadata, explicit refresh/back and unavailable transcript/return. No selected media bytes fetched before a deliberate evidence action; exact selected record and file metadata rechecked. A native Android foreground service captures segmented AAC audio. The meeting UI starts, pauses/resumes, finishes, adds a photo, quick note or highlight, and requires explicit participant consent. An approved upload destination is optional per session.

# Interfaces and data

- MainActivity buttons and service commands update timestamped meeting state.
- Private files and atomic JSON metadata include an open-segment journal before recorder output. Successful physical stop, drained own input callbacks, actual bounded AAC validation and hash atomically append the media and clear that journal. Interrupted/recovered media stays separate and local.
- Full camera output requires a durable exact open-photo reservation and scoped content URI; no gallery scanning. Atomic finish reservation rejects any outstanding camera result, even across Activity instances. Actual microphone Pause and Finish are exact meeting/generation notification controls independent of pending camera/UI/store work; a stale Finish pauses without sealing. Explicit lost-photo recovery requires paused capture. The staged legacy camera-retention correction uses a durable request-specific private source, separate validated final snapshot and exact owner/generation checks. Taking a photo requires explicit local-only confirmation and disables that meeting’s automatic upload. Callback/cancel/recovery never proves an external descriptor closed: retained mutable camera sources are excluded from stable viewing/ZIP and counted separately when present; actual stock/late-writer camera qualification remains pending.
- Server setup is saved separately; its token is encrypted with Android Keystore and not part of the meeting manifest.

# Invariants

- Explicitly provisionable single-process owner reservation fences legacy and disabled canonical capture paths, exact terminal release and stopped recovery; no startup provisioning or canonical launch. Unprovisioned legacy behavior is unchanged. See [ownership contract](../../android/CAPTURE_OWNERSHIP.md).
- No capture outside deliberate consented sessions. Pause releases the recorder, resume starts a new segment, and finish stops capture.
- Interrupted raw files are retained even when not committed; explicit review/keep local, selected audio playback, and user-selected sanitized ZIP export are available. Unknown tails are not asserted playable and never become silently uploadable.
- Recorder-owned input confirmation requires API29+; physical stop has an independent safety lane, bounded AAC verification/hash run on the service worker, history/persistence/photo hashing on Activity workers; bounded recent history and explicit local export do not block the UI thread with full audio hashing. No measured performance gain or physical device behavior is claimed.
- A session's destination and upload permission are not changed by later server setup.
- Java source compiled and a debug APK was signed; physical-device permission, screen-lock/background behavior, pause silence, photo capture and lifecycle remain unverified. No real meeting data was tested.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/MainActivity.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LivingProductState.java`
- `android/tests/LivingProductStateTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/ProductPreferences.java`
- `android/tests/ProductPreferencesTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/PreferenceChoices.java`
- `android/tests/PreferenceChoicesTest.java`
- `android/tests/product_settings_smoke.py`
- `android/tests/test_product_settings_smoke.py`
- `android/PRODUCT_TEST_QUALIFICATION.md`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacySelectedMeeting.java`
- `android/tests/LegacySelectedMeetingTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/SelectedMediaFence.java`
- `android/tests/SelectedMediaFenceTest.java`
- `android/LIVING_PRODUCT_UI.md`
- `android/app/src/main/java/com/inpersonmeetkit/app/CaptureService.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyRecorder.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyProcessFence.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyStartGesture.java`
- `android/tests/LegacyCaptureAdmissionTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyInputSignals.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyStopFence.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyAacValidator.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyAacPacketTimeline.java`
- `android/tests/LegacyRecorderSafetyTest.java`
- `android/tests/LegacyAacPacketTimelineTest.java`
- `android/LEGACY_CAPTURE_SAFETY.md`
- `android/app/src/main/java/com/inpersonmeetkit/app/MeetingStore.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/FoundationPolicy.java`
- `android/tests/MeetingStoreContractTest.java`
- `android/tests/FoundationPolicyTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/PhotoProvider.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/Secrets.java`
- `android/app/src/main/AndroidManifest.xml`
- `android/README.md`

# Related

[Private transport](transport.md), [separate-layer decision](../decisions/0001-capture-processing-delivery.md).

- Optional API31+ immediate private foreground-service notice request preserves exact own-notice and gesture gates. Finite process-local first failure reason is displayed on capture status for diagnosis only; no raw exceptions or journal schema change. See `android/app/src/main/java/com/inpersonmeetkit/app/CaptureDiagnostic.java` and [legacy capture safety](../../android/LEGACY_CAPTURE_SAFETY.md). Actual device compatibility remains unqualified.
