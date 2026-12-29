# Living Meeting · interactive synthetic UI prototype

This is a separate presentation-state prototype, **not** the Android production UI and not a recorder. Open [index.html](index.html) from this directory in a browser, or serve this directory on an owner-controlled loopback connection:

```sh
python -m http.server 8765 --bind 127.0.0.1
```

Open localhost:8765 in the browser that can reach the environment. Alternatively, from repository root run `python ui-prototype/build-demo.py MeetKit-demo.html` to bundle the same UI as a standalone offline HTML file (hash-pinned embedded CSS/JS and SVG; no network). No build, package install, login, microphone or camera permission, upload, external API call, persisted meeting, speech/model invocation or external action. The prototype uses fictional fixtures exclusively. Enter fictional text only. A reload clears it.

The initial consent confirmation explicitly says no real recording will begin. Press **Start demo meeting** to explore a seeded sample already at 24:18 active time (plus two-minute break). The recording waveform is illustrative. The active timer freezes during pause; sample photos/notes/highlights added during a pause are marked as break evidence. The UI distinguishes seeded exact fixture links from newly added approximate/non-audio evidence; clip preview is silent position-only, not audio. Finish opens the synthetic replay screen, then review a fictional draft issue. The draft remains in memory; saving it does not create an issue, notify agents, share, or upload.

## Native integration contract

This module stays outside the Android Gradle project while foundation work proceeds. **Do not embed the HTML in the production Android app.** Port the tested presentation concepts and action/state semantics to the native Compose/View UI after the capture foundation is stable. The demo reducer in `state.js` is the behavior contract example, not the authoritative storage/capture state machine. The production view model must receive immutable snapshots/events from the actual service and durable repositories, issue asynchronous intents, and render actual acknowledgements.

| Presentation input | Demo state | Native source / invariants |
|---|---|---|
| Current phase | idle, recording, paused, sealed | Real service lifecycle includes starting, pausing, resuming, stopping, interrupted, recovery pending and permission denied; transient controls disabled until acknowledged. No fictitious recording/resuming. |
| Active time | monotonic demo interval plus fictional seeded segments | Monotonic segment-relative clock plus committed segment journal. Exclude pauses; suppress tick announcements. No on-main-thread manifest parsing/hash. |
| Wall/break time | independent wall elapsed, break timeline | Persist anchor mapping and explicit break events. Do not guess shutter time or convert unknown capture timing into exact values. |
| Evidence items | id, kind, label, activeMs, wallMs, timing, quote | Durable event IDs, stable chronology, real asset/consent/visibility state; thumbnail loaded on demand. Timing state exact, approximate, unknown or break. Source offsets/segment IDs explicit. Never auto-show content outside scope. |
| Replay | selected evidence ID, bounded clip/offset, play state | Real decoder/player acknowledgement; stream only selected authorized clip; uncertainty/unavailable/no audio visible. Don't reuse synthetic timer as real playback position. |
| Draft | explicit title/text, nullable owner/deadline, local review status | Immutable report/draft revision, real evidence references; display unresolved owner/deadline. Review/Edit/Keep local/Dismiss separate from external action permission. |
| Commands | deliberate click, sample reducer transition | START only after current consent + real visible foreground acknowledgement; PAUSE/FINISH release mic, recovery local only. Photo/note moment appears only after durable save. Upload and agent receipt remain separate states. |

Native accessibility: controls min 48dp, reading-order text actions, no information conveyed by color alone, no mandatory animations, stable accessible labels, RTL/localized strings, scalable type and TalkBack semantics. Avoid duplicating orbital and chronological evidence announcements; collapse orbit into accessible list when cramped. Use scoped path; no component directly reads microphone/files, calls a notification service, or creates an external draft/action.

## Visual design

- Dark midnight canvas; amber primary action and lilac evidence links.
- Capture: actual explicit label for simulation, breathing ring, anchored orbital items, active/break counters, photo/note/mark row, pause and finish. Large-text / narrow-screen fallback keeps chronological controls.
- Replay: illustrated sample whiteboard, timestamp, exact fixture quote or honest no-linked-audio status, bounded preview seek, break gap.
- Action: two source chips connect to a fictional draft card; missing owner/deadline explicit.

## Tests and evidence

```sh
node ui-prototype/tests/state.test.js
# from repository root, Python Playwright + Chromium installed locally:
python ui-prototype/tests/browser_test.py
python ui-prototype/tests/bundle_test.py
```

Set `CHROMIUM` to your installed browser executable and `MEETKIT_UI_OUTPUT` for screenshots / receipt. Test matrix exercises 320/360/390/430px phones, landscape, simulated 150%/200% root fonts, reduced-motion preference, consent, pause/resume freeze, note preservation, escaped inputs, break evidence (no audio), finish, bounded silent replay, evidence navigation, draft edit/review/dismiss and reset. It checks viewport overflow, enabled touch target dimensions/labels, visible keyboard focus after stage navigation, list-vs-orbit focus preservation, async preview-end focus preservation, external requests and page errors. The standalone bundle test verifies embedded CSS/JS/SVG execution and checks actual CSP violations. Pixel screenshots are produced only by actual Chromium execution. Physical Android, TalkBack, system font/RTL, actual microphone/camera, screen-off recording and native rendering must still be separately tested.

**Current qualification (29 Dec 2026):** state-machine Node test passed, capability validator and all three capability tests passed. All eight real headless Chromium 159.0.8154.112 UI scenarios passed, including narrow/landscape, simulated 150%/200% root-font sizes, keyboard focus, reduced-motion and the complete fictional journey. No page errors or external requests were observed. The downloaded single-file HTML also passed a 390×844 reduced-motion smoke test with no CSP violations, external requests or page errors; clean browser screenshots were inspected. This is browser-only synthetic evidence. Native Android, physical-device operation, TalkBack and RTL remain unverified. No performance comparison, real capture or pilot qualification is claimed.
