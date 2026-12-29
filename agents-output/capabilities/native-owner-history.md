---
type: Capability
title: "Native owner meeting history seam"
description: "Disabled repository-backed native read view for owner-scoped history, original evidence, derived transcript and confirmed agent insights."
---
# Overview

Native presentation and bounded SQL read-model adapter, without Activity registration/wiring, storage initialization, recording, sending, publishing or model activity. Trusted owner and room are injected and must be revalidated by an authoritative source; view does not grant access.

# Boundaries and evidence

- Keyset page of 20 metadata records plus one lookahead, without result/solution text or media. Selected exact journal revision/seal/result revision and section-only lines are paginated separately. Stale, tombstoned, wrong-scope and malformed results fail closed.
- Transcript source/availability and independent handoff/confirmed result receipt status are separate in both list and selected detail. Impossible not-requested + confirmed result fails closed; a failed/reviewing handoff does not conceal a prior confirmed result. Derived text remains uncertain; confirmed result receipt is not factual verification. Evidence refs are passive, unverified action drafts not executable. No separate writable return authority. Native view reads off main thread, discards old navigation callbacks and clears on detachment or host invalidation.
- JDBC-independent host fixture uses actual persisted SQLite with Python standard library read-only transactions. 401 owner meetings in 21 pages, two additional scopes, exact SQL and indexed plan checks. Device usability, real repository integration, actual authorization/lifecycle, physical persistence and hosting remain unqualified. No route or pilot activation.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/OwnerMeetingHistory.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/OwnerMeetingHistoryProjection.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/OwnerMeetingHistoryView.java`
- `android/tests/OwnerMeetingHistoryTest.java`
- `android/tests/owner_history_fixture.py`
- `android/OWNER_MEETING_HISTORY.md`

# Related

[Capture-ready handoff and returned insights](capture-handoff.md), [Native canonical timeline adapter](native-canonical-timeline-adapter.md), [Private transport](transport.md).
