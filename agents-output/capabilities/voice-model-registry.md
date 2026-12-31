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
