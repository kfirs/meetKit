# Local Android Toolchain Lockfile & Reproducible Cache Guide

This document describes the repo-controlled Android API 36 toolchain lockfile (`android/toolchain-pins.json`), the offline-first warm-cache verifier and idempotent helper (`android/tools/bootstrap_android_toolchain.py`), and local-only cache practices for **MeetMeKit** (`com.meetmekit.app`).

> **Scope & governance boundaries (partial warm-cache verification, NOT fresh-cloud recovery):**
> - **Partial warm-cache verification only:** This tool verifies already-installed/cached artifacts (`gradle-wrapper.jar`, `platforms/android-36/android.jar` + `source.properties`, `bundletool-all-1.18.3.jar`, and optional offline Hebrew pack inputs) plus repo pin parity. It does **not** perform full fresh-cloud recovery from scratch and does **not** cryptographically attest upstream Android SDK platform/build-tools download archives, executed SDK host binaries (`aapt2`, `zipalign`, `adb`), host OS/JDK archives, or the extracted Gradle distribution / Maven AGP `8.12.3` dependency closure inside `GRADLE_USER_HOME`.
> - **Local-only cache:** Do not upload binaries, Android SDK components, Gradle caches, or model weights to git or public registries, and do not create private registries or paid infrastructure from this recipe.
> - **Android SDK license compliance:** Google Android SDK licenses are **never** embedded in the repository or auto-accepted (`yes | sdkmanager --licenses` is forbidden). The machine owner must install Android SDK packages interactively from official Google repositories and accept the license directly.
> - **No secrets or signing:** Never store keystores (`*.jks`, `*.keystore`, `keystore.properties`), tokens, `.env` files, or credentials in toolchain caches or cache manifests. Release signing, Play upload, live CI dispatch, and production model/agent activation remain disabled.

---

## 1. Immutable Artifact Pins vs. Mutable Constraints & Fresh-Cloud Gaps

`android/toolchain-pins.json` strictly separates **immutable binary artifact pins** (`immutable_pin: true`, exact byte size and SHA-256), **mutable declared constraints** (`immutable_pin: false`, `pin_class: "declared_constraint_not_immutable_artifact"`), and **`recovery_scope`** (`fresh_cloud_recovery_complete: false` with explicit `unverified_fresh_cloud_gaps`):

### Immutable Artifact Pins (`immutable_artifacts`)
- **Gradle Wrapper JAR** (`android/gradle/wrapper/gradle-wrapper.jar`): `43,705` bytes, SHA-256 `81a82aaea5abcc8ff68b3dfcb58b3c3c429378efd98e7433460610fecd7ae45f`.
- **Gradle 8.13 Distribution** (`gradle-8.13-bin.zip`, pinned in `android/gradle/wrapper/gradle-wrapper.properties`): SHA-256 `20f1b1176237254a6fc204d8434196fa11a4cfb387567519c61556e8710aed78`.
- **Android 16 / API 36 Platform JAR** (`platforms/android-36/android.jar`): `27,768,026` bytes, SHA-256 `d9eb9da824d9e247a352f570f01e1169e725b2954bca9e283a71786c59b59f9a`, with `platforms/android-36/source.properties` (`Platform.Version=16`, `Pkg.Revision=2`, `AndroidVersion.ApiLevel=36`, `AndroidVersion.ExtensionLevel=17`, `AndroidVersion.IsBaseSdk=true`).
- **Bundletool `1.18.3`** (`bundletool-all-1.18.3.jar`): `32,520,401` bytes, SHA-256 `a099cfa1543f55593bc2ed16a70a7c67fe54b1747bb7301f37fdfd6d91028e29`.
- **Offline Hebrew Pack Inputs** (100% parity with `android/tools/offline_hebrew_pack.py`, `android/tools/stage_offline_hebrew_pack.py`, and `android/offline-hebrew-pack.gradle`): `sherpa-onnx-2.0.4.aar`, `classes.jar`, 2 ARM64 `.so` libraries (with 16 KiB `PT_LOAD` segment counts), 3 Kotlin `1.7.20` jars (SHA-1 + SHA-256), 4 Hebrew model files, 7 license files, and `android/tools/offline-hebrew-NOTICES.txt`.

