---
type: Capability
title: "Voice model plugin registry source"
description: "Disabled typed model/runtime catalog, explicit verified installation and version selection contract."
---
# Overview

[Voice model plugin registry design](../../docs/VOICE_MODEL_PLUGIN_REGISTRY.md) separates immutable data model descriptors, compiled-in adapter/output contract and runtime ABI/artifact from recording, local proof and sharing. Explicit language/kind, exact detached release approval, bounded asset verification, generation CAS activation, previous-version rollback and same-install authenticated reauthorization are separate. Both catalog entries remain candidates. No new real installer/journal/engine/approval key or normal app registration. Existing Hebrew authority remains unchanged; English and diarization remain unqualified. New work holds explicit full-state selection token, current scope and model provenance; a rollback cannot revive an older queued token, older results retain original version.

# Open these files

- `android/app/src/main/java/com/inpersonmeetkit/app/VoiceModelRegistry.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/VoiceModelCatalog.java`
- `android/app/src/main/java/com/inpersonmeetkit/app/VoiceModelReleaseApproval.java`
- `android/tests/host/VoiceModelRegistryTest.java`
- `android/tests/test_voice_model_registry_source.py`

# Verification

Synthetic Java host tests exercise explicit bounded installation into a test transaction, exact signed approval and language/ABI/data validation, CAS upgrade/rollback including uncertain publication, stale selection rejection and provenance isolation. This does not prove actual private Android storage, real model accuracy/runtime or any product activation. See [local transcript boundary](native-transcript-agent-handoff.md).

The separate unregistered private metadata SQLite follow-up implements strict complete descriptor/approval encoding, scoped append-only install/approval and selection generations with CAS/rollback/reauthorization, API29+ private noBackup driver and strict DELETE/FULL/FK readback. Every actual model asset and current release qualification remains externally trusted and separately verified; no model bytes, new installer or grant authority in the database. See [private metadata SQLite adapter](../../docs/VOICE_MODEL_PLUGIN_REGISTRY.md#private-metadata-sqlite-adapter-separate-inert-follow-up). Actual real SQLite synthetic tests include process death before/after COMMIT, lost acknowledgement/cold reconciliation, immutable-row denial, corrupted metadata and scope isolation. Android runtime remains held.

## Optional diarization candidate (held)

[Offline diarization candidate](../../docs/OFFLINE_DIARIZATION_CANDIDATE.md) records separate typed model metadata for pyannote int8 + ERes2Net using the same pinned Sherpa runtime; it is not listed or registered in the app. Exact static ARM64 classes/JNI available; actual isolated synthetic x86 two-voice results promising, noisy three-voice quality and native cancellation failed qualification. No additional pack installed, no voice identity or external sharing, no Android/runtime release.

## Independent quality receipt (inert host gate)

[Voice model quality receipt R2](../../docs/VOICE_MODEL_QUALITY_RECEIPT.md) adds a typed expected ASR descriptor/runtime/geometry binding and exact canonical host metric gate; independently authenticated review and body digests are required. Synthetic arithmetic passage is METRICS_PASS_ONLY and cannot issue installation or release authority. No current caller or approval-v1 change; diarization, actual accuracy, device and model activation remain separately held.
