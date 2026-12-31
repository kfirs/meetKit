import hashlib
import os
import pathlib
import unittest
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "app"
MAIN_MANIFEST = APP / "src/main/AndroidManifest.xml"
APP_GRADLE = APP / "build.gradle"
ROOT_GRADLE = ROOT / "build.gradle"
WRAPPER_PROPS = ROOT / "gradle/wrapper/gradle-wrapper.properties"
WRAPPER_JAR = ROOT / "gradle/wrapper/gradle-wrapper.jar"
MAIN_ACTIVITY = APP / "src/main/java/com/inpersonmeetkit/app/MainActivity.java"
LOCAL_FLOW_QUAL = APP / "src/main/java/com/inpersonmeetkit/app/LocalFlowQualification.java"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"

EXPECTED_GRADLE_813_DIST_SHA256 = (
    "20f1b1176237254a6fc204d8434196fa11a4cfb387567519c61556e8710aed78"
)
EXPECTED_GRADLE_813_WRAPPER_JAR_SHA256 = (
    "81a82aaea5abcc8ff68b3dfcb58b3c3c429378efd98e7433460610fecd7ae45f"
)


class GooglePlayReadinessSourceTest(unittest.TestCase):
    def test_gradle_wrapper_supply_chain_checksums_pinned(self):
        self.assertTrue((ROOT / "gradlew").is_file())
        self.assertTrue((ROOT / "gradlew.bat").is_file())
        self.assertTrue(WRAPPER_JAR.is_file())
        jar_sha = hashlib.sha256(WRAPPER_JAR.read_bytes()).hexdigest()
        self.assertEqual(jar_sha, EXPECTED_GRADLE_813_WRAPPER_JAR_SHA256)

        props = WRAPPER_PROPS.read_text()
        self.assertIn("gradle-8.13-bin.zip", props)
        self.assertIn(f"distributionSha256Sum={EXPECTED_GRADLE_813_DIST_SHA256}", props)

    def test_gradle_api36_identity_cli_only_signing_16kb_packaging_gating_lint_and_held_r8(self):
        app_gradle = APP_GRADLE.read_text()
        root_gradle = ROOT_GRADLE.read_text()
        self.assertIn("namespace 'com.inpersonmeetkit.app'", app_gradle)
        self.assertIn("applicationId 'com.meetmekit.app'", app_gradle)
        self.assertIn("compileSdk 36", app_gradle)
        self.assertIn("targetSdk 36", app_gradle)
        self.assertIn("minSdk 26", app_gradle)
        self.assertIn("rootProject.file('build-config.properties')", app_gradle)
        # 16 KB page-size packaging readiness for ARM64 native ASR libs.
        self.assertIn("useLegacyPackaging = false", app_gradle)
        self.assertIn("keepDebugSymbols += ['**/libonnxruntime.so', '**/libsherpa-onnx-jni.so']", app_gradle)
        # Release gate: R8 held until integrated Sherpa JNI / 16 KB qualification; lint remains gating.
        self.assertNotIn("minifyEnabled", app_gradle)
        self.assertNotIn("shrinkResources", app_gradle)
        self.assertNotIn("abortOnError false", app_gradle)
        # Strict CLI-only signing opt-in via gradle.startParameter.projectProperties (immune to env/gradle.properties).
        self.assertIn("gradle.startParameter.projectProperties", app_gradle)
        self.assertNotIn("project.hasProperty('meetkitReleaseSign')", app_gradle)
        self.assertRegex(root_gradle, r"version '8\.1[0-9]\.\d+'")

    def test_manifest_preserves_issue15_rules_uses_dynamic_authorities_and_no_debug_overlay(self):
        self.assertFalse((APP / "src/debug").exists())
        tree = ET.parse(MAIN_MANIFEST)
        app_el = tree.getroot().find("application")
        self.assertIsNotNone(app_el)
        self.assertEqual(app_el.attrib.get(f"{ANDROID_NS}usesCleartextTraffic"), "false")
        self.assertEqual(app_el.attrib.get(f"{ANDROID_NS}allowBackup"), "false")
        self.assertEqual(app_el.attrib.get(f"{ANDROID_NS}dataExtractionRules"), "@xml/data_extraction_rules")
        self.assertEqual(app_el.attrib.get(f"{ANDROID_NS}fullBackupContent"), "@xml/backup_rules")
        self.assertEqual(app_el.attrib.get(f"{ANDROID_NS}icon"), "@mipmap/ic_launcher")
        self.assertEqual(app_el.attrib.get(f"{ANDROID_NS}roundIcon"), "@mipmap/ic_launcher_round")

        activities = {
            el.attrib.get(f"{ANDROID_NS}name", ""): el for el in app_el.findall("activity")
        }
        self.assertIn("com.inpersonmeetkit.app.MainActivity", activities)
        self.assertEqual(
            activities["com.inpersonmeetkit.app.MainActivity"].attrib.get(
                f"{ANDROID_NS}enableOnBackInvokedCallback"
            ),
            "true",
        )

        providers = {
            el.attrib.get(f"{ANDROID_NS}name", ""): el.attrib.get(f"{ANDROID_NS}authorities", "")
            for el in app_el.findall("provider")
        }
        self.assertEqual(providers.get("com.inpersonmeetkit.app.PhotoProvider"), "${applicationId}.photos")
        self.assertEqual(
            providers.get("com.inpersonmeetkit.app.CanonicalPhotoProvider"),
            "${applicationId}.canonical-photos",
        )

    def test_photo_uri_dynamic_and_journeytest_gate_not_broadened(self):
        main_src = MAIN_ACTIVITY.read_text()
        self.assertNotIn("content://com.inpersonmeetkit.app.photos/", main_src)
        self.assertIn('Uri.parse("content://"+getPackageName()+".photos/"+meeting+"/"+photo)', main_src)
        qual_src = LOCAL_FLOW_QUAL.read_text()
        self.assertIn('"com.inpersonmeetkit.app.journeytest".equals(packageName)', qual_src)
        self.assertNotIn("com.meetmekit.app", qual_src)

    def test_adaptive_icons_single_strict_packaging_checker_and_gitignore_rules(self):
        for rel in [
            "src/main/res/mipmap-anydpi/ic_launcher.xml",
            "src/main/res/mipmap-anydpi/ic_launcher_round.xml",
            "src/main/res/drawable/ic_launcher_background.xml",
            "src/main/res/drawable/ic_launcher_foreground.xml",
            "src/main/res/drawable/ic_launcher_monochrome.xml",
            "src/main/res/drawable/meetmekit_launcher.xml",
        ]:
            self.assertTrue((APP / rel).is_file(), f"Missing {rel}")

        # Reuse the stricter PR #32 checker exclusively; do not keep a weaker duplicate checker.
        self.assertTrue((ROOT / "tools/offline_hebrew_pack.py").is_file())
        self.assertTrue((ROOT / "tools/stage_offline_hebrew_pack.py").is_file())
        self.assertTrue((ROOT / "offline-hebrew-pack.gradle").is_file())
        self.assertFalse((ROOT.parent / "scripts/check_android_packaging.py").exists())
        ignore = (ROOT / ".gitignore").read_text()
        for entry in [".offline-hebrew-stage/", "keystore.properties", "*.jks", "*.keystore", "*.aab", "*.apk"]:
            self.assertIn(entry, ignore)
        readme = (ROOT / "README.md").read_text()
        self.assertIn("stage_offline_hebrew_pack.py stage --fetch --cache-dir", readme)

    def test_offline_hebrew_pack_cli_only_opt_in_pin_parity_and_fail_closed_staging(self):
        import importlib.util
        import json
        import subprocess
        import sys
        import tempfile
        import urllib.request

        app_gradle = APP_GRADLE.read_text()
        pack_gradle = (ROOT / "offline-hebrew-pack.gradle").read_text()
        self.assertIn("cliProjectProps['meetkitOfflineHebrewPack'] == 'true'", app_gradle)
        self.assertNotIn("project.hasProperty('meetkitOfflineHebrewPack')", app_gradle)
        self.assertIn("cliProjectProps.containsKey('meetkitPython')", app_gradle)
        self.assertNotIn("ProcessBuilder", app_gradle)
        self.assertIn("apply from: rootProject.file('offline-hebrew-pack.gradle')", app_gradle)
        self.assertIn("verifyAndMaterializeSnapshot", app_gradle)
        self.assertIn("verifyOfflineHebrewSnapshot", app_gradle)
        self.assertIn("verifyOfflineHebrewBundle", app_gradle)
        self.assertIn("SingleArtifact.BUNDLE", app_gradle)
        self.assertIn("signTask.intermediaryBundleFile", app_gradle)
        self.assertIn("MeetkitSnapshotCleanupService", app_gradle)
        self.assertNotIn("intermediary_bundle", app_gradle)
        self.assertIn("verifyBuiltAabBytes", app_gradle)
        self.assertIn("abiFilters 'arm64-v8a'", app_gradle)
        self.assertIn("StandardOpenOption.CREATE_NEW", pack_gradle)
        self.assertIn("verifyStrictBoundedZipCentralDirectory", pack_gradle)
        self.assertNotIn("JsonSlurper", pack_gradle)
        self.assertIn("snapshot_receipt_canonical_bytes_mismatch", pack_gradle)
        self.assertIn("snapshot_receipt_size_overflow", pack_gradle)
        self.assertIn("0x04034b50", pack_gradle)
        self.assertIn("zip_lfh_name_mismatch", pack_gradle)
        self.assertIn("zip_lfh_flags_mismatch", pack_gradle)
        self.assertIn("zip_lfh_method_mismatch", pack_gradle)
        self.assertIn("zip_lfh_size_or_crc_mismatch", pack_gradle)
        self.assertIn("zip_lfh_overlapping_entries", pack_gradle)
        self.assertNotIn(".replace('\\\\', '/')", pack_gradle)

        stager_path = ROOT / "tools/stage_offline_hebrew_pack.py"
        spec = importlib.util.spec_from_file_location("stage_offline_hebrew_pack", stager_path)
        stager = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(stager)

        # 100% pin parity between Python verifier/stager and Gradle pure-JVM verifier.
        for rel, (size, sha) in stager.PACK.ASSETS.items():
            self.assertIn(f"'{rel}': [size: {size}L, sha256: '{sha}']", pack_gradle)
        self.assertIn(
            f"'assets/NOTICES.txt': [size: {stager.NOTICE_PIN[0]}L, sha256: '{stager.NOTICE_PIN[1]}']",
            pack_gradle,
        )
        for name, (size, sha) in stager.PACK.NATIVE.items():
            self.assertIn(f"'arm64-v8a/{name}': [size: {size}L, sha256: '{sha}'", pack_gradle)
        self.assertIn(stager.PACK.CLASSES_SHA, pack_gradle)
        for name, jar_spec in stager.KOTLIN_JARS.items():
            self.assertIn(name, pack_gradle)
            self.assertIn(f"size: {jar_spec['size']}L", pack_gradle)
            self.assertIn(jar_spec["sha1"], pack_gradle)
            self.assertIn(jar_spec["sha256"], pack_gradle)

        # Every upstream URL must pass strict HTTPS + approved-host validation and have no main/master.
        all_urls = list(stager.AAR_URLS)
        for urls in stager.ASSET_URLS.values():
            all_urls.extend(urls)
        for jar_spec in stager.KOTLIN_JARS.values():
            all_urls.extend(jar_spec["urls"])
        for url in all_urls:
            stager.validate_approved_https_url(url)
            self.assertNotIn("/main/", url)
            self.assertNotIn("/master/", url)

        # Redirect & URL allowlist policy checks (offline, zero network).
        stager.validate_approved_https_url("https://us.gcp.cdn.hf.co/xet-bridge-us/abc")
        stager.validate_approved_https_url("https://release-assets.githubusercontent.com/file")
        for bad_url in [
            "http://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.4/sherpa-onnx-2.0.4.aar",
            "https://evil.example.com/sherpa-onnx-2.0.4.aar",
            "https://cdn.hf.co.evil.example/model.onnx",
            "https://user:pass@github.com/file",
            "https://github.com:8443/file",
            "ftp://github.com/file",
        ]:
            with self.assertRaises(ValueError, msg=f"Should reject {bad_url}"):
                stager.validate_approved_https_url(bad_url)

        handler = stager.StrictHttpsRedirectHandler(max_redirects=2)
        req0 = urllib.request.Request(
            "https://github.com/a",
            headers={"Authorization": "Bearer secret", "Cookie": "a=b"},
        )
        req1 = handler.redirect_request(req0, None, 302, "Found", {}, "https://release-assets.githubusercontent.com/b")
        self.assertIsNotNone(req1)
        self.assertIsNone(req1.get_header("Authorization"))
        self.assertIsNone(req1.get_header("Cookie"))
        with self.assertRaises(ValueError):
            handler.redirect_request(req0, None, 302, "Found", {}, "http://release-assets.githubusercontent.com/b")
        with self.assertRaises(ValueError):
            handler.redirect_request(req0, None, 302, "Found", {}, "https://unapproved.example.net/b")
        req2 = handler.redirect_request(req1, None, 302, "Found", {}, "https://objects.githubusercontent.com/c")
        with self.assertRaises(ValueError):
            handler.redirect_request(req2, None, 302, "Found", {}, "https://objects.githubusercontent.com/d")

        # Simulated Windows NTFS junction/reparse point detection (no OS dependency).
        from unittest import mock

        fake_reparse = mock.Mock(st_mode=0o040755, st_file_attributes=0x0400, st_reparse_tag=0xA0000003)
        with mock.patch.object(stager.os, "lstat", return_value=fake_reparse):
            self.assertTrue(stager._is_symlink_or_reparse(pathlib.Path("/tmp/fake-junction")))

        # Fail-closed walk error callback check.
        with self.assertRaises(ValueError):
            stager._walk_fail_closed(PermissionError("denied"))
        self.assertIn("onerror=_walk_fail_closed", stager_path.read_text())

        # Synthetic path-boundary sentinel tests (never touch tracked repo files).
        repo_root = ROOT.parent
        for forbidden_repo_path in [
            repo_root / "docs",
            repo_root / ".git",
            ROOT / "app",
            APP / "src",
            APP / "src" / "main",
            ROOT / "tools",
            ROOT,
            repo_root,
        ]:
            with self.assertRaises(ValueError, msg=f"Must reject stage_dir={forbidden_repo_path}"):
                stager._check_safe_stage_dir(forbidden_repo_path)
            with self.assertRaises(ValueError, msg=f"Must reject cache_dir={forbidden_repo_path}"):
                stager._check_safe_cache_dir(forbidden_repo_path)

        with tempfile.TemporaryDirectory() as tmp:
            scratch = pathlib.Path(tmp)
            cache = scratch / "cache"
            stage = scratch / "stage"

            # Valid disjoint paths under owned scratch root succeed validation.
            self.assertEqual(stager._check_safe_cache_dir(cache, scratch), cache)
            self.assertEqual(stager._check_safe_stage_dir(stage, cache, scratch), stage)

            # Reject cache/stage overlap (equal, ancestor, descendant) and scratch root itself.
            with self.assertRaises(ValueError):
                stager._check_safe_stage_dir(cache, cache, scratch)
            with self.assertRaises(ValueError):
                stager._check_safe_stage_dir(cache / "sub", cache, scratch)
            with self.assertRaises(ValueError):
                stager._check_safe_stage_dir(scratch, cache, scratch)
            with self.assertRaises(ValueError):
                stager._check_safe_cache_dir(scratch, scratch)

            # Reject symlinked stage dir, symlinked ancestor, and symlinked cache dir.
            real_target = scratch / "real-target"
            real_target.mkdir()
            sym_stage = scratch / "sym-stage"
            sym_stage.symlink_to(real_target)
            with self.assertRaises(ValueError):
                stager._check_safe_stage_dir(sym_stage, cache, scratch)
            with self.assertRaises(ValueError):
                stager._check_safe_stage_dir(sym_stage / "nested", cache, scratch)
            with self.assertRaises(ValueError):
                stager._check_safe_cache_dir(sym_stage, scratch)

            # Reject nested cache prefix symlinks (cache/kotlin and cache/assets/models) before any leaf I/O.
            nested_cache = scratch / "nested-sym-cache"
            (nested_cache / "assets").mkdir(parents=True)
            outside_target = scratch / "outside-sentinel"
            outside_target.mkdir()
            outside_keep = outside_target / "keep.txt"
            outside_keep.write_bytes(b"outside-cache-untouched")
            (nested_cache / "kotlin").symlink_to(outside_target)
            (nested_cache / "assets" / "models").symlink_to(outside_target)
            with self.assertRaises(ValueError):
                stager._verify_fixed_cache_leaf(nested_cache, ("kotlin", "kotlin-stdlib-1.7.20.jar"))
            with self.assertRaises(ValueError):
                stager._verify_fixed_cache_leaf(nested_cache, ("assets", "models", "tokens.txt"))
            self.assertEqual(outside_keep.read_bytes(), b"outside-cache-untouched")

            # Reject unrelated pre-existing directory WITHOUT deleting or modifying its sentinel file.
            unrelated = scratch / "unrelated-dir"
            unrelated.mkdir()
            sentinel = unrelated / "important-user-file.txt"
            sentinel.write_bytes(b"keep-me-intact")
            with self.assertRaises(ValueError):
                stager.stage_pack(cache, unrelated, fetch=False, scratch_root=scratch)
            self.assertTrue(sentinel.is_file())
            self.assertEqual(sentinel.read_bytes(), b"keep-me-intact")

            # Reject marker + unrelated nested files under EACH allowed top-level directory, preserving every byte.
            for label, nested_rel in [
                ("nested-assets", "assets/models/user-data/keep.txt"),
                ("nested-jnilibs", "jniLibs/arm64-v8a/keep.txt"),
                ("nested-libs", "libs/keep.txt"),
            ]:
                nested_dir = scratch / label
                (nested_dir / "assets" / "models").mkdir(parents=True)
                (nested_dir / "assets" / "licenses").mkdir(parents=True)
                (nested_dir / "jniLibs" / "arm64-v8a").mkdir(parents=True)
                (nested_dir / "libs").mkdir(parents=True)
                (nested_dir / stager.STAGE_MARKER_NAME).write_bytes(stager.STAGE_MARKER_BYTES)
                nested_file = nested_dir / nested_rel
                nested_file.parent.mkdir(parents=True, exist_ok=True)
                nested_file.write_bytes(b"preserve-nested-sentinel")
                with self.assertRaises(ValueError, msg=f"Must reject {nested_rel}"):
                    stager.stage_pack(cache, nested_dir, fetch=False, scratch_root=scratch)
                self.assertTrue(nested_file.is_file())
                self.assertEqual(nested_file.read_bytes(), b"preserve-nested-sentinel")

            # Hardlink alias rejection (st_nlink > 1).
            hl_src = scratch / "hl-source.txt"
            hl_src.write_bytes(b"hardlink-data")
            hl_dup = scratch / "hl-dup.txt"
            os.link(hl_src, hl_dup)
            with self.assertRaises(ValueError):
                stager._open_regular_single_link_readonly(hl_dup, "hl-dup.txt")

            # Fail-before-swap preservation: existing directory survives a failed re-stage intact.
            prev_owned = scratch / "prev-owned-stage"
            (prev_owned / "assets").mkdir(parents=True)
            (prev_owned / stager.STAGE_MARKER_NAME).write_bytes(stager.STAGE_MARKER_BYTES)
            prev_marker_data = prev_owned / "assets" / "NOTICES.txt"
            prev_marker_data.write_bytes(b"prior-good-stage-sentinel")
            empty_cache = scratch / "empty-cache"
            with self.assertRaises(ValueError):
                stager.stage_pack(empty_cache, prev_owned, fetch=False, scratch_root=scratch)
            self.assertTrue(prev_marker_data.is_file())
            self.assertEqual(prev_marker_data.read_bytes(), b"prior-good-stage-sentinel")

            # Synthetic fail-closed negative tests on verify_stage (zero network).
            missing = scratch / "does-not-exist"
            res = subprocess.run(
                [sys.executable, str(stager_path), "verify", str(missing)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertEqual(json.loads(res.stdout)["state"], "HELD")

            def make_bad_tree(name: str):
                d = scratch / name
                (d / "assets" / "models").mkdir(parents=True)
                (d / "assets" / "licenses").mkdir(parents=True)
                (d / "jniLibs" / "arm64-v8a").mkdir(parents=True)
                (d / "libs").mkdir(parents=True)
                (d / stager.STAGE_MARKER_NAME).write_bytes(stager.STAGE_MARKER_BYTES)
                for rel in stager.PACK.ASSETS:
                    (d / rel).write_bytes(b"bad-bytes")
                (d / "assets" / "NOTICES.txt").write_bytes(stager.PACK.NOTICE.read_bytes())
                for so in stager.PACK.NATIVE:
                    (d / "jniLibs" / "arm64-v8a" / so).write_bytes(b"bad-so")
                (d / "libs" / "sherpa-onnx-classes.jar").write_bytes(b"bad-jar")
                for jar in stager.KOTLIN_JARS:
                    (d / "libs" / jar).write_bytes(b"bad-kotlin")
                return d

            t0 = make_bad_tree("missing-marker")
            (t0 / stager.STAGE_MARKER_NAME).unlink()
            with self.assertRaises(ValueError):
                stager.verify_stage(t0)

            t1 = make_bad_tree("altered-model")
            with self.assertRaises(ValueError):
                stager.verify_stage(t1)

            t2 = make_bad_tree("missing-notice")
            (t2 / "assets" / "NOTICES.txt").unlink()
            with self.assertRaises(ValueError):
                stager.verify_stage(t2)

            t3 = make_bad_tree("extra-abi")
            (t3 / "jniLibs" / "x86_64").mkdir()
            (t3 / "jniLibs" / "x86_64" / "libonnxruntime.so").write_bytes(b"x86")
            with self.assertRaises(ValueError):
                stager.verify_stage(t3)

            t4 = make_bad_tree("symlink-asset")
            target = scratch / "outside.txt"
            target.write_bytes(b"outside")
            (t4 / "assets" / "NOTICES.txt").unlink()
            (t4 / "assets" / "NOTICES.txt").symlink_to(target)
            with self.assertRaises(ValueError):
                stager.verify_stage(t4)

            # Finding #1 regression: stage-receipt.json must match exact canonical bytes;
            # non-JSON/altered receipt fails verification and is NEVER deleted by cleanup/replace.
            good_receipt_path = scratch / "good-stage-receipt.json"
            good_receipt_path.write_bytes(stager._expected_stage_receipt_bytes())
            stager._verify_stage_receipt_file(good_receipt_path)

            t5 = make_bad_tree("bad-receipt-stage")
            bad_receipt_sentinel = b"not-json-important-user-file\n"
            (t5 / "stage-receipt.json").write_bytes(bad_receipt_sentinel)
            fake_elf_loads = iter([
                stager.EXPECTED_ELF_LOADS["libonnxruntime.so"],
                stager.EXPECTED_ELF_LOADS["libsherpa-onnx-jni.so"],
            ])
            with (
                mock.patch.object(stager, "_verify_file", return_value=b"ok"),
                mock.patch.object(
                    stager,
                    "_verify_classes_jar",
                    return_value=(stager.CLASSES_JAR_SIZE, stager.PACK.CLASSES_SHA),
                ),
                mock.patch.object(
                    stager.PACK,
                    "elf_arm64",
                    side_effect=lambda _raw: next(fake_elf_loads),
                ),
            ):
                with self.assertRaisesRegex(ValueError, "stage_receipt_size_mismatch"):
                    stager.verify_stage(t5)
            self.assertEqual((t5 / "stage-receipt.json").read_bytes(), bad_receipt_sentinel)

            with (
                mock.patch.object(
                    stager,
                    "_verify_classes_jar",
                    return_value=(stager.CLASSES_JAR_SIZE, stager.PACK.CLASSES_SHA),
                ),
                mock.patch.object(
                    stager.PACK,
                    "elf_arm64",
                    side_effect=lambda _raw: stager.EXPECTED_ELF_LOADS["libonnxruntime.so"]
                    if _raw == b"onnx"
                    else stager.EXPECTED_ELF_LOADS["libsherpa-onnx-jni.so"],
                ),
            ):
                # Make _verify_file return marker for onnx vs jni so both ELF counts match.
                def _fake_verify(path, _sz, _sha, _sha1=None, collect=False):
                    if not collect:
                        return None
                    return b"onnx" if path.name == "libonnxruntime.so" else b"jni"

                with mock.patch.object(stager, "_verify_file", side_effect=_fake_verify):
                    with self.assertRaisesRegex(ValueError, "stage_receipt_size_mismatch"):
                        stager._remove_verified_owned_stage(t5)
                    self.assertEqual((t5 / "stage-receipt.json").read_bytes(), bad_receipt_sentinel)
                    with self.assertRaisesRegex(ValueError, "stage_receipt_size_mismatch"):
                        stager.stage_pack(cache, t5, fetch=False, scratch_root=scratch)
                    self.assertEqual((t5 / "stage-receipt.json").read_bytes(), bad_receipt_sentinel)
                    # Same-length mutated receipt must fail canonical byte check and remain untouched.
                    mutated_same_len = bytearray(stager._expected_stage_receipt_bytes())
                    mutated_same_len[0] = ord("X")
                    (t5 / "stage-receipt.json").write_bytes(bytes(mutated_same_len))
                    with self.assertRaisesRegex(ValueError, "stage_receipt_bytes_mismatch"):
                        stager.verify_stage(t5, require_receipt=True)
                    self.assertEqual((t5 / "stage-receipt.json").read_bytes(), bytes(mutated_same_len))
                    # Missing stage-receipt.json must also fail when require_receipt=True.
                    (t5 / "stage-receipt.json").unlink()
                    with self.assertRaisesRegex(ValueError, "stage_missing_required_files"):
                        stager.verify_stage(t5, require_receipt=True)

            # Finding #2 regression: download deadline must be enforced AFTER every blocking read
            # (including EOF returning after 180s) and BEFORE atomic os.replace promotion.
            dl_cache = scratch / "dl-deadline-cache"
            dl_cache.mkdir()
            payload = b"hello-deadline-test"
            payload_sha256 = hashlib.sha256(payload).hexdigest()

            class _SlowEofResponse:
                def __init__(self, clock_box, expire_on_first_chunk=False):
                    self._clock = clock_box
                    self._expire_on_first = expire_on_first_chunk
                    self._step = 0
                    self.fp = None

                def __enter__(self):
                    return self

                def __exit__(self, *_exc):
                    return False

                def geturl(self):
                    return "https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.4/test.bin"

                def read(self, _n):
                    self._step += 1
                    if self._step == 1:
                        self._clock[0] = 1181.0 if self._expire_on_first else 1001.0
                        return payload
                    self._clock[0] = 1181.0
                    return b""

            for case_name, expire_first in [("eof_after_deadline", False), ("chunk_after_deadline", True)]:
                clock = [1000.0]
                fake_opener = mock.Mock()
                fake_opener.open.side_effect = lambda _req, timeout=None: _SlowEofResponse(
                    clock, expire_on_first_chunk=expire_first
                )
                rel = ("kotlin", f"{case_name}.bin")
                dest = dl_cache / rel[0] / rel[1]
                with (
                    mock.patch.object(stager, "_build_strict_opener", return_value=fake_opener),
                    mock.patch.object(stager.time, "monotonic", side_effect=lambda: clock[0]),
                ):
                    with self.assertRaisesRegex(ValueError, "download_deadline_exceeded", msg=case_name):
                        stager._download_verified(
                            ("https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.4/test.bin",),
                            dl_cache,
                            rel,
                            len(payload),
                            payload_sha256,
                        )
                self.assertFalse(dest.exists(), f"{case_name} must not promote destination file")

    def test_privacy_and_release_docs_disclose_screen_off_optional_routes_and_asr_gap(self):
        repo = ROOT.parent
        privacy = (repo / "docs/PRIVACY_POLICY.md").read_text()
        guide = (repo / "docs/GOOGLE_PLAY_RELEASE.md").read_text()
        for doc in (privacy, guide):
            self.assertIn("com.meetmekit.app", doc)
            self.assertIn("screen is off", doc.lower())
            self.assertIn("private https", doc.lower())
            self.assertIn("agent", doc.lower())
            self.assertIn("Agree & start meeting", doc)
            self.assertNotIn("check the explicit participant consent confirmation", doc.lower())
            self.assertNotIn("check explicit participant consent", doc.lower())
        self.assertIn("gradle.startParameter.projectProperties", guide)
        self.assertIn("offline_hebrew_pack.py", guide)
        self.assertIn("stage_offline_hebrew_pack.py", guide)
        self.assertIn("offline-hebrew-pack.gradle", guide)
        self.assertIn("same-uid", guide.lower())
        self.assertIn("development-signed", guide.lower())
        self.assertIn("splitSourceDirs", guide)
        self.assertIn("16 KB", guide)
        self.assertIn("side-by-side", guide.lower())


if __name__ == "__main__":
    unittest.main()
