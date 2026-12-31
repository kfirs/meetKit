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
- Agent preferences are names/languages only, not verified authorization. Send to agent is disabled in the normal package; no active models or backend route there. Existing private HTTPS upload client needs owner-configured origin/credential and separate opt-in; no default or live qualification.
- Private upload candidate guards job admission at 90, checks sealed size/hash and each chunk before transfer, and never creates a missing Keystore alias on a read. Server enforcement, queue draining and device validation remain open; see [upload reliability](../../docs/UPLOAD_RELIABILITY.md).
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

Source-stage optional normal-Finish proof and local transcript integration are not enabled in this normal package. Existing local capture/export behavior remains the qualified V3 baseline; see [local transcript and selected-agent handoff source](native-transcript-agent-handoff.md) for separate qualification gates.

- `android/app/src/main/AndroidManifest.xml`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyAacValidator.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LegacyInputSignals.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/FinishUiOutcome.java`
- `android/tests/test_capture_lifecycle_hardening_source.py`

- `android/app/src/main/java/com/inpersonmeetkit/app/UploadIntegrity.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/Secrets.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/ServerOrigin.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalPhotoStaging.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/AndroidCanonicalCompanion.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CaptureOwnership.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LocalMediaViewer.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/BoundedPhotoJpeg.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/DetailBackRegistration.java`
- `android/tests/UploadIntegrityTest.java`

# Camera safety source-stage follow-up

See [camera storage safety follow-up](../../docs/CAMERA_STORAGE_SAFETY_FOLLOWUP.md) for bounded JPEG validation, private pre-publish temporary cleanup and explicit retained-source admission limits. Hardware, HDR and retained-source deletion remain separately qualified; no transfer eligibility change.


## Android platform/privacy candidate (Issue #15)

The proposed detail-only Android 13+ Back callback dynamically registers while the selected meeting detail is resumed and visible, and retires on close, selection changes or lifecycle exit. Home navigation retains system Back and Android 8–12 retain the existing legacy override. The manifest excludes app data from both legacy backup and Android 12+ cloud/device transfer using explicit domain rules; the existing allowBackup=false remains. Text editors request no personalized keyboard learning; sensitive credential fields also exclude autofill, and all remain non-saved. These are source/host-qualified only, not actual Samsung D2D, keyboard compliance or predictive-gesture runtime claims. See [platform privacy qualification](../../docs/PLATFORM_PRIVACY_PATCH.md).

The combined source candidate and all fourteen review dispositions are tracked in [Issue #15 staged integration](../../docs/ISSUE15_STAGED_INTEGRATION.md). This is not the previously tested V3 app tree or a new runtime receipt.

## Event-driven read refresh (source candidate)

Confirmed ready idle can retire the 800 ms metadata refresh. Capture/finish uncertainty, lifecycle and permission transitions retain authoritative reads; the recorder safety watchdog is unchanged. Local journal and ownership writes invalidate UI by process-local epoch without delivering private payload; read-only history uses a bounded worker independent of mutation I/O. No Android device or journey performance claim.


## Second-wave source candidate

Compact explicitly consented Start, editable nonpersisted local title, default-off independent Upload switch and informational Meeting info disclosure are integrated with the event-driven idle refresh authority fence. A stale event generation immediately disables Start and title edits cannot re-enable it. Permissions require a new explicit tap. The local Playback/dark-window dialog theme and bounded date/locale display helpers are integrated separately; no complete Hebrew UI or physical accessibility claim. Prior D1 runtime proof for the exact #24 composite is not this changed second-wave source. See [second-wave integration](../../docs/SECOND_WAVE_SOURCE.md).

## Per-meeting upload disclosure (source candidate)

Immediately above the existing default-off native Upload switch and before the consented Start, an always-visible English/Hebrew disclosure describes the meeting ID, title, timestamps, consent record, item details and eligible audio/photos/notes/marked moments sent to the user's configured HTTPS server after Finish, possible background retry and the exact verified destination (bidi formatting for display only). Unknown destination is explicit; switch status remains below. Settings explains server retention and separate agent delivery. This changes no target, token, stored consent, upload eligibility or network behavior. A verified public privacy URL and exact release/device accessibility and runtime qualification remain release gates.

- `android/app/src/main/res/values/upload_disclosure_strings.xml`
- `android/app/src/main/res/values-b+he/upload_disclosure_strings.xml`
- `android/tests/test_upload_disclosure_source.py`

## Min26/API36 compatibility follow-up (source-only)

[API compatibility review](../../docs/API_COMPATIBILITY_FOLLOWUP.md) on #25 adds guarded SeekBar API29 sizing, fail-closed API28 packet-size and API27 descriptor identity/fsync prerequisites, versioned navigation-bar styling and scoped Back compatibility annotations. No old-platform receipt fallback, no capture/consent/permission weakening, no app ID or target migration. API26–28 local playback and API29+/36 capture/Back/edge-to-edge and exact integrated Gradle lint remain separate runtime/build gates.

## Disabled product-local original audio witness

The source-only [original capture witness](../../docs/LOCAL_HEBREW_ORIGINAL_CAPTURE_WITNESS.md) preserves normal native authority and Finish. Default-null provider, bounded optional Begin worker, immutable exact writer-backed durable SQLite v2 witness, no retrospective seal, no active transcription/agent. Actual Android and owner/install/pack provisioning gates remain held.

## Google Play packaging readiness (`com.meetmekit.app`, API 36)

Packaging targets Android 16 (`compileSdk`/`targetSdk 36`, AGP `8.12.3`) with checksum-pinned Gradle `8.13` wrapper, shared `android/build-config.properties` metadata, permanent `applicationId` `com.meetmekit.app` (preserving Java `namespace` `com.inpersonmeetkit.app` and `aapt2 --custom-package com.inpersonmeetkit.app`), dynamic `${applicationId}` / `getPackageName()` provider authorities, API 26+ adaptive launcher icons, explicit `jniLibs.useLegacyPackaging = false` (plus `keepDebugSymbols` for pinned `.so` files), gating Android Lint, and strict CLI-only opt-ins via `gradle.startParameter.projectProperties` (`meetkitReleaseSign=true` for upload signing; `meetkitOfflineHebrewPack=true` for qualification offline-pack bundling). Default `:app:bundleRelease` remains an unsigned capture-only bundle (`:app:assembleDebug` is development-signed; `./build-debug.sh --unsigned` is unsigned). Reproducible staging (`android/tools/stage_offline_hebrew_pack.py`) enforces owned stage/cache boundaries, non-destructive transactional swap, bounded HTTPS-only approved-host redirects, and `#32`'s exact `android/tools/offline_hebrew_pack.py` pins (including the 1,020-byte `NOTICES.txt`); Gradle verifies all 18 files in-JVM via `android/offline-hebrew-pack.gradle` (forbidding `-PmeetkitPython`), consumes a read-only per-build snapshot, and re-checks packaged AAB bytes before signing. Because installed product trust currently refuses nonempty `splitSourceDirs`, local ARM64 pilot qualification uses the universal single APK while Play-style splits are checked separately for aggregate inventory and 16 KiB alignment. R8/shrinking remains held; `LocalFlowQualification` stays strictly `com.inpersonmeetkit.app.journeytest` (debuggable only); actual ARM64 hardware inference, API 36 runtime behavior, side-by-side install migration, and Play Console registration/signing remain pending. See [Google Play release guide](../../docs/GOOGLE_PLAY_RELEASE.md), [offline Hebrew product pilot](../../docs/OFFLINE_HEBREW_PRODUCT_PILOT.md), and [privacy policy](../../docs/PRIVACY_POLICY.md).

