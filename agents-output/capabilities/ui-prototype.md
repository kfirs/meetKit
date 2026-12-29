---
type: Capability
title: "Synthetic Living Meeting UI prototype"
description: "Isolated capture, replay and action walkthrough using fictional presentation state."
---

# Overview

An interactive browser-only demonstration under `ui-prototype/` illustrates the Living Meeting design while the Android recording foundation evolves separately. It does not implement production capture, replay, storage, AI or agent delivery.

# Interfaces and data

- A pure reducer and snapshot clock expose idle/recording/paused/sealed synthetic phases, view navigation, bounded archive/search, sample moments, clip selection and per-meeting returned draft review.
- Consent confirmation is required for the sample; the timer starts from a fictional seeded meeting and freezes during pause.
- The replay sample distinguishes exact fixture links, breaks and approximate newly added moments. The draft includes unresolved owner/deadline and never publishes.
- Settings → Agents configures multiple fixed fictional choices and a default once per page session, preserved across meeting reset. At start, pin the default or the initiating configured agent. Local-only is default; automatic sample handoff requires deliberate per-meeting opt-in.
- A sealed sample capture becomes ready, with no MeetKit-produced transcription/report prerequisite, then one explicit scope-confirmed **Send to agent** (ordinary) or **Send back to agent** (requester-origin), or pre-approved automatic sample handoff, advances fictional requested/accepted/reviewing/insights states. Manual recipient changes reset scope confirmation. No real routing, notification, model, or transfer; timers are local and do not poll agents. The selected agent's fictional returned transcript/insights are visible only after review. The prior-meeting archive retains distinct results/status/notes/follow-ups in page-session memory, with exact meeting ID for background simulated progression and no cross-meeting retarget.
- Native port contract maps these presentation states and deliberate intents to future authoritative service/data snapshots.

# Invariants

- Clear DEMO label; no microphone, camera, external network, service calls, media upload, real audio playback, or external actions. Bounded history is in-memory; no persistence across reload, real data or credentials.
- User-entered fictional text is escaped and never sent or used to create the seeded insight fixture; no linked audio is asserted for break or newly added approximate evidence.
- Node synthetic state-machine test and eight narrow/landscape/large-font/reduced-motion Chromium journeys (including manual agent handoff, history navigation and isolation) passed; requester-origin manual and standalone HTML automatic agent handoff smoke passed. Actual native Android, physical-device and TalkBack/RTL qualification remain pending; not a native/production implementation.

# Open these files

- `ui-prototype/README.md`
- `ui-prototype/index.html`
- `ui-prototype/style.css`
- `ui-prototype/state.js`
- `ui-prototype/app.js`
- `ui-prototype/tests/state.test.js`
- `ui-prototype/tests/browser_test.py`
- `ui-prototype/tests/bundle_test.py`

# Related

[Meeting capture](capture.md), [report processing and agent delivery](processing-delivery.md).
