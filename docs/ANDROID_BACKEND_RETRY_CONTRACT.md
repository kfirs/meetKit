# Android/backend lost-receipt integration contract

**Scope:** isolated synthetic cross-lane acceptance tests; not a deployment, physical Android test, actual recording, credential provisioning or provider use. Backend parent is exact #3 head `36b0b72c5b028792aaba7285e13936cc60ca6926` (tree `70cac919900abe291ff4d821a49813d7ce16fad3`). Android contract was inspected at #6 candidate `2eed359aa0697e9ae2bf3ca5b5e902be60bd2af3`, not a claim of final reviewed #6 or integration. Revalidate these contracts at the final #3+#6 union SHA, and include the isolated test files there. No other branch/PR modified.

## Run and interpret

```sh
PYTHONPATH=. python tests/test_android_backend_lost_receipts.py
```

Requires Python dependencies in the repository and local FFmpeg/ffprobe executables. Uses a private temporary directory and actual Uvicorn loopback HTTP; no Internet, actual user data, real model or notification delivery. The fault gateway accepts only explicitly listed fixture write paths, forwards them to a fixed localhost backend, observes the actual successful server response, then closes the client socket before forwarding any response byte. The durable test client journal intentionally models just the relevant UploadJob checkpoint semantics; a new Python object reloads the local journal and retries. This is not Android JobScheduler, actual Java/HttpURLConnection, physical device, Android Keystore, TLS or microphone execution.

Five scenarios each use synthetic AAC in M4A plus JPEG, with valid exact lengths/SHA and unique immutable manifest/item IDs:

| Failure location after backend acceptance | First client's durable state | Retry outcome |
|---|---|---|
| POST manifest response disappears | manifest not accepted | identical manifest accepted idempotently |
| PUT AAC receipt disappears | AAC not locally accepted; verified backend inode/receipt exist | duplicate returns stored/idempotent; JPEG once |
| PUT JPEG receipt disappears | AAC locally accepted; JPEG not; both backend objects verified | AAC skipped, duplicate JPEG returns idempotent |
| POST complete receipt disappears | both local item checkpoints present; delivery pending; backend queued | complete reused, one logical processing claim and one ready event |
| POST complete receipt disappears and processing fails before retry | same accepted objects; backend processing_failed; no report or event | upload accepted with explicit failed-processing receipt; no report or ready event and no duplicate processing |

Each test expects precisely two successful origin requests for the lost-reply operation, one for the other operations, one manifest, two verified object/receipt files matching original bytes, one exact agent grant, and no report while queued/failed. In success cases run the fixture processor once; a repeated process_one call is rejected, ready event remains byte-identical, report is accessible, and processing attempts is one. Failure case records one fixture summary failure and no further automatic processing. All sender/provider variables remain unset/disabled. Tokens are random test values restricted to localhost and discarded with the fixture.

## Exact Android contract (candidate above; check final #6 source)

- `UploadJob.transfer` reads the per-meeting manifest receipt; on missing receipt it resends the same `MeetingStore.manifest`. Server receipt must contain exact meeting_id and acceptable state. `markManifestAccepted` happens only after receipt. Each object sends stable item UUID, length, MIME, bytes; `markItemAccepted` follows affirmative stored receipt. Accepted item IDs are loaded before the upload loop; a lost response leaves a safe duplicate retry. `MeetingStore.manifest` emits only meeting_id/title/started_at/ended_at/consent/items. No private config/token metadata in payload.
- `UploadAttemptFence` and the generation in `UploadJob` scope receipt writes and completion callbacks to the current attempt. The Java/host-double fence and store tests must cover canceled/replaced attempts, lost receipt checkpoint, and restart. Run the exact #6 host-double unit tests and APK build at the union commit; review actual Java behavior, not this Python client as a substitute.
- `FoundationPolicy.acceptedServerState` accepts queued, processing, ready and processing_failed as **transfer submission acceptance**. `UploadJob` stores delivery “uploaded (server accepted: {state})”; the local history renders this delivery text, not a generated insight. On processing_failed, upload must not retry forever or be labeled “report ready,” and the report endpoint stays unavailable. Any later product UI must visibly distinguish transfer accepted, processing, processing failed, report ready, and agent acknowledged. Actual report readiness comes from a separately authorized status/report fetch, not upload success.
- `get_report` requires the scoped reader grant and backend state ready. No notification or live agent wake is tested here. Backend lease prohibits simultaneous worker claim/delete; the durable event ID is only created after model fixture processing succeeds.

## Physical/real Android gate (not qualified by this harness)

On a consenting synthetic fixture test device, with a private authenticated HTTPS test server and no real meeting content, verify actual Android capture lifecycle separately. Use a deliberately produced test AAC/JPEG (no microphone required for the lost-receipt gate), enqueue only an opted-in sealed fixture through normal application UI. Instrument the controlled server path to close exactly one successful response before the Android receipt is saved. Record server receipt and local job trace with no secret. Force app/worker termination after server acceptance but before checkpoint, then restore network/relaunch/reboot and verify persistent JobScheduler retry, stable manifest/object IDs and per-meeting generation fencing, exactly one logical backend upload/completion/processing, no stale old attempt marking delivery, one visible local meeting, and state label remains upload accepted until a separately verified ready report. In a second fixture, cause a deterministic processing failure after transfer: UI must distinguish upload accepted from processing failed; no false summary, no ready-event notification; local capture/export remains intact. Repeat response drop after manifest, each media item and completion. Include pause/finish/interrupt recovery, actual file permission handling, screen-off and physical-device usability gates separately, none implied by this local transport fixture.