- `android/build.gradle`
- `android/app/build.gradle`
- `android/offline-hebrew-pack.gradle`
- `android/build-config.properties`
- `android/build-debug.sh`
- `android/gradle/wrapper/gradle-wrapper.properties`
- `android/tools/offline_hebrew_pack.py`
- `android/tools/stage_offline_hebrew_pack.py`
- `android/tests/test_build_hygiene_source.py`
- `android/tests/test_google_play_readiness_source.py`
- `android/tests/test_offline_hebrew_pack_source.py`

## Quick Note configuration recreation (source-stage fix)

An explicitly opened, unsaved Quick Note can survive only a same-process Android configuration recreation. Its at-most-4,000-character text is held in a one-shot nonconfiguration object tied to the exact active meeting UUID and recorder segment generation. A new Activity displays it only after a fresh accepted local journal read proves the same recording/open segment and current confirmed microphone/notification owner; no automatic save or keyboard focus. Background/stale views hide and clear the field, and a different or ended recorder/meeting, Finish or explicit Discard retires the draft. The editor remains excluded from saved view state/autofill; no draft bytes, token or recovery record is written to Bundle, prefs, database or files. Process death still loses an unsaved draft.

Explicit Save consumes the current text into one worker write; the retained state contains only a text-free completion ticket for an admitted save. The existing MeetingStore monitor encloses exact current active meeting/recording/open segment checks and append, so a Finish/Pause journal transition cannot interleave. Known success closes the same draft; an unconfirmed commit never restores submitted text or retries. A fresh same-recording view can warn that a note may already be saved, and only an explicit acknowledgement opens a blank new note. A late completion cannot clear a different draft or grant recording/share authority. Existing normal capture, mark, photo, transcript, upload, and agent trust paths remain unchanged. See [Quick Note rotation contract](../../docs/QUICK_NOTE_ROTATION.md). Source and synthetic lifecycle tests only; actual Android recreation, IME/view geometry and interrupted save qualification remain held.
