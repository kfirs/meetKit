---
type: Capability
title: "Capture-ready handoff and returned insights reference"
description: "Local synthetic coordination of verified capture grant, ID-only handshake, bounded return and owner history."
---

# Overview

The configured personal agent, not MeetKit, is expected to analyze a capture. The isolated coordinator never calls an agent or model, sends a notification, or starts recording. It uses synthetic trusted role fixtures and pre-existing explicit control, routing and canonical journal boundaries.

# Interfaces and data

- Explicit capture capability and preseal auto consent or separate postseal manual transfer, exact original item selection, frozen configured recipient and current pairing for agent-origin capture; no silent default fallback. `prepare_auto_capture` and `prepare_manual_capture` expose an ID-only disabled doorbell.
- `resolve_doorbell`, `acknowledge`, `claim`, `read_manifest`, and scoped `read_media` recheck identity, seal, scope and current receipt. Authorized resolution now includes a versioned selection digest binding exact selected IDs to the correlation/seal/scopes; no selected IDs, content or URLs in this additional metadata. Return state allows partial progress, complete actual payload, bounded safe failure and monotonic timeout.
- `initialize_capture_returns` is an explicit local SQLite setup. `return_update` commits bounded structured untrusted-agent insights then confirms the row after a fresh check. `history` and `owner_results` read confirmed owner-local results; old meetings stay independent of new captures or default changes. `review_complete` and `followup_binding` require the exact reviewed revision and never execute actions.

# Invariants

- No invented insights, transfer without explicit owner consent, or use of legacy report authorization as original capture scope.
- Exact request, selected original artifacts, owner, configured/verified initiating agent, immutable sealed revision/digest and grant scope must match. Partial progress is not completion. Duplicate identical returns are idempotent; conflicting results and stale/expired/revoked handoffs fail closed. Terminal consent revocation or deletion purges logical returned payload records.
- Returned content is untrusted and review-required; it cannot execute external actions. A persisted unconfirmed result is hidden from history. At confirmation the canonical journal grant is checked inside the transaction, then the coordinator rechecks control/routing and monotonic deadline immediately before confirming. That is the local acceptance point; a later route revocation blocks future access, not previously accepted owner history. Owner status rechecks canonical tombstones even for already blocked/terminal sessions and drops their cached return binding. Capture-ready and return SQLite checks share a journal transaction at the persistence boundaries, but control and routing authority stores are separate. A single process local coordinator lock is not distributed atomicity; restart does not restore in-memory capability/consent/claim/time authority and cannot resume handoff. Owner-local confirmed history remains durable. Actual hosted identity, media/device integration, notification, real insights quality, restart recovery, physical retention, and production authorization are unqualified.

# Open these files

- `backend/capture_handoff.py`
- `backend/capture_returns.py`
- `backend/capture_ready.py`
- `tests/test_capture_handoff.py`

# Related

[Configured-agent selection](agent-routing.md), [Paired control protocol](control-protocol.md), [Canonical event journal](event-journal.md), [Private transport](transport.md).
