---
type: Capability
title: "Opt-in local durable control snapshot reference"
description: "Explicit SQLite setup, fenced atomic control state snapshots and fail-closed recovery without transport or hardware."
---

# Overview

This separate reference adapter wraps the reviewed in-memory control protocol without changing it. It accepts a private caller-owned SQLite connection and trusted, authenticated application identities/attestations. It does not authenticate those identities, open a database on import, expose an API/MCP route, send push notifications, or control a microphone. Do not connect a real device or use real user data with it.

# Interfaces and data

- Explicit `setup_schema(connection)` creates the version-1 snapshot table in one transaction. Opening never runs DDL; a missing schema fails. The call is deliberately not an automatic startup operation or an upgrade migration.
- `DurableControlStore(connection, recover_existing=False)` opens a fresh store; reopening an existing store requires explicit `recover_existing=True`. A new transactionally committed writer fence invalidates every older runtime for that logical SQLite database. A copied backup is a separate database, not a shared writer fence.
- Control operations delegate to a candidate copy of the exact protocol state, persist bounded JSON (8 MiB cap, no silent truncation), and publish the candidate only after commit. The adapter uses a process lock and SQLite transaction, version/revision/fence and checksum checks; failed/uncertain storage writes require explicit recovery. A payload digest detects accidental corruption and unexpected in-place writer changes, not malicious database forgery.
- Only opaque control identifiers, scoped grant/revocation, owner request provenance IDs, device observations, remembered meeting IDs, commands and receipts are persisted. Pairing offers remain ephemeral. No secrets, arbitrary source text, transcript, audio, photo, push tokens or elapsed ticks are persisted. Database permissions, encryption and lifecycle are the caller's responsibility.

# Invariants

- Recovery never reconstructs monotonic deadlines from wall-clock metadata. It expires all nonterminal commands and unissued intents and discards pairing offers. Prior exact terminal command receipts and revoked grants are preserved; a recovered observation is stale until a trusted current device observation. A renewed owner intent is rejected before that device reports again.
- No transport or hardware action is authorized by a persisted receipt, local file, or remote claim alone. An old or copied snapshot cannot be interpreted as current mic state. A deployed adapter must authenticate the device, enforce fresh/replay-resistant observations, fence execution on the device and reconcile after interruption. If the device moved through multiple revisions while unreachable, this narrow reference rejects gaps; a future recovery protocol must reconcile them safely.
- One runtime handles the whole local snapshot. This intentionally bounded single-owner/synthetic approach is not a scalable tenant production store, nor is it proven for real disk crash/power loss, multi-host use, DB backup rollback, encryption, retention, or network authentication. The snapshot checksum is not a signature; do not restore untrusted/copy stale databases to production.
- Process-local tick values are never serialized. Explicit recovery always supersedes prior runtime state on the same database, and old runtime operations fail closed. No schema startup DDL or hosted migration.

# Open these files

- `backend/control_store.py`
- `tests/test_control_store.py`
- `backend/control_protocol.py`
- `tests/test_control_protocol.py`

# Related

[Paired agent/device command protocol](control-protocol.md), [Meeting capture](capture.md), [Private transport](transport.md).
