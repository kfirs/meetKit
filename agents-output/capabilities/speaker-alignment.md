---
type: Capability
title: "Synthetic anonymous-speaker alignment"
description: "Pure bounded token/span matching and canonical PCM break mapping; unknown remains unknown."
---

# Overview

Isolated deterministic reference. No speech model, audio reading, identity/biometric inference, storage, application or provider integration.

# Interfaces and invariants

- `align_speakers` maps selected contiguous PCM sample offsets to separate sealed canonical media segments and active offsets. Epoch clock mapping is absent without an explicit verified PCM anchor. Never invent break audio or cross-epoch wall time.
- Preserve Unicode token pieces, group BPE/whitespace approximately, retain missing duration without guessing. A 70% unique dominant overlap is only a candidate; simultaneous speakers, gap, turn, collar (150–250ms), malformed timing and source segment discontinuity keep main speaker unknown. Only uncontested interior groups receive heuristic labels, never identified people or statistical confidence.
- Explicit bounds and cancellation return complete immutable output or safe error. No external effect, no persistence, no delivered report. Production identity, device, real speech/diarization, accuracy, retention and authority remain unqualified.

# Open these files

- `backend/speaker_alignment.py`
- `tests/test_speaker_alignment.py`
- `docs/SPEAKER_ALIGNMENT.md`

# Related

[Canonical event journal](event-journal.md), [Configured-agent selection](agent-routing.md), [Meeting capture](capture.md).
