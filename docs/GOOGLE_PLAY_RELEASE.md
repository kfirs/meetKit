# Google Play Release Readiness Guide (`com.meetmekit.app`)

This guide documents how to package, verify, sign, and prepare **MeetMeKit** (`com.meetmekit.app`) for Google Play Console (Internal Testing → Closed Testing → Production).

> **Governance boundary:** Never commit keystores, `keystore.properties`, release `.aab`/`.apk` artifacts, model weights, or credentials to git. Leave production ASR activation, Google Play package registration, and release signing disabled until physical-hardware qualification and explicit owner approval are complete.

---

## 1. Permanent App Identity, SDK Targets & Build Supply Chain

| Setting | Value | Notes |
|---|---|---|
| `applicationId` | `com.meetmekit.app` | **Permanent once first AAB is uploaded to Play Console.** Separate install from `com.inpersonmeetkit.app`. |
| `namespace` (Java package) | `com.inpersonmeetkit.app` | Preserved for Java sources, tests, and generated `R.java` (including manual `aapt2 --custom-package`). |
| Shared build metadata | `android/build-config.properties` | Restricted contract (`versionCode`, `versionName`, `javaRelease=8`) shared by Gradle and `build-debug.sh`. |
| `minSdk` / `compileSdk` / `targetSdk` | `26` / `36` / `36` | Meets Google Play's Android 16 (API 36) requirement (effective Aug 31, 2026); recording requires API 29+. |
| Gradle wrapper supply chain | Gradle `8.13` (AGP `8.12.3`) | `gradle-wrapper.jar` SHA-256 `81a82aaea5abcc8ff68b3dfcb58b3c3c429378efd98e7433460610fecd7ae45f`; `distributionSha256Sum` pinned to `20f1b1176237254a6fc204d8434196fa11a4cfb387567519c61556e8710aed78`. |
| Provider authorities | `${applicationId}.photos`, `${applicationId}.canonical-photos` | Derived from `applicationId` in manifest and runtime `getPackageName()` in `MainActivity` / `AndroidCanonicalCompanion`. |
| Qualification package gate | `com.inpersonmeetkit.app.journeytest` (debuggable only) | Never broaden `LocalFlowQualification` to `com.meetmekit.app` or any normal package. |
| Native library packaging | `jniLibs.useLegacyPackaging = false` | Stores ARM64 `.so` binaries uncompressed and 16 KB aligned in AAB/APK outputs (`android:extractNativeLibs="false"`). |
| Strict packaging verifier | `android/tools/offline_hebrew_pack.py` | Bounded non-ZIP64 directory, strict member/mode checks, ELF64 AArch64 `PT_LOAD` 16 KB + `p_offset`/`p_vaddr` alignment, APK 16 KB offset, and exact SHA-256 pins for Sherpa `2.0.4` + Hebrew model + licenses/notices. |
| Backup & D2D exclusions | 9-domain rules (`backup_rules.xml`, `data_extraction_rules.xml`) | Excludes cloud backup and Android 12+ device-to-device migration across all storage domains. |
| R8 / shrinking | **Held (`false`)** | Deferred until integrated release-mode reflection, pinned Sherpa JNI/native ABI, and 16 KB page-size runtime qualification pass. |
| Android Lint | **Gating** | `abortOnError` remains enabled (default `true`); lint errors fail the build. |

---

## 2. Strict CLI-Only Release Signing (No Implicit Signer)

Release signing reads `gradle.startParameter.projectProperties['meetkitReleaseSign'] == 'true'`. Because it checks **only** explicit CLI `-P` arguments:
- `gradle.properties`, `~/.gradle/gradle.properties`, and `ORG_GRADLE_PROJECT_meetkitReleaseSign=true` environment variables **never** activate signing.
- Unsigned verification builds never touch `keystore.properties` or `MEETKIT_UPLOAD_KEYSTORE*` environment variables.

