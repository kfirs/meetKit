---
type: Capability
title: "Versioned synthetic owner settings and history API"
description: "Owner-only local settings, explicit default choice, advisory route and immutable result reads over existing stores."
---

# Overview

The disabled local capture ASGI app exposes additive owner v1 under /local-test/capture/owner/v1 for prospective Android UI. Responses explicitly label synthetic local connection observation, unverified hosted identity and disabled external delivery. No owner principal or credential in request bodies. Trusted injected synthetic bearer registry authorizes roles; no production registration, provider check or wake.

# Interfaces

- GET /settings lists active preconfigured agents and their locally observed availability, capture capability ceiling and current default. Null default valid; no tokens, raw principals, URLs or provider credentials.
- POST /settings/default requires config_id (nullable), expected_config_id (nullable), confirmed=true. Existing owner-configured only; compare-and-set in routing transaction rejects stale writes. Default suggests future owner capture, not permission.
- GET /meetings/{meeting_id}/route reports canonical nondeleted owner meeting, origin, frozen selection, selected config/label, connection observation, scope ceiling and transfer state. Agent-origin points to verified initiator rather than changed default. Read is advisory, not consent.
- POST /meetings/{meeting_id}/prepare-transcript is an explicit synthetic owner confirmation of config ID, expected canonical revision, exact transcript version/digest/seal and explicitly selected sorted photo/note IDs. No audio input. Initiating route additionally needs verified existing Finish receipt, never default fallback. Same exact request can retry to original disabled doorbell; conflict/stale/revoked is denied. Route change is deferred until canonical revision commit succeeds, then compared-and-set against original routing selection. Stale journal request cannot mutate routing. If a separate routing write wins after canonical authorization, no outbox is emitted and explicit reconciliation is required; these stores are not a distributed transaction. No automatic agent call.
- GET /events/{correlation} returns current owner-only synthetic receipt/status, not proof of delivery. POST /events/{correlation}/cancel-transcript requires explicit confirmation and exact seal; canonical revocation denies further agent reads/callback. Same-session exact cancellation retry is idempotent. Failed terminal attempt is not a result; after process restart claimed/failed status requires reconciliation rather than invented replay.
- GET /history and GET /meetings/{meeting_id}/results/{revision} expose existing bounded owner history and exact confirmed result incl review-required payload. History persists through coordinator restart; terminal deletion removes access. No broad agent access.

# Invariants

Actual hosted identity, registration, credential provisioning, verified device consent, real scoped grant preparation and delivery require separate production qualification. The synthetic prepare/cancel endpoints use existing trusted local owner transcript import and coordinator only. UI must treat fields as observations only; no implied connected/granted state. Explicit owner default cannot retarget existing meetings or upgrade grants. No new persistence, startup DDL or externally registered endpoint.

# Open these files

- `backend/agent_routing.py`
- `backend/capture_handoff.py`
- `backend/capture_transport.py`
- `tests/test_capture_owner_api.py`
- `tests/test_capture_owner_flow.py`

# Related

[Agent routing](agent-routing.md), [Synthetic local capture HTTP transport](local-capture-transport.md), [Capture-ready handoff](capture-handoff.md).
