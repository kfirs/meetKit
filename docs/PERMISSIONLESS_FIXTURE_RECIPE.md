# Durable local permissionless UI fixture recipe

Exact product base #46 8f2abaa013a2e3b00a6a4cf153256a06f9950444, tree 2897f30950175160215b3c6430b7b2700894ceea. This is an additive test-source recipe, not an app package, build integration, automatic CI, signer, installer, provider, or fresh toolchain bootstrapping. No binaries/weights/media, secrets or user data in this change. The two previously independently reviewed fixtures remain completely separate; copy only their test-only Activity/data/store and exact manifest, use pinned actual #46 product Java classes rather than duplicate them.

| Fixture | Package | Synthetic display | Exact product class families + test overlay |
|---|---|---|---|
| agentreviewlab | com.meetmekit.agentreviewlab | Explicit recipient + selected transcript, local deterministic review result/cold/revoke | 5+2 |
| speakerreviewlab | com.meetmekit.app.qa44speakerfixture | Synthetic anonymous labels, optional local alias and review presentation; no inference | 7+2 |

Agent prior fixture source ZIP SHA d77a8440f77d3b1edea616a73104000a6a004f85ae49229c11233e5e7882b2da; raw unsigned APK SHA afaa5c8e314835115f4c24accda5629ea2c8be8ef286c5a71c628156194666bd 37,662 bytes. Speaker prior fixture evidence ZIP SHA 5e5922632e11e109b9bbc47689dcf7fb1ca2b4c9f79a8d21945bd620c068478a; raw unsigned APK SHA 196a898ec16349d06a08cdd8c368c7dbb15ddd0aa929244e276a9e60cedb37c0. These prior hashes identify independently retained review evidence, not build dependencies. Fixture source and manifest bytes are copied exactly. Prior build receipts are not runtime proof.

## Source verification and explicit build plan

Run from repo with Python stdlib (no network):
```sh
python android/tools/permissionless_fixture_recipe.py --fixture agentreviewlab
python android/tools/permissionless_fixture_recipe.py --fixture speakerreviewlab
```
This verifies 12 exact immutable Git blob+SHA256 source pins and checked-in manifest/overlay SHA256, fixed package/label/launcher/no permissions and exact source family set. No Gradle or other tool executes. Tests use ordinary local synthetic negatives.

For an independently approved local unsigned build, use the existing independently verified **Linux x86_64** official API36 platform files and BT35.0.0 extracted artifacts. Do not fetch anything in this recipe; no SDK license package or command. #45 toolchain cache helper separately addresses wider acquisition and warm-cache declarations. Pins in this recipe concern only six actually consumed extracted tools/API files (android.jar, core-for-system-modules.jar, aapt2, zipalign, dexdump, d8.jar), not full SDK provenance or Gradle dependency closure. JDK17+ compiler module, Java8 source+target; JDK distro not immutable-pinned here. No Windows runtime guarantee.

Choose separate nonexisting private scratch directories, outside checkout, before each fixture. Example (paths are placeholders):
```sh
python android/tools/permissionless_fixture_recipe.py --fixture agentreviewlab \
  --platform /owned/sdk/platforms/android-36 --build-tools /owned/sdk/build-tools/35.0.0 \
  --fresh-work /owned/scratch/agentreviewlab-fresh
```
Use same command with speakerreviewlab and its own fresh work. The JSON output is a **verified input plan only**, does not execute compilation, does not create output directories, and is not a successful package receipt. Verify JDK major and module independently. Run the emitted argv arrays as argv, not interpolated shell; use exact explicit paths, create only the two planned empty output directories. Compile only listed Java sources with generated target Java8 classes, enumerate ONLY .class files in planned class directory, require exact top-level family names (strip nested/synthetic suffix after first dollar). Append this enumerated class-file list to D8 prefix. Use minSDK29 (agent) or 26 (speaker), AAPT2 link explicit target36, append exactly classes.dex to unsigned base APK using Python ZipFile in append mode, then zipalign. Verify alignment, dump actual compiled manifest and permissions and DEX descriptors using the emitted verify commands. Require package, label, one exported launcher, no permissions/services/providers/receivers, backup/cleartext disabled, exactly expected families and only manifest/resources.arsc/classes.dex; no signing. Previous DEX descriptor counts in lockfile are historical reference (80 agent, 67 speaker after D8), not a byte-identical promise across compiler builds. Verify actual output; do not claim exact prior APK hash from fresh build. Retain source/manifest/tool digests + APK hash and compiled checks privately only. No app/Play/emulator/phone or runtime invocation from this recipe.

## Existing test fixtures and evidence boundaries
Agent overlay uses actual common controller/Handoff, fixed synthetic local SQLite (noBackup fixed row), no live route. Speaker overlay uses actual panel/presenter with deterministic reviewed synthetic observations and anonymous alias/UI semantics. No public model, media, biometric identity, inferred names, credentials or third-party connection. Actual source/host compile and previous unsigned build evidence are distinct from real runtime, cold persistence, accessibility/layout and no-media device test. New recipe only source/plan checks. Do not run real-device tests without separate owner approval.
