---
type: Capability
title: "Configured-agent selection and frozen meeting handoff"
description: "Owner-scoped local reference for configured agents, verified initiating return, explicit scoped consent and immutable result authorization."
---

# Overview

Android Settings → Agents implements device-local display-name and language preferences only, with explicit save, no default initially and no connection or routing authority. The isolated SQLite reference below supports future Start/Finish routing. The reference is not integrated with Android, the existing API/MCP, the control-plane transport, capture, report generation, uploads, notification or agent wake. Actor identities, visible confirmations, initiation proofs and sealed result metadata are trusted synthetic application inputs, never arbitrary client assertions. No real credentials, audio, photographs or transcripts are stored or sent.

# Interfaces and data

- `setup_routing_schema(connection)` is an explicit local v1 migration. Opening a private SQLite connection never creates tables. An owner configures multiple approved synthetic agent principals once (display labels are presentation only; identities use immutable config IDs), records synthetic availability, and explicitly sets/clears a default. Each configuration permits the report and only named optional artifact kinds; per-meeting consent is still required.
- Owner-started meeting metadata is local-only and initially suggests the configured default (or an explicitly chosen configured agent). A later default change never silently changes that suggestion. Owner may explicitly select an alternative before consent. An absent default/connection never prevents local capture.
- An agent-origin meeting preselects the initiating configured principal using an injected trusted owner/device/request lookup. The proof must match this exact owner, device, meeting and request, current runtime epoch and unexpired elapsed request deadline, plus current pairing. No caller-supplied agent name or default fallback. Its action is **Send back to agent**; owner-origin action is **Send to agent**. The initiating connection is frozen, so a failed/revoked return remains local until separately reviewed. The injected pairing check is repeated at authorization and is distinct from start request expiry.
- Auto handoff is explicit per-meeting opt-in before the sealed result; manual handoff requires explicit post-result consent bound to the exact manifest/report IDs. Consent freezes the recipient, scope, and consent ID. Scope is that report plus optional exact selected evidence descriptors (bounded, no blanket full media). The reference does not automatically widen auto consent for artifacts created later; the owner may choose report-only or exact known evidence, and any amended scope/version requires a separate reviewed flow.
- `record_sealed_result` accepts trusted fixture identifiers from the future authoritative capture/processing adapter. Result identity and evidence descriptors are immutable under this route. Owner handoff and agent read authorization return metadata receipts only for exact consent/manifest/report and an equal or narrower selected scope, currently active configured recipient, correct principal and current initiating pairing. Actual upload, read, notification, or acknowledgement are not implied.

# Invariants

- Configuration/default choice, capture confirmation and transfer consent are distinct. No implicit sharing; a changed default, agent health, expiry, revoke or reconfiguration never silently retargets an existing meeting. Revoking a default clears it without choosing another. Reconfigured agent has a new config ID; prior consents do not revive.
- Agent-origin cannot be routed to a different configured recipient even when unavailable. A separately reviewed owner-selected sharing flow is future work, not an automatic fallback. Transfer consent revocation preserves the route as blocked and cannot be overwritten in this reference.
- No authorization before an exact sealed result and active consent. Optional evidence must match exact IDs in the sealed manifest and be permitted by both configured agent and owner consent. Missing selected auto evidence blocks the grant, not silently narrowed/widened.
- Owner/agent role and owner-scoped metadata checks prevent cross-account selection, disclosure or read authorization by another principal, even with matching display labels or meeting IDs. Registry availability and proof facts are trusted fixture inputs, not production account linking or hardware attestation. The current control protocol's one-device grant model is unchanged; this registry supports multiple configured recipients, not verified simultaneous control grants.
- Only small scoped metadata persists; runtime proof deadline/epoch is not stored. Reopen changes local epoch: old proof cannot initiate a new route; existing route revalidates current pairing. SQLite backup/restore tested with separate in-memory databases; production authentication, tenant storage encryption, retention, durable revocation across backup rollback, multi-process concurrency, timeline/media integration and actual agent delivery remain unqualified. The future adapter must authenticate and transactionally recheck current grant/manifest/report/evidence before each access; no callback, push or external write is implemented here.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/ProductPreferences.java` — local preference metadata, no verified principal or grant
- `android/tests/ProductPreferencesTest.java`
- `backend/agent_routing.py`
- `tests/test_agent_routing.py`

# Related

[Paired agent/device control protocol](control-protocol.md), [Meeting report and agent delivery](processing-delivery.md), [Private transport](transport.md).
