---
type: Capability
title: "Private upload and scoped transport"
description: "Transfer explicitly selected meeting artifacts through a private idempotent API."
---

# Overview

The Android persistent network job uploads a manifest, individual binary objects, and a completion request. The local reference backend stores private files and metadata and grants approved scope separately from upload.

# Interfaces and data

- Writer credential: POST meeting manifest, PUT individual objects, POST completion, DELETE meeting. Separate reader grants cover a meeting UUID and protected reads.
- Manifest has UTC timestamps, consent, item type, UUIDs, capture times and media filename, MIME, byte count, SHA-256; audio/photo objects stream separately.
- HTTPS origin validation, no redirects; server streams and validates exact size and hash. Default-agent grant optional at completion. Deleting revokes that meeting's access.
- Current data store is single-owner local file-backed storage, not production object storage or a multi-tenant database.

# Invariants

- No automatic upload without per-meeting opt-in; no public object URLs.
- Idempotent identical manifest/object/completion; distinguish integrity conflicts from retryable transport failures.
- Writer cannot read protected meeting content; reader cannot write; no cross-meeting reads.
- Successful client upload means server queued or accepted, not report/agent delivery.
- The synthetic local HTTP + MCP handoff passed; hosted TLS, remote connector, resumable transfer, explicit retention/audit, quotas and secure multi-user storage are separate and not qualified.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/UploadJob.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/ServerOrigin.java`
- `android/tests/ServerOriginTest.java`
- `backend/api.py`
- `tests/test_handoff.py`
- `docs/VALIDATION.md`

# Related

[Capture](capture.md), [processing and delivery](processing-delivery.md), [separate-layer decision](../decisions/0001-capture-processing-delivery.md).
