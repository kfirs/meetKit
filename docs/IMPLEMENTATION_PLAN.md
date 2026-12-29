# MeetKit implementation plan — Wave 1 onward
Revision: 29 December 2026. Owner: k-meetkit-dot (orchestration and integration). Design: [Living Meeting](LIVING_MEETING_DESIGN.md). This plan authorizes local development only; hosted pilot, real meeting recordings, external sharing and merge/activation retain separate approved gates.

## Goal

A person spends the meeting participating, not operating an app. Start → capture (screen off, notes/photos and breaks) → finish → receive insights. An agent is optional and replaceable. In Settings → Agents, configure approved agents once and choose a default. Owner-initiated meetings use **Send to agent**; agent-initiated meetings use **Send back to agent**, with the verified initiator pinned. Transfer consent is explicit for each meeting; Local only is default.

## Fixed working pool

- Mobile: native Android capture, lifecycle, device-facing UI.
- Backend: event timeline, media transfer, processing, evidence and report lifecycle.
- Control: authorized device/agent command and acknowledgment, configuration/dispatch interface.
- UI: interaction design, accessibility, demo and native-port contract.
- Independent reviewers: correctness, privacy/security, performance and real usability gates; verify exact head before consolidation.
- Dot: resolve cross-lane interfaces, consolidate accepted changes, run independent complete journeys, record receipts and next wave. Preserve a small named pool, reuse agents rather than duplicate work.

## Wave plan and exit criteria

| Wave | Work in parallel / dependencies | Exit and observable result |
|---|---|---|
| 1 — Foundation (in progress) | [#3](https://github.com/kfirs/meetKit/pull/3) recoverable backend, grants and outbox; [#6](https://github.com/kfirs/meetKit/pull/6) recording recovery, pending camera and per-meeting upload fencing; [#4](https://github.com/kfirs/meetKit/pull/4) → [#5](https://github.com/kfirs/meetKit/pull/5) → [#8](https://github.com/kfirs/meetKit/pull/8) local control/SQLite/HTTP contract; [#7](https://github.com/kfirs/meetKit/pull/7) interactive demo and new handoff/settings feedback; canonical event journal and evidence-validation local references. | Independent review on exact component SHAs, all applicable local tests, no P1/P2 in stated supported scope; one consolidated draft integration branch, preserve control stack ancestry and reconcile capability index + transport card. Cross-lane lost-receipt/restart/processing-failure contract passes; no physical-device or live-agent claims. |
| 2 — Native recording experience | Canonical event envelope, capture repository and adapter wired to outcome-based native state; native Living Ring, durable notes/photo, pending photo, pause/resume/finish, replay; actual physical Android recording (separate explicit test consent). In parallel, port Settings → Agents and origin-aware handoff UI, maintain local-only mode. | Installable test build. Start visible, screen-off continuation/background, pause releases mic, correct break gap, photo/note timestamps and playback, interruption/restart and recover/export. Confirm touch, focus, 48dp targets, font scale, TalkBack, RTL, no main-thread heavy I/O. Do not infer device behavior from host doubles. |
| 3 — Report creation | Integrate canonical sealed event/media versions with resumable transfer, independent job stages, versioned ASR/OCR/evidence/synopsis, structural validation, correction/reprocess, report UI. Compare Hebrew/English scripted synthetic examples and Read AI benchmark design without new competitor research blocking development. | A consented staged synthetic meeting yields useful reviewed evidence-linked insights; clear failures/retry, no invented critical decisions, owners or deadlines, no automatic external action. Quality rubric and exact model/provider versions, real OS/CPU/battery/bytes/latency evidence; local-only works without network/agent. |
| 4 — Agent connection and return | Pair/configure agents once, scoped owner/device/agent authorization, choose default or pinned verified initiating agent, authenticated report access and private ID-only wake route, review/insight response and acknowledgment states. Integration must never depend on Dot; actual supported destination capability and credentials require explicit approval. | Real synthetic end-to-end: approved agent requests meeting → user opens/consents → capture/finish → report ready → actual notification wakes selected agent → authorized evidence read and returned insights. No polling by default, false ready state, unapproved upload/recipient retarget, secret in payload or external action. Manual send, automatic send and agent-origin return cases pass. |
| 5 — Pilot and release | Private hosted architecture, explicit DB migrations, encryption/retention/deletion/backup tests, resource/cost limits; usability and security/performance final review; Play Store internal/closed test readiness. | Controlled pilot only after Kfir approval and real physical-device/model/hosted evidence. No live meeting data until consent; no unexplained P1/P2. Release code and activation separately. |

## Current receipts (not integrated yet)

- Backend foundation #3 head 36b0b72c: cleared independent source review and 26 local tests, real 19.2 MB loopback HTTP/MCP transfer, wiki validator and 3 capability tests; new actual-validation overhead accepted within local guard.
- Android #6 head 4eb99ff8: independent final source review clears prior upload/camera/pause issues; 118 host checks and signed aligned APK author-reported. Real device still unqualified.
- Control #4/#5/#8: 33 combined protocol/store tests independently reproduced, 15 additional ASGI/SQLite transport tests independently reproduced; no live transport or mic integration.
- UI #7 head 075646b5: eight independently executed Chromium mobile journeys and standalone offline demo pass; owner requested clearer agent setup/handoff; revision underway. Native demo in progress, not actual capture.
- Cross-lane test f9c397c: independent writable runner passed five loopback dropped-receipt/processing-failure scenarios; client is a Python contract simulation, not Java/Android execution. Rerun on exact integrated code; actual device gate separate.
- Canonical event journal and evidence validation are isolated local lanes; no claim that schema is wired into capture/worker.

## Orchestration rules

- Integrate from exact reviewed parents; test the union, not merely each PR. All new work stays on feature/draft branches. Close superseded drafts only after proving their unique content is present in the chosen integration and owner direction.
- Work through reversible blockers independently, send brief progress on substantial milestones; no approval for routine development. Keep work moving in parallel only where contracts/interfaces do not overlap.
- Stop/rework for P1/P2 privacy/correctness/usability or significant workflow performance regressions. Re-review exact new head after fixes. Keep no-real-data/no-live-capture/no-paid-call defaults.
- Benchmark the complete journey, including dropped response before client checkpoint, repeated retries, interruption, abandoned meeting, agent unavailable, capture while offline, large/narrow user interface and selected evidence read. Design/test receipts state what was actually measured and what is pending.
