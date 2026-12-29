---
type: Capability
title: "Synthetic selected transcript handoff"
description: "Disabled trusted fixture bridge of exact transcript identity into existing scoped capture grants."
---

# Overview

Explicit synthetic owner import uses a typed transcript reference and trusted local native-fixture resolver. The resolver must validate native READY version, model and detailed token timing provenance. Backend independently checks identity, canonical digest, original segment/hash/size/duration/clock linkage and selected PCM axis against the current owner-local seal. No actual device upload or real native inference is registered.

# Interfaces

- Explicit private journal transcript schema initialization; no startup DDL. Import only after exact local-only owner approval; immutable digest/version and scoped meeting/source, terminal deletion purge.
- Existing manual capture grant optionally includes exact transcript version UUID, payload digest, seal revision/digest. New capture_transcript scope required. Exact grant job key and ID-only resolution commitment bind version. Raw-only serialized grants unchanged. Explicit optional photo/note scopes and IDs; no audio unless expressly selected. Agent receives selected text, digest and review-required label, not source originals or full token provenance.
- Existing ASGI/MCP, selected client, disabled outbox and canonical returned insight history reused. Evidence references exact selected transcript version ID. No external provider or wake.

# Limits

Trusted synthetic resolver is not device attestation. Actual ASR correctness, model/token provenance verification, mobile-to-backend trust, hosting and retention unqualified. Imported copy remains private on transfer revoke; terminal meeting deletion purges it.

# Open these files

- `backend/capture_transcript.py`
- `backend/capture_ready.py`
- `backend/capture_handoff.py`
- `backend/capture_delivery_client.py`
- `tests/test_capture_transcript.py`

# Related

[Capture-ready handoff](capture-handoff.md), [Explicit selected capture client](local-capture-delivery-client.md).
