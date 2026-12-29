# Canonical timeline — isolated local reference

Source of truth: draft design PR #2, exact revision `022f6be84ea6031a15d965cd411ef672585e7b0a`, §4.2, §7.4 and §8.1. This three-file local lane is not integrated into PR #1, PR #3, Android or the hosted proof. Its local commit is a standalone root, not a fabricated upstream parent. No existing capability card changes until this interface actually becomes part of the application.

## Narrow API and invariants

- Explicitly invoke `initialize_store(Path(...))` for a fresh private SQLite file (0600). It does create-once versioned DDL, rollback journaling and full synchronous writes. `Journal(path)` opens an already initialized DB in read-write mode and verifies its schema version; startup never creates a database/table or executes DDL.
- `CaptureContext(tenant_id, capture_source_id)` stands for the authenticated caller/paired device *derived by the future application boundary*. UUIDs are not credentials. The reference has no actual authentication or multi-device support. All appends and projections check tenant and fixed single capture-source identity; no scope is derived from provider text.
- `append(context, event, expected_revision, idempotency_key)` validates typed envelope, UUIDs, sequence, clock/UTC, consent ref and exact payload shape. Structured media descriptors are not bytes. SQLite `BEGIN IMMEDIATE` serializes writes, validates current revision, commits the ordered event and revision in one transaction, and returns an immutable receipt. Same stable key + identical typed event returns the original receipt even after later appends/restart; different payload conflicts, duplicate event UUID with another key conflicts. Revisions start at 0 before creation; creation sequence is 1. Capture envelope schema is 1; sealed manifest projection is proposed schema 2.
- Projection reconstructs from actual persisted ordered events, checks stored event hashes/sequence/revision, and rejects inconsistency. There is no stored competing capture-state snapshot. This transparent reference is O(n) per append/read and caps journal at 10,000 normal events; production performance requires reviewed bounded checkpoints and measured complete journeys, not a claim from these tests.
- `OPEN_MEDIA` means a durable open-segment journal before recorder I/O, **not** proof that the microphone is on. A validated closed descriptor from the trusted capture adapter is required before counting recorded duration. It must match an existing open media UUID, supported MIME, size, SHA-256 and positive plausible decoded duration. The Boolean `validated` is an assertion by that future adapter; no file was decoded by this journal. Only complete descriptor/note evidence may be cited; unresolved media IDs and cross-meeting references fail closed.
- Pause confirms the microphone has been released after a closed segment; resume confirms explicit foreground action before another segment can be opened. Only confirmed closed durations count as active recording. Break duration is computed from same-epoch monotonic outcomes, never from UTC display-clock edits. Capture time may move backwards across a **new** clock epoch only through an interruption; no old epoch reuse. Reboot during a break leaves its unknown end/duration visibly unknown.
- Photo request is durable before the result. Save/cancel must match pending photo ID and same epoch. A bounded external-camera capture interval may straddle a break, which becomes approximate; photo evidence during a break is marked break, no audio link. All non-audio evidence remains unlinked to speech in this narrow reference. On interruption, open media/photo IDs remain unresolved until explicit recovery names the exact incomplete IDs to discard. This version cannot salvage open bytes; the future adapter must quarantine/delete them separately. Closed media survives. Recovery acknowledgement yields `RECOVERY_READY` (seal permitted, new media/photo opening forbidden). To continue capture, a separate same-consent `capture_resumed` event must explicitly confirm the visible foreground action. No automatic resume or claim of missing audio duration.
- Seal requires explicit stopped outcome, no pending/unresolved segment or photo, and nonempty completed evidence. Immutable canonical manifest includes exact event sequence through the seal, verified-descriptor assertions, active and known break duration, incomplete-break flag, recovery/discard IDs and frozen destination selection. Its digest and revision are stable as later transfer-control events append. Default local-only. For a capture that already selected an agent, explicit `transfer_authorized` must exactly match the previously frozen destination/scope and sealed revision/digest. For a default/explicit local-only capture, the owner's post-Finish **Send to agent** action can append `postseal_transfer_authorized` to atomically select and authorize the first destination/scope against the exact sealed revision/digest. This does not mutate the sealed capture. Once either authorization exists, no retarget, scope widening or regrant after revocation; revocation fences further authorization. Control events may be recorded after device reboot without inventing new capture timeline time. A transfer event is only intent, never a network/agent receipt. The paired-agent origin is deliberately not implemented here: the future app must verify the initiating agent principal/request and selected device, pin an immutable origin reference at creation, resolve **Send back to agent** to that verified origin, or **Send to agent** to an explicitly chosen verified Settings route. These are suggestions until the owner confirms the exact destination and scoped report/media use. The current opaque destination UUID and trusted context are not proof of a pairing, actual authorized agent wake or provider connection.
- Explicit owner/device terminal delete or capture-consent revocation atomically purges all event/payload/idempotency rows and keeps only opaque tenant/meeting/source identity, monotonically advanced revision and terminal receipt digest/IDs as the tombstone. It does not need to reconstruct corrupted raw history and never permits recreation of the same meeting UUID. Old idempotency receipts cannot recover deleted content. The local strict policy purges on capture-consent revocation; transfer-only revocation preserves private local capture. Logical deletion plus SQLite secure-delete is **not** guaranteed forensic disk/backup erasure or deletion of separate media storage. The eventual app must remove/expire external bytes, derivatives, backups, grants, and reconcile in-flight work independently. This reference holds no actual media bytes.

## Event shape

```json
{
  "schema_version": 1,
  "tenant_id": "<tenant UUID>",
  "meeting_id": "<meeting UUID>",
  "event_id": "<stable event UUID>",
  "sequence": 1,
  "expected_revision": 0,
  "type": "meeting_created",
  "capture_source_id": "<paired device UUID>",
  "clock_epoch": "<boot/session UUID>",
  "monotonic_start_ms": 1000,
  "monotonic_end_ms": 1000,
  "display_utc": "2026-01-01T10:00:00+00:00",
  "consent_ref": null,
  "payload": {"title":"Fictional title"},
  "evidence_refs":[]
}
```

Supply the separate stable UUID idempotency key and expected revision to append. A provider must not invent source/device, consent, descriptor validation, replay time or submission outcomes. Network/API/schema validation, immutable revision synchronization, actual file journal/PTS reconciliation, processing stages and grant/outbox delivery remain separate implementation lanes.

## Local evidence

`PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test_event_journal.py -v`

24 synthetic tests pass, including concurrent same-revision/duplicate writers; SQLite transaction rollback and actual child-process death between event insertion/revision update followed by restart and exact idempotent retry; scoped access isolation; consent and invalid transitions; immutable seal digest; explicit recovery across multiple clock epochs; complete/break-unknown durations; paused/cross-break photos; explicit foreground resume after recovery; exact transfer control after reboot; post-Finish local-only explicit approval, immutable digest and denied retarget/revoke; deletion of corrupted history and tombstoned old-receipt denial. No microphone, photos, real meeting data, credentials, network, real models or production provisioning.
