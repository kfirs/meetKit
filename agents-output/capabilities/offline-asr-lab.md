---
type: Capability
title: "Offline ASR Lab experiment"
description: "Standalone synthetic Android ARM64 feasibility benchmark for a pinned Hebrew Zipformer model with no app integration."
---

# Overview

An independent debug-only `com.inpersonmeetkit.asrtest` package. The source-only experiment is not part of the actual MeetKit build, capture service, agent route, or deployment. Original reviewed APK has no declared permissions, service, provider or receiver; no microphone, networking or actual meeting media.

# Interfaces and data

- The owner can explicitly start three known synthetic clips or confirm an optional 45-minute repeated synthetic workload, view actual transcript/expected text/elapsed/RTF/sampled PSS, and cancel. No benchmark launches automatically. Severe device thermal status cooperatively stops at a safe boundary.
- Uses exact official Sherpa ONNX Android v2.0.4 ARM64 native runtime and pinned multilingual-purpose test fixtures; model is Hebrew-specific, English and mixed tests exploratory only. Asset pins, source and licenses are required; no weights, audio files, runtime binaries, or signing key in repository.
- Source wrapper verifies only explicit approved assets and hash-pinned dependencies, including optimized Python; builds from a fresh exact asset staging directory. The previously delivered binary predates wrapper tightening and its independent APK inspection passed.

# Boundaries and evidence

- Host synthetic screening suggests Hebrew Zipformer as an optional candidate, not accuracy on human speech, not an English/mixed solution. No default engine or production model selected. Physical Android inference, memory/battery/thermal, timing, lifecycle, accessibility and long workload remain untested.
- Standalone test can run without network once installed. No claim that present expanded source-only wrapper rebuilt APK end-to-end; exact prior APK compile/signature/permissions/model and frame alignment reviewed separately; source guard tests pass normal and optimized Python.

# Open these files

- `experiments/android-asr-lab/README.md`
- `experiments/android-asr-lab/BUILD_RECEIPT.md`
- `experiments/android-asr-lab/src/com/inpersonmeetkit/asrtest/BenchmarkActivity.java`
- `experiments/android-asr-lab/AndroidManifest.xml`
- `experiments/android-asr-lab/build.sh`
- `experiments/android-asr-lab/verify-assets.py`
- `experiments/android-asr-lab/acquire.py`
- `experiments/android-asr-lab/test_source_guards.py`
- `experiments/android-asr-lab/assets/benchmark.json`
- `experiments/android-asr-lab/assets/NOTICES.txt`

# Related

[Capture](capture.md), [processing and agent delivery](processing-delivery.md), [capture-ready handoff](capture-handoff.md).
