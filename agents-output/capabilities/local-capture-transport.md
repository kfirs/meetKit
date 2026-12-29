---
type: Capability
title: "Synthetic local capture and returned-insights HTTP seam"
description: "Opt-in loopback-only ASGI contract for exact scoped originals and returned result receipts."
---

# Overview

This separate reference application is disabled unless the test harness explicitly enables it. It never launches a server, registers an MCP integration, sends a notification or starts recording. It has no independent handoff database. Existing capture coordinator, journal, routing, retention and result stores remain authoritative; the recoverable coordinator is supported by injection. Use fictional inputs only.

# Interfaces and data

- Owner and agent credentials are separately injected synthetic bearer tokens bound to immutable roles. Local-only middleware verifies the real loopback peer and Host, rejects forwarded/origin headers, query strings, oversized and malformed JSON, and specifies no-store.
- Owner can obtain the ID-only doorbell/status metadata, list recent confirmed history, read one exact stored result revision, and explicitly confirm review. The agent can resolve an already-known correlation, including an additive versioned ID-only selection digest (no item IDs or content), acknowledge and claim the immutable seal, fetch the scoped manifest and read selected originals in explicit chunks up to 1 MiB, then return structured bounded partial/complete/failure updates. Status and callback receipt never echo insight text. Existing owner review remains necessary.
- Preparation, route/consent, recovery, expiration, revocation, deletion and durable result confirmation are handled by the existing coordinator / canonical journal. The transport offers no agent-wide discovery, no new grant, no remote recovery attestations and no automatic delivery.

# Invariants

- Synthetic local/test-only; not production identity, authenticated hosted provisioning, transport encryption or a distributed security boundary. Do not mount or externally bind it, or place it behind a proxy. No credentials in URLs, logs, keys on disk or source. Domain rejections are deliberately redacted and don't distinguish foreign, missing or revoked IDs.
- Request bodies have a 128 KiB wire bound and strict field/sequence/range validation; the existing returned-payload serialization remains independently limited to 64 KiB. Manifest allowance is still coordinator's 2 MiB and selected originals 256 MiB. Exact history result response returns at most one payload; existing history store reads its bounded meeting revisions. No new authority or persistence and no real delivery; previously fetched data cannot be recalled. Process restart requires fresh explicit trusted local recovery and no auto-replay after claim.

# Open these files

- `backend/capture_transport.py`
- `backend/control_transport.py`
- `backend/capture_handoff.py`
- `backend/capture_ready.py`
- `backend/capture_recovery.py`
- `tests/test_capture_transport.py`

# Related

[Capture-ready handoff](capture-handoff.md), [Synthetic control HTTP transport](control-transport.md). Tests use actual local ASGI TestClient and file-backed SQLite, generated silent WAV and PNG, not a real agent or device.
