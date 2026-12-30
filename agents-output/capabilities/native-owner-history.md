---
type: Capability
title: "Native owner meeting history seam"
description: "Disabled repository-backed native read view for owner-scoped history, original evidence, derived transcript and confirmed agent insights."
---
# Overview

Native presentation, bounded SQL read model and unregistered private native composition, without Activity registration/wiring, startup storage initialization, recording, sending, publishing or model activity. Explicit private SQLite discovery provisioning and selected canonical-file reader are provided, but no actual authority is registered. Trusted owner and room are injected and must be revalidated by an authoritative source; view does not grant access.

# Boundaries and evidence

- Keyset page of 20 metadata records plus one lookahead, without result/solution text or media. Selected exact journal revision/seal/result revision/content snapshot and section-only lines are paginated separately via owner/room+key+section-bound continuation. Transcript version or backend seal mapping changes invalidate stale selections even when older revision values do not change. Stale, tombstoned, wrong-scope and malformed results fail closed.
- Transcript source/availability and independent handoff/confirmed result receipt status are separate in both list and selected detail. Impossible not-requested + confirmed result fails closed; a failed/reviewing handoff does not conceal a prior confirmed result. Derived text remains uncertain; confirmed result receipt is not factual verification. Evidence refs are passive, unverified action drafts not executable. No separate writable return authority. Native view reads off main thread, discards old navigation callbacks and clears on detachment or host invalidation.
- JDBC-independent host fixture uses actual persisted SQLite with Python standard library read-only transactions. 401 owner meetings in 21 pages, two additional scopes, exact SQL and indexed plan checks. A separate native binding uses fixed app-private indexed discovery and selected canonical-file replay. It verifies exact local native-event digest (not backend manifest/transfer digest) and metadata against independently authoritative bounded complete page/header; separate current return/derived availability is mandatory. The actual whole-file canonical store cannot establish the required atomic bounded page/auth/return fence; no real Authority instance or route is provided. Native SQLite instrumentation, real authority integration, actual authorization/lifecycle, physical persistence and hosting remain unqualified. No route or pilot activation. A separate new **local-only transactional** namespace now demonstrates one SQLite transaction for NativeTimeline journal plus authoritative indexed metadata, matching proof and fixed local profile. Explicit provisioning/owner-lease guard, revision/consent fencing, hidden/revoked visibility, selected-only original evidence. No existing recorder connection/migration, actual owner-authentication lease, remote handoff or transcript/return authority; no startup DDL. Android driver and real persisted host transaction tests are isolated and disabled.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/OwnerMeetingHistory.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/OwnerMeetingHistoryProjection.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/OwnerMeetingHistoryView.java`
- `android/tests/OwnerMeetingHistoryTest.java`
- `android/tests/owner_history_fixture.py`
- `android/OWNER_MEETING_HISTORY.md`
- `android/app/src/main/java/com/inpersonmeetkit/app/NativeOwnerHistoryBinding.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/NativeOwnerHistoryRepository.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/NativeOwnerHistoryIndex.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/AndroidOwnerHistoryIndex.java`
- `android/tests/NativeOwnerHistoryRepositoryTest.java`
- `android/tests/native_owner_history_sqlite.py`
- `android/NATIVE_PRIVATE_OWNER_HISTORY.md`
- `android/app/src/main/java/com/inpersonmeetkit/app/TransactionalLocalHistory.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/AndroidTransactionalLocalHistory.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/TransactionalLocalHistoryBinding.java`
- `android/tests/TransactionalLocalHistoryTest.java`
- `android/tests/transactional_local_history_sqlite.py`
- `android/TRANSACTIONAL_LOCAL_HISTORY.md`

# Related

[Capture-ready handoff and returned insights](capture-handoff.md), [Native canonical timeline adapter](native-canonical-timeline-adapter.md), [Private transport](transport.md).
