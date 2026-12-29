# inPersonMeetKit AgentsWiki

Read the closest Open Knowledge Format capability card, then open its listed source. This lean index is the project's knowledge entry point, not proof of deployed behavior.

| Capability | Scope |
|---|---|
| [Meeting capture](capture.md) | consent, audio, pause/resume, photo, offline state |
| [Private transport and upload](transport.md) | upload, checksums, retries, storage, access and revocation |
| [Report processing and agent delivery](processing-delivery.md) | speech, OCR, summary, agent authorization and selected artifacts |
| [Paired agent/device command protocol](control-protocol.md) | synthetic consent, expiry, replay-safe commands and observed acknowledgements |
| [Opt-in local durable control snapshot reference](control-store.md) | synthetic transactional recovery, writer fencing, restart expiry |
| [Synthetic local control HTTP transport](control-transport.md) | isolated test entry point, scoped identities, bounded local requests |
| [Synthetic Living Meeting UI](ui-prototype.md) | fictional capture, replay and action walkthrough; native port contract |
| [Living Meeting native fictional UI](living-meeting-native-demo.md) | presentation-only capture/replay/handoff, sample Settings and insights |
| [Configured-agent selection and frozen meeting handoff](agent-routing.md) | owner settings, initiating return, per-meeting consent and exact result authorization |
| [Canonical event journal reference](event-journal.md) | isolated local recovery, immutable seal and explicit transfer intent |
| [Structured evidence validation reference](evidence-validation.md) | scoped citations, literal support, human review requirement |
| [Capture-ready handoff and returned insights reference](capture-handoff.md) | disabled ID-only handoff, exact returned revisions and owner history |
| [Synthetic selected transcript handoff](capture-transcript.md) | exact immutable version, explicit scope, existing disabled grant and result history |
| [Explicit selected capture client](local-capture-delivery-client.md) | disabled local selected original intake and manual exact callback retry |
| [Synthetic agent-side capture MCP](local-capture-mcp.md) | local SDK memory protocol, one exact agent-bound command, disabled by default |
| [Versioned synthetic owner settings and history API](owner-capture-api.md) | configured agent default, advisory current route, exact owner result receipt |
| [Synthetic local capture HTTP transport](local-capture-transport.md) | exact seal, scoped reads, returned receipts, owner history; disabled by default |
| [Native owner history read seam](native-owner-history.md) | disabled owner/room-scoped metadata and selected transcript/insights |
| [Canonical capture lifecycle](canonical-capture-lifecycle.md) | disabled hardware-port binding; exact consent, pause/recovery/media contracts |
- [Isolated Android capture qualification lab](android-capture-lab.md) — separate manual audio-only test, no product activation.
| [Post-seal local transcript lab](local-transcript-lab.md) | isolated selected synthetic fixture, immutable version, cancellation and recovery; disabled |
| [Offline ASR Lab experiment](offline-asr-lab.md) | permissionless standalone Hebrew synthetic speech benchmark; no application integration |
| [Speaker alignment reference](speaker-alignment.md) | synthetic deterministic token/anonymous-speaker timing alignment; no model or app wiring |
| [Optional local speaker roster experiment](local-speaker-roster-experiment.md) | optional names, exact manual mapping and local sample planner; source-only disabled |

| [Native canonical timeline adapter](native-canonical-timeline-adapter.md) | prospective event mapping and exact receipts; not wired |
| [Sealed AAC PCM adapter](sealed-aac-pcm.md) | disabled MediaCodec, bounded post-seal conversion contract |

[Design decision: separate capture, processing and delivery](../decisions/0001-capture-processing-delivery.md).
See the [architecture](../../docs/ARCHITECTURE.md) and [validation](../../docs/VALIDATION.md) for planned hosting and remaining gates. Structural validator: `python scripts/check_capabilities.py`.

Cards use the [canonical starter](../../.agents/skills/okf-capabilities/templates/card.md). Source paths are root-relative in backticks under **Open these files**; wiki and decision links are Markdown relative paths. Keep cards concise and update the index for new or superseded entries. Never include actual meeting media, data, credentials or production access links.
