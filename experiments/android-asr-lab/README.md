# MeetKit ASR Lab ARM64 benchmark APK

Separate package com.inpersonmeetkit.asrtest, version 0.1-lab, one launcher, no declared permissions or service/provider/receiver. No microphone, camera, network, real recording, external account, agent, real speech or upload. Normal MeetKit is not replaced or changed. Three exact synthetic Piper fixtures + 69 MiB unmodified upstream Hebrew Zipformer INT8 assets. Model hashes validated before loading. Model and fixture attribution bundled under assets/NOTICES.txt and assets/licenses. Runtime v2.0.4 official AAR, only arm64 libonnxruntime.so / libsherpa-onnx-jni.so packaged. Both ELF LOAD alignments 0x4000. Kotlin 1.7.20 upstream build version; standard libraries pinned by published checksums. Android API35 / build-tools 35.0.0 and ECJ 3.39.0 used. Signed debug only, v2/v3 and 16KiB zipalign checks passed.

Open the separate app on an Android arm64 device, tap Start 3-clip benchmark; actual local transcript, expected text, elapsed seconds, RTF and sampled process PSS are displayed. Model checksum and initial load latency shown separately. Optional sustained workload repeats mixed sample, independent streams with one model loaded and 2700 seconds total synthetic audio, explicitly requested and cancellable while app remains visible. Severe thermal status stops at safe check boundary; no new worker after background. Cancel is cooperative, does not guarantee immediate interruption of a native decode step. No battery metric claimed. Real phone installation, runtime/native compatibility, 45-min outcome, battery and usability untested. This is synthetic ASR feasibility and not recording reliability or real-meeting quality qualification.

Exact APK 825bbebe28cd1b07c3c2eb96533121afd19dfef881eb50aaa23e78521c4d5ba3; exact model and fixture metadata in assets/benchmark.json. No private signing key in delivery.

## Source-only reference (no binaries in Git)

Place this directory under experiments/android-asr-lab/. It is deliberately outside application/startup/deployment paths. Source package includes exact metadata, original Android Activity/manifest, upstream license texts, build script, and synthetic fixture generator provenance. It does not include native libs, model weights, WAVs, APK or signing key. The three exact Piper WAVs must be supplied from the authorized separate fixture artifact; use the checksummed manifest rather than assuming re-synthesis reproduces identical PCM. Model assets require an explicit developer fetch, not automatic user download.

From this directory, after obtaining exact fixtures:
```sh
python prepare-assets.py --fixtures /path/to/exact/synthetic/fixtures --download-model
bash build.sh
```

The source-only attribution clarification and reproducible scripts were added after the delivered APK build; a new build uses different debug key and will not have the same APK SHA, but exact model/fixture hashes must match. The previously delivered APK's build receipt remains the original evidence. No claim that the expanded wrapper itself was run end-to-end. Actual phone test required.

Source wrapper review correction: packaging first copies **only** the fixed manifest, three exact synthetic WAVs, four pinned model assets and eight pinned license/card files plus notices to a fresh private temporary directory, with full SHA-256 verification twice. Extra directories/files (including .partial and unrelated recordings), symlinks and nonempty staging directories fail closed; aapt2 never sees the input tree. Tool downloads require fixed publisher digests and raise explicit exceptions before atomic rename even under Python optimization. No-network guard unit tests pass normally and with `python -O -m unittest test_source_guards`. Original delivered APK predates this wrapper correction; asset inventory already independently verified, no binary behavior changed.
