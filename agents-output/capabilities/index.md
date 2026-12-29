# inPersonMeetKit AgentsWiki

Read the closest Open Knowledge Format capability card, then open its listed source. This lean index is the project's knowledge entry point, not proof of deployed behavior.

| Capability | Scope |
|---|---|
| [Meeting capture](capture.md) | consent, audio, pause/resume, photo, offline state |
| [Private transport and upload](transport.md) | upload, checksums, retries, storage, access and revocation |
| [Report processing and agent delivery](processing-delivery.md) | speech, OCR, summary, agent authorization and selected artifacts |
| [Living Meeting native fictional UI](living-meeting-native-demo.md) | presentation-only capture/replay/handoff, sample Settings and insights |

[Design decision: separate capture, processing and delivery](../decisions/0001-capture-processing-delivery.md).
See the [architecture](../../docs/ARCHITECTURE.md) and [validation](../../docs/VALIDATION.md) for planned hosting and remaining gates. Structural validator: `python scripts/check_capabilities.py`.

Cards use the [canonical starter](../../.agents/skills/okf-capabilities/templates/card.md). Source paths are root-relative in backticks under **Open these files**; wiki and decision links are Markdown relative paths. Keep cards concise and update the index for new or superseded entries. Never include actual meeting media, data, credentials or production access links.
