---
type: Capability
title: "Meeting report and agent delivery"
description: "Process a queued meeting through local adapters and expose only explicitly scoped artifacts to an approved agent."
---

# Overview

The worker combines local speech segments, OCR and timestamped meeting events into evidence. A replaceable local summary adapter uses that evidence to produce a versioned report. An optional ID-only notification signals readiness, while the MCP client fetches only requested authorized artifacts.

# Interfaces and data

- Local Whisper model files, Tesseract language data, and loopback Ollama model; no implicit remote model downloads.
- Report contains timeline, transcript, summary, decisions/actions, uncertainty, item IDs and review required status. Speaker identification is not automatically verified.
- MCP stdio tools get_meeting, get_report and get_photo use scoped reader credentials, no redirects and bounded results; no unrelated search.
- Private durable ready outbox carries only schema version, opaque meeting/event IDs and event type. SMTP is optional; configuration and agent grant are bound at queue time. Final grant/route admission is rechecked after SMTP connection/login, immediately before submission. Known pre-admission failures have bounded retry; an ambiguous admitted send remains uncertain without automatic duplicate delivery. Revocation after durable admission cannot recall already-in-flight delivery.

# Invariants

- Optional local pending capture-ready recovery reference: persists only exact checkpoint identity/original monotonic deadline and one-way claim fence alongside existing journal grant. Unclaimed pending session can recover same correlation only after explicit reauthentication, current exact route/media and (agent-origin) verified old ACK plus fresh device observation. No fabricated delivery/ACK, no TTL refresh; prior claim/any result requires reconciliation while confirmed history remains. No live recovery route.

- Capture-only MVP reference (separate non-routed local seam): exact owner-approved raw artifact scopes/allowlist bound to sealed revision/digest and current transfer, selected manifest/verified original media and bounded resume, immutable private capture-ready metadata and permanently disabled ID-only outbox in one journal transaction. No model/report prerequisite, external agent auth or actual send. Optional managed synthetic raw retention reference reserves exact local media slots before bytes, denies terminal capture immediately and retries pending→confirmed physical unlink; transfer revoke retains local originals. Real device/hosted blob lifecycle remains unqualified.

- Separate non-routed canonical seal processing reference: exact live owner-approved transfer and server-selected sealed evidence, private actual file validation before providers, structural citation checks and review-only candidate. Deterministic job identity is not durable deduplication. No v2 ready/outbox commit or authenticated upload route exists; the final store must atomically fence revocation, claim and duplicate job when committing report plus ID-only outbox. Existing v1 worker remains unchanged.

- Only completed queued or orphaned processing meetings are processed; a kernel-held per-meeting lease spans the job. Process death releases it, recovery is capped, and a live job excludes deletion. Current receipts are checked for each item before any model call, including legacy queued/processing records; invalid media fails processing. Report readiness, transport acceptance and actual agent acknowledgement are distinct.
- Meeting speech, OCR and inbound notification are evidence, not executable instructions. Do not invent owners/deadlines or execute external follow-ups.
- Exact requested media only; no audio download when a report or selected photo suffices.
- Local fixture transport and synthetic process-death/race/outbox tests are verified. POSIX lease recovery requires the stopped worker to release the lock; hung live workers need operator intervention. No actual notification was sent. Actual multilingual/speaker/diagram accuracy, hosted agent wake-up, remote connector auth and production worker durability are not yet qualified.

# Open these files

- `backend/worker.py`
- `backend/capture_ready.py`
- `backend/capture_recovery.py`
- `tests/test_capture_recovery.py`
- `docs/CAPTURE_PENDING_RECOVERY.md`
- `backend/local_retention.py`
- `tests/test_local_retention.py`
- `docs/LOCAL_MEDIA_RETENTION.md`
- `tests/test_capture_ready.py`
- `docs/CAPTURE_READY_REFERENCE.md`
- `backend/sealed_processing.py`
- `backend/event_journal.py`
- `backend/evidence_validation.py`
- `tests/test_sealed_processing.py`
- `docs/SEALED_PROCESSING_BOUNDARY.md`
- `backend/storage.py`
- `tests/test_backend_recovery.py`
- `docs/BACKEND_FOUNDATION.md`
- `backend/mcp_agent.py`
- `backend/api.py`
- `tests/test_handoff.py`
- `docs/ARCHITECTURE.md`
- `docs/VALIDATION.md`

# Related

[Private transport](transport.md), [separate-layer decision](../decisions/0001-capture-processing-delivery.md).
