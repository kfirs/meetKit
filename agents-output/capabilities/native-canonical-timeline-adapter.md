---
type: Capability
title: "Native canonical timeline adapter"
description: "Prospective local-only capture event mapping, revision and receipt contract."
---
# Overview

Java adapter produces local canonical journal schema 1 envelopes and tracks exact ordered receipts. The disabled canonical storage seam persists newly created local-only journals to a separate explicit version-marked AtomicFile store and serializes expected-revision mutations under the existing writer monitor. No real capture, transfer, UI or network wiring; existing recorder behavior unchanged. Explicitly provisioned single-process owner reservation now fences both modes and stopped recovery; actual media validation and Android device qualification remain mandatory before activation.

# Boundaries and evidence

Local synthetic checks: 91 host assertions; 19/19 Java events and digest receipts accepted by actual Python backend 7d552dd, 19/19 exact duplicates idempotent; 30/30 whitespace inputs rejected (all 29 Python whitespace code points plus mixed). Physical qualification and atomic Android storage integration remain open. Event outcomes require real native verification and explicit consent; legacy wall times are not backfilled as exact evidence.

# Open these files
- `android/app/src/main/java/com/inpersonmeetkit/app/CaptureOwnership.java`
- `android/tests/CaptureOwnershipTest.java`
- `android/CAPTURE_OWNERSHIP.md`
- `android/app/src/main/java/com/inpersonmeetkit/app/CanonicalMeetingStore.java`
- `android/tests/CanonicalMeetingStoreTest.java`
- `android/CANONICAL_STORAGE_SEAM.md`
- `android/app/src/main/java/com/inpersonmeetkit/app/NativeTimeline.java`
- `android/tests/NativeTimelineTest.java`
- `android/NATIVE_TIMELINE_ADAPTER.md`

# Related
[Capture](capture.md), [Private transport](transport.md).
