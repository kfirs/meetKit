---
type: Capability
title: "Explicit selected capture delivery client"
description: "Disabled synthetic agent client, selected original verification and manual exact callback retry."
---

# Overview

A test client composes the existing local capture MCP/ASGI protocol. The canonical journal already stores the immutable ID-only disabled capture outbox, original authorization, and confirmed returned results. The client does not add a second outbox, database, route registry, or persistence authority. It never wakes an agent or calls a model/provider.

# Interfaces and data

- `DeliveryPlan` is a trusted local synthetic owner's ceiling: exact pre-existing doorbell, sealed digest/revision, scopes and selected source IDs. It is not a grant. The configured recipient must resolve the same plan through the actual MCP session, including a versioned ID-only commitment to the exact selected item IDs before acknowledgement/claim or any manifest response; no recipient fallback or inferred authorization. Ordinary captures use the explicitly selected route, agent-origin captures the verified initiator.
- `receive_selected` is explicitly enabled, then resolves, acknowledges, claims and reads the selected manifest. It validates the exact ID/scope set and each original's bounded range receipts, final size and SHA-256 before exposing the bundle. This memory-only synthetic helper caps aggregate original bytes at 8 MiB; larger production streaming is unqualified.
- `ReturnIntent` binds the original plan and immutable structured result revision/ID/digest. `return_selected` is explicit; the caller must retain the exact same intent if a callback receipt is uncertain. It does not auto-retry or re-download. A new SDK connection can resolve and resend an exact complete callback; owner history remains one confirmed revision. After coordinator restart with claimed handoff, reconciliation remains necessary; confirmed owner history remains readable. Failed-terminal exact retry is same connection only.

# Invariants

- No actual network server, notification, model, hardware, credentials on disk, content persistence, automatic replay or action execution. A failed/uncertain local result is not evidence of transmission; revoke/expiry and the existing canonical tombstone remain stronger than prior receipt. Previously obtained bytes cannot be recalled.
- Note/photo-only selection may avoid audio. The disabled [synthetic selected transcript seam](capture-transcript.md) exposes exact typed versions only; generic legacy transcript scope remains rejected. Future private transcript delivery must separately authorize an immutable derived transcript version and canonical payload digest bound to owner/tenant/meeting/source, exact sealed revision/digest, selected source segment/media IDs and original hashes/size/duration and active offsets, pinned model/tensors/runtime/language/token timing provenance. Optional original photos/notes require their own explicitly selected IDs and allowed scopes. Never encode transcripts as notes or expand an existing capture grant. No transcript/route/provider integration in this lane.

# Open these files

- `backend/capture_delivery_client.py`
- `backend/capture_mcp.py`
- `backend/capture_ready.py`
- `backend/capture_returns.py`
- `tests/test_capture_delivery_client.py`

# Related

[Synthetic agent-side MCP](local-capture-mcp.md), [Capture-ready handoff](capture-handoff.md). Tests use real MCP SDK memory session, local ASGI and same-journal SQLite, synthetic silent WAV/PNG and fictional insight payload.
