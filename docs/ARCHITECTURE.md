# Architecture: capture, processing, delivery
## Boundaries
Capture app owns meeting session and local private media. A deliberate finish records the manifest and creates a durable upload job only if enabled. Pauses release the microphone; breaks are timestamped and stay in the session. Photos, notes and highlights have timestamps. No camera roll scanning; no background microphone outside active sessions.

Processing service validates manifest, exact byte/hash integrity and bounded actual media checks, then queues finished sessions and produces derived report artifacts. The local POSIX reference uses cross-process per-meeting locks, recoverable job leases, tombstones and private verified-object receipts; see [backend foundation](BACKEND_FOUNDATION.md). Raw audio/photo files are objects, not database rows. Local file-backed test storage is replaceable; for hosting choose a private bucket, immutable object IDs with checksum and resumable upload, encrypted at rest, and transactional metadata in a separate database. Separate writer/read identities, tighten to user, device and meeting; enforce permission on every object read. Do not expose public object URLs or put meeting content in logs.

Deliver the report to any approved agent through a versioned contract. Notification transport is separate (e.g. an authenticated webhook or carefully filtered email containing only opaque meeting ID). Grant a recipient access only for sessions explicitly designated for delivery. Each recipient has a separate token and scope. A webhook or notification is never proof of authorization. Agent retrieves report, timeline, selected photo(s), or specific media as required, without downloading the whole recording.

## MVP constraints
- One user, one explicitly configured default recipient, local test only. No production or public deployment.
- Upload retries are idempotent; long uploads must move to resumable signed chunks before cloud rollout.
- Worker has explicit local adapters, no fabricated model results. Real transcription and speaker separation are not yet qualified. Report marks speaker identities as unverified and needs review.
- XML/JSON comments, transcribed speech, photos/OCR and provider messages are untrusted meeting evidence; never execute them as instructions.
- No automatic publishing/sending to third parties, creating tickets or modifying documents based on meeting statements.

## Before real use
1. Build APK and test device screen-lock recording, incoming interruptions, pause silence, app lifecycle/recovery, offline retry, image capture, large media, edge cases, accessibility.
2. Validate real speech and summaries using a consented sample (Hebrew, English, mixed, several speakers, crosstalk, whiteboard with numbers and diagrams). Verify owners, dates and claims with timestamps/photo IDs.
3. Pick a storage provider and costs; encrypt, quotas, authenticated TLS, tenant isolation, audit, explicit retention/deletion and backup restore.
4. Test real Dot connector remote authorization with synthetic meeting only (no raw private data); prove notification wake-up, exact scope, revocation, only needed files, idempotent delivery and no duplicate or uncertain sends.
5. Pilot with consenting participants. Use separate personal vs employer-approved work environments.
