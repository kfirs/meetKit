# MeetKit implementation plan — capture-first revision 1.3
Revision: 29 December 2026. Owner: k-meetkit-dot (orchestration and integration). [Living Meeting](LIVING_MEETING_DESIGN.md) and normative [Capture-first ADR](CAPTURE_FIRST_AGENT_ADR.md). Local development only; real participant recording, actual external sharing or paid calls, pilot/merge/activation require separate approved gates.

## Goal

Start → capture (screen off, breaks, notes/photos) → finish → explicitly send sealed original capture to a capable selected personal agent → receive grounded insights back into the same meeting → revisit the meeting and follow up. AI transcription/insights are the agent's responsibility, not a mandatory MeetKit worker. Local-only capture/history/replay/export works without AI or network. Settings → Agents configures approved agents/default once. Owner-started uses **Send to agent**, verified agent-initiated uses **Send back to agent**. Explicit auto opt-in per meeting; Local only default. Preserve exact result revisions in private history, don't overwrite another meeting or silently change recipient.

## Fixed working pool

- Mobile: native Android capture lifecycle, one authoritative durable journal, real device qualification plan.
- Backend: minimal sealed capture/media repository and resumable transfer/authorization; no mandatory ASR/LLM service.
- Control: paired commands, capture-ready request/return receipt, result revision and route/consent; target-agent capability/wake proof.
- UI: Meetings/history + current capture/replay/result workflow, web demo and native port; explicit pending/failure/unavailable state.
- Reviewers: correctness, privacy, accessibility, performance and exact-head review. Dot integrates accepted changes, validates complete journeys, and records receipts. Reuse fixed pool rather than starting redundant tasks.

## Revised wave plan and exit criteria

| Wave | Work and dependencies | Observable exit |
|---|---|---|
| 1 — Foundation (consolidated draft) | PR #9 contains reviewed foundational backend, Android, control protocol/routing, timeline/evidence references and revised demos. Preserve their scope and tested ancestry; no requirement to activate all optional paths. | Exact `7def698a` passed 146 Python, 184 Java host checks, eight browser scenarios and bundle smoke. No physical capture/real delivery claim. |
| 2 — Native capture and history | One authoritative capture owner and explicit durable storage; no fabricated legacy migration; start consent, lock screen, pause releases mic, pending camera and recovery. Native/UI demo history navigation, previous meetings playback/photos/notes and per-meeting returned insights, owner-scoped local store. | Installable separately approved test build; visible explicit start, screen-off continuation, actual pause gap, exact media capture timestamps/receipt, interruption/restart and safe export. Verify 48dp, focus, large fonts, RTL and accessibility; no fake progress or cross-meeting result. |
| 3 — Capture-ready contract | Scope selected originals to exact seal/grant; bounded resumable transfer to qualified direct/user-owned route, minimal durable ID-only `capture.ready` event with receipt/dedup/revoke/delete. No ASR, report or provider required before send. No automatic cloud cost/storage choice. | Synthetic approved seal + original items delivered once via local loopback, dropped receipts/retries, partial failures, stale approval denied, offline stays local and pending remote revoke explicit. Actual route not inferred from local fixture. |
| 4 — Agent/return vertical journey | Verified configured agent starts optionally (owner confirms on phone), requests exact artifact grant, receives originals and performs transcript/insights, authenticated result revisions stored against original meeting with evidence/coverage/partial/failure, user review and follow-up. First a short fictional capability probe; actual device/agent/network/model cost separately authorized. | One qualified end-to-end selected-agent route; physical scripted 45-min Hebrew/English, locked, photos/notes/breaks, returned grounded insights and follow-up. Track completeness, actual bytes/retries, time, costs and setup. Manual, auto opted in and verified initiator cases. If agent can't wake/ingest/return, say so and offer explicit manual transfer or separate alternative, no fake success. |
| 5 — Release/pilot | Prioritize actual device/route/retention/security gates, choose private relay only if direct or user-owned route cannot satisfy workload. Owner consent and cost/operating limits; tested Android package rollout and retention/deletion/recovery. | Controlled pilot only after Kfir approval; no P1/P2; actual device and source quality demonstrated; no automatic actions or unapproved transfers. Merge/code rollout and real activation separate. |

**Defer:** compulsory MeetKit ASR/OCR/summary, hosted processing queues, report-ready precondition, standalone intelligence pipeline, model and object-storage subscriptions, advanced cross-meeting graph or profiles. Existing reviewed references are useful optional work, not MVP activation. If target agent fails audio/quality/cost capability gate, evaluate a separate optional transcription/evidence adapter only with additional consent; no automatic fallback.

## Optional offline transcription working lane (not a release gate for capture-only)

See [offline model decision and evidence](OFFLINE_TRANSCRIPTION_EVALUATION.md). One optional local model per explicitly selected meeting language, with model downloads and device readiness separate from capture. Hebrew Zipformer on-device benchmark first; English candidate remains unqualified. Separate shared-runtime offline diarization and deterministic speaker/token alignment follow post-seal only; decoder and alignment reference lanes are underway. Mixed-language speech must pass a separate qualification or stay capture-only/agent-led. No concurrent ASR with recording and no automatic cloud fallback.

## Evidence at changeover

- #9 integrated draft as above; independent code and synthetic tests, no live capture, delivery or hosting.
- #11 latest prospective integration `cfe59b0e98c1537cee1d276ae1857d3d4e262e26`: 215 Python tests, 285 Java host checks at the prior unchanged Android tree, five end-to-end synthetic capture-only journeys, verified capture-ready/returned-result history/terminal retention and explicit opt-in pending handoff restart recovery. Disabled references only; actual agent wake, device recording, live storage/transport and provider integration unqualified. The report-first processing reference is deferred.
- #10 isolated Android history demo signed and checked zero declared permissions, separate package, 67 native presentation checks. #7 updated browser history demo passed eight Chromium scenarios, standalone and independent review. Both are fictional in-session history; no physical device claim.
- Separate permissionless ARM64 ASR Lab APK built and independently inspected; on-device inference/accuracy, battery, thermal, duration and interruption behavior still untested. No actual agent wake or production recording qualified.

## Orchestration and acceptance rules

- Integrate from exact reviewed parents and verify the union. Keep drafts and truthful capability cards; don't close superseded branches without confirming unique content/owner direction. 
- Prioritize the minimal complete capture → handoff → returned result → review/history/follow-up journey. No new independent model pipeline blocking it. Challenge with route-specific limits and real measured costs, not subscription assumptions.
- Work through reversible local development independently, notify at substantial milestones. Separate explicit approval for real audio, actual agent/cloud connections, paid calls, external writes and release.
- Stop/rework P1/P2 correctness, privacy, UX, or performance. Benchmark long/short meeting, partial/failed transfer, retry, abandoned upload, cancelled grant, unavailable agent, screen lock/recovery, offline delete/pending remote confirmation, prior history and result correctness on exact head.
