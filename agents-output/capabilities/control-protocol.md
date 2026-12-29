---
type: Capability
title: "Paired agent/device command protocol reference"
description: "Synthetic owner intent, one-use device pairing, bounded commands and explicit local state observation."
---

# Overview

This is an isolated in-memory protocol model. It implements the command-state contract only: it is not wired to HTTP, MCP, push, Android, physical recording or report delivery. Its objects must not be used as transport authentication.

# Interfaces and data

- Trusted owner creates a one-time pairing offer for an already authenticated device and named agent. The device confirms the displayed identity, and acceptance expires after 120 seconds.
- Trusted owner-specific request provenance creates an immutable one-action intent bound to a particular active grant, meeting (except start) and exact device revision. A paired agent may issue only that intent. One outstanding command per grant; duplicate issue returns the original command.
- Device fetch/delivery, visible local consent, single execution authorization and actual authenticated acknowledgement are distinct. Commands expire after 120 seconds for start/resume and 60 seconds for pause/finish. Start and resume require explicit visible owner confirmation and current consent both before execution and in actual receipt.
- Actual state comes from a device observation (with server receipt time), not the requested action; stale after 60 monotonic seconds. Pairing, intent and command TTLs also use a monotonic elapsed-time clock; UTC/wall timestamps are informational and can jump. Local transitions cancel pending commands. Expired command followed by actual local state is reported as local observation, never as command success.
- Revoke pairing invalidates control without affecting the owner's ability to pause or finish locally. No media credentials, payload, live audio, upload or external writes are present.

# Invariants

- Actor data and confirmation attestations are trusted application inputs, not public request body fields. The current implementation does not authenticate actors or enforce hardware state. An integration must do both.
- Wrong tenant, device, agent, active session, capture revision, terminal command and stale/expired/replayed actions fail closed. Reusing command authorization cannot grant a second execution attempt; exact duplicate receipt is idempotent.
- A process-local lock serializes synthetic state; concurrent duplicate issue/ack tests exercise the model. Restart loses all state; process-local elapsed ticks must not be persisted or exposed as wall timestamps. Hosted integration needs an explicit clock/restart policy that fails closed on clock uncertainty, as well as durable transactions and device-local serialized idempotency/recovery; server checks cannot make a device-side operation atomic with revocation or transport timeout.
- Local reference tests cover paired lifecycle, visible consent, rejection/revocation/expiry, local intervention and replay. Native app opening, push/agent wake, actual device operation, multi-process persistence, authentication and real recording remain unqualified.

# Open these files

- `backend/control_protocol.py`
- `tests/test_control_protocol.py`

# Related

[Meeting capture](capture.md), [meeting report and agent delivery](processing-delivery.md).
