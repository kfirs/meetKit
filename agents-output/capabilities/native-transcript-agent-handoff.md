---
type: Capability
title: "Native selected transcript to returned insights seam"
description: "Disabled native transcript-only owner consent and exact private result persistence."
---
# Overview

An injectable native Android view and transcript-only handoff component bind the current validated local legacy meeting seal and selected transcript version to one explicitly confirmed verified account/agent configuration. No actual authenticated product authority/provider transport is furnished or registered. The `Connection` value is not an authentication credential. Names alone do not grant access. The canonical backend capture transcript import remains separate and is not used to fabricate legacy capture identity.

# Interfaces

- Host must supply authoritative exact `meeting` UUID, `seal` SHA-256, `version` SHA-256 independently derived and revalidated from the legacy source, `language`, bounded selected plain transcript, verified owner/config UUID and provider principal, private transport and an idle/selection/owner/recipient authority lease. Scope `transcript_only`; no original audio, photos, notes or speaker names. This is selected text; not necessarily the complete meeting.
- Android view prompts explicit transcript preview and one-time consent, offers manual result checks, displays AI-generated review-required summary/action draft/observation/question as inert text. No automatic start/wake or external actions. Mandatory synchronous host publication lease revalidates exact current authority immediately before UI mutation, and host invalidation retires panel, clears content and dismisses consent on selection, authorization and lifecycle transitions. Detached or hidden panels retire and cannot be reused. Host must supply atomic gate and invalidate on the UI thread. No product route registered.
- The receipt binds exact request ID, owner/config/principal, meeting/legacy seal/transcript version and approved envelope digest. A durable intent marker precedes the first send; uncertain receipt blocks reoffer pending future reconciliation. A single complete result revision 1 is bound to the exact receipt and selected version, digest, bounded text and evidence reference. Store uses separate immutable files with file and directory fsync gates, keeps original meeting untouched, checks current authority before read/write, never replaces conflicting result. Cold read, fetch, and final persistence require canonical byte equality with the original stored receipt and matching durable intent. Authenticated transport returns raw canonical UTF-8; duplicate keys, noncanonical formats and malformed UTF-8 are rejected before trust, and wire strings require actual string type. Host must implement lifecycle-wide authoritative exclusion; the local class does not establish it independently.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/AgentTranscriptHandoff.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/AgentInsightPanel.java`
- `android/tests/AgentTranscriptHandoffTest.java`

# Verification and limitations

Host-only actual localhost HTTP journey with synthetic text and separate ephemeral fixture owner/agent credentials, bounded selected payload, returned fixture insights, cold receipt/result reopen and negative gates. 60 host checks pass, including fabricated/unpersisted receipts, disappearance or revocation during fetch, invalid string types/UTF-8, and stale publication-fence callbacks. Directory fsync succeeded on host; actual Android filesystem/crash durability and registration callback qualification remain required. Android class compilation only, no registered product route, emulator UI, actual provider, account linking, real speech or agent analysis. Actual hosted private transport must verify roles, scope, revocation, expiry, tenant isolation, and exact request/version at every operation. Do not use the host-only responder outside the local isolated test.

## Separate disposable journeytest variant

The combined test-only source binds an explicitly selected local D2 projection under a held capture-priority read lease and exact private synthetic fixture pairing. `DebugJourneyAgentBinding` is restricted to `com.inpersonmeetkit.app.journeytest` and debug-only runtime; its manifest permits cleartext solely to literal emulator loopback. Read-only test selection metadata excludes text and credentials. The owner selects saved nonempty segments; pairing confirmation and separate consent remain mandatory. Explicit close, history/tab/activity transition retires the panel and cancels the held lease. This is not a production account or adapter. See `experiments/full-journey-debug/ACCEPTANCE.md`; R2 correction applied; actual Android journey and combined cancellation qualification remain pending. Selection metadata publication requires exact epoch and one-shot held-read claim; separate session uses its own read lease and repeated pinned UI checks.
