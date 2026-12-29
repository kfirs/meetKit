---
type: Capability
title: "Synthetic Living Meeting UI prototype"
description: "Isolated capture, replay and action walkthrough using fictional presentation state."
---

# Overview

An interactive browser-only demonstration under `ui-prototype/` illustrates the Living Meeting design while the Android recording foundation evolves separately. It does not implement production capture, replay, storage, AI or agent delivery.

# Interfaces and data

- A pure reducer and snapshot clock expose idle/recording/paused/sealed synthetic phases, view navigation, sample moments, clip selection and local-only draft review.
- Consent confirmation is required for the sample; the timer starts from a fictional seeded meeting and freezes during pause.
- The replay sample distinguishes exact fixture links, breaks and approximate newly added moments. The draft includes unresolved owner/deadline and never publishes.
- Native port contract maps these presentation states and deliberate intents to future authoritative service/data snapshots.

# Invariants

- Clear DEMO label; no microphone, camera, external network, service calls, media upload, real audio playback, or external actions. No persistence across reload.
- User-entered fictional text is escaped and never sent; no linked audio is asserted for break or newly added approximate evidence.
- Node synthetic state-machine test and eight narrow/landscape/large-font/reduced-motion Chromium journeys passed; standalone HTML smoke passed. Actual native Android, physical-device and TalkBack/RTL qualification remain pending; not a native/production implementation.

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