### Mutable Declared Constraints (`declared_constraints` — NOT Immutable Pins)
- **Host OS (`Ubuntu 24.04 LTS x86_64`)**, **JDK (`java` & `javac`, minimum major 17, reference 21, compiling Java 8 target per `android/build-config.properties`)**, and **Python (`3.12+`, stdlib-only)**: mutable OS/apt packages verified by runtime compatibility, never treated as immutable binary pins.
- **Android Gradle Plugin (`com.android.application` `8.12.3`)** and **local Gradle dependency cache (`~/.gradle` / `GRADLE_USER_HOME`)**: mutable resolution state unless backed by separate Gradle dependency verification metadata.
- **Android SDK catalog coordinates** (`cmdline-tools;19.0`, `platform-tools`, `platforms;android-36`, `build-tools;35.0.0`): upstream catalog identifiers; only verified extracted artifact digests (such as `platforms/android-36/android.jar`) are treated as immutable pins.

### Unverified Fresh-Cloud Recovery Gaps (`recovery_scope.unverified_fresh_cloud_gaps`)
- `upstream_sdk_platform_and_build_tools_download_archives`
- `executed_sdk_host_binaries_aapt2_zipalign_adb`
- `host_jdk_distribution_archive_and_os_packages`
- `extracted_gradle_distribution_and_maven_agp_dependency_closure`

---

## 2. Local-Only Cache Layout & Bounded Scans (Outside Tracked Repository)

Keep all caches outside the git working tree. Cache directory scans are strictly bounded (`MAX_SCAN_DEPTH=4`, `MAX_SCAN_ENTRIES=256`) and each verified file is hashed **once per invocation** (no duplicate full-model hash passes):

