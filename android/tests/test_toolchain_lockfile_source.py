import hashlib
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from unittest import mock

ANDROID_ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = ANDROID_ROOT.parent
LOCKFILE = ANDROID_ROOT / "toolchain-pins.json"
BOOTSTRAP_SCRIPT = ANDROID_ROOT / "tools" / "bootstrap_android_toolchain.py"
CACHE_DOC = REPO_ROOT / "docs" / "LOCAL_TOOLCHAIN_CACHE.md"


def _load_bootstrap():
    spec = importlib.util.spec_from_file_location("bootstrap_android_toolchain", BOOTSTRAP_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


class ToolchainLockfileSourceTest(unittest.TestCase):
    def test_lockfile_schema_immutable_vs_mutable_partial_recovery_and_repo_only_scope(self):
        boot = _load_bootstrap()
        lock, lock_sha = boot.load_and_validate_lockfile(LOCKFILE)
        self.assertRegex(lock_sha, r"^[0-9a-f]{64}$")

        # Partial warm-cache recovery scope MUST be explicit and never claim fresh-cloud completion.
        rec = lock["recovery_scope"]
        self.assertEqual(rec["mode"], "partial_warm_cache_verifier_not_fresh_cloud_recovery")
        self.assertIs(rec["fresh_cloud_recovery_complete"], False)
        for gap in (
            "upstream_sdk_platform_and_build_tools_download_archives",
            "executed_sdk_host_binaries_aapt2_zipalign_adb",
            "host_jdk_distribution_archive_and_os_packages",
            "extracted_gradle_distribution_and_maven_agp_dependency_closure",
        ):
            self.assertIn(gap, rec["unverified_fresh_cloud_gaps"])

        # Mutable host/plugin/catalog constraints MUST NOT be labeled as immutable pins.
        for cname in ("os_reference", "jdk", "python", "agp_plugin", "android_sdk_catalog_packages"):
            c = lock["declared_constraints"][cname]
            self.assertIs(c["immutable_pin"], False, f"{cname} must not be marked immutable")
            self.assertEqual(c["pin_class"], "declared_constraint_not_immutable_artifact")

        # SDK license policy must forbid embedding/auto-accepting licenses.
        self.assertIs(lock["security_policy"]["embed_sdk_licenses"], False)
        self.assertEqual(
            lock["declared_constraints"]["android_sdk_catalog_packages"]["license_policy"],
            "owner_interactive_acceptance_required_never_embedded",
        )

        # Verify 100% repo pin parity (wrapper jar, wrapper properties, AGP, build-config, offline Hebrew pack).
        repo_res = boot.verify_repo_pins(lock, repo_root=REPO_ROOT)
        self.assertEqual(repo_res["offline_pack_pin_parity"], "EXACT_MATCH")

        # Cross-check parity with android/offline-hebrew-pack.gradle constants as well.
        pack_gradle = (ANDROID_ROOT / "offline-hebrew-pack.gradle").read_text(encoding="utf-8")
        p_lock = lock["immutable_artifacts"]["offline_hebrew_pack"]
        for rel, spec in p_lock["assets"].items():
            self.assertIn(f"'{rel}': [size: {spec['bytes']}L, sha256: '{spec['sha256']}']", pack_gradle)
        self.assertIn(
            f"'assets/NOTICES.txt': [size: {p_lock['notices']['bytes']}L, sha256: '{p_lock['notices']['sha256']}']",
            pack_gradle,
        )
        for so_name, spec in p_lock["native"].items():
            self.assertIn(
                f"'arm64-v8a/{so_name}': [size: {spec['bytes']}L, sha256: '{spec['sha256']}', loads: {spec['elf_load_segments_16k']}]",
                pack_gradle,
            )
        self.assertIn(p_lock["classes_jar"]["sha256"], pack_gradle)
        for jname, spec in p_lock["kotlin_jars"].items():
            self.assertIn(jname, pack_gradle)
            self.assertIn(spec["sha256"], pack_gradle)
            self.assertIn(spec["sha1"], pack_gradle)

        # Explicit --scope repo-only returns REPO_PINS_VERIFIED_ONLY (never claims full verification).
        proc = subprocess.run(
            [sys.executable, str(BOOTSTRAP_SCRIPT), "verify", "--scope", "repo-only"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["state"], "REPO_PINS_VERIFIED_ONLY")
        self.assertEqual(out["scope"], "repo-only")
        self.assertIs(out["full_toolchain_verified"], False)
        self.assertIs(out["warm_cache_checks_passed"], False)
        self.assertIs(out["gradle_distribution_verified"], False)
        self.assertIs(out["gradle_dependency_closure_verified"], False)
        self.assertIs(out["recovery_scope"]["fresh_cloud_recovery_complete"], False)
        self.assertIn("sdk_root", out["unverified_in_repo_only_scope"])
        self.assertIn("jdk", out["unverified_in_repo_only_scope"])

        # Passing local cache args to --scope repo-only must fail closed.
        proc_bad = subprocess.run(
            [sys.executable, str(BOOTSTRAP_SCRIPT), "verify", "--scope", "repo-only", "--sdk-root", "/tmp/x"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_bad.returncode, 1)
        self.assertIn("repo_only_scope_forbids_local_cache_args", json.loads(proc_bad.stdout)["reason"])

    def test_missing_sdk_missing_or_unparseable_jdk_and_missing_tools_fail_closed_in_full_mode(self):
        boot = _load_bootstrap()
        lock, _ = boot.load_and_validate_lockfile(LOCKFILE)

        # Full verify with NO ANDROID_HOME/ANDROID_SDK_ROOT and NO --sdk-root MUST fail closed.
        clean_env = {k: v for k, v in os.environ.items() if k not in ("ANDROID_HOME", "ANDROID_SDK_ROOT")}
        proc_no_sdk = subprocess.run(
            [sys.executable, str(BOOTSTRAP_SCRIPT), "verify", "--scope", "full"],
            env=clean_env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_no_sdk.returncode, 1)
        out_no_sdk = json.loads(proc_no_sdk.stdout)
        self.assertEqual(out_no_sdk["state"], "HELD")
        self.assertIn("sdk_root_required_for_full_verification", out_no_sdk["reason"])

        # Full verify with SDK present but missing --tools-dir MUST fail closed.
        proc_no_tools = subprocess.run(
            [sys.executable, str(BOOTSTRAP_SCRIPT), "verify", "--scope", "full", "--sdk-root", "/tmp/any-sdk"],
            env=clean_env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_no_tools.returncode, 1)
        out_no_tools = json.loads(proc_no_tools.stdout)
        self.assertEqual(out_no_tools["state"], "HELD")
        self.assertIn("tools_dir_required_for_full_verification", out_no_tools["reason"])

        # bootstrap with NO SDK resolved MUST fail closed (never returns full success without SDK).
        with tempfile.TemporaryDirectory() as tmp:
            proc_boot_no_sdk = subprocess.run(
                [sys.executable, str(BOOTSTRAP_SCRIPT), "bootstrap", "--tools-dir", str(pathlib.Path(tmp) / "tools")],
                env=clean_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_boot_no_sdk.returncode, 1)
            out_boot = json.loads(proc_boot_no_sdk.stdout)
            self.assertEqual(out_boot["state"], "HELD")
            self.assertIn("sdk_root_required_for_bootstrap", out_boot["reason"])

        # Missing java binary -> HELD
        with mock.patch.object(boot.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "jdk_java_missing"):
                boot.detect_host_constraints(lock, require_jdk=True)

        # Unparseable java -version output -> HELD
        fake_bad_java = mock.Mock(returncode=0, stdout="", stderr="openjdk unknown build")
        with (
            mock.patch.object(boot.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"),
            mock.patch.object(boot.subprocess, "run", return_value=fake_bad_java),
        ):
            with self.assertRaisesRegex(ValueError, "jdk_version_unparseable"):
                boot.detect_host_constraints(lock, require_jdk=True)

        # Missing javac binary -> HELD
        fake_ok_java = mock.Mock(returncode=0, stdout="", stderr='openjdk version "21.0.13"')
        with (
            mock.patch.object(boot.shutil, "which", side_effect=lambda name: "/usr/bin/java" if name == "java" else None),
            mock.patch.object(boot.subprocess, "run", return_value=fake_ok_java),
        ):
            with self.assertRaisesRegex(ValueError, "jdk_javac_missing"):
                boot.detect_host_constraints(lock, require_jdk=True)

        # Mismatched java vs javac major version -> HELD
        fake_mismatch_javac = mock.Mock(returncode=0, stdout="javac 17.0.9\n", stderr="")
        with (
            mock.patch.object(boot.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"),
            mock.patch.object(boot.subprocess, "run", side_effect=[fake_ok_java, fake_mismatch_javac]),
        ):
            with self.assertRaisesRegex(ValueError, "jdk_java_javac_major_mismatch"):
                boot.detect_host_constraints(lock, require_jdk=True)

    def test_no_secrets_private_paths_or_unlawful_sdk_license_embedding_in_added_files(self):
        for path in (LOCKFILE, BOOTSTRAP_SCRIPT, CACHE_DOC):
            self.assertTrue(path.is_file(), f"Missing {path}")
            txt = path.read_text(encoding="utf-8")
            self.assertNotIn("BEGIN PRIVATE KEY", txt)
            self.assertNotIn("BEGIN RSA PRIVATE KEY", txt)
            self.assertNotIn("/home/antigravity", txt)
            if path != CACHE_DOC:
                self.assertNotIn("yes | sdkmanager", txt.lower())
            self.assertNotIn("24333f8a63b6825ea9c5514f83c2829b004d1fee", txt)
        doc_txt = CACHE_DOC.read_text(encoding="utf-8")
        self.assertIn("immutable_pin: false", doc_txt)
        self.assertIn("NOT fresh-cloud recovery", doc_txt)
        self.assertIn("REPO_PINS_VERIFIED_ONLY", doc_txt)
        self.assertIn("WARM_CACHE_TOOLCHAIN_VERIFIED", doc_txt)
        self.assertIn("sdkmanager", doc_txt)
        self.assertIn("emit-cache-manifest", doc_txt)
        self.assertIn("--offline", doc_txt)

    def test_success_status_preserves_partial_warm_scope(self):
        import io
        from contextlib import redirect_stdout
        boot = _load_bootstrap()
        lock, lock_sha = boot.load_and_validate_lockfile(LOCKFILE)
        for scope, extra, expected in (
            ("repo-only", [], False),
            ("full", ["--sdk-root", "synthetic-sdk", "--tools-dir", "synthetic-tools"], True),
        ):
            out = io.StringIO()
            with mock.patch.object(sys, "argv", [str(BOOTSTRAP_SCRIPT), "verify", "--scope", scope] + extra), \
                mock.patch.object(boot, "load_and_validate_lockfile", return_value=(lock,lock_sha)), \
                mock.patch.object(boot, "verify_repo_pins", return_value={}), \
                mock.patch.object(boot, "detect_host_constraints", return_value={}), \
                mock.patch.object(boot, "verify_sdk_root", return_value={}), \
                mock.patch.object(boot, "verify_bundletool", return_value={}), redirect_stdout(out):
                self.assertEqual(boot.main(), 0)
            result=json.loads(out.getvalue())
            self.assertIs(result["full_toolchain_verified"], False)
            self.assertIs(result["warm_cache_checks_passed"], expected)
            self.assertIs(result["gradle_distribution_verified"], False)
            self.assertIs(result["gradle_dependency_closure_verified"], False)
            self.assertIs(result["recovery_scope"]["fresh_cloud_recovery_complete"], False)
        status=boot.verification_status(True)
        self.assertIs(status["warm_cache_checks_passed"], True)
        self.assertIs(status["full_toolchain_verified"], False)
        self.assertIs(status["gradle_distribution_verified"], False)
        self.assertIs(status["gradle_dependency_closure_verified"], False)
        # Ordinary successful offline bootstrap on a synthetic existing tool.
        # Mock exact byte verifiers here; this regression only tests status scope.
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            tools=root/"tools"
            tools.mkdir()
            (tools/lock["immutable_artifacts"]["bundletool_jar"]["filename"]).write_bytes(b"synthetic")
            with mock.patch.object(boot, "load_and_validate_lockfile", return_value=(lock,lock_sha)), \
                mock.patch.object(boot, "verify_repo_pins", return_value={}), \
                mock.patch.object(boot, "detect_host_constraints", return_value={}), \
                mock.patch.object(boot, "verify_sdk_root", return_value={}), \
                mock.patch.object(boot, "_verify_file_exact", return_value=(9,"synthetic")), \
                mock.patch.object(boot, "_download_verified_tool", side_effect=AssertionError("no network")):
                got=boot.bootstrap_toolchain(LOCKFILE,REPO_ROOT,root/"sdk",tools,None,None,None,None,False)
            self.assertEqual(got["bundletool"]["status"], "reused_verified")
            self.assertIs(got["full_toolchain_verified"], False)
            self.assertIs(got["warm_cache_checks_passed"], True)
            self.assertIs(got["gradle_distribution_verified"], False)
            self.assertIs(got["gradle_dependency_closure_verified"], False)

    def test_strict_json_rejects_duplicate_keys_floats_and_non_finite_constants(self):
        boot = _load_bootstrap()
        with self.assertRaisesRegex(ValueError, "duplicate_json_key"):
            boot._strict_json_loads(b'{"a": 1, "a": 2}', "dup")
        with self.assertRaisesRegex(ValueError, "float_not_allowed"):
            boot._strict_json_loads(b'{"a": 12.9}', "flt")
        with self.assertRaisesRegex(ValueError, "non_finite_json_constant"):
            boot._strict_json_loads(b'{"a": NaN}', "nan")

    def test_synthetic_repeatability_single_pass_hashing_bounded_walk_checksums_and_no_secrets(self):
        boot = _load_bootstrap()
        real_lock, _ = boot.load_and_validate_lockfile(LOCKFILE)

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fake_sdk = root / "sdk"
            fake_tools = root / "tools"
            fake_pack_cache = root / "pack-cache"
            fake_gradle = root / "gradle-home"
            (fake_gradle / "caches").mkdir(parents=True)

            jar_bytes = b"PK\x03\x04synthetic-android-36-jar-bytes"
            (fake_sdk / "platforms" / "android-36").mkdir(parents=True)
            (fake_sdk / "platforms" / "android-36" / "android.jar").write_bytes(jar_bytes)
            (fake_sdk / "platforms" / "android-36" / "source.properties").write_text(
                "\n".join(
                    [
                        "Pkg.Desc=Android SDK Platform 16",
                        "Platform.Version=16",
                        "Pkg.Revision=2",
                        "AndroidVersion.ApiLevel=36",
                        "AndroidVersion.ExtensionLevel=17",
                        "AndroidVersion.IsBaseSdk=true",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            (fake_sdk / "build-tools" / "35.0.0").mkdir(parents=True)
            for tool_name in ("zipalign", "aapt2"):
                tp = fake_sdk / "build-tools" / "35.0.0" / tool_name
                tp.write_bytes(b"#!/bin/sh\nexit 0\n")
                tp.chmod(0o755)
            (fake_sdk / "platform-tools").mkdir(parents=True)
            adb = fake_sdk / "platform-tools" / "adb"
            adb.write_bytes(b"#!/bin/sh\nexit 0\n")
            adb.chmod(0o755)

            bt_bytes = b"PK\x03\x04synthetic-bundletool-1.18.3"
            fake_tools.mkdir(parents=True)
            bt_path = fake_tools / "bundletool-all-1.18.3.jar"
            bt_path.write_bytes(bt_bytes)

            aar_bytes = b"synthetic-aar"
            (fake_pack_cache / "kotlin").mkdir(parents=True)
            (fake_pack_cache / "assets" / "models").mkdir(parents=True)
            (fake_pack_cache / "assets" / "licenses").mkdir(parents=True)
            (fake_pack_cache / "sherpa-onnx-2.0.4.aar").write_bytes(aar_bytes)

            syn_lock = json.loads(json.dumps(real_lock))
            syn_lock["immutable_artifacts"]["android_platform_36_jar"]["bytes"] = len(jar_bytes)
            syn_lock["immutable_artifacts"]["android_platform_36_jar"]["sha256"] = _sha256(jar_bytes)
            syn_lock["immutable_artifacts"]["bundletool_jar"]["bytes"] = len(bt_bytes)
            syn_lock["immutable_artifacts"]["bundletool_jar"]["sha256"] = _sha256(bt_bytes)
            syn_lock["immutable_artifacts"]["offline_hebrew_pack"]["aar"]["bytes"] = len(aar_bytes)
            syn_lock["immutable_artifacts"]["offline_hebrew_pack"]["aar"]["sha256"] = _sha256(aar_bytes)

            for jname, jspec in syn_lock["immutable_artifacts"]["offline_hebrew_pack"]["kotlin_jars"].items():
                jb = f"synthetic-{jname}".encode("utf-8")
                (fake_pack_cache / jspec["cache_relpath"]).write_bytes(jb)
                jspec["bytes"] = len(jb)
                jspec["sha256"] = _sha256(jb)
                jspec["sha1"] = _sha1(jb)

            for rel, aspec in syn_lock["immutable_artifacts"]["offline_hebrew_pack"]["assets"].items():
                ab = f"synthetic-{rel}".encode("utf-8")
                p = fake_pack_cache / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(ab)
                aspec["bytes"] = len(ab)
                aspec["sha256"] = _sha256(ab)

            syn_lock_path = root / "synthetic-toolchain-pins.json"
            syn_lock_path.write_bytes((json.dumps(syn_lock, indent=2, sort_keys=True) + "\n").encode("utf-8"))
            loaded_lock, loaded_sha = boot.load_and_validate_lockfile(syn_lock_path)

            fake_host = {
                "immutable_pin": False,
                "pin_class": "declared_constraint_not_immutable_artifact",
                "python_version": "3.12.0",
                "jdk_checked": True,
                "jdk_major": 21,
                "javac_major": 21,
            }

            with (
                mock.patch.object(boot, "verify_repo_pins", return_value={"offline_pack_pin_parity": "EXACT_MATCH"}),
                mock.patch.object(boot, "detect_host_constraints", return_value=fake_host),
            ):
                # 1. Repeatability: emit cache manifest twice -> byte-identical output, zero host paths/secrets.
                m1 = boot.build_sanitized_cache_manifest(
                    loaded_lock,
                    loaded_sha,
                    repo_root=REPO_ROOT,
                    sdk_root=fake_sdk,
                    tools_dir=fake_tools,
                    pack_cache_dir=fake_pack_cache,
                    gradle_user_home=fake_gradle,
                )
                m2 = boot.build_sanitized_cache_manifest(
                    loaded_lock,
                    loaded_sha,
                    repo_root=REPO_ROOT,
                    sdk_root=fake_sdk,
                    tools_dir=fake_tools,
                    pack_cache_dir=fake_pack_cache,
                    gradle_user_home=fake_gradle,
                )
                self.assertEqual(m1, m2)
                m_text = m1.decode("utf-8")
                self.assertNotIn(str(root), m_text)
                self.assertNotIn(str(REPO_ROOT), m_text)
                self.assertIn("pack-cache/assets/models/tokens.txt", m_text)
                self.assertIn('"immutable_pin": false', m_text)

                m_path = root / "cache-manifest.json"
                m_path.write_bytes(m1)
                vres = boot.verify_cache_manifest(
                    m_path,
                    loaded_lock,
                    loaded_sha,
                    repo_root=REPO_ROOT,
                    sdk_root=fake_sdk,
                    tools_dir=fake_tools,
                    pack_cache_dir=fake_pack_cache,
                )
                self.assertEqual(vres["verified_entries"], 19)

                # 2. Single-pass hashing proof: during bootstrap --manifest-out, each pinned asset/tool/SDK
                # file is opened & hashed ONCE (zero duplicate full-model hash passes!).
                boot_manifest = root / "boot-manifest.json"
                open_counts: dict[str, int] = {}
                orig_open = boot._open_regular_single_link_readonly

                def _counting_open(path, label):
                    key = os.path.abspath(str(path))
                    open_counts[key] = open_counts.get(key, 0) + 1
                    return orig_open(path, label)

                with (
                    mock.patch.object(boot, "_open_regular_single_link_readonly", side_effect=_counting_open),
                    mock.patch.object(boot, "_download_verified_tool", side_effect=AssertionError("must not download")),
                ):
                    r1 = boot.bootstrap_toolchain(
                        lockfile_path=syn_lock_path,
                        repo_root=REPO_ROOT,
                        sdk_root=fake_sdk,
                        tools_dir=fake_tools,
                        pack_cache_dir=fake_pack_cache,
                        stage_dir=None,
                        gradle_user_home=fake_gradle,
                        manifest_out=boot_manifest,
                        fetch=False,
                    )
                self.assertEqual(r1["bundletool"]["status"], "reused_verified")
                self.assertIs(r1["offline_hebrew_pack_verified"], True)
                self.assertIs(r1["recovery_scope"]["fresh_cloud_recovery_complete"], False)
                for checked_file in (
                    fake_sdk / "platforms" / "android-36" / "android.jar",
                    bt_path,
                    fake_pack_cache / "sherpa-onnx-2.0.4.aar",
                    fake_pack_cache / "assets" / "models" / "encoder.int8.onnx",
                    fake_pack_cache / "kotlin" / "kotlin-stdlib-1.7.20.jar",
                ):
                    self.assertEqual(
                        open_counts.get(os.path.abspath(str(checked_file)), 0),
                        1,
                        f"Expected single hash pass for {checked_file.name}",
                    )

                # Idempotent second offline bootstrap produces byte-identical manifest.
                b1 = boot_manifest.read_bytes()
                with mock.patch.object(boot, "_download_verified_tool", side_effect=AssertionError("must not download")):
                    r2 = boot.bootstrap_toolchain(
                        lockfile_path=syn_lock_path,
                        repo_root=REPO_ROOT,
                        sdk_root=fake_sdk,
                        tools_dir=fake_tools,
                        pack_cache_dir=fake_pack_cache,
                        stage_dir=None,
                        gradle_user_home=fake_gradle,
                        manifest_out=boot_manifest,
                        fetch=False,
                    )
                self.assertEqual(r2["bundletool"]["status"], "reused_verified")
                self.assertEqual(b1, boot_manifest.read_bytes())

                # 3. Bounded cache walk checks (depth cap & entry cap fail closed).
                deep_dir = root / "deep-tools"
                deep_leaf = deep_dir / "a" / "b" / "c" / "d" / "e"
                deep_leaf.mkdir(parents=True)
                with self.assertRaisesRegex(ValueError, "cache_walk_depth_exceeded"):
                    boot._scan_dir_no_symlinks_or_secrets(deep_dir, loaded_lock["security_policy"]["forbidden_cache_patterns"], "deep")

                wide_dir = root / "wide-tools"
                wide_dir.mkdir()
                for idx in range(boot.MAX_SCAN_ENTRIES + 2):
                    (wide_dir / f"f{idx}.txt").write_bytes(b"x")
                with self.assertRaisesRegex(ValueError, "cache_walk_entries_exceeded"):
                    boot._scan_dir_no_symlinks_or_secrets(wide_dir, loaded_lock["security_policy"]["forbidden_cache_patterns"], "wide")

                # 4. Missing bundletool in offline mode must fail closed.
                with self.assertRaisesRegex(ValueError, "missing_artifact_offline"):
                    boot.bootstrap_toolchain(
                        lockfile_path=syn_lock_path,
                        repo_root=REPO_ROOT,
                        sdk_root=fake_sdk,
                        tools_dir=root / "empty-tools",
                        pack_cache_dir=None,
                        stage_dir=None,
                        gradle_user_home=None,
                        manifest_out=None,
                        fetch=False,
                    )

                # 5. Fail-closed checksum & manifest tamper checks.
                jar_p = fake_sdk / "platforms" / "android-36" / "android.jar"
                orig_jar = jar_p.read_bytes()
                jar_p.write_bytes(bytes([orig_jar[0] ^ 0xFF]) + orig_jar[1:])
                with self.assertRaisesRegex(ValueError, "sha256_mismatch"):
                    boot.verify_sdk_root(fake_sdk, loaded_lock)
                with self.assertRaisesRegex(ValueError, "sha256_mismatch"):
                    boot.verify_cache_manifest(m_path, loaded_lock, loaded_sha, REPO_ROOT, fake_sdk, fake_tools, fake_pack_cache)
                jar_p.write_bytes(orig_jar)

                sp_p = fake_sdk / "platforms" / "android-36" / "source.properties"
                orig_sp = sp_p.read_text(encoding="utf-8")
                sp_p.write_text(orig_sp.replace("AndroidVersion.ApiLevel=36", "AndroidVersion.ApiLevel=35"), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "android_36_source_prop_mismatch"):
                    boot.verify_sdk_root(fake_sdk, loaded_lock)
                sp_p.write_text(orig_sp, encoding="utf-8")

                bt_path.write_bytes(bytes([bt_bytes[0] ^ 0xAA]) + bt_bytes[1:])
                with self.assertRaisesRegex(ValueError, "sha256_mismatch"):
                    boot.verify_bundletool(fake_tools, loaded_lock)
                bt_path.write_bytes(bt_bytes)

                tok_p = fake_pack_cache / "assets" / "models" / "tokens.txt"
                orig_tok = tok_p.read_bytes()
                tok_p.write_bytes(bytes([orig_tok[0] ^ 0x55]) + orig_tok[1:])
                with self.assertRaisesRegex(ValueError, "sha256_mismatch"):
                    boot.verify_pack_cache(fake_pack_cache, loaded_lock)
                tok_p.write_bytes(orig_tok)

                bad_m = root / "bad-manifest.json"
                parsed_m = json.loads(m_text)
                parsed_m["lockfile_sha256"] = "0" * 64
                bad_m.write_text(json.dumps(parsed_m), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "cache_manifest_lockfile_sha256_mismatch"):
                    boot.verify_cache_manifest(bad_m, loaded_lock, loaded_sha, REPO_ROOT, fake_sdk, fake_tools, fake_pack_cache)

                parsed_m = json.loads(m_text)
                parsed_m["mutable_caches"]["gradle_user_home"]["immutable_pin"] = True
                bad_m.write_text(json.dumps(parsed_m), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "cache_manifest_mutable_cache_cannot_be_immutable"):
                    boot.verify_cache_manifest(bad_m, loaded_lock, loaded_sha, REPO_ROOT, fake_sdk, fake_tools, fake_pack_cache)

                for bad_key in ("/etc/passwd", "tools/../secret.txt", "tools/unknown.jar"):
                    parsed_m = json.loads(m_text)
                    parsed_m["immutable_entries"][bad_key] = {"bytes": 1, "immutable_pin": True, "sha256": "a" * 64}
                    bad_m.write_text(json.dumps(parsed_m), encoding="utf-8")
                    with self.assertRaises(ValueError, msg=f"Must reject key {bad_key}"):
                        boot.verify_cache_manifest(bad_m, loaded_lock, loaded_sha, REPO_ROOT, fake_sdk, fake_tools, fake_pack_cache)

                # 6. No-secrets enforcement in cache directories & manifest output names
                for secret_name in ("upload.jks", "keystore.properties", ".env", "priv.pem", "my_auth_token.txt"):
                    sec = fake_tools / secret_name
                    sec.write_bytes(b"secret")
                    with self.assertRaisesRegex(ValueError, "forbidden_secret_entry", msg=secret_name):
                        boot.verify_bundletool(fake_tools, loaded_lock)
                    sec.unlink()

                with self.assertRaisesRegex(ValueError, "forbidden_manifest_filename"):
                    boot.bootstrap_toolchain(
                        lockfile_path=syn_lock_path,
                        repo_root=REPO_ROOT,
                        sdk_root=fake_sdk,
                        tools_dir=fake_tools,
                        pack_cache_dir=None,
                        stage_dir=None,
                        gradle_user_home=None,
                        manifest_out=root / "keystore.properties",
                        fetch=False,
                    )

                # 7. Path boundaries, symlinks, hardlinks, NTFS reparse points
                with self.assertRaisesRegex(ValueError, "refuse_path_inside_repo"):
                    boot._check_non_repo_path(REPO_ROOT / "android" / "tmp-tools", REPO_ROOT, "tools_dir")

                sym_tools = root / "sym-tools"
                sym_tools.symlink_to(fake_tools)
                with self.assertRaisesRegex(ValueError, "symlink_or_reparse_forbidden"):
                    boot.verify_bundletool(sym_tools, loaded_lock)

                hl = root / "hardlink-bt.jar"
                os.link(bt_path, hl)
                with self.assertRaisesRegex(ValueError, "hardlink_alias_forbidden"):
                    boot.verify_bundletool(fake_tools, loaded_lock)
                hl.unlink()

                fake_reparse = mock.Mock(st_mode=0o040755, st_file_attributes=0x0400, st_reparse_tag=0xA0000003)
                with mock.patch.object(boot.os, "lstat", return_value=fake_reparse):
                    self.assertTrue(boot._is_symlink_or_reparse(root / "junction"))

            # 8. Strict HTTPS URL/redirect & post-read EOF deadline enforcement
            approved = set(real_lock["security_policy"]["approved_https_hosts"])
            for bad_url in (
                "http://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar",
                "https://evil.example/bundletool.jar",
                "https://user:pass@github.com/x",
                "https://github.com:8443/x",
            ):
                with self.assertRaises(ValueError):
                    boot.validate_approved_https_url(bad_url, approved)

            handler = boot.StrictHttpsRedirectHandler(approved_hosts=approved, max_redirects=2)
            req0 = urllib.request.Request(
                "https://github.com/a",
                headers={"Authorization": "Bearer secret", "Cookie": "sid=1"},
            )
            req1 = handler.redirect_request(req0, None, 302, "Found", {}, "https://release-assets.githubusercontent.com/b")
            self.assertIsNone(req1.get_header("Authorization"))
            self.assertIsNone(req1.get_header("Cookie"))
            with self.assertRaises(ValueError):
                handler.redirect_request(req0, None, 302, "Found", {}, "https://unapproved.example/b")

            dl_dest = root / "dl" / "tool.jar"
            dl_payload = b"hello-tool"
            clock = [1000.0]

            class _SlowEofResp:
                fp = None

                def __init__(self):
                    self.step = 0

                def __enter__(self):
                    return self

                def __exit__(self, *_a):
                    return False

                def geturl(self):
                    return "https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar"

                def read(self, _n):
                    self.step += 1
                    if self.step == 1:
                        clock[0] = 1001.0
                        return dl_payload
                    clock[0] = 1181.0
                    return b""

            fake_opener = mock.Mock()
            fake_opener.open.return_value = _SlowEofResp()
            with (
                mock.patch.object(boot, "_build_strict_opener", return_value=fake_opener),
                mock.patch.object(boot.time, "monotonic", side_effect=lambda: clock[0]),
            ):
                with self.assertRaisesRegex(ValueError, "download_deadline_exceeded"):
                    boot._download_verified_tool(
                        ["https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar"],
                        dl_dest,
                        len(dl_payload),
                        _sha256(dl_payload),
                        approved,
                        "tool.jar",
                    )
            self.assertFalse(dl_dest.exists())


if __name__ == "__main__":
    unittest.main()
