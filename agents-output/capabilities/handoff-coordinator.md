---
type: Capability
title: "Optional private-candidate AUTO coordinator reference"
description: "Synthetic paired start, explicit preseal auto opt-in and exact sealed report-only processing boundary; not capture-only MVP."
---

# Overview

This is an **optional future reference**, not a required MVP architecture. The capture-only MVP hands sealed evidence to a capable personal agent, not a MeetKit-generated report. This isolated coordinator exercises the earlier candidate-processing design for one agent-origin, report-only AUTO path, with synthetic actors and a private note-only fixture. Do not activate or wire it to actual capture, an agent, notification or any publication API.

# Interfaces and data

- Existing synthetic TestClient control commands are resolved with all three trusted owner/device/agent identities. Binding requires exact acknowledged START (visible consent, current recording observation, same grant/meeting/revision and live elapsed start deadline), and FINISH on the same pairing with actual synthetic sealed observation. Routing uses the verified initiating principal, not the default or displayed name.
- `confirm_auto_report` accepts a trusted canonical preseal device sharing event and explicit owner opt-in while control reports a current active capture. It commits route consent plus exact journal selection event and retains the event digest/receipt in memory. The later sealed manifest must contain that receipt. A direct routing-store consent, mismatched journal selection, or partial commit is insufficient.
- Exact complete sealed manifest/digest, consent identity, journal transfer generation and selected configured recipient must match. Recovered/incomplete capture is held; optional evidence scopes and manual returns are not translated into broader journal permissions. The owner explicitly approves the nonempty canonical processing item ID set (separate from report-only recipient scope).
- `authorize_auto_seal` appends one exact transfer authorization for this reference path and returns a frozen process-local plan. `prepare_private_candidate` uses the actual existing sealed-processing boundary, rechecks current route, pairing, control receipt, and exact journal grant before, between and after stages, caches one private candidate for identical retry, and never sets report-ready, returns agent content or sends anything.

# Invariants and limits

- No identity from untrusted body/meeting text; no default fallback, auto-expansion from selected evidence, expired/revoked grant, direct postseal AUTO, or silent reauthorization on restart. If canonical journal transfer authorization is already committed but no matching local plan exists, stop for reconciliation.
- Control, routing and journal are separate SQLite transactions. A route/consent or journal transfer event may commit before a subsequent step fails; this does **not** authorize publication. Rechecks/frozen receipt prevent the reference returning a new candidate on mismatch, not a cross-store atomic guarantee. The candidate is private and structurally validated only. Actual durable publication/egress requires atomic, current authority at its own boundary.
- Candidate processing may finish an already-admitted stage during revocation; cannot recall computation. No new stage/return after a failed gate. Cached bytes are blocked on revoked use; this local fixture has no production retention mechanism.
- Synthetic TestClient + actual shared-memory SQLite journal/control/routing + real sealed-processing note provider fixture; no TCP listener, real media, model call, external delivery, wake, actual mic/device assertion or deployment. Manual handoff currently needs a separately authorized local-ready report and exact result; this reference must not fabricate it.

# Open these files

- `backend/handoff_coordinator.py`
- `tests/test_handoff_coordinator.py`
- `backend/sealed_processing.py`

# Related

[Configured-agent selection](agent-routing.md), [Canonical journal](event-journal.md), [Synthetic local control HTTP transport](control-transport.md).
