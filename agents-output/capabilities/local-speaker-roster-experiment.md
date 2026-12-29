---
type: Capability
title: "Optional local speaker roster experiment"
description: "Disabled source-only local display-name roster, manual anonymous label mapping and representative sample planner with fictional UI."
---

# Overview

Independent experimental files outside product source. Participants are optional local display labels, not accounts or voice identities. The fictional UI has simulated stock TTS, not actual audio or model evidence. No current product binding, ASR, network, agent action, or sharing grant.

# Interfaces and invariants

- The pure roster contract binds mapping to exact owner/meeting/source/seal/transcript/alignment and revision. A rerun invalidates old assignment; original anonymous labels remain. Manual assignments can map multiple anonymous clusters to one display name, never infer Unknown.
- The pure sample planner accepts only bounded uncontested exact selected media/timing plans and re-derives a playback plan. It does not read/play audio or establish authority.
- Android isolated roster-only private sidecar adapter requires an authority lease, explicit mutation, bounded canonical JSON/UTF-8, CAS and exact readback. Host fake authority does not establish actual selection or retention. Not compiled into product and not linked to media/transcript, API or agent.
- Default anonymous export/summary is illustrative domain behavior. Future name-bearing transfer needs separate exact scoped consent and authority, not current recording/agent preference. Real selection/lease, lifecycle and cleanup, diarization/accuracy, decoder/player, actual UI, privacy and deletion remain held.

# Open these files

- `experiments/speaker-roster/README.md`
- `experiments/speaker-roster/domain/speaker_roster_contract.py`
- `experiments/speaker-roster/planner/speaker_sample_contract.py`
- `experiments/speaker-roster/android/LocalParticipantRoster.java`
- `experiments/speaker-roster/android/LocalParticipantRosterTest.java`
- `experiments/speaker-roster/demo/MeetMeKit-participants-v2.html`
- `experiments/speaker-roster/demo/test-state.cjs`

# Related

[Speaker alignment reference](speaker-alignment.md), [Post-seal local transcript lab](local-transcript-lab.md), [Native owner history](native-owner-history.md), [Meeting capture](capture.md).
