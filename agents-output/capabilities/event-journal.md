---
type: Capability
title: "Canonical event journal reference"
description: "Isolated local event append, projection, recovery, immutable sealing and transfer intent."
---

# Overview

This explicit SQLite reference has no application, device, recording, transport or agent integration. Its capture context must be derived from a future authenticated application boundary, not guessed from an ID.

# Interfaces and data

- `initialize_store` is explicit; `Journal.append` checks scope, expected revision and stable idempotency key. Projection derives state from committed evidence events.
- A separate trusted capture adapter is responsible for observed media outcomes and descriptor validation. Clock epochs and foreground recovery remain explicit.
- Sealed capture revision/digest is immutable. First owner-authorized postseal selection from local-only is an intent, not a delivery receipt.

# Invariants

- No capture or automatic resume after interruption without current consent and explicit foreground resume. Pending media must be resolved before sealing.
- No implicit sharing, retargeting, widening or regrant after revocation. No actual device pairing or network handling.
- Scoped logical deletion/tombstone is not evidence of external media deletion or forensic erasure. Real media synchronization, identity, retention and performance remain unqualified.

# Open these files

- `backend/event_journal.py`
- `tests/test_event_journal.py`
- `docs/CANONICAL_EVENT_JOURNAL.md`

# Related

[Meeting capture](capture.md), [Configured-agent selection](agent-routing.md), [Private transport](transport.md).
