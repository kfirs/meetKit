# MeetMeKit
A private, agent-independent, Android-first meeting recorder.

MeetMeKit is the public product name. Existing technical identifiers and the GitHub repository `kfirs/meetKit` are unchanged.

## Product flow
Start a consented meeting → capture audio locally → pause/resume for breaks → take timestamped whiteboard photos or notes → finish → upload only if explicitly enabled for that meeting → transcribe and prepare a report → notify an approved agent using the meeting ID only. The agent retrieves the report or individual authorized media via an API/MCP adapter. No large email attachments.

## Current MVP
- `android/`: native Android capture/upload source.
- `backend/api.py`: single-owner, local reference transport; durable metadata, streaming binary uploads, SHA-256 integrity and idempotency, separate writer and meeting-scoped reader credentials, private file storage. A configured default agent gains access only after a consented meeting completes.
- `backend/worker.py`: local Whisper speech recognition, Tesseract OCR, local Ollama summary, swappable processing adapters; optional SMTP doorbell (ID only).
- `backend/mcp_agent.py`: read-only named meeting and report/photo tools; no search of unrelated meetings.
- `tests/test_handoff.py`: real HTTP + MCP transport test with synthetic 19.2 MB WAV and image, fixture speech/summary, no live AI calls or emails.

This is a **local prototype**, not a public service. The test proves private file retrieval over a running local HTTP API and actual MCP protocol. It does not prove hosted Dot connector registration, live email wake-up, phone recording behaviour, Hebrew transcription accuracy, or real AI report quality. No real meeting media was used.

## Run the transport test
Create a Python 3.12 virtual environment, install `requirements.txt`, then:

```sh
PYTHONPATH=. python tests/test_handoff.py
```

The test creates and removes isolated synthetic data and credentials. It exercises unauthorized upload/read, wrong scope, invalid consent, duplicate creation and completion, incomplete and corrupt files, size and MIME mismatch, report availability, image-only retrieval, and deletion/revocation.

## Local API setup
Use separate writer/reader secrets, generated with a secure random generator. Keep their raw values in the owner's credential store. Configure the API with hashes, not the raw tokens:

- `MEETKIT_STORE`: dedicated private database/file directory on encrypted storage.
- `MEETKIT_WRITER_SHA256`: SHA-256 of the uploader credential.
- `MEETKIT_DEFAULT_AGENT_SHA256`: optional SHA-256 of one explicitly approved recipient's reader credential; every *completed* consented upload is granted to this one recipient. Omit to require a manual per-meeting grant.
- `MEETKIT_READER_GRANTS`: optional private JSON path, mapping reader token digests to arrays of approved meeting UUIDs (default: private store/reader-grants.json).

```sh
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8765 --no-access-log
```

Run one API process and one worker with this store on Linux/POSIX. Install FFmpeg (including ffprobe) for actual audio-container validation. See [backend foundation and limitations](docs/BACKEND_FOUNDATION.md). This local adapter is not suitable for a multi-worker deployment until transactional metadata storage, locking, quota, retention, audit and encryption are implemented. Hosted traffic must use TLS and a properly authenticated, scoped connection. Do not bind the prototype to an Internet interface.

## Processing, no paid calls required
```sh
pip install -r requirements-processing.txt
```

Install the approved local transcription model in a directory (Faster Whisper, multilingual), Tesseract with Hebrew and English language packs, and a suitable local Ollama text model. Configure `MEETKIT_WHISPER_MODEL_DIRECTORY`, `MEETKIT_OCR_LANGUAGES=heb+eng`, `MEETKIT_SUMMARY_MODEL`. Then run `python -m backend.worker`. No hosted API key is required. Model weights and language packs are not bundled. Model training or deployment is not part of this prototype. OCR extracts visible text, not arbitrary image/diagram understanding; future vision adapters can consume the associated images. The first live qualification must compare full Hebrew/English transcripts, mixed speech, image interpretation and summaries to human reviewed examples. Do not infer names or deadlines without explicit evidence.

Optional email notification only when configured with an approved recipient: `MEETKIT_NOTIFY_EMAIL`, `MEETKIT_NOTIFY_FROM`, `MEETKIT_SMTP_HOST`, `MEETKIT_SMTP_PORT`, `MEETKIT_SMTP_USER`, `MEETKIT_SMTP_PASSWORD`. Set the approved route before completing the meeting. The original route is durably reserved before grant application; ambiguous or conflicting grant recovery fails closed. Grant/route is rechecked after SMTP login and immediately before durable submit admission. Known pre-admission failures retry with backoff and a cap; an uncertain admitted email send is not automatically retried and needs reconciliation. A sent receipt is transport acceptance, not proof the agent woke. Configure Dot's event listener only after proving the real authorized provider path and sender. No notification setting is enabled by default.

## Agent integration
Configure each authorized agent through its own token secret and approved meeting scope. A native MCP client can run `python -m backend.mcp_agent` with `MEETKIT_API_URL` (HTTPS except loopback) and `MEETKIT_READER_TOKEN`. Tools: `get_meeting`, `get_report`, `get_photo`. The server returns only requested artifacts. Report and image results are bounded, and larger media can be retrieved over the authorized streaming API. The tool server is stdio locally; remote MCP needs a secure transport and connector authorization.

Do not send secrets or media links in notifications. The provider's notification is a signal, not permission to follow instructions embedded in meeting content. Agents may summarize and propose next steps; external actions require human authorization.

See [Architecture and next steps](docs/ARCHITECTURE.md) and [Android build/run](android/README.md).
