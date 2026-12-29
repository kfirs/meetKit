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
- GET /history and GET /meetings/{meeting_id}/results/{revision} expose existing bounded owner history and exact confirmed result incl review-required payload. History persists through coordinator restart; terminal deletion removes access. No broad agent access.

# Invariants

Actual hosted identity, registration, credential provisioning, verified device consent, scoped grant preparation and delivery require separate production qualification. UI must treat fields as observations only; no implied connected/granted state. Explicit owner default cannot retarget existing meetings or upgrade grants. No new persistence, startup DDL or externally registered endpoint.

# Open these files

- `backend/agent_routing.py`
- `backend/capture_handoff.py`
- `backend/capture_transport.py`
- `tests/test_capture_owner_api.py`

# Related

[Agent routing](agent-routing.md), [Synthetic local capture HTTP transport](local-capture-transport.md), [Capture-ready handoff](capture-handoff.md).
