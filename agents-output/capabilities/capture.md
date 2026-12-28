---
type: Capability
title: "Consented Android meeting capture"
description: "Deliberately record microphone audio, photos and notes into an app-private session."
---

# Overview

A native Android foreground service captures segmented AAC audio. The meeting UI starts, pauses/resumes, finishes, adds a photo, quick note or highlight, and requires explicit participant consent. An approved upload destination is optional per session.

# Interfaces and data

- MainActivity buttons and service commands update timestamped meeting state.
- Private local files and atomic JSON manifest are persisted before transmission.
- Full camera output uses a scoped content URI; no gallery scanning.
- Server setup is saved separately; its token is encrypted with Android Keystore and not part of the meeting manifest.

# Invariants

- No capture outside deliberate consented sessions. Pause releases the recorder, resume starts a new segment, and finish stops capture.
- Interrupted raw files are retained; interrupted sessions remain local rather than silently uploaded.
- A session's destination and upload permission are not changed by later server setup.
- Java source compiled and a debug APK was signed; physical-device permission, screen-lock/background behavior, pause silence, photo capture and lifecycle remain unverified. No real meeting data was tested.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/MainActivity.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/CaptureService.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/MeetingStore.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/PhotoProvider.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/Secrets.java`
- `android/app/src/main/AndroidManifest.xml`
- `android/README.md`

# Related

[Private transport](transport.md), [separate-layer decision](../decisions/0001-capture-processing-delivery.md).