- `ANDROID_HOME` (e.g., `/opt/android-sdk` or `~/Android/Sdk`): owner-installed official Android SDK (`platforms;android-36`, `build-tools;35.0.0`, `platform-tools`).
- `GRADLE_USER_HOME`: a writable consumer home, outside the repository. It contains the independently seeded, verified Gradle 8.13 Wrapper distribution under `wrapper/dists` as well as local writable caches. Do not copy an arbitrary complete home containing init scripts, credentials, or signing material.
- `GRADLE_RO_DEP_CACHE`: optional separate read-only, prewarmed **dependency** cache with the compatible `modules-2` layout (see [Gradle dependency caching](https://docs.gradle.org/current/userguide/dependency_caching.html)). It does not supply the Wrapper distribution or replace the fresh writable consumer home. Seed that distribution separately from the SHA-256-verified archive/pinned setup; [Gradle directory layout](https://docs.gradle.org/current/userguide/directory_layout.html) describes the distinction. This verifier does not authenticate the extracted distribution or build dependency closure.
- Disposable tools directory (e.g., `/tmp/meetkit-tools`): holds `bundletool-all-1.18.3.jar`.
- Disposable offline pack cache (e.g., `/tmp/meetkit-offline-cache`): holds verified upstream Sherpa/Kotlin/Hebrew model inputs for `stage_offline_hebrew_pack.py`.

---

## 3. Commands (Explicit `repo-only` vs `full` Scope, Cache Manifest & Offline Helper)

### A. Explicit repo-only verification (`REPO_PINS_VERIFIED_ONLY`, zero network)
Verifies repository lockfile schema and cross-file pin parity only (never claims host JDK, Android SDK, `bundletool`, or caches are verified):
```bash
python3 android/tools/bootstrap_android_toolchain.py verify --scope repo-only
```

### B. Scoped warm-cache checks (`WARM_CACHE_TOOLCHAIN_VERIFIED`, zero network)
All successful scopes report `full_toolchain_verified: false`, `gradle_distribution_verified: false`, and `gradle_dependency_closure_verified: false`. Only a successful full warm-cache check or bootstrap sets `warm_cache_checks_passed: true`; repo-only and manifest emission do not. This means the subset of local checks passed, not that Gradle can build offline.

Fails closed if JDK (`java`/`javac`), Android SDK (`--sdk-root` or `ANDROID_HOME`), or `bundletool` (`--tools-dir`) is missing, unparseable, or altered. Add `--pack-cache-dir` to also verify the opt-in offline Hebrew pack cache in a single hash pass:
```bash
python3 android/tools/bootstrap_android_toolchain.py verify --scope full \
  --sdk-root "$ANDROID_HOME" \
  --tools-dir /tmp/meetkit-tools \
  --pack-cache-dir /tmp/meetkit-offline-cache
```

### C. Emit & verify a sanitized deterministic local cache manifest (zero network)
Generates canonical JSON containing only relative logical keys, `lockfile_sha256`, exact immutable `bytes`/`sha256` entries, and a mutable-cache flag (`immutable_pin: false`)—zero host paths, usernames, secrets, or SDK licenses. Running twice produces byte-identical output:
```bash
python3 android/tools/bootstrap_android_toolchain.py emit-cache-manifest \
  --output /tmp/meetkit-cache-manifest.json \
  --sdk-root "$ANDROID_HOME" \
  --tools-dir /tmp/meetkit-tools \
  --pack-cache-dir /tmp/meetkit-offline-cache \
  --gradle-user-home "$HOME/.gradle"

python3 android/tools/bootstrap_android_toolchain.py verify --scope full \
  --sdk-root "$ANDROID_HOME" \
  --tools-dir /tmp/meetkit-tools \
  --pack-cache-dir /tmp/meetkit-offline-cache \
  --cache-manifest /tmp/meetkit-cache-manifest.json
```

### D. Idempotent local warm-cache helper (`WARM_CACHE_TOOLCHAIN_READY`)
- **Offline default (no downloads):** requires installed JDK and verified Android SDK, reuses verified `bundletool` without downloading, and fails closed if any required artifact is missing:
```bash
python3 android/tools/bootstrap_android_toolchain.py bootstrap \
  --sdk-root "$ANDROID_HOME" \
  --tools-dir /tmp/meetkit-tools \
  --pack-cache-dir /tmp/meetkit-offline-cache \
  --gradle-user-home "$HOME/.gradle" \
  --manifest-out /tmp/meetkit-cache-manifest.json
```
- **Explicit network fetch (`--fetch`):** downloads only missing pinned `bundletool` (and optional `--stage-dir` pack inputs via `stage_offline_hebrew_pack.py`) from approved HTTPS hosts with bounded redirects, post-read/EOF deadline checks, and exact SHA-256 verification. If the Android SDK is missing, `bootstrap` fails closed and prints the exact official `sdkmanager` command for interactive owner installation and license acceptance:
```bash
sdkmanager "cmdline-tools;19.0" "platform-tools" "platforms;android-36" "build-tools;35.0.0"
```

### E. Offline Gradle verification builds
Only after a separately prepared, authorized persistent seed exists. Recovery evidence is a future independent clean-consumer test: exact frozen source, fresh writable `GRADLE_USER_HOME` initialized with separately verified Wrapper distribution, compatible read-only dependency seed, exact SDK/JDK inputs, and external egress denied. Run the normal unsigned build and lint checks; record exact dependency/artifact receipts, wall time and whether any unseeded input was required. `--offline` alone does not seed the Wrapper. A passing warm checker or deterministic manifest is not proof of recovery or measured rebuild speedup. No such clean-consumer run is claimed here.
```bash
cd android
./gradlew --no-daemon --offline :app:assembleDebug :app:bundleRelease :app:lintDebug :app:lintVitalRelease
```

---

## 4. Hardware & Runtime Boundary
This local warm-cache lockfile and verification workflow covers **static API 36 builds, lint, host-JVM tests, and `bundletool`/`zipalign` packaging checks only**. Full fresh-cloud archive attestation, live Android 16 UI emulator execution (requiring KVM), and ARM64 / 16 KiB hardware inference remain separate qualification gates.
