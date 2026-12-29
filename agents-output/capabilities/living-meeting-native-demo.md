---
type: Capability
title: "Living Meeting native fictional UI"
description: "Separate synthetic native Android presentation prototype for capture, replay and selected-agent handoff."
---

# Overview

A separate, non-exported fictional Activity; the real launcher now has actual Living Meeting navigation rather than a demo-entry button. A separately built permission-free `com.inpersonmeetkit.demo` APK includes only the fictional presentation classes. Real capture/transport code remains unchanged by the demo itself.

# Interfaces and data

- Native dark waveform, active/break counters, photo/note/highlight chronology, exact-fixture silent replay and evidence-linked draft.
- Settings → Agents maintains fictional configured sample choices and default in memory, separately from a meeting. Owner-started meeting shows selected existing/default agent, transfer opt-in off; verified fictional agent request fixes initiating sample agent as return destination. Both require deliberate sample consent.
- Capture sealed locally with immediate replay, sample request/acceptance/agent reviewing/insights returned, **Send to agent** or **Send back to agent** with explicit scope confirmation, local draft review. No actual notification, agent call, recording, media or external action.
- Meetings list starts with two distinct fictional records, retains newly created samples and their evidence/returned insights/drafts independently in memory. Agent settings shared; pinned origins and chosen recipients remain per meeting. No persisted credentials or meeting data. Cold process resets the demo library.

# Boundaries and evidence

- All data and receipt states are fictional, not a production state authority. A real UI must derive state from durable capture/timeline, separately authorized connections and actual verified receipts.
- Compact/native touch targets, scalable labels and reduced-animation handling are designed, not independently rendered or device-qualified. Host state tests and signed/aligned APK build do not prove visual or lifecycle behavior.
- No microphone/camera use, real files or real agent data; no embedded browser UI.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/LivingMeetingDemoActivity.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LivingMeetingDemoState.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/LivingMeetingDemoGraphics.java`
- `android/app/src/main/res/values/living_meeting.xml`
- `android/demo/AndroidManifest.xml`
- `android/build-demo.sh`
- `android/tests/LivingMeetingDemoStateTest.java`
- `android/LIVING_MEETING_DEMO.md`

# Related

[Capture](capture.md), [private transport](transport.md), [processing and agent delivery](processing-delivery.md).
