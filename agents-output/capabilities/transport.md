---
type: Capability
title: "Private upload and scoped transport"
description: "Transfer explicitly selected meeting artifacts through a private idempotent API."
---

# Overview

An Android persistent network job per finished consented meeting uploads the manifest, separate binary objects, and completion; local receipts suppress acknowledged repeat uploads. The local reference backend stores private files and metadata and grants approved scope separately from upload.

# Interfaces and data

- Writer credential: POST meeting manifest, PUT individual objects, POST completion, DELETE meeting. Separate reader grants cover a meeting UUID and protected reads.
- Manifest has UTC timestamps, consent, item type, UUIDs, capture times and media filename, MIME, byte count, SHA-256; audio/photo objects stream separately.
- HTTPS origin validation, no redirects; server streams, validates exact size and SHA-256, and probes actual media before committing a verified receipt. Optional default-agent grant at completion: durable immutable route intent precedes grant application; conflicting or ambiguous missing grants fail closed, no retarget or silent regrant. Deleting journals a tombstone and revokes that meeting's access; the same UUID cannot be reopened.
- Current data store is single-owner local file-backed storage, not production object storage or a multi-tenant database.

# Invariants

- No automatic upload without per-meeting opt-in; no public object URLs.
- Idempotent identical manifest/object/completion; a stored receipt avoids rehashing/probing the immutable object on retries and completion. Changed fingerprints fail closed and legacy unreceipted objects require fresh verification outside the metadata lock.
- Local per-meeting POSIX locks coordinate API and worker; a late upload cannot restore deleted content. Active staged uploads own inode locks; abandoned files are reclaimed on subsequent upload/completion or deletion. Already-authorized in-flight reads can finish; new reads after revocation are denied.
- Actual audio container/first packet and bounded photo decoding are verified with ffprobe/Pillow. Full audio decoding, adversarial media sandboxing and distributed storage are not qualified.
- On Android, durable local acceptance receipts avoid repeated confirmed PUTs (uncertain requests can retry). Separate per-meeting scheduling, persisted attempt generation and commit fence order replacement/receipt updates; stale workers cannot mutate after replacement. Pending jobs reconcile on app opening or explicit retry. Permanent rejections block; partially interrupted capture never uploads automatically.
- Writer cannot read protected meeting content; reader cannot write; no cross-meeting reads.
- Successful client upload means server queued or accepted, not report/agent delivery.
- The synthetic local HTTP + MCP handoff passed; hosted TLS, remote connector, resumable transfer, explicit retention/audit, quotas and secure multi-user storage are separate and not qualified.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/UploadJob.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/UploadAttemptFence.java`
- `android/tests/UploadAttemptFenceTest.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/ServerOrigin.java`
- `android/tests/ServerOriginTest.java`
- `android/tests/FoundationPolicyTest.java`
- `android/tests/MeetingStoreContractTest.java`
- `backend/api.py`
- `backend/storage.py`
- `backend/media.py`
- `tests/test_backend_recovery.py`
- `docs/BACKEND_FOUNDATION.md`
- `tests/test_handoff.py`
- `docs/VALIDATION.md`

# Related

[Capture](capture.md), [processing and delivery](processing-delivery.md), [separate-layer decision](../decisions/0001-capture-processing-delivery.md).
