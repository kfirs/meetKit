---
type: Capability
title: "Synthetic local control HTTP transport"
description: "An opt-in FastAPI factory for the local test command protocol and durable store, with scoped test identities."
---

# Overview

`create_local_test_app(store, credentials)` is an isolated ASGI test entry point. It wraps the reviewed control protocol and SQLite store without registering routes in the existing backend. It has no server launcher, MCP registration, notification provider, microphone, hardware access or production authentication. Do not mount, expose, or connect it to real identities or meeting data.

# Interfaces and data

- A local admin explicitly calls `setup_schema` on a private synthetic SQLite database and opens the store; recovery must be explicitly chosen before constructing a new app. The factory never creates a schema, starts a listener, generates credentials or activates capture. The connection must support threads (TestClient uses synchronous route workers).
- The admin supplies a bounded tuple (1–32) of synthetic test credentials: one high-entropy URL-safe bearer token per configured immutable Actor, all agent/device identities tied to a configured owner. The app retains only token digests plus test actors; credentials are not persisted or returned. Request bodies cannot assert actor identity or role.
- Under `/local-test/control`, the owner offers/revokes pairing and creates explicit action intents; the paired agent issues; the paired device accepts pairing, fetches/delivers, explicitly authorizes visible start/resume with consent, acknowledges synthetic observed results, and provides independent local observations. Owner/agent may cancel, device may reject. Status reads enforce tenant/role/device scope.
- Responses are explicit allowlists and include `synthetic_only: true`. A pending/authorized request is not actual recording; only a scoped synthetic acknowledgement changes the reference observed state. Capture status exposes staleness; no private elapsed ticks, raw credentials, media, transcript or arbitrary instructions are returned.
- Guard accepts direct loopback peer plus local Host only, rejects forwarded headers, browser Origin, query strings, ambiguous credentials, non-JSON payloads, duplicate JSON keys, nonfinite constants, body on bodyless actions, bodies above 4 KiB or 64 chunks, and extra fields. Error responses redact supplied values; protocol rejection does not identify cross-tenant resources. Response caching is disabled.

# Invariants

- These test credentials are not OAuth, device attestation or actual proof of participant consent. The synthetic device can only submit fixture observations, and the transport cannot verify a real microphone or local gesture. Actual integration needs independently authenticated, replay-resistant device observations and owner provenance, hardware lifecycle and secure credential handling.
- Local peer checks are defense in depth and depend on an honest ASGI server, not proxy-rewritten client metadata. No public listener, reverse proxy, remote access or live application plugin is supplied or supported.
- Durable store revocation, expiry, single-execution authorization, restart fencing and exact duplicate acknowledgement semantics are preserved; recovered old observations remain stale until a fresh device observation. Wire timestamps are advisory wall-clock values; internal deadlines remain monotonic.
- Local FastAPI TestClient + real SQLite synthetic tests validate the HTTP entry point, including roles, tenant separation, start/pause/resume/finish, confirmation, expiry, cancellation/rejection, concurrent duplicate acknowledgement, reboot and body limits. No real HTTP TCP listener, disk power-loss recovery, hosted authentication, actual phone, microphone, push or agent wake qualification.

# Open these files

- `backend/control_transport.py`
- `tests/test_control_transport.py`
- `backend/control_store.py`
- `backend/control_protocol.py`

# Related

[Paired agent/device control protocol](control-protocol.md), [Opt-in local durable snapshot](control-store.md), [Meeting capture](capture.md).
