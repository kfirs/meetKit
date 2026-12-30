# MeetMeKit first product test qualification

Target source: branded product launcher, not Living Meeting demo or isolated capture diagnostic. Use the exact candidate commit and APK digest in every receipt. An emulator or parser pass is not a physical-phone or speech-quality qualification. This change is test-only: no launcher, app permission, recording behavior, new CI job, delivery or product activation.

## A — Actual product UI without recording (runnable smoke, not yet executed)

Use an **already installed debug APK** built from the exact candidate; the smoke checks the on-device base APK hash against the local artifact, the package, label, launcher and icon via Android SDK `aapt2 dump badging`, and the launcher resolves to `MainActivity`. Do not install or run against a personal/real device. The fresh disposable emulator must contain no previous app-private setup/recordings, have microphone and notification permissions denied, and be network-isolated with airplane mode on, Wi-Fi and mobile data off, and ONLY loopback enabled or addressed. All non-loopback interfaces must be down; both IPv4 and IPv6 interface addresses and route tables (including VPN/policy tables, connected subnets and link-local networks) must contain no usable non-loopback path. Explicit loopback evidence for both IP families must parse successfully. The harness fails if any command is unsupported, output is missing or ambiguous, or any non-loopback interface/route is active. It does not configure network isolation; prepare the disposable emulator through its isolated local ADB environment first, and stop if this cannot be verified. It checks isolation before and after app launch, unconsented Start, before fixture staging, after history, before preference save/reopen/private origin save, and at completion/cleanup. This is point-in-time guest isolation evidence, not proof of a continuous host firewall policy. Prepare separate fresh emulator snapshots for the profiles:

| Profile flag | Suggested portrait viewport | Font scale | RTL |
|---|---|---|---|
| `phone` | 393 x 852 dp | 1.0 | off |
| `narrow-large` | 320 x 640 dp | 2.0 | off |
| `rtl-large` | 320 x 640 dp | 2.0 | on |

The script records actual pixel width/height, density, dp width, font scale and RTL configuration; it rejects mismatched profiles. Labels currently remain English; RTL layout is not translation qualification. Run from repository root:

```bash
python android/tests/product_settings_smoke.py \
  --serial emulator-5554 --fresh-disposable-emulator \
  --apk /path/to/exact-candidate-debug.apk \
  --aapt2 /verified/android-sdk/build-tools/35.0.0/aapt2 \
  --profile phone
```

Use a Gradle debug package with actual `run-as` support (the current standalone manual build may not mark the manifest debuggable). If the prerequisite is missing, stop and report; do not weaken app signing or data isolation. The script does not install, grant permissions, switch emulator settings, enable capture, launch a camera, send data or invoke an agent.

Acceptance sequence:
1. Exact product package/launcher/label/icon and actual MeetMeKit header; no configured upload and no selected agent. No CaptureService and denied permissions before/after the deliberately **unconsented** Start; no permission dialog and checkbox remains unchecked.
2. Empty Meetings and explicit Refresh. Add one **notes-only**, finished local synthetic fixture with no media or upload capability to the empty disposable app via its own debug package sandbox. Open details, verify 10/12 and 2/12 note pages, previous page, selected Refresh, back to same list and Meetings tab. Transcript unavailable and Send to agent disabled.
3. Settings named preference and Hebrew language, explicit Save; verify Capture summary says not connected and model requires qualification. Force-stop/reopen, same persisted preference. Use a reserved `.invalid` synthetic private origin and fake local token to verify displayed exact origin; upload remains unchecked and offline.
4. Reachable visible controls with unobscured 48dp hit targets, bounded scrolling and no ambiguous selector. Any missing or undersized control fails. Repeat all three profiles; record PASS/HOLD separately. Human TalkBack/rotation/interaction comfort and actual media still require further qualification.

The script only creates a synthetic manifest and local display preferences with synthetic origin credentials on the disposable emulator. Discard it afterwards; no reset/deletion of real records. The parser unit test uses fabricated XML and package metadata, not a running app. A failed preflight is HOLD, not an app bug unless the exact observed behavior is corroborated.

## B — Product recording / pause / lock-screen qualification (separate, gated)

Do **not** execute this phase until the independent capture diagnostic passes with the same recorder path on a disposable emulator using explicit null/synthetic emulator audio, and the supervising owner authorizes the device test. Never use a real microphone, physical camera, real meeting, real account, external network or upload in this qualification. If synthetic null-audio recording is unavailable or the diagnostic is held, report recording as unqualified; do not bypass the microphone guard. Use a fresh offline emulator and exact test build. Do not reuse Phase A's staged local data.

| Test | Required observation |
|---|---|
| Consent and start | Before consent no mic permission request or CaptureService. After explicit synthetic test consent, request only required OS grants; verify visible foreground recording notification and actual recorder state. Keep automatic upload unchecked. |
| Foreground + locked screen | With synthetic/null emulator audio and qualified recorder only, record foreground, lock screen for a fixed interval, reopen and verify recording continued using recorder state and local committed metadata. No inference from elapsed UI clock alone. |
| Pause / break / resume | Pause in app / notification; verify recorder released microphone, no new active segment throughout fixed break, resume creates new segment. Compare committed segment durations and total decoded duration with recorded intervals, excluding pause; verify monotonic ordering and no duplication. Keep data local. |
| Notes / mark | During approved synthetic recording, add a uniquely labelled synthetic note and mark, then finish. Verify exact note/mark once in selected local history, no cross-meeting data, and prior record remains accessible. |
| Photo | Separate authorization and declared disposable **synthetic camera fixture only**; no physical camera. Exact JPEG evidence on an explicit photo action, cancellation and return while microphone pause remains reachable; verify photo is attached only to the correct meeting and pending/failed states remain visible. If unavailable, report photo unqualified independently. |
| Finish and reopen | Finish releases recorder, notification cleared, no active meeting. Verify local record, selected metadata and evidence labels; no agent result invented. Force-stop/reopen, confirm identity and expected content preserved. |
| Offline & errors | Verify offline no delivery or agent action; denial/cancel/interruption/recovery retains original local bytes and explicit uncertainty. Verify exact candidate after relaunch. |

Collect exact commit, APK SHA256/signature, emulator API/profile, diagnostic run ID, actual stage receipts, explicit permissions, start/pause/resume/finish times, recorder/notification state and synthetic media integrity results. Do not transmit captured data or invent speaker/transcript quality. A successful isolated diagnostic is necessary but not sufficient: it does not prove this product UI journey, real background device behavior, or Android hardware capture. No app release/pilot/actual phone test unless separate gates and owner consent are satisfied.
