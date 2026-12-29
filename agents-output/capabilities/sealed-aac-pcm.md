---
type: Capability
title: "Sealed AAC PCM adapter"
description: "Disabled Android post-seal bounded 16kHz PCM conversion and exact media verification."
---
# Overview

File-only MediaExtractor/MediaCodec adapter and pure converter, with canonical exact seal binding and transactional sink seam. No recorder, upload, UI, ASR engine, checkpoint storage or durable production integration.

# Boundaries and evidence

35 synthetic contract checks and Android API35 source compilation passed. Physical decoder PTS/padding/rate compatibility, cancellation/free resources, resampling quality, memory/thermal and 45-minute scale remain unverified. Never infer active offsets from wall/break time or use unverifiable media. Actual deployment remains disabled.

# Open these files
- `android/app/src/main/java/com/inpersonmeetkit/app/SealedAacPcm.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/AndroidSealedAacDecoder.java`
- `android/tests/SealedAacPcmTest.java`
- `android/SEALED_AAC_DECODER.md`

# Related
[Native canonical timeline](native-canonical-timeline-adapter.md), [Capture](capture.md).
