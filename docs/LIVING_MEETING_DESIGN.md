# MeetKit — The Living Meeting
## Technical design and interaction specification

**Status:** Proposed for review; implementation and activation are not approved by this document.  
**Revision:** 1.3 · 29 December 2026 (capture-first MVP; canonical timeline, optional agent intelligence, explicit delivery and return contracts)  
**Author:** k-meetkit-dot  
**Audience:** Android, backend, AI integration, design, QA and security reviewers  
**Baseline:** [PR #1](https://github.com/kfirs/meetKit/pull/1), commit [385e1a1](https://github.com/kfirs/meetKit/tree/385e1a1548fdc07ac13669f7824d434215ddbfb3). All sample meeting data and artwork are fictional.

![Living Meeting: Capture, Replay, Action](living-meeting-concept.jpg)

## 1. Product decision

**MVP priority:** [ADR 0002 — Capture-first](CAPTURE_FIRST_AGENT_ADR.md) is normative for the first agent workflow and supersedes report-first prerequisites in earlier text. The capable selected agent owns transcription, insights, context and follow-ups. MeetKit owns capture, a private evidence timeline, consent, scoped handoff and truthful display of returned results. Local-only recordings need no agent or AI. Report-first/agent-assisted and standalone ASR/OCR/summary infrastructure below are optional later designs, disabled for the MVP; no existing report or processing worker is required to send a sealed capture. Direct/user-owned transfer is preferred if qualified; hosted relay only if necessary and separately approved.

MeetKit is a phone-first recorder for in-person meetings. The owner should be able to put the phone on the table, explicitly start recording with participants' consent, pause for breaks, capture photos/notes, finish, and let their chosen agent prepare the next piece of work. No exporting transcripts, emailing attachments, manually pasting prompts or mandatory proprietary hardware.

The visual concept makes the meeting feel alive: a circular amplitude waveform and artifacts during capture, an evidence-linked replay, then an AI-generated **draft** that the owner can inspect and approve. The experience should be dramatic at transitions and quiet during a meeting. The agent is replaceable; MeetKit owns the private evidence and its consent policy. Photo-linked notes and agent connectors exist in other products; our differentiation hypothesis is the full, low-friction path from the room to a usable, traceable draft in the owner's existing workflow.

**Design contract:** truth before spectacle. An animation must never suggest that a microphone is on, a file has been saved, a report is ready, or an agent has received it unless the corresponding durable state is true. Never invent speaker identity, task owner, deadline, certainty, or a successful external action.

### 1.1 In scope

- Android-first capture and replay, local-first storage and explicit consent. **MVP mandatory:** an explicitly started recording continues while the screen is locked/off or another app is foregrounded, subject to OS interruption handling; real pause releases the microphone.
- Agent-assisted control: owner asks a paired agent to request recording on the selected phone; the app shows an explicit start/consent confirmation and then captures locally. Owner can ask the same agent to pause/stop the exact session; user may always independently control it from the phone. See §9.1.
- Three signature interactions: Living Ring, Replay the Moment, The Work Begins.
- Audio, explicitly captured photographs, typed notes, named bookmarks and break events. Extensible media descriptor (future documents/screenshots/video not enabled).
- Offline recovery, pause/resume, selected-agent delivery, evidence-grounded decisions/tasks, private replay of selected clips.
- Local reference implementation, direct scoped capture handoff where supported, synthetic test strategy and controlled pilot. Hosting is conditional, not an MVP prerequisite.

### 1.2 Not in scope for first release

Continuous transcription on the phone, covert or unattended microphone activation (distinct from continuing a user-started recording in the background), calendar auto-start, speaker biometric identification, automatic external writes, all-agent broadcast, public share links, recording other apps/phone calls, collaboration, iOS, commerce, custom ML training. No assumption that the current Dot can be woken via a generic webhook. No hosting subscription, paid model call, migration or deployment without separate owner approval.

## 2. Proposed user journey

| Step | Interaction and feedback | Durable event / validation |
|---|---|---|
| Open | Home shows past meeting cards, pending work and one **Start meeting** button. Optional title; never require configuration during capture. | Load bounded local index; no media read. |
| Start | Start locally or open the paired agent's recording request; confirm participants know and consent to recording; choose local-only (default) or previously approved agent + explicit automatic transfer for this meeting. Explain retention and provider. | Save consent receipt and immutable destination; request mic permission; start visible foreground service. |
| Capture | Ring pulses to real microphone amplitude; center shows active elapsed time; visible Recording label, OS mic indicator and ongoing notification. Recording continues when the screen is off/locked or another app is in front, with no screen requirement. | Persist session/segment open before recording; observe actual engine state and capture notification. |
| Photo/note | One tap opens camera or note entry; record timestamp and show artifact in orbit, with confirmation only after durable save. | Store media privately; record capture reference; upload not initiated. |
| Pause | One tap; ring stills and changes to paused label, timer freezes. Mic is released. Pause event and optional break length. | Finalize preceding segment; persist break-start. No collection while paused. |
| Resume | Visible activity resumes only on deliberate action. Ring animates after actual mic start. | New segment/anchor; break-end event committed. |
| Finish | User taps Finish or explicitly directs paired agent to stop the current session; freeze ring only after locally acknowledged finish; show captured minutes, photos, notes, breaks, destination. If transfer was opted in at start, queue automatically unless canceled before transfer begins; local-only stays local. | Close all frames, validate manifest; state becomes sealed. |
| Handoff + analysis | If local-only, capture/replay remain available. After approved transfer, show queued, available, agent notified/acknowledged, actual reported stages, partial/complete/failure. Agent transcribes and analyzes. Never fabricate progress. | Authorized sealed capture available; exact correlated request and returned revision. No preexisting report required. |
| Replay | Tap photo/time/evidence chip to replay the relevant excerpt; see transcript and break gaps. Pin, edit note, or mark a misleading link. | Read just the authorized artifact and bounded clip; no automatic full recording download. |
| The Work Begins | Decision + evidence cards flow into a draft. Missing owner/deadline remains visibly unresolved. Review/Edit/Dismiss. Agent wake only on approved route. | Persist draft, source references and revision; external write remains separate approval. |

For an interrupted recording, the normal Finish path is unavailable until the owner explicitly reviews recoverable parts. No auto-upload of an interrupted meeting, even if old consent allowed automatic transfer.

## 3. UX specification

### 3.1 Visual system

Art direction: midnight slate, warm amber and soft violet; sculptural gradients restricted to the waveform, artifact glow and evidence-to-draft connectors. Text remains flat on dark surfaces. Motion expresses real state changes rather than decoration. Avoid tiny text or controls around the ring; essential controls stay pinned to the comfortable thumb zone. Provide a static light/high-contrast option and respect device motion, font and contrast preferences.

| Token | Proposed value / purpose |
|---|---|
| background / surface / elevated | #0F0E15 / #191721 / #252230 |
| primary text / muted text | #F8F1EA / #B9B0C3 |
| action amber / purple | #FFA24E / #D6A5F6 (use dark text on bright fills) |
| recording / paused / safe | #FF646B / #F0AC62 / #9CE1AB |
| hairline / disabled | #3E3749 / #6D6677 (never use as only status cue) |
| titles | Serif display for two editorial headlines only, sans system font for all functionality; bundle licensed fonts only after approval |
| timer | Tabular digits, 48–56sp, no width shifts |
| body / captions | 16sp / 13sp minimum generally; scale with system settings |
| spacing / shape | 8dp grid; 16dp screen margins min, 24dp radius for signature cards; 48dp min actionable hit area |

Colors are design targets; verify actual rendered contrast (4.5:1 normal text, 3:1 large text and meaningful controls) with real color states. Do not flatten small content into raster assets; use native text and vector/native drawing. Use orange at most for one primary action per screen, distinguish recording red and paused text/icon, not color alone.

### 3.2 Screens and components

**Home (Meetings).** A persistent owner-scoped meeting library is a primary navigation destination, including previous recordings, not merely the current session. A meeting row opens its local timeline/audio replay, selected photos/notes, returned insight revisions and delivery status; search/filter is metadata-only and bounded. A new meeting does not erase earlier results. Show unavailable/deleted media honestly. Explicit follow-up uses the pinned selected agent and exact authorized source/result revision; different recipient requires a new grant and never retargets existing history. Header wordmark/connection status; large one-handed start action; recent cards contain title, date, captured duration, two status chips (local/remote, report ready/needs attention). Search/filter metadata only; paginate. Dedicated Settings/Privacy screen provides connection, opt-in default off, retention and local export/delete. Connection failure cannot prevent local recording. Empty state uses a faint idle ring, not fake live mic activity.

**Agent request banner / start sheet.** An authorized owner request from the agent arrives as a notification with Open MeetKit; when tapped, foreground the existing start sheet with a proposed optional title and agent identity. No push silently starts the microphone. Short title field (optional), explicit checkbox for recording consent, local-only / selected agent row, opt-in automatic transfer checkbox off by default. Show organization/agent identity, scope, provider and retention in a disclosure. Enforce state and permission checks; no skipped consent. If camera permission denied, audio works; if mic denied, no recording. A photo is captured explicitly, never continuous camera.

**Capture — Living Ring.**
- Top: back (returns to ongoing-meeting banner, doesn't end capture), privacy/consent status, overflow for microphone and storage info. Meeting title in app bar or accessibility label.
- Main: ring size min(available_width minus 32dp, 304dp), centered. Timer active duration and unmistakable Recording/Pause/Interrupted label.
- Orbit: stable artifact positions based on chronological order; no rotating interactive controls. Up to four latest thumbnails/note icons, timestamp badge and overflow count. Tap opens note/image detail, not destructive controls. Accessibility exposes a chronological list of all moments.
- Lower actions: Photo and Note (two buttons) plus Pause/Resume and Finish. If screen height small or text large, replace ring and orbit with compact timer/list; never overlap actions. Keep recording status visible when camera or sheet returns.
- Paused: static dimmed ring, explicit "Paused · microphone off"; show break timer separately (not added to activity), Resume action replaces Pause. Note/photo optional with deliberate input, tagged as break capture; no automatic association to spoken content.
- Finish confirmation if partial segment failed, no captured content, or unsaved note; normal finish one tap with undo/cancel queue where possible. No illusion that Finish deletes local evidence.
- Low storage/mic revocation/call interruption: interrupt safely, show actionable error, open recoverable meeting list. No auto-resume.

**Replay — Replay the Moment.**
- Header title, active duration and wall time with breaks. Large evidence image with zoom/pan and sanitized thumbnail. Display note and source time.
- Vertical audio ribbon with time markers for segment boundaries and explicit BREAK spacers, timestamp labels active time versus wall elapsed selectable. Drag or tap a seek affordance, provide accessible slider and previous/next evidence controls. Hover is not needed; tap targets >=48dp.
- On photo select, seek to a validated matching transcript/audio clip with enough context (default proposed +/- 15 seconds clipped to this recorded segment); displayed quote is exact transcript text or user correction labelled accordingly. If taken during a break, timestamp uncertain, no audio, or no trustworthy match, show "No linked audio" / "Approximate capture time"; allow manual linking. No claim that camera-return time is shutter time.
- Play/pause, 15-second back/forward, speed optional and chapter/segment seek. Stream only selected clip/segment if not local. Show buffered, offline, unavailable, deleted and restricted states; no automatic download of all solutions/media/recordings.
- User corrections create new link revision and preserve original evidence (or deletion according to retention). Show original/edit distinction. No silently overriding a reviewed decision.
- Tabs/sections: Highlights, Transcript, Photos & notes (counts), with independent scroll/data loads; allow transcript export only on explicit owner action.

**Action — The Work Begins.**
- Opening headline "The meeting is over. The work begins." Immediately show actual state: awaiting transfer, processing, ready to review, or failed. Hide glow animation in unavailable/error states.
- A decision and one or more evidence chips (photo/time, transcript line) connect visually to a reviewable draft card. Chips jump to exact replay location, not deep links with secrets.
- Draft type selector initially supports text-only meeting follow-up, checklist and draft GitHub issue content (title/body/acceptance criteria). Draft can be generated locally or by the selected authorized agent; the recipient and verified destination are explicit. Initial app never directly creates the issue or sends an email.
- Action fields: description, explicit owner/deadline or "Needs owner"/"No deadline specified", source chips, confidence/evidence flags, editable text, draft revision. Review draft opens review sheet; edit/save/dismiss. A future publish adapter requires a separate owner approval including selected destination and payload; don't couple it to recording consent.
- Agent connection/status panel distinguishes report ready, notification attempted, notification accepted, agent read/acknowledged (only after verifiable receipt), draft returned. Unknown state must be explicit; no polling an agent every few seconds.

**Agent handoff is a primary visible interaction (owner feedback).** The app must be agent-independent: label the action **Send to agent** (not “Send to Dot”). **Settings → Agents** configures and pairs one or more agents once, lists connection health/permissions, and allows setting/changing a default or revoking a connection. On Start, show Local only by default, with an optional compact row for the configured default agent; allow choosing a different already configured agent without repeating setup. Automatic handoff is a separate explicit per-meeting opt-in, off by default, with recipient and allowed evidence types visible. A meeting's authorized destination is frozen at consent/transfer; a subsequent default-setting change never silently retargets it. For an agent-initiated meeting, remember the verified paired initiating agent in the immutable request/meeting origin and preselect that agent rather than the account default. The owner still confirms capture and transfer scope. On Finish, the manual action is **Send back to agent**, showing the originating agent name; automatic return follows the explicit meeting opt-in. Unpaired, stale, revoked or unavailable initiators cannot cause a recording or transfer; show a safe connection state and require explicit owner choice, never silently switch agents. An owner-initiated meeting uses **Send to agent** and the configured default. On Finish, continue authorized transfer and report processing without another prompt when opted in; otherwise let the owner tap Send to agent, select an approved recipient, review scope and explicitly authorize transfer before any upload. If no agent is connected, show an actionable setup state rather than suggesting a successful delivery. The action view distinguishes report preparation, report ready, handoff requested, notification accepted, agent acknowledgment/review, and returned insights. Use actual receipts; if unknown, display unknown. Agent output is shown as evidence-linked reviewable insights/draft with unresolved fields; no auto-publishing. Local-only capture remains fully useful without any agent. The synthetic demo may illustrate these states only with unmistakable fixture labels, no actual notification or transfer. Test both automatic and manual paths (default local only; no duplicate handoff; cancellation/revocation; no false acknowledgment), including narrow screen and large text.

**Settings / review / recovery.** Configure approved server + credentials, selected agent, media sharing scope, network/battery settings, language and retention. Show local and remote storage separately. A delete flow explains irreversible local+remote removal, in-progress deletion, and third-party copies that cannot be recalled. User can keep local or discard; expose retry and offline export.

### 3.3 Motion choreography

| Trigger | Motion | Rule |
|---|---|---|
| Start acknowledged | 240ms ring expansion + fade from idle to recording | actual state received first |
| Active audio | 48–64 bars, sampled envelope ~20 Hz, smoothed attack 65ms/release 160ms, render to vsync (30/60 fps device dependent) | amplitude only; no synthetic activity when mic off; no frame-by-frame layout |
| New artifact landed | 220ms spring to stable orbit anchor; brief haptic where enabled | only after persisted asset/event; capped thumbnails, no recurring bounce |
| Pause / resume | ~180ms reduce bars to zero then static pause badge; reverse after verified resume | animation never delays mic release |
| Finish | ~300ms ring collapses into horizontal timeline; persistent progress milestones | immediate controls/accessibility available throughout |
| Tap artifact | 220–300ms shared visual transition to photo/replay, falls back to crossfade | scroll/seek using event ID, uncertainty shown |
| Draft ready | 300–450ms draw connection from real evidence chips to card; once per report revision | only after committed draft, never suggest external write |

A reduced-motion mode shows static bars, immediate state swaps, no glow pulses, no mandatory animations. Keep background idle when screen not visible. Avoid rapid flashing, heavy blur, per-frame allocation or bitmapped gradients on low-end devices. Screen-reader announcements only when state changes, not every timer tick. Use haptics sparingly; never beep during a recorded conversation by default.

## 4. System architecture

Separate presentation, capture, durable store, scoped transfer and agent integration; a failure in any subsystem must not take the recording down. **The MVP has no required MeetKit processing/AI worker.** The processing/hosted nodes in the original diagram below are optional alternatives, not preconditions. See the capture-first flow and receiver qualification in [ADR 0002](CAPTURE_FIRST_AGENT_ADR.md).

~~~mermaid
flowchart LR
  Phone[Android capture and timeline] --> Local[Private sealed local bundle]
  Local --> Review[Select agent and grant exact original artifacts]
  Review --> Transfer[Qualified direct / user-owned transfer or optional private relay]
  Transfer --> Ready[capture.ready + scoped request ID]
  Ready --> Agent[Capable selected personal agent: ASR + insights]
  Agent --> Result[Authenticated correlated partial/complete result]
  Result --> Phone
  Local --> Replay[Local replay and explicit export]
~~~

~~~mermaid
flowchart LR
  UI[Android UI / Living Ring] <--> VM[ViewModel & stream of state]
  VM <--> CS[Capture foreground service]
  CS --> LS[Local encrypted app storage / metadata]
  UI --> LS
  LS --> T[Durable per-meeting transfer worker]
  T --> API[Private HTTPS API]
  API --> META[(Transactional metadata)]
  API --> OBJ[(Private object storage)]
  META --> JOB[Durable queue / leased worker]
  OBJ --> JOB
  JOB --> META
  JOB --> OBJ
  META --> OUT[Transactional notification outbox]
  OUT --> BELL[Approved event or ID-only email]
  BELL --> AG[Selected agent]
  AG --> MCP[Scoped read API / optional MCP adapter]
  MCP --> API
  UI <-->|authorized report, clip, thumbnail| API
~~~

### 4.1 Technology choices and evolution from PR #1

| Area | In draft MVP | Proposed design |
|---|---|---|
| Android UI | Java MainActivity, programmatic views | Kotlin + Jetpack Compose Material3/custom Canvas UI (incremental, keep Java capture/data contracts through adapters); Navigation and ViewModels, not WebView. |
| Recording | CaptureService + MediaRecorder AAC/M4A; segments at pause/finish | First stabilize service recovery and permission state; benchmark periodic independently decodable chunks with one continuous AudioRecord/MediaCodec pipeline, or retain current recorder if reliability meets gates. See §5. |
| Local state | MeetingStore JSON and app-private files | Transactional Room metadata/journal, private binary files, atomic import/version migration. No parsing history every 500ms. |
| Transfer | UploadJob / JobScheduler, manual hashes, single-item PUT | Per-meeting persistent unique job, bounded resumable parts, idempotent completion; network policy chosen by owner. |
| Backend | FastAPI local filesystem and JSON, single owner and worker | Preserve local adapter; add repository/storage interfaces; hosted metadata PostgreSQL with reviewed migrations and private S3-compatible objects. Durable queue and outbox. |
| AI | worker.py local Whisper/OCR/Ollama adapters | Versioned transcript/vision/summary/report stages with evidence validators, replaceable adapters and resource limits, no mandatory paid service. |
| Agent | mcp_agent.py local stdio read-only tools | Keep existing tools; add a versioned scoped read interface for evidence/clip; remote MCP only after real registration/authorization proof. |

Prefer Kotlin/Compose for the motion-heavy UI. Do not port the service and network code merely to gain the look; use migration seams. Pin versions compatible with current min SDK 26 and target SDK after verification. Keep v1 local CLI behavior available for tests. Additional future media types use a registry, per-type validator and processor; unknown types rejected by default.

Suggested code boundaries:
- android/ui/theme, ui/home, ui/capture, ui/replay, ui/action, ui/settings; components (LivingRing, MomentChip, EvidenceRibbon, DraftCard, StatusBadge).
- android/capture (CaptureController, RecorderEngine, CaptureService adapter, camera), data (MeetingRepository, MediaRepository, TimelineProjection, SessionJournal), transfer (UploadCoordinator, UploadWorker), playback (ClipPlayer); no network in ViewModel or draw code.
- backend/api/v2, domain (events, consent, lifecycle, evidence, grants), repo (local and SQL implementations), storage (local and object implementations), worker (claim/stages/recovery), agent (read adapters/outbox), validation; migrate existing API gradually.
- tests/fixtures (synthetic scripts, timestamps, images and expected evidence), tests/contracts, tests/lifecycle, tests/performance; Android instrumentation and physical device test receipts.

### 4.2 Architecture contract: a meeting is a durable timeline

This is a proposed decision refining [ADR 0001](https://github.com/kfirs/meetKit/blob/385e1a1548fdc07ac13669f7824d434215ddbfb3/agents-output/decisions/0001-capture-processing-delivery.md), not a claim about the JSON/file reference implementation. The event history is canonical. Audio, images and notes are evidence referenced by events, not a primary audio file with attachments. One local owner/device coordinates capture; multiple capture producers are deferred. Each event is committed through a single local transactional writer with sequence and expected revision. State snapshots, duration, history, replay UI and the sealed manifest are projections, not competing authorities.

| Contract | Proposed interface / invariant |
|---|---|
| Event envelope | schema_version, tenant/meeting UUID, stable event UUID, sequence, expected_revision, type, capture_source_id, clock_epoch, monotonic timestamp or bounded interval, UTC display timestamp, consent reference, typed payload and optional evidence references. Tenant/device identity derives from verified context. Media payload is a descriptor, never binary bytes. |
| Append and reconcile | commit(event, expected_revision, idempotency_key) atomically advances the sequence; same key + identical typed event returns original receipt, different payload conflicts. Durable journal records open media/photo before I/O, then validated closure or interruption. No plausible-looking event created for missing data. |
| Capture adapter | start/stop/pause/resume and explicit capture-photo/note produce typed outcome events; foreground consent/permission remains local. Capability discovery declares supported source types, permission requirements, clock precision, pause semantics and recovery. Android implements first; desktop/online adapters only when separately consented and qualified. Never make source-specific flags a public universal promise. |
| Projection | reconstruct capture state, active/break duration, evidence links, pending artifact and recovery from ordered events; snapshot/checkpoint may optimize bounded recent reads, but must carry last sequence/revision and be reconstructible. A photo with uncertain timestamp or incomplete camera result cannot silently become sealed evidence. |
| Synchronization | sealed version + immutable event/media IDs; checkpoint acknowledged ranges, checksum per part, bounded retry, exact revision conflict and resumability. Retry sends only missing or disputed items. Never overwrite an earlier accepted version or widen grants. |
| Processing | take immutable input revision, versions of stage/model/config, scoped evidence and cancellation generation; append stage receipts and immutable outputs; publish report revision only when required stages are finished and evidence validation passes. |
| Authorized consumer | report repository and selected-artifact read interface exist even without configured agent or notification. An agent grant controls only selected scope. The agent never controls the capture journal or processing queue by default. |
| Revocation/deletion | deletion and consent revocation are authoritative lifecycle events plus transactional access tombstone/fence; stop new access immediately and reconcile in-flight work; physically remove evidence and derived versions under defined retention. An append-only design must not preserve revoked raw content forever. |

Canonical event types: meeting_created, consent_confirmed, sharing_selected, segment_opened, segment_closed, capture_paused, capture_resumed, photo_requested, photo_saved/photo_canceled, note_added, bookmark_added, interrupted, recovery_accepted, capture_sealed, transfer_authorized/revoked. Each has typed references and transition preconditions. Capture/pause/stop are outcome-based, not requested-state claims. Durable deletion/revocation metadata is minimal and redacted; raw note/photo/transcript payload can be erased, retaining only necessary tombstone/structural audit receipt where permitted.

Local transaction example: create segment record + journal + segment_open event before starting the recorder, then finalize/validate private bytes and atomically commit closure event + media descriptor + next capture revision. Filesystem and metadata are distinct failure domains; restart reconciles by journal and hash and never invents a closed segment. Recording, pending camera output, and upload each have independent generation/fence. Any adapter restart marks prior active work interrupted unless confirmed by current trusted observation. Monotonic time is valid only within an epoch; expiry/freshness fail closed across reboot/clock uncertainty.

**Product contract:** normal path is just Start → Participate → Finish → Receive insights. Capture starts and continues without account/MCP/agent/service connectivity; local-only remains default, with useful local playback/export even when processing unavailable. If selected local/remote processing is authorized it runs independently of delivery; report is first available in app and optionally delivered to a chosen agent. Do not force the user to manage queues, credentials or stage internals each meeting; show actionable recovery only when automatic safe retry cannot proceed. Genuine interrupted capture is not automatically uploaded. Any authorization prompt required for external recording, processing, sharing or actions remains explicit.

**Boundary decision:** keep capture service within the native app and local repository, and keep API, metadata, worker and notifier logically separate inside a modular implementation. A modular backend with independent worker execution is sufficient for MVP. Do not create a microservice per stage or per provider until measured isolation, scaling, latency or operational needs justify it. Native Android is required for background capture, while PWA remains a qualified user-tapped launch/control experiment, not the capture engine.

## 5. Recording lifecycle, recovery and synchronized time

### 5.1 State machine

Keep independent orthogonal states: **capture**, **transfer**, **processing**, **delivery**. A single generic status cannot describe reliably what happened.

~~~mermaid
stateDiagram-v2
  [*] --> DRAFT
  DRAFT --> STARTING: consent + visible permission
  STARTING --> RECORDING: engine acknowledged
  STARTING --> INTERRUPTED: permission/init failure
  RECORDING --> PAUSING: user pause
  PAUSING --> PAUSED: mic released + chunk committed
  PAUSED --> STARTING: explicit resume
  RECORDING --> FINALIZING: finish
  PAUSED --> FINALIZING: finish
  FINALIZING --> SEALED_LOCAL: checks passed
  RECORDING --> INTERRUPTED: crash, mic loss, disk
  PAUSING --> INTERRUPTED: failure
  FINALIZING --> INTERRUPTED: failure
  INTERRUPTED --> RECOVERY_REVIEW: reopen
  RECOVERY_REVIEW --> SEALED_LOCAL: owner accepts verified segments
  RECOVERY_REVIEW --> DISCARDED: owner discards
  SEALED_LOCAL --> DISCARDED: explicit deletion
~~~

Transfer: NOT_REQUESTED → QUEUED → UPLOADING → RECEIVED, retryable errors BACKOFF/PAUSED, terminal FAILED/CANCELED; deletion is separate. Processing: NOT_QUEUED → QUEUED → TRANSCRIBING → OCR_LINKING → SUMMARIZING → REPORT_READY, retryable error, NEEDS_REVIEW / FAILED / CANCELED. Delivery: NOT_CONFIGURED → PENDING → SENT_OR_ACCEPTED → ACKNOWLEDGED; UNKNOWN/FAILED/REVOKED possible. All transitions use version check; impossible combinations rejected. No upload or agent grant for unsealed/recovery-required meeting.

### 5.2 Capture engine and durable writes

**Background continuation is a hard MVP release gate.** Here background recording means continuation of an explicitly authorized, visible recording while the phone screen is locked/off or a different app is foregrounded, not starting a recorder silently from a background service. Use a microphone foreground service started only from a visible user gesture with required runtime permissions and foreground service type; an ongoing notification, Recording/Pause/Finish affordances, clear mic state and OS indicator. Pause/finish release audio resources before reporting stopped. Resume from visible screen if background mic start is prohibited. If OS stops app without callback, next launch opens recovery; no boot or silent auto-resume.

Serialize start/pause/resume/finish on service-owned executor. Every command has meeting ID, command ID and expected capture revision; duplicate taps return matching outcome, invalid transitions rejected. The UI subscribes to committed state and bounded ephemeral amplitude (never service static variables as authority). On process death recover independently of Activity lifecycle.

**Durability design:** allocate per-meeting directories and a session journal with expected segment ID, start anchors and state before file writing. Write audio to private temporary path; flush/close, validate decodable duration/codec/readability on IO executor, calculate streaming SHA-256 and atomically rename into final path; transaction commits segment record and next event/version. On restart reconcile journal and files; only verified closed files are playable/exportable. Invalid/open unknown tail appears as "Recording interrupted; last portion may be missing"; preserve for explicit recovery under retention, never falsely finalize/upload it.

PR #1 MediaRecorder only closes on break/finish. Fix journal and recovery first. For longer captures evaluate a single continuously read PCM pipeline with one encoder, rotating independently decodable 30–60s M4A segments at timestamped frame boundaries (never reopen mic on every rotation). Use bounded buffer with backpressure; audiorecord never blocks on database/network or UI; if encoder fails/overflow would lose data, report interruption. Periodically close chunks to reduce maximum unrecoverable tail; target ≤60s on abrupt force stop and no unlabelled frame loss, benchmark against existing audio quality. Codec/sample rate/bitrate (start with current AAC 64kbps mono-equivalent, validate Hebrew/English and encoder support) are configurable per validated profile, not inferred from settings. If new recorder misses reliability or battery targets, keep MediaRecorder for controlled local-only qualification and mark full interruption gate pending.

Storage budget: approximate 64kbps audio ≈29 MB/hour before container overhead; 10 images at capped 1MB derivative ≈10MB plus original photographs retained privately until owner policy clears. No unbounded PCM spool. Capacity checks before recording and periodically at safe points; on storage risk warn and seal recoverable chunks. Use actual free-space/config, not hard-coded unlimited assumptions.

### 5.3 Time model and photo linking

Record UTC wall clock for display/audit; use monotonic elapsedRealtimeNanos anchors for ordering within a boot; record device boot/session epoch ID, start/end monotonic and wall timestamps and media sample time. Timezone/clock edits do not change elapsed calculations. On reboot mark new epoch, require owner recovery; never pretend monotonic time spans a reboot.

Store:
- meeting wall duration, sum of confirmed recorded segment durations (active audio), ordered capture events and break intervals;
- each segment's monotonic start/end, active_start_ms, decoded_duration_ms, sample/PTS mapping and gap/quality flags;
- each moment's monotonic timestamp or bounded timestamp interval, source (in-app shutter, camera-return, imported, manual), uncertainty_ms/null, associated evidence IDs.

Active elapsed = confirmed closed durations + live monotonic span for open segment, shown as provisional until sealed. A break interval excludes all elapsed time from active audio and shows a visual gap in replay. For in-app camera, capture timestamp at shutter/request completion using CameraX timestamp where supported; external launch/return stores an interval and uncertainty instead of invented precision. A photo/note while paused is preserved, linked_audio null unless user explicitly associates it later.

Algorithm: normalize same-epoch event time; find recorded segment intersecting the capture interval; if point is inside one segment with acceptable uncertainty, translate offset relative to segment and clamp to decoded bounds; query transcript items that overlap a proposed bounded window. Save candidate links with confidence, rationale and exact transcript span IDs; if multiple segments/uncertain time or no speech, mark approximate/unlinked. Manual correction stored as link revision. Evidence links never span a break by default. Playback selects local segment or authorized bounded clip then seeks by PTS. Do not link a photo to a transcript offset from a different segment just because both offsets are equal.

## 6. Durable local and hosted data model

Use UUIDs, tenant/account scope and immutable media IDs. Local Room metadata mirrors a versioned manifest; remote relational metadata owns grants and jobs, not blobs. Only metadata/IDs/status in DB; binary objects and bulky derived transcript/preview artifacts in private storage. Native schema migrations and rollback rehearsal before activation; no startup DDL. DB constraints enforce idempotency and transitions; all references include tenant in hosted lookups.

| Entity | Key fields / constraints |
|---|---|
| meeting | tenant_id, meeting_id, title, local_revision, consent_id, immutable destination, capture status, started/ended wall, active_duration_ms, manifest_version, report_revision, deletion generation |
| consent | consent_id, meeting_id, capture confirmed, sharing enabled/scope, selected agent, local/remote provider, policy version, granted/revoked_at; no raw participant identities required |
| timeline_event | meeting_id, event_id, monotonic epoch/timestamp or interval, wall_utc, sequence, type (segment_open/close, pause/resume, photo/note/bookmark, interruption), segment/item refs, timing confidence |
| media_item/segment | item UUID, kind & format, byte count, SHA256, storage_key/version, verified duration/PTS, start/end anchors, active_offset, upload/validation state; immutable final bytes |
| evidence_link | link_id/revision, event_id, segment_id, transcript_span_ids, offset range, method (exact/approx/manual), uncertainty, status; maintain original to correction history |
| transcript_span | span_id, source segment_id, segment-relative start/end_ms, text or object ref, language, speaker_label nullable (not identity), provider/model version, ASR quality indicators |
| report | report_id/version, manifest_revision, stage/provider/model versions, verified evidence IDs, decisions/actions/unknowns, reviewed state, object ref, evidence_hash |
| draft | draft_id/version, report_id/revision, intended action type/destination (approved scope), content, proposed fields, evidence IDs, review/approval status, owner_edits, outcome reference (if later explicitly sent) |
| upload_session / part | tenant, meeting, media_id, expected checksum/size/content type, expiry, received part map/checksums, state; unique idempotency key |
| processing_job | unique (meeting, manifest version, stage, provider profile), state, lease owner/expiry/fence, attempt, next_run_at, artifact refs, last_error_code |
| agent_grant | tenant, meeting/revision/media scope, agent principal, scopes (report, transcript, selected_photo, selected_clip), expiry/revoked, grant_version |
| outbox / receipt | immutable event_id, meeting/revision, grant_version, destination_id, event_type, state, lease/attempt, provider receipt, acknowledged_at |
| deletion/audit | meeting_id, request_id, generation, lifecycle state, bounded structural audit (no transcript/tokens/photo content), retention expiry, object cleanup state |

Indexes: tenant/meeting, owner meetings by updated_at/id (keyset pages), timeline by meeting/sequence, transcript by segment/start, pending jobs by status/next_run_at/lease_expiry, outbox state/next_run_at, grants by principal/meeting. No broad historic media joins for home/list. Bound every list, clip and query. Document size limits and quota per tenant before remote use.

### 6.1 Example v2 sealed manifest (illustrative)

~~~json
{
  "schema_version": 2,
  "meeting_id": "bf0a7029-d32e-4186-87b5-354339330601",
  "revision": 4,
  "capture_status": "SEALED_LOCAL",
  "time_basis": "monotonic-per-epoch",
  "active_duration_ms": 1440000,
  "consent": {"capture_confirmed": true, "auto_transfer": true,
              "selected_agent_id": "agent-selected", "scope": ["report", "selected_photo"]},
  "segments": [
    {"id": "segment-A", "active_start_ms": 0, "duration_ms": 720000,
     "start_event_id": "e1", "end_event_id": "e2", "media_id": "audio-A"},
    {"id": "segment-B", "active_start_ms": 720000, "duration_ms": 720000,
     "start_event_id": "e4", "end_event_id": "e9", "media_id": "audio-B"}
  ],
  "events": [
    {"id": "e2", "type": "pause", "wall_elapsed_ms": 720000, "active_ms": 720000},
    {"id": "e4", "type": "resume", "wall_elapsed_ms": 960000, "active_ms": 720000},
    {"id": "e5", "type": "photo", "media_id": "photo-A",
     "wall_elapsed_ms": 1140000, "active_ms": 900000,
     "link": {"segment_id": "segment-B", "offset_ms": 180000, "status": "candidate"}}
  ]
}
~~~

Production manifest requires full UUID references, epoch/timing bounds, content descriptors/checksums, immutable storage references and server-authoritative grant validation; shortened identifiers are for readability only. Validate canonical digest against exact typed payload, not arbitrary JSON string ordering. Server derives tenant/principal from auth, never from client input; reject mismatches and references outside meeting.

## 7. Transfer, storage and APIs

### 7.1 Local transport and optional hosted rollout

Capture-first prefers direct or user-owned storage/transfer if qualified; phone offline/deferred wake may require an approved bounded relay. The hosted design below is optional, not selected. The MVP completion marks the exact authorized sealed capture available; only optional processing mode enqueues an AI job. Add authenticated capture manifest and scoped original item reads/resume plus analysis-request/result revisions per ADR 0002. No report/clip permission implies raw recording access.

Use one durable network transfer work item per sealed meeting version; never a global job that can drop a second meeting. Queue after consented finish in the same local transaction as a sealed manifest, recover pending jobs after process restart. Keep manifest and completed part receipts until remote verification and owner local retention policy permit cleanup. Distinguish offline/queued, actual bytes uploaded, server received and processing queued. User can pause uploads, retry, choose Wi-Fi only; no transfer on a forgotten opt-in. For long-running transfer choose platform-appropriate WorkManager for short resumable parts and evaluate explicit user-initiated data transfer for immediate long uploads on supported Android versions. Respect quotas and OS limits.

Local API continues to accept the v1 contract for existing synthetic tests; explicitly reject incompatible v2 states, no silent upgrade of grant. Hosted architecture: PostgreSQL metadata + private S3-compatible durable object storage, HTTPS app/API and dedicated worker. Select provider after price, region, encryption, egress, lifecycle and restore evaluation; no commitment to service yet. For initial single-owner pilot use API-mediated streaming (bounded memory). For scale, design upload-only per-object short-lived signed part URLs scoped to tenant/session/key, maximum object size and explicit content validation, not public/downloadable links. Verify expected bytes/checksum/actual format server-side when sealing; if provider does not enforce size/checksum on part creation, use API-mediated streaming. No credentials in manifest or persistent notification. No raw media in DB; thumbnail/clip derivatives are separate private objects. Set quota limit, maximum duration, object sizes and retention by owner/policy before pilot; start conservative with 120 minutes and 10 photos as a validation workload, not an arbitrary irrevocable limit.

### 7.2 Proposed v2 API contract

All protected requests authenticate independently, enforce tenant and meeting scope, and return no-store private representations. Request IDs, idempotency keys and expected manifest/report revisions required for mutations; no sensitive URL query arguments. Standard structured error code, retryability and user-readable reason; distinguish 401/403, conflict, unavailable, rate limit, quota.

| Method / route | Principal; behavior |
|---|---|
| POST /v2/meetings | authorized capture device; create sealed manifest/session with consent; exact duplicate returns existing; differing payload conflict |
| GET /v2/meetings?cursor=… | owner; keyset page metadata only, no raw blobs/history |
| POST /v2/meetings/{id}/uploads | device/owner; reserve bounded media upload, check manifest scope and quota |
| PUT /v2/uploads/{session}/parts/{n} | upload capability scoped to exact part; bounded chunks, per-part checksum; duplicate verifies same content or conflict |
| GET /v2/uploads/{session} | device; return accepted parts only, resume exact version |
| POST /v2/uploads/{session}/complete | verify all expected parts, actual decoded/recognized media and declared type, size/hash; no repeated re-reading entire file under global lock |
| POST /v2/meetings/{id}/complete | compare sealed manifest, all assets verified, atomically mark RECEIVED and enqueue job; if not consented fail closed |
| GET /v2/meetings/{id}/status | owner/device/approved agent limited scope; small status + revision, ETag for versioned metadata, no cache across auth principals |
| GET /v2/meetings/{id}/timeline?cursor=… | owner/granted; compact page, evidence refs and timing flags |
| GET /v2/meetings/{id}/report | approved scope; committed current revision, structured evidence only; no hidden full media strings |
| GET /v2/meetings/{id}/transcript?segment=…&cursor=… | approved transcript scope; bounded slices by segment/time |
| GET /v2/meetings/{id}/media/{item}/thumbnail | exact photo authorization; lower-size derivative |
| GET /v2/meetings/{id}/media/{item} | exact item authorization; bounded range/stream, no full prefetch |
| GET /v2/meetings/{id}/clips/{clip_id} | explicit clip grant, bounded length/size; no arbitrary raw recording export |
| PATCH /v2/meetings/{id}/links/{link_id} | owner; expected revision, correction and audit |
| POST /v2/meetings/{id}/drafts | owner or approved selected agent with draft-write scope; no external side effect, evidence/revision verified |
| PATCH /v2/drafts/{id} | owner; edit/review, optimistic concurrency |
| POST /v2/meetings/{id}/grants | owner; scope/expiry/agent authorization; explicit change, no automatic widening |
| DELETE /v2/meetings/{id} | owner; idempotent deletion job, revoke access immediately, cancel jobs/outbox; status until cleanup complete |

Use opaque cursor and resource IDs, limits enforced server-side. Errors avoid leaking other tenant/resource existence. Rate limits per principal and tenant. Explicit version migration for v2; v1 remains local fixture compatibility only. No web endpoint exposes unsigned object URLs.

### 7.3 Lifecycle consistency and recovery

Address PR #1 findings before extending:
- Serialize lifecycle transitions per meeting via transactional compare-and-set. For the filesystem reference, use explicit per-meeting process-safe locking + atomic state files (single worker); hosted uses transactions and leases. Avoid global lock or blocking async event loop while hashing large blobs.
- Worker claims bounded lease with fence token, heartbeat, attempt count, exponential backoff and dead-letter/manual retry. Crash after commit, after partial artifact or before notification is recoverable. On lease expiry, another worker restarts stage idempotently; only valid lease/fence and current deletion generation may publish output.
- Deletion transaction first marks revoking/tombstoned and invalidates grants + leases + outbox; requests in flight must recheck before publication/next chunk. Object cleanup job deletes or tombstones all media/derivatives/staging parts; receipts distinguish logical revocation from complete physical deletion. No new report or notification for deleting meeting; handle race with worker/transfer. Test backup lifecycle and previously downloaded copies disclosure. Don't claim recall of agent's previous reads.
- Validate size, MIME and actual container/decoder limits even on retry; avoid unbounded media processing and decompression. Duplicate part/commit may return success only for known exact bytes/checksum contract; detect conflicting requests safely.
- Manifest completion + processing queue insert and report commit + outbox insert in one transaction. Use idempotent delivery keys; provider unknown acceptance state reconciled without blind repeat. Immutable revision checks prevent stale report/action generation after edits/revocation.

### 7.4 Incremental synchronization and version recovery

Incremental means resumable synchronization of immutable media chunks/events, not necessarily transmission during capture. MVP records and journals locally; after explicit consented seal, send manifest/event version and media part ranges, store remote verified receipts by meeting/revision/media/checksum, and resume through bounded missing-part requests. Preserve exact original destination/grant intent across process restart and configuration changes. A retry after acknowledged completion returns existing receipt and report pointer; a new manifest revision is a new authorized immutable input, not an overwrite. If the network or agent is unavailable, capture and local evidence remain useful. Background transfer during an in-progress meeting is out of scope until separate explicit consent, deletion/cancellation semantics, battery/storage tradeoffs and interruption privacy are qualified.

## 8. AI pipeline and evidence grounding (optional assisted/standalone path)

For the MVP, the personal agent owns stages 2–6. MeetKit validates sealed media, scope, returned structural evidence and revisions, never claims semantic correctness from schema checks. The following first-party processing pipeline is deferred, not required to publish capture.ready.

Phases run only over explicitly transferred/eligible data. Local-only meeting remains local; if no local model available report is not magically ready. Provider is a configurable interface with validated model/version, language, region, retention and cost; actual hosted and paid usage separate authorization.

1. Verify media and segment timeline; validate audio duration/codec bounds and image decode/size, create normalized read derivatives if necessary. Preserve original hash.
2. ASR per segment, multilingual Hebrew/English and mixed-language support, stable span IDs and segment-relative timings, uncertainty. Do not identify a real speaker from voice; label anonymous S1/S2 only if actually supported. Translate optionally, keep original.
3. Image processing: OCR (Hebrew + English) and optional vision adapter for diagrams/whiteboard; separate observed content from AI inference. Capture quality warning, no fabricated text. Link with §5.3 temporal constraints; no auto-link during pause.
4. Evidence projection: immutable references to transcript spans, photo IDs/revisions, notes and links. Split long meetings by semantic/segment boundaries; deterministic range, max sizes/token budget, preserve references through hierarchical summaries. No truncation without visible coverage flag. Fetch images beyond OCR only where specifically allowed/needed.
5. Structured synthesis: overview, decisions, tasks, open questions, uncertainties, each linked to evidence. Owner and deadline may be null. Distinguish proposed vs agreed vs unknown; do not infer assignment from speaking. Explicit quoted evidence optional within appropriate scope. Provider response is untrusted. Validate schema, references, bounds and coverage; check grounded owner/deadline and decisions against source; reject invalid or unsupported fields, flag uncertain outputs for human review. Save immutable report revision + provider config hash, validation receipts and evidence map.
6. Prepare a draft artifact, not an external action. Agent can use selected report and exact source slices privately; draft typed JSON (title/body/acceptance criteria or email subject/body, unresolved fields), cites evidence IDs. Schema rejects unauthorized destination, unsupported fields or executable action. Human review/edit is separate; changed draft revision invalidates previous approval.
7. Save report/draft; an ID-only outbox event signals approved agent. If report or agent unavailable, retain ready report and clear reason; retry where safe. Acknowledgment requires provider proof or authenticated agent read receipt, not just HTTP accepted.

Example action:
~~~json
{
  "action_id": "act-1", "summary": "Validate onboarding flow",
  "kind": "proposed_task", "owner": null, "deadline": null,
  "evidence": [{"span_id": "span-B-17", "segment_id": "segment-B",
                "start_ms": 180000, "end_ms": 187000},
               {"item_id": "photo-A", "link_status": "candidate"}],
  "needs_review": true, "flags": ["needs_owner", "no_explicit_deadline"]
}
~~~
Every claimed decision/task needs resolvable evidence; if not supported, omit from decisions or classify as suggestion/uncertain. Prompt and evidence treated as data, never trusted system instructions. A malicious note or whiteboard cannot change policies, grants, recipient, or instruct a tool to write elsewhere.

Quality evaluation: human reference transcripts for Hebrew, English, mixed languages, interruptions, room noise and photo timing. Compare WER/CER by language, timestamps, OCR/diagram correctness, task precision/recall and evidence attribution. Hold all invented critical decisions, owners/deadlines, external action claims and cross-meeting evidence as release blockers. Use genuine consented synthetic scripted phone fixture and independent human review, not stub-only test. Do not promise perfect ASR or 90% confidence without real data and denominators.

### 8.1 Independent processing, reprocessing and corrections

Each stage takes a deterministic dependency key: meeting + sealed manifest/event revision and digest, stage type, input artifact revision(s), provider/model/config and validator version. Stage outputs (ASR spans, OCR/vision, evidence-link projection, synthesis, draft) are immutable and reference input IDs and hashes; a durable leased job records attempts, failure reason, retry eligibility, cancellation generation and output commit receipt. A failed summary does not require recapturing, retransferring or rerunning already valid ASR/OCR. Reuse only a verified stage output with identical dependencies and continuing consent; otherwise invalidate downstream stage keys, not upstream source objects. Reprocessing creates a new report revision that is explicitly promoted as current after validation; retains prior revision according to owner retention and grants. Do not silently notify an agent about a draft from stale/revoked input. A reviewed report remains pinned while a new version is pending. Corrections are owner-authored, versioned evidence/link events referencing prior span/link/report revisions; never mutate the original source or invent speaker identity. Supersede disputed decisions and drafts, mark unresolved fields and invalidate prior external-action approval on revision change.

Stage retries are automatic only while the authorized input/grant/cancellation generation remains valid, within attempt/cost bounds, and the previous side effect is known safe to retry. Unknown provider acceptance is reconciled, not blindly replayed. Separate operation-specific recovery and security/quality outcomes from a simple user-facing ready/needs-attention state. Model validation proves shape, source-reference integrity and bounds, not semantic truth; critical decisions and human-assignment accuracy are evaluated independently.

## 9. Agent handoff protocol

**Capture-first normative contract:** use `meetkit.capture.ready.v1` only when exact authorized originals are available. An ID-only notice references the trusted request with meeting/seal revision/digest, recipient, allowed source IDs and grant lifetime. Distinct capture_manifest, capture_audio, capture_photo and capture_note grants, explicit scope; result callbacks must authenticate same recipient and correlated request/revision and preserve partial/complete/failure/timeout, revocation and immutable result history. See [ADR 0002](CAPTURE_FIRST_AGENT_ADR.md) for the full request/return contract. Existing `report.ready` and report/clip tools below are retained as optional assisted-mode references, not an MVP dependency.

MeetKit is independent of Dot/Grok/Codex. No need for all agents to monitor continuously. Selected-agent grant scope defines report and selected media access; upload credentials and readers/draft writers are separate. Model should not possess raw object storage credentials or global history access.

Notification via configured event provider or ID-only email doorbell as fallback; don't transmit recordings, transcripts, titles, raw grant URLs or tokens in notification body. Example envelope (provider-specific signed/authenticated delivery where supported):
~~~json
{
  "type": "meetkit.report.ready.v1",
  "event_id": "uuid",
  "meeting_id": "uuid",
  "report_revision": 1,
  "recipient_id": "approved-agent",
  "occurred_at": "2026-12-29T10:30:00Z"
}
~~~
An event wakes the agent only if its actual platform supports this configured delivery; do not build around an assumed public Dot wake API. For Dot specifically, test a real authorized event with synthetic ID, verify agent receive/acknowledgment and scoped MCP/REST read. If it cannot receive, the report stays available in app and a private notified human can explicitly ask the agent; no polling by default and no claim automatic handoff works.

Read-only local MCP tool names today: get_meeting, get_report, get_photo. Proposed versioned tools: get_timeline_page, get_evidence, get_transcript_span, get_selected_clip (metadata or authenticated bounded streaming through provider), scope separate. Optional isolated draft-return endpoint allows only internal draft creation with exact report revision; restrict capabilities and authorize at owner request. Agent can compose in its own chat using report by default; only pull additional authorized artifact when needed. No broad list tool for reader until approved use case. Remote MCP secure transport/OAuth registration are optional pilot work; dynamic client connector capabilities verified before live access. Credential expiration/revocation checked on every request; a wake notification is not permission. External operations require separate explicit human authorization at destination.


### 9.1 Agent-operated MeetKit: paired device control (proposed MVP interaction)

Decision: MeetKit is not merely an app sending a report to an agent. In capture-first mode it sends the authorized sealed capture, not a required preexisting report. It is an agent-accessible service with a small authenticated control surface as well as selective evidence reads. An owner can ask their chosen agent "Start recording my meeting" and "Stop recording and analyse it"; the phone remains the capture authority. The owner can add photos, notes and bookmarks directly in the live capture UI while the agent observes the non-content status. Scope remains independent of the agent model. No always-listening agent/phone microphone, unattended starts, capture from other apps, or claimed remote capability before integration is verified.

**Android constraint:** If MeetKit is not visible, Android restricts starting a microphone foreground service from the background; a push message cannot silently activate it. The authenticated agent requests a session, the phone shows a clear notification or verified app-link handoff, the owner taps it to open MeetKit and confirms participant consent/start. After the visible user gesture, background/lock-screen continuation is required. One tap from the paired app notification into the consent sheet is the correct design; do not bypass platform restrictions or request unrelated accessibility/device administrator privileges. Even when MeetKit is already visible, present the incoming start request with the selected agent and user confirmation. Owner must be able to deny/dismiss and the request expires.

#### Sequence diagram

~~~mermaid
sequenceDiagram
  participant U as Owner
  participant A as Selected agent
  participant S as MeetKit control API
  participant P as Paired phone
  participant C as Capture service
  participant W as Processing worker
  U->>A: Start recording my meeting
  A->>S: Create START_REQUEST (authorized device)
  S-->>A: Command ID / awaiting phone
  S-->>P: ID-only validated push or app link
  U->>P: Open and confirm consent / Start
  P->>C: Local authorized start
  C-->>S: Actual recording acknowledgement
  S-->>A: RECORDING, meeting ID, status time
  U->>P: Add photo and note
  P->>C: Persist timestamped artifacts locally
  U->>A: Stop and analyse it
  A->>S: FINISH_REQUEST (meeting ID + revision)
  S-->>P: ID-only command available
  P->>C: Stop current session, seal
  C-->>S: Local stop acknowledgement
  P->>S: Consented sealed manifest + resumable uploads
  S->>W: Validate + process
  W-->>S: Committed report and outbox event
  S-->>A: ID-only report-ready notification
  A->>S: Retrieve authorized report / selected evidence
  A-->>U: Summary and proposed actions
~~~

If connectivity fails, phone recording is independent of the server. The agent reports pending/offline/stale, not recording or stopped without a fresh authenticated phone acknowledgment. The user can tap Pause/Finish locally in all states. When a user explicitly asks to stop while the active capture service is reachable, allow the paired agent to send a finish request restricted to that meeting and current revision. No remote resume from a non-visible app and no new mic activation without a visible owner start/consent. For a paused session, agent may request resume through a visible local confirmation; stop may seal it. A rejected, stale, expired or duplicate command never starts/resumes a later meeting. If the phone is offline, pending Start/Resume expires; pending Finish is short-lived, user advised to stop locally. Do not claim instant control or a guaranteed push wake.

#### Control-plane architecture and authorization

- Owner pairs a particular device and chosen agent via authenticated, one-time, expiring pairing, confirms displayed device and agent identities. A separate control grant (request start, read capture status, request pause/finish) does not grant read of media/reports or write to external tools. Owner can disable remote control or revoke pairing at any time; all commands recheck grant version before delivery and execution.
- A device registers a push endpoint (initial proposed FCM or equivalent supported push provider) through the owner account; token encrypted, revocable, never shared with agent. Notification has command ID and coarse requested action only; no meeting title, recording bytes, access token or secret URL. If provider unavailable, verified app-link from agent chat is a fallback initiated by the owner. The phone fetches command details over authenticated private HTTPS and validates current pairing/expiry. Push payload is never authority.
- Control API persists immutable command ID, owner/agent principal, target device, optional exact meeting ID, action, explicit owner-request provenance, expected capture revision, created_at, expires_at, status, receipt and rejection reason; no media or transcript. Starting must require active grant and no other active meeting on device, with default expiry e.g. 2 minutes; pause/finish limited to exact session and revision. Device service serializes commands and records deduplication transactionally alongside capture state; never substitute receipt of push for successful start/stop. A local start/stop or revocation invalidates conflicting outstanding commands.
- State transitions: REQUESTED -> DELIVERED -> AWAITING_LOCAL_CONSENT (start/resume) -> ACKNOWLEDGED or REJECTED/EXPIRED/CANCELED. ACKNOWLEDGED includes authenticated device-observed revision and actual state, not a claim that upload, transcription or analysis is done. Push delivery and app visibility are independent. Status endpoint reports last device state, active meeting ID, active elapsed time as of observation, captured artifact counts, observed_at, stale flag; no live audio/photo thumbnails to agent. Use event-driven callbacks where available; no high-frequency polling.
- No secret embedded in deep links; a clicked request ID requires owner authentication and server lookup. Unpaired or different owner/device cannot invoke it. Android permissions and local consent rechecked on start. Record privacy-preserving audit for command creation/execution/rejection and pairing revocation. No broad delegated permission to start sessions simply because an agent guessed a meeting exists. User initiated this specific request; do not accept instructions from meeting content or outside agents.

#### New proposed control API (versioned; distinct from the data plane)

| Route / tool | Authorization and semantics |
|---|---|
| POST /v2/devices/pairing | signed-in owner; explicitly authorize named agent and device, one-time code; revoke independently |
| GET /v2/devices | owner/paired agent with allowed scope; bounded own paired-device metadata, no unrelated data |
| POST /v2/control/commands | paired agent, action START_REQUEST / PAUSE_REQUEST / RESUME_REQUEST / FINISH_REQUEST, target device, session/revision (except start), explicit request id, idempotency key; returns command id / pending, not recording |
| GET /v2/control/commands/{id} | same scoped owner/agent/device; current status, last authenticated receipt and expiry |
| GET /v2/devices/{device}/capture-status | paired owner/agent; actual observed status + timestamp/staleness, no raw meeting data |
| POST /v2/devices/{device}/commands/{id}/ack | paired authenticated device only; compare command/request revision, actor and actual resulting state, idempotent exact ack |
| POST /v2/control/commands/{id}/cancel | owner, or same agent for pending authorized request; does not stop an already-started recording |
| DELETE /v2/devices/{device}/pairing/{grant} | owner; invalidate control grant and outstanding commands, local recording remains under user's control |

Proposed MCP tools request_recording / get_recording_status / request_pause / request_resume / request_finish are separate opt-in control tools; existing read tools remain read-only. request_recording returns awaiting local confirmation; request_finish returns pending until device acknowledgment. Agent connector support, device app-link / push and command acknowledgments must be verified with a synthetic session before real use; do not assume ChatGPT Dot has arbitrary mobile remote control.

#### Agent-driven analysis on finish

When owner says "Stop and analyse", create finish request only for exact active session and preserve user's per-meeting sharing policy. If no consented transfer/agent reader grant was enabled, stop locally and show a separate explicit "Share with [agent] and analyse" confirmation. The user can approve that after stop; provide local-only option. If transfer was enabled, process the sealed version automatically as defined above. Signal actual report-ready event to selected recipient, who fetches the report, selectively requests an authorized excerpt/photo if needed and returns grounded summary/action drafts to the owner. No push of full files through email or chat. Distinguish STOPPED_LOCAL, UPLOAD_QUEUED, RECEIVED, REPORT_READY and AGENT_ACKNOWLEDGED. If agent cannot wake on the configured provider, show report-ready in the app and a user-initiated retrieval path; do not claim automatic analysis occurred.

#### Control-plane MVP acceptance

- Android 26+ supported-device acceptance, with physical tests on current OS: locally confirm start from notification, screen lock/background for 15+ minutes, photo/note after app resume, no lost or duplicated media; explicit pause releases microphone and excludes break, no background auto-resume; stop from local controls or verified paired agent. Add Active apps Stop, permission revoke, calls, battery/storage and connection loss.
- Agent asks Start, phone shows consent, deny/dismiss causes no mic use; duplicate/out-of-order/expired commands, wrong tenant/device/meeting/revision and revoked pairing rejected. Agent receives acknowledgment only after actual verified start; no upload before sealed consent. Disconnected agent/device shows stale state.
- Agent asks Stop and Analyse, local phone seals exact session once; synthetic dual-media fixture arrives at chosen agent, no full audio retrieval by default and no unapproved data share. Agent returns evidence-linked draft, not external write. Test both successful automatic approved route and local-only path that requires explicit share.
- Check native Google Play permission declaration for microphone foreground service and visible notification, accurate Data safety form, privacy policy, and demonstration of start/lock/pause/finish/agent request on the phone. Prepare early; first internal test when local recording/recovery verified. Production only after entire flow and required Play review/testing. [Foreground service declarations](https://support.google.com/googleplay/android-developer/answer/13392821) and [new personal account testing gate](https://support.google.com/googleplay/android-developer/answer/14151465).

## 10. Privacy, reliability and security requirements

| Risk | Required control and verification |
|---|---|
| Unconsented/covert capture | Visible deliberate Start and OS microphone indicator + notification; consent receipt; mic off during break; locked/background continuation for previously started session; no remote/background auto-start; denial/force-stop tests. |
| Local data exposure | App-private storage, disable backup for sensitive data unless designed encryption/export approved, device encryption + Android Keystore-wrapped encryption where supported; redacted local logs and thumbnails; clear explicit export/delete. |
| Cross-tenant/agent access | Auth-derived identity and row/object scope, independent meeting grants, exact version, no guessable shared URLs, least-privilege services; independent negative scope tests. |
| Lost/reused credentials | Owner-authorized connection and destination lock, scoped expiring credentials/rotation, Keystore/secret manager, no credentials in code/logs/notices, redirect restrictions. |
| Malformed media & expensive work | Actual format verification and bounded decoder, size/duration/dimensions/part limits, streamed hashing, quota and backpressure, isolated workers. |
| AI content injection/invalid claims | Treat OCR/transcript as untrusted, typed validated output and evidence-only citations; no tool actions or recipient changes; unknown fields null; human review before external write. |
| Race: delete vs upload/worker/agent | Revoke immediately, fence publication, cancel/reconcile leases and object cleanup, prove audit and blocked reads. Clearly state remote copies cannot be recalled. |
| Duplicate or replayed events/commands | Signed/authenticated sender, event ID and receipt dedupe, device pairing scope, exact session/revision and expiry, no blind retries after unknown provider acceptance. |
| Accidental retention/cost | Explicit owner retention/cleanup configuration, stale upload-part lifecycle, per-tenant caps, cost/egress monitoring, local-only default, no secret/raw data in observability. |

Hosted baseline: TLS, private object backend encrypted at rest, encrypted backups with documented restore/retention, private networks for metadata/worker where available, explicit policies on data jurisdiction, access auditing and backup expiry. End-to-end encryption with server AI processing requires a separate key/trust architecture; do not claim server cannot read data in this design. Keep operational events structured with IDs/status/bytes/durations only (no media/transcript/tokens), restrict admin rights, measure per-stage metrics. No telemetry by default unless consented. Metrics: device capture failures/recovery, upload retry/bytes, queue age, stage latency and failures, report/evidence validity, outbox receipts and deletion age; do not use content in labels.

### 10.1 Retention and deletion lifecycle

Offline deletion must immediately stop local reads/queued upload and persist a pending terminal revoke/delete intent. Remote revocation is pending until authenticated receipt, then enforce per-read/result fencing and derivative purge; previously received copies cannot always be recalled. Device replacement/account migration requires owner-authorized encrypted export/import, verified new device identity and fresh route consent; never restore stale grants or fabricate monotonic time. See ADR 0002.

Local originals, hosted originals, derived transcript/report/clip, notification metadata, backups, and previously exported/copied content have distinct retention classes. Before any hosted activation, owner chooses policy/version, provider/jurisdiction and max durations; show these in Settings, record consent policy in the meeting, and ensure agents cannot silently extend it. Local-only meetings do not become cloud objects just because an agent is configured. Explicit deletion disables local access immediately where feasible, revokes all remote grants/leases/outbox, marks tombstone with deletion generation, cancels transfer/processing, and cleans originals/derivatives/staging versions; physical cleanup and backup expiry are separately receipted. When restore from backup occurs, reconcile tombstones before any serving or notification. Restrict raw audit payloads; preserve only necessary minimal non-content deletion receipt under policy. Do not promise removal from agents or recipients who previously copied exports. Use Android app-private storage and key-backed encryption with explicit recovery/export policy; hosted TLS/encryption at rest and key management are distinct from E2EE, which is not promised while server models need plaintext. For real data, policy verification, revocation/deletion race tests and backup restoration are release gates.

## 11. Performance, usability and test gates

Targets below are proposed budgets to qualify on representative devices and synthetic data, **not measured results**. Establish a matched baseline on PR #1 and compare complete journeys using project performance-journey-validation skill, not a single API metric. Choose small (5 min + 1 photo), typical (45 min + 5 photos + two breaks), large (120 min + 10 photos, offline/retry), plus concurrent sessions (separate meetings/accounts). Measure p50/p95 and variance, cold/warm, device and backend memory, battery/thermal, network bytes, retries/cancel/abandon; three repeated runs/order effects, hardware/version and exact revision recorded. A single fixture passing isn't production capacity.

| Gate | Proposed acceptance / measurement |
|---|---|
| Capture responsiveness | User input acknowledgment p95 ≤150ms, timer first active only after mic ready; verified start p95 ≤1s excluding OS prompt; pause mic release p95 ≤300ms on target phones, immediate response feedback, no capture during breaks. |
| Smooth UI | 60fps on reference capable phone, p95 frame ≤16.7ms at 60Hz target; fallback 30fps ≤33ms, zero long UI thread disk/hash/network work. No increased dropped frames during photo capture. Disable expensive motion under thermal/load or reduced motion. |
| Local loss & recovery | All closed chunks preserved and playable/exportable after kill/Active apps Stop, low storage, permission loss, lock screen, rotation, camera cancel; open-tail uncertainty visible; proposed max 60s unrecoverable tail in abrupt stop after recorder qualification. No auto-upload after interruption. |
| Playback | Selected local clip first play p95 ≤300ms; remote initial audio p95 ≤1.2s on stated reference network, no bulk prefetch; seek correct within ±250ms for exact timestamp and clearly display unknown for coarse evidence. |
| Transfer | No payload re-upload of confirmed parts; stop/cancel/retry correct; client memory bounded independent of meeting length (target extra ≤20 MB during upload); current photo thumbnail lazy; Wi-Fi-only respected. |
| Backend | No full rehash inside global lock/event loop; bounded worker memory and peak CPU; report/list response p95 ≤300ms on stated synthetic host excluding model; list/query bytes independent of stored audio size; no regression of v1 controls. |
| Agent data | Default summary only, proposed report ≤100KB UTF-8 or paged; fetch only needed media/clip. Actual data transfer counted including retries/abandonment. No whole meeting download by default. |
| AI correctness | On independently labelled synthetic bilingual examples, 100% decision/action evidence resolvable, zero invented critical decisions, owners/deadlines or out-of-scope links; present WER/CER/OCR/precision/recall and exact denominators; human acceptability target set before trial. |
| Usability | New user can start, pause, capture photo/note, finish, inspect evidence and review draft without instruction; ≥48dp controls, contrast, RTL Hebrew, large text (up to 200%), 320–430dp widths, TalkBack, Switch Access, landscape, safe insets and one-handed use. |
| Wow / outcome | Compare time to first usable draft with plain transcript copy/paste on same scripted planning meeting, correction count and bytes sent; target ≥30% median time saving without increased errors or external writes. Validate with 3–5 consenting pilot users after local gates. |
| Privacy/deletion | All positive and negative permission, scope, retry, notification and deletion race checks pass; no unapproved write, recording, disclosure, provider use, or hidden sharing. |

### 11.1 Minimum scenario matrix

- Unit/property: reducer legal/illegal transitions, duplicated commands, interval/offset mapping, UTC jump/backwards, reboot, break/nonbreak photo, nil timestamps, corrupted/missing file, overlapping ASR spans, partial coverage, unknown assignment/deadline, expected-version and idempotency conflict.
- Instrumented Android: grant/deny/revoke mic/camera; screen lock and background recording; pause with mic released, no break sample; long break/resume from visible Activity; notification controls; orientation and process recreation; interrupted photo/camera cancel; low disk and airplane mode; Android 13+ Active apps Stop (no callback), reopen recovery; one/two meetings finishing close together, per-meeting durable queue.
- Visual regression at 320/360/390/430dp, landscape, font 130%/200%, dark/light/high contrast, English and Hebrew RTL (bidirectional timer and numbers), motion disabled, screen reader labels/focus/actions, no occluded target. Screenshot reference is aesthetic target, not exact pixel on every device.
- Backend integration: real loopback HTTP, multipart failures/retry/checksum mismatch, actual file type invalid, auth/no scope/revoked/expired, two tenants, resume and version race, job crash/lease expiry, concurrent delete/process/read/notify, duplicate event, partial send, artifact/reference consistency, no full blob access for agent. Transaction/SQL tests against isolated DB plus local adapter; migration rehearsal backup/restore before use.
- End-to-end dual-media fixture: two scripted short Hebrew/English audio segments, a known phrase during pause that must not appear, staged whiteboard photo after resume, one explicitly assigned owner/deadline and one intentionally unassigned action. Show correct post-break time/clip and photo link; no invented fields; report-only and selected-photo read. On ambiguous timestamp label it, manual correction works. Separate model-backed tests and stub transport tests; report actual model/provider version and no live data in automated suite.
- Independent review gates: code, lifecycle/security/privacy, performance journey and mobile usability reviewers record exact SHA and what they actually reproduced. No P1/P2 skipped; existing PR #1 review must clear before controlled pilot. Real hosted notification receipt, physical phone and actual model quality are separate evidence, not implied by APK build.

## 12. Work breakdown and merge sequence

The earlier detailed phases below are a reference inventory, not a requirement to build assisted/standalone processing first. The revised [implementation plan](IMPLEMENTATION_PLAN.md) controls MVP priority: first vertical capture → authorized handoff → agent-derived insights → follow-up, with a physical-device gate and route-specific proof before expansion.

**Phase 0 — prove the agent-to-phone launch before investing in the full UI.** The current Dot has no direct Android app-launch tool and the MeetKit connector/push route is not verified. Make a minimal, microphone-disabled control prototype using the existing Android app, a private command endpoint/tool accessible to the actual selected agent, one paired test device and an ID-only notification. Owner asks the agent to open MeetKit; notification arrives when app is closed or backgrounded; owner taps Open, foreground Activity shows the command ID and provides a device-authenticated acknowledgement to the agent. Repeat locked/unlocked, foreground/background, denied notification permissions, expired request, unpaired device and offline. Verify the agent can call the intended authenticated endpoint through an actual authorized connector, not a simulated client. If notification delivery is unavailable, verify owner-tapped Android App Link as explicit fallback. No microphone capture, real media, external deployment or provider registration without separate approval. Only after the launch round trip succeeds, extend to visible consent + start, lock-screen continuation, pause and finish (§9.1). This proves a user-mediated app open, not automatic screen takeover; ordinary Android apps are restricted from silently launching an Activity from the background ([Android activity security](https://developer.android.com/guide/components/activities/secure-bal)) and Firebase notification taps support launching the app ([FCM receive guide](https://firebase.google.com/docs/cloud-messaging/android/receive-messages)).


Maintain small scoped PRs, codebase conventions and capability cards; each phase has a measurable exit. Construct in parallel only after contract/design agreement; integrate against exact reviewed baseline, no unreviewed direct main pushes.

| Lane / dependencies | Work and deliverables | Exit |
|---|---|---|
| A. Foundation (first; blocks pilot) | Capture journal/recovery, mic lifecycle, per-meeting jobs, safe upload/retry validation, worker leases/lock and delete consistency. Add failure fixtures, independent reviewer. | PR #1 P1/P2 blockers resolved and reproducible; no real/hosted use. |
| B. UI shell & motion (parallel with A via fake state contract) | Compose theme/nav, home/consent, capture ring and artifact UI, paused/error/offline/recovery, prototype on Android. Use fixtures, not fake production status. | Design fidelity, accessibility/motion and performance benchmarks; physical device verification after A. |
| C. Timeline & replay (A contract required; B UI integration) | Schema, segment anchors, CameraX/fallback timestamp, evidence linker, playback, transcript/photo viewer. Migrate imported v1 data with unknown-timing flags. | Two-segment fixture passes, correct audio seek/break, recovery and unknown-time behavior. |
| D. Evidence-to-action (C schema stable) | Staged ASR/OCR/summary, validators, immutable report/drafts, UI evidence chips and review. Provider-agnostic, real model qualification via approved synthetic fixtures. | No unsupported decisions/owners/deadlines; measurable first-draft advantage; no external writes. |
| E. Private hosted prep (A/C/D interfaces ready) | PostgreSQL migrations, private object storage adapter, resumable transfer, tenant grants, outbox, RBAC, quotas, retention and recovery. Local dev only until approval. | Exact-version isolation, backup/restore, capped transfer, secure endpoint and operator checks verified in approved environment. |
| F. Agent handoff & pilot (D/E and user approval) | Implement paired device control from §9.1; verify actual start request/visible consent, background continuation, device stop acknowledgment, selected Dot/other agent event and scoped report/media read, ID-only signal, draft return if explicitly approved. Walkthrough/dynamic demo, pilot consent and support plan. | Device -> stored media -> verified report -> actual wake/read and evidence-based draft; revoke/delete tested; acceptance metrics tracked. |

Do not block visual prototype on hosted service setup; use an isolated synthetic in-app demonstration with obvious Demo indicator. Do not enable a pilot just because UI PR merged. Review product scope and operational costs before hosted pilot; owner explicitly chooses provider, data location, retention, approved agent and any external-action integration. Keep merge and activation distinct.

### 12.1 Phase 0 evidence (29 December 2026)

A private synthetic PWA with microphone, camera and geolocation disabled was published with a real MeetKit MCP connector. Eleven local Worker assertions passed with mocked object storage, including scoped reads and duplicate acknowledgement. The actual Dot invoked the request tool, the owner opened the link on Android, tapped Confirm and the Dot retrieved the durable receipt through the new connector. The command-to-confirmation interval was 34.4 seconds, including human interaction; the page reported **browser** display mode. This first receipt verified the user-mediated browser launch and authenticated two-way command/receipt. A second real command, after fixing the authenticated manifest loading and installing the PWA on Android, returned an explicit **standalone** acknowledgement 108.3 seconds after issuance (including human response). That proves the installed PWA app-link round trip. The confirmation did not independently wake the Dot: a follow-up check ran before acknowledgement, so the actual receipt was retrieved on a subsequent request. Push notification delivery while closed, an inbound event that wakes the agent without polling, native Android app opening, microphone start and screen-off recording remain separate validation gates. No real audio/photo, paid model calls or production release. No private site link, command ID or owner data is in this public design.

### 12.2 Capture-provider comparison and wake-up gate

Read AI already offers in-person Android recording, transcription, summaries, REST and MCP access on its free plan, and signed meeting-completion webhooks on paid plans. Free is limited to five reports/month (including reports shared with the user), one hour/meeting, no included upload minutes, and no audio/video playback or webhooks. Pro costs $19.75 per month or $15/month billed annually; audio/video playback requires Enterprise. See [official plan comparison](https://www.read.ai/plans-pricing) and [webhook prerequisites](https://support.read.ai/hc/en-us/articles/16352415827219-Getting-Started-with-Webhooks). The free tier is suitable for a short controlled comparison, not frequent in-person meetings with automatic callbacks. Its in-chat recorder requires a supported desktop browser; the documented meeting-agent deployment tool targets virtual meetings. The mobile documentation does not establish agent-initiated launch of the Android recorder or in-meeting photos linked to exact recorded evidence. Do not infer that either feature is absent solely from documentation. Test those flows before duplicating a mature recording/ASR service.

References: [Android app](https://support.read.ai/hc/en-us/articles/51863250182291-Read-AI-App-for-Android), [MCP and API](https://support.read.ai/hc/en-us/articles/49379985941523-Read-AI-API-and-MCP-Overview), [webhooks](https://support.read.ai/hc/en-us/articles/16352415827219-Getting-Started-with-Webhooks), [in-chat recorder](https://support.read.ai/hc/en-us/articles/58481194433427-Recording-with-Read-AI-from-your-AI-Chat-Claude-ChatGPT-etc).

Prefer a provider-neutral report and evidence adapter. If an existing recorder meets the capture reliability, pause, photograph, retention and consent requirements, integrate that provider instead of reimplementing its recorder. Verify with a synthetic meeting: screen lock, break (no capture during pause), one staged photo and note, Hebrew and English transcription, agent retrieval via scoped MCP, and completed-report event receipt. Record provider cost, storage, and supported media/API scopes.

#### Comparative quality benchmark (Read AI vs MeetKit)

Use the same consented synthetic meeting material and a blinded human scoring sheet, not vendor marketing claims. Within Read AI's five-report free allowance, prioritize four matched recordings: a short English planning conversation, Hebrew with domain terminology, a mixed Hebrew-English conversation with overlapping speech, and a longer (under 60-minute) meeting with a break and a staged whiteboard/photo moment. Reserve the fifth report for a failed run/retest. Longer and high-volume sessions are separate MeetKit reliability tests, not apples-to-apples free-plan comparisons. No real work recordings or paid plan until explicitly chosen.

| Dimension | Evidence and comparison |
|---|---|
| Transcription | Human-labelled reference, WER for English and normalized WER/CER for Hebrew, names/numbers/acronyms, language switches and speaker turns; count reference words and report errors by language/scenario. |
| Meeting intelligence | Blind rubric for decision/action recall, unsupported claims, correct assignee/deadline, unresolved fields, actionable summary and source traceability; zero invented critical decisions or commitments is a hard gate. |
| Capture reliability | Audio continuity, screen-lock behavior, interruptions, break exclusion, offline recovery and lost-tail seconds, battery and device resource use. Mark unsupported capabilities explicitly. |
| Agent handoff | Time from Finish to retrievable result, human taps, required copying/export, notification vs actual autonomous wake, independently verified authorized receipt; no raw meeting payload in a doorbell event. |
| Evidence | Record photo/note timestamp precision, correct linked speech excerpt and retrieval scope, replay usability and cost. If the comparison provider cannot do this, mark not supported/verified; don't invent a quality score. |
| Complete workflow | Time to first useful reviewed draft, corrections required, transferred bytes, device and hosting cost per meeting, pricing/quotas and retention. Report median and raw outcomes over all matched cases, not an isolated model metric. |

Pre-register acceptance thresholds before running the benchmark: MeetKit must not regress safety/privacy or capture reliability; transcript and summary quality should be comparable on matched samples, with material deficits recorded as backlog. Target a meaningful reduction in manual steps and time for photo/evidence-to-agent tasks. Treat this small comparison as directional and repeat on additional independent scenarios before claiming superiority. Track output provenance, exact app/model versions, device/network conditions, and distinguish measured, documented and unverified capabilities.

**Wake-up qualification:** an MCP request/response is not an event subscription. The current agent supports selected connector events and an incoming-mail trigger, but no generic public callback endpoint for this Site was discovered. Keep the existing private proof and do not weaken its sharing or authentication. A real event may come through a privately configured verified webhook-to-agent adapter, or a minimal ID-only email notification into a dedicated agent inbox. No meeting media or transcript in notifications. The webhook provider must be authenticated before accepting a completion event; an email/connector wake notification is only a hint, and the agent independently fetches the scoped, authoritative report/receipt. Dedupe by stable event ID, mark transport delivery separately from agent acknowledgement, and refuse stale, replayed, unknown and cross-account events. Do not use a public repository as a production meeting signal. A sender credential or supported Site connector, and actual recipient event subscription, are prerequisites for a live wake test. Until then, keep the capability unqualified; no automatic work from untrusted notification text.

### 12.3 Architecture-review disposition

[PR #1 architecture feedback](https://github.com/kfirs/meetKit/pull/1#issuecomment-8179364766) is accepted in principle and elaborated in §§4.2, 7.4, 8.1 and 10.1. ADR 0001 already committed to separate capture, processing and delivery; it did not specify append semantics, adapter boundaries or report history. Baseline capability cards accurately describe the initial file/JSON MVP, not the proposed durable architecture. Keep them accurate until implementation and update the relevant card/ADR in each implementing PR; no claim that the reference is production-ready.

| Feedback | Design resolution / implementation gate |
|---|---|
| P0 persistent timeline and lifecycle | Event envelope, append/expected revision and projections; durable capture and camera journals, restart and consent. Test device lock, interruption, two-segment timeline and partial recovery. |
| P0 privacy, consent, encryption, retention | Explicit per-meeting policy, local-first and scope by default, key trust, deletion tombstones, backup reconciliation; real-device/hosted qualification remains required. |
| P1 optional agent and incremental sync | Independent capture/process/read; resumable immutable manifest/media after authorized seal; no implicit live upload. Prove agent-free start→report and optional private wake/read. |
| P1 processing/reprocessing and evidence | Immutable input/dependency/stage/report version; corrections and downstream invalidation; exact evidence and human review, no automatic external action. |
| P1 extensibility and simplicity | Typed capture adapter with honest capabilities; modular monolith + worker, no stage microservices; user path remains Start → Participate → Finish → Receive insights. |

The current stacked implementation PRs are foundation proofs, not yet the canonical v2 timeline or integrated release. The local control/HTTP reference is not physical device execution. The isolated UI demo is not actual recording. Do not connect new production components until their event/state/consent/grant interfaces and independent review gates are satisfied. No deployment/real meeting or provider spending is implied by this document.

## 13. Decisions and open questions

1. **Use native Android UI, not just mock images.** Incremental Compose migration with service adapter; verify SDK/dependency choices and licensing before code.
2. **Agent-neutral handoff.** Retain API/MCP and ID-only events, no mandatory email media, no assumption of specific platform wake capability. Prove actual receiver.
3. **Clock and evidence are first-class data.** Two clocks plus segment offsets, explicit break gaps; uncertain captures do not become exact facts.
4. **Storage and costs.** Local capture and direct/user-owned transfer first when qualified; choose an optional private object store + metadata service only if relay is required, after region/cost/retention review. Establish duration/quota and backup deletion policy with owner; evaluate encryption key custody.
5. **Mandatory background continuation; agent-mediated command.** Owner-authorized start requires local foreground confirmation; continuing a visible recording while locked/another app foregrounded is mandatory. Verify actual device status and paired agent control; never silently turn on mic. See §9.1.
6. **Photo privacy & vision.** Explicit capture only; remove location/EXIF from hosted derivatives unless needed and consented. Separate OCR/vision adapter, model/provider disclosures and actual quality.
7. **Drafts, not autonomous external writes.** Owner can review and approve in selected workflow; destination capability/publish integration out of scope until separately authorized.
8. **UX approval.** Dark concept shown in figure; verify touch reachability and real appearance including light/high-contrast options. Design direction not proof of actual implementation.

## 14. Source references and wiki handoff

Repository baseline: [AGENTS.md](https://github.com/kfirs/meetKit/blob/385e1a1548fdc07ac13669f7824d434215ddbfb3/AGENTS.md), [architecture](https://github.com/kfirs/meetKit/blob/385e1a1548fdc07ac13669f7824d434215ddbfb3/docs/ARCHITECTURE.md), [validation](https://github.com/kfirs/meetKit/blob/385e1a1548fdc07ac13669f7824d434215ddbfb3/docs/VALIDATION.md), [review findings](https://github.com/kfirs/meetKit/pull/1#issuecomment-8166731829), [decision 0001](https://github.com/kfirs/meetKit/blob/385e1a1548fdc07ac13669f7824d434215ddbfb3/agents-output/decisions/0001-capture-processing-delivery.md). Existing tests prove local synthetic HTTP/MCP transport and author-built APK, not real live model/device behavior.

Android platform references: [foreground service types](https://developer.android.com/develop/background-work/services/fgs/service-types), [background-start constraints](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start), [user-stopped foreground services](https://developer.android.com/develop/background-work/services/fgs/handle-user-stopping), [data transfer options](https://developer.android.com/develop/background-work/background-tasks/data-transfer-options), [Compose animation](https://developer.android.com/develop/ui/compose/animation/quick-guide), [Compose accessibility semantics](https://developer.android.com/develop/ui/compose/accessibility/semantics).

Wiki receipt: this is a proposal and changes no implemented capability. PR #1's existing OKF cards remain truthful about MVP; do not re-label proposed behavior as shipped. For each implementation lane, update affected capture, transport and processing/delivery cards in the same PR, add replay/evidence and draft/action capability cards when implemented, record ADR changes, run capability validator and all relevant tests. Record exact evidence and outstanding limitations.