### Default verification builds & gating lint (capture-only)
- `:app:assembleDebug` produces a **development-signed** debug APK (signed by AGP's local debug keystore, never Play/upload credentials).
- `:app:bundleRelease` (without CLI `-PmeetkitReleaseSign=true`) produces an **unsigned** Play App Bundle (`.aab`).
- `./build-debug.sh --unsigned` produces an **unsigned** direct-tool verification APK without any signer access.

```bash
cd android
./gradlew :app:assembleDebug :app:bundleRelease :app:lintDebug :app:lintVitalRelease
```
Direct tool unsigned APK verification (equivalent main-only path):
```bash
cd android
./build-debug.sh --unsigned
```

### Signed Play Upload Bundle (explicit CLI opt-in only)
Google Play uses **Play App Signing**. Generate your upload keystore **outside** the repository (e.g., `~/.android/`):
```bash
keytool -genkeypair -v \
  -keystore "$HOME/.android/meetmekit-upload.jks" \
  -storetype PKCS12 \
  -alias meetmekit-upload \
  -keyalg RSA -keysize 4096 -validity 10000
```
Build the signed `.aab` **only** by explicitly passing `-PmeetkitReleaseSign=true` on the CLI along with env vars (or untracked `android/keystore.properties`):
```bash
export MEETKIT_UPLOAD_KEYSTORE="$HOME/.android/meetmekit-upload.jks"
export MEETKIT_UPLOAD_KEYSTORE_PASSWORD="<store-password>"
export MEETKIT_UPLOAD_KEY_ALIAS="meetmekit-upload"
export MEETKIT_UPLOAD_KEY_PASSWORD="<key-password>"

cd android
./gradlew :app:bundleRelease -PmeetkitReleaseSign=true
```
If CLI `-PmeetkitReleaseSign=true` is passed with any missing credential or missing keystore file, Gradle fails fast rather than silently producing an unsigned bundle.

Output bundle: `android/app/build/outputs/bundle/release/app-release.aab`

---

## 3. Offline ASR Runtime, Hebrew Model & ARM64 / 16 KB Packaging Gate

**Default vs opt-in bundle scope:**
- **Default (`./gradlew :app:bundleRelease`):** produces an unsigned **capture-only** bundle without the Sherpa-ONNX runtime or 69 MB Hebrew model pack. `android/tools/offline_hebrew_pack.py aab` honestly returns `HELD` on capture-only bundles.
- **Explicit CLI opt-in (`-PmeetkitOfflineHebrewPack=true`):** bundles the verified offline Hebrew runtime, ARM64 JNI libraries, 4 model assets, 7 license files, and exact 1,020-byte `assets/NOTICES.txt` into the base artifact for **qualification only**. Uses `gradle.startParameter.projectProperties['meetkitOfflineHebrewPack'] == 'true'` so ambient `ORG_GRADLE_PROJECT_*` env vars or `gradle.properties` never activate it, fails closed on any missing/altered component or unexpected ABI (never silently falls back to capture-only), and keeps production ASR activation, Play registration, and release signing disabled.

**Verified upstream ARM64 / 16 KB status:**
- The exact pinned `sherpa-onnx` `2.0.4` ARM64 libraries (`libonnxruntime.so` and `libsherpa-onnx-jni.so`, AAR SHA-256 `1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc`) have **already been verified at 16 KB ELF alignment**, so **no relink is needed** for those binaries. See `docs/OFFLINE_HEBREW_PRODUCT_PILOT.md` and `android/tools/offline_hebrew_pack.py` for the exact byte-size and SHA-256 pins covering the AAR, `classes.jar`, both ARM64 `.so` files, Kotlin `1.7.20` runtime jars, all 4 Hebrew model files (`encoder.int8.onnx`, `decoder.int8.onnx`, `joiner.int8.onnx`, `tokens.txt`), all 7 license files, and the 1,020-byte `assets/NOTICES.txt`.

**Reproducible staging, unsigned bundle build & `bundletool` verification (qualification only):**
No model weights, AAR binaries, or Kotlin jars are committed to git. `android/tools/stage_offline_hebrew_pack.py`:
- Constrains `--cache-dir` to a disposable child directory under an owned scratch root outside the repo (defaulting to the system temp dir), rejects symlinks, Windows NTFS junctions/reparse points, and aliases across every fixed cache prefix and leaf, constrains `--stage-dir` to the exact gitignored leaf `android/.offline-hebrew-stage` (or a disjoint child of the disposable scratch root), never removes any pre-existing directory unless **every single descendant** passes exact owned-stage verification (`verify_stage`, exact subdirectories + exact 18 pinned files + marker + byte-exact canonical `stage-receipt.json` + `st_nlink == 1` + fail-closed `os.walk` `onerror`), and uses transactional swap retaining any prior valid stage on failure.
- Enforces bounded HTTPS-only redirects (max 5 hops, port 443, no credentials/userinfo, per-file deadline enforced before/after every blocking read including EOF and immediately before atomic promotion, with socket timeout clamped to remaining deadline) limited to documented upstream hosts: `github.com`, `release-assets.githubusercontent.com`, `objects.githubusercontent.com`, `raw.githubusercontent.com`, `huggingface.co`, `*.cdn.hf.co`, `cas-bridge.xethub.hf.co`, `cdn-lfs.hf.co`, `cdn-lfs-us-1.hf.co`, `cdn-lfs.huggingface.co`, `maven-central.storage-download.googleapis.com`, and `repo1.maven.org`.
- When `-PmeetkitOfflineHebrewPack=true` is passed to Gradle, `android/offline-hebrew-pack.gradle` verifies all 18 files in-JVM (no external interpreter override; `-PmeetkitPython` is forbidden), writes them via `CREATE_NEW` into a private read-only per-build sealed snapshot with an exact canonical UTF-8 SHA-256 receipt (cleaned on build completion via a Gradle `BuildService`, never following symlinks), re-verifies the bounded raw receipt bytes byte-for-byte (zero JSON parser coercion) and re-hashes all 18 snapshot files before compilation/packaging/signing, and binds AGP's actual `signReleaseBundle` `intermediaryBundleFile` + `SingleArtifact.BUNDLE` providers (with `upToDateWhen { false }`) to a `#32`-parity raw Central Directory + Local File Header (`PK\x03\x04`) ZIP + ELF64 16 KiB AAB verifier.
- **Threat-model boundary:** Local snapshot/build checks defend against accidental drift, symlinks/junctions, alias attacks, and malformed archives, not a malicious same-UID process on the build host; final AAB asset/native checks cannot prove unchanged jar/DEX code provenance alone without separate reproducible/signed build attestation.

```bash
# 1. Stage & verify all pinned components (fails closed on any size/hash/ELF mismatch):
python3 android/tools/stage_offline_hebrew_pack.py stage --fetch \
  --cache-dir /tmp/meetkit-offline-cache \
  --stage-dir android/.offline-hebrew-stage

# 2. Verify the pinned Sherpa-ONNX 2.0.4 AAR directly:
python3 android/tools/offline_hebrew_pack.py aar /tmp/meetkit-offline-cache/sherpa-onnx-2.0.4.aar

# 3. Build the explicit opt-in unsigned offline-pack release AAB (no ambient signing, no production trust):
cd android
./gradlew --no-daemon --offline clean :app:bundleRelease -PmeetkitOfflineHebrewPack=true
cd ..

# 4. Verify AAB exact component bytes (must return COMPONENT_BYTES_VERIFIED_ONLY):
python3 android/tools/offline_hebrew_pack.py aab android/app/build/outputs/bundle/release/app-release.aab

# 5. Generate universal single APK & ARM64 device-targeted Play-style splits with bundletool
#    (if bundletool requires signing, use only an explicitly authorized disposable qualification key,
#    never Play/upload or existing beta credentials), then verify:
python3 android/tools/offline_hebrew_pack.py apk <universal-qualification.apk>
zipalign -P 16 -c -v 4 <universal-qualification.apk>
```

**Packaging vs installed trust clarification:**
- `AndroidProductHebrewIdentity.verify` and `AndroidProductHebrewSetupHost.Distribution` currently refuse nonempty `splitSourceDirs` and attest a **single approved installed APK**.
- For the initial local ARM64 offline pilot, qualify the **universal single APK** containing the complete exact inventory (`assets/models/*`, `assets/licenses/*`, `assets/NOTICES.txt`, `lib/arm64-v8a/*`).
- ARM64 device-targeted Play-style splits generated by `bundletool` are verified separately for aggregate asset/native inventory and per-native-APK 16 KiB alignment; Play-delivered split installs **cannot** activate ASR merely because the AAB passes, and any future split-set trust adapter requires a separately reviewed exact signer, package, base/split inventory, and member-byte contract.
- Static package and 16 KiB alignment verification do **not** prove actual ARM64 inference; hardware inference on a 16 KiB ARM64 device remains a separate mandatory gate.

---

## 4. Google Play Console Declarations (All Transfer & Recording Paths)

### A. Store Listing & Assets
- **App name:** MeetMeKit
- **Privacy Policy URL:** Host `docs/PRIVACY_POLICY.md` at a public HTTPS URL and configure it in Play Console → **App content → Privacy policy**.
- **Graphic assets:** 512×512 PNG icon (no alpha), 1024×500 feature graphic, and ≥2 phone screenshots.

### B. Foreground Service (`microphone`) Declaration
- **Type:** `microphone` (`FOREGROUND_SERVICE_MICROPHONE`)
- **Justification:** User-initiated, explicitly consented in-person meeting audio recorder that continues recording **while the screen is off or the app is in the background** under a visible ongoing notification with direct **Pause microphone** and **Finish meeting** controls.
- **Required ~30-second video demonstration:**
  1. Open MeetMeKit, confirm all participants agree, and tap **Agree & start meeting**.
  2. If Android prompts for microphone or notification permissions, grant them and explicitly tap **Agree & start meeting** again.
  3. Show the active recording view and pull down the notification shade showing the visible ongoing notification with **Pause microphone** and **Finish meeting** actions.
  4. Lock the screen / switch apps briefly to demonstrate screen-off continuation, then return and pause/finish to show microphone release and notification removal.

### C. Data Safety Form Guidance (Do Not Over-Simplify Optional Routes)
Review [Google Play Data Safety guidance](https://support.google.com/googleplay/android-developer/answer/10787469) carefully against the **exact features enabled in the submitted build**:
- **Local-only default:** In default mode without user-configured server upload, audio, photos, notes, and display preferences remain in app-private device storage.
- **Optional private HTTPS upload & future/optional agent delivery:** Because the app includes an owner-configurable private HTTPS upload path (and may later enable owner-authorized agent delivery), **do not** assume default-local behavior covers every optional transmission path. Before submission, verify whether user-configured private server upload / optional agent handoff requires declaring **Audio**, **Photos**, and **Other user-generated content** as optional, encrypted-in-transit, user-initiated transfers (with no third-party sharing/advertising).
- **Backup & D2D:** Excluded across all 9 Android storage domains (`allowBackup="false"`, `backup_rules.xml`, `data_extraction_rules.xml`).

---

## 5. Mandatory Qualification Gates Before Play Upload & Production

The following remain **unqualified** and must be verified on physical Android hardware before external distribution:

1. **Android 16 (API 36) real-device runtime checks:**
   - Predictive Back (`enableOnBackInvokedCallback="true"` + `DetailBackRegistration`) in selected meeting detail vs top-level tabs.
   - API 36 edge-to-edge / cutout / IME insets across portrait, landscape, and large-font scales.
   - Typed `microphone` foreground service start, screen-off continuation, pause/finish wake-lock sealing, call/audio-focus interruption, and Android 14–16 notification visibility behavior.
   - `UploadJob` / `JobScheduler` admission and retry behavior on API 36.
2. **Side-by-side Application ID migration test (`com.inpersonmeetkit.app` → `com.meetmekit.app`):**
   - Install `com.meetmekit.app` alongside an existing `com.inpersonmeetkit.app` install containing a synthetic prior meeting.
   - Confirm the old beta install, its local history, and its ZIP export remain completely intact (never deleted).
   - Confirm `com.meetmekit.app` starts empty with distinct provider authorities (`com.meetmekit.app.photos`).
3. **ARM64 / 16 KiB hardware inference, trust & R8 gates:**
   - Qualify actual ARM64 model load and fixed synthetic Hebrew audio inference on a 16 KiB ARM64 device (verify actual page size and ABI, short/long + silence/interruption, RAM/RSS, warm/cold latency, thermal/battery, and Hebrew accuracy corpus; no real meeting data).
   - Independently qualify owner/install/signer identity and detached whole-artifact metadata before enabling normal-package ASR/agent trust (and separately review any Play split-set contract if moving beyond a single universal APK).
   - Complete release-mode reflection keep rules and R8 regression testing before enabling `minifyEnabled`/`shrinkResources`.
4. **Pre-Closed-Testing / Pre-Production Play Store gates:**
   - Decide whether non-exported `LivingMeetingDemoActivity` is moved into a reviewed debug-only variant and hide disabled placeholder UI controls (`Send to agent`, `Transcript: Unavailable`) to satisfy Google Play's Minimum Functionality policy.
   - **Personal developer account (created after Nov 13, 2023):** 12 real opted-in testers continuously for 14 days in Closed Testing before applying for Production access (Organization accounts with D-U-N-S are exempt).
