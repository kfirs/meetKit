#!/usr/bin/env python3
"""Fail-closed repo-controlled Android toolchain warm-cache verifier, cache-manifest tool, and idempotent helper.

Scope & governance boundaries:
- Partial warm-cache verification ONLY — NOT full fresh-cloud recovery. Upstream Android SDK platform/build-tools
  download archives, executed SDK host binaries (aapt2/zipalign/adb), host OS/JDK archives, and the Gradle/Maven
  build-dependency closure remain outside cryptographic verification unless separately attested.
- Strictly separates `--scope repo-only` (`REPO_PINS_VERIFIED_ONLY`) from `--scope full`
  (`WARM_CACHE_TOOLCHAIN_VERIFIED`), which fails closed on missing SDK, missing/unparseable JDK (`java`/`javac`),
  or missing `bundletool`.
- Single-pass per-invocation file hashing and bounded cache directory walks (`MAX_SCAN_DEPTH=4`,
  `MAX_SCAN_ENTRIES=256`).
- Default verification (`verify`) and manifest generation (`emit-cache-manifest`) perform ZERO network calls.
- `bootstrap` defaults to offline reuse; downloads require explicit `--fetch` and enforce HTTPS-only approved
  hosts, max 5 redirects, post-read/EOF deadline checks, and exact byte/SHA-256 verification.
- NEVER embeds, writes, copies, or auto-accepts Google Android SDK licenses (`sdkmanager --licenses` must be
  accepted interactively by the owner).
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import importlib.util
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ANDROID_DIR = TOOLS_DIR.parent
REPO_ROOT = ANDROID_DIR.parent
DEFAULT_LOCKFILE = ANDROID_DIR / "toolchain-pins.json"

MAX_JSON_BYTES = 256 * 1024
MAX_SCAN_DEPTH = 4
MAX_SCAN_ENTRIES = 256
MAX_REDIRECTS = 5
SOCKET_TIMEOUT_SECONDS = 30.0
MAX_DOWNLOAD_SECONDS = 180.0
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
SAFE_LOGICAL_KEY_RE = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")

EXPECTED_LOCKFILE_TOP_KEYS = {
    "schema_version",
    "immutable_artifacts",
    "declared_constraints",
    "recovery_scope",
    "security_policy",
}
EXPECTED_MANIFEST_TOP_KEYS = {
    "schema_version",
    "lockfile_sha256",
    "immutable_entries",
    "mutable_caches",
}


def _need(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def _load_sibling_module(name: str, filename: str):
    path = TOOLS_DIR / filename
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable_to_load_module:{filename}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _is_symlink_or_reparse(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    file_attrs = getattr(st, "st_file_attributes", 0)
    reparse_tag = getattr(st, "st_reparse_tag", 0)
    if (file_attrs & 0x0400) or reparse_tag != 0:
        return True
    return False


def _verify_no_symlink_chain(raw_path: Path, label: str) -> Path:
    raw_str = str(raw_path)
    _need(len(raw_str) > 0 and "\x00" not in raw_str, f"invalid_path:{label}")
    for part in raw_path.parts:
        _need(part != ".." and "\\" not in part, f"unsafe_path_segment:{label}")
    abs_path = Path(os.path.abspath(str(raw_path)))
    cur = Path(abs_path.anchor)
    for part in abs_path.parts[1:]:
        cur = cur / part
        if os.path.lexists(cur):
            _need(not _is_symlink_or_reparse(cur), f"symlink_or_reparse_forbidden:{label}")
            _need(os.path.realpath(cur) == str(cur), f"path_alias_mismatch:{label}")
    return abs_path


def _check_non_repo_path(raw_path: Path, repo_root: Path, label: str) -> Path:
    safe_repo = _verify_no_symlink_chain(repo_root, "repo_root")
    safe = _verify_no_symlink_chain(raw_path, label)
    _need(safe != safe_repo, f"refuse_repo_root:{label}")
    try:
        safe.relative_to(safe_repo)
        raise ValueError(f"refuse_path_inside_repo:{label}")
    except ValueError as err:
        if "refuse_path_inside_repo" in str(err):
            raise
    try:
        safe_repo.relative_to(safe)
        raise ValueError(f"refuse_repo_ancestor:{label}")
    except ValueError as err:
        if "refuse_repo_ancestor" in str(err):
            raise
    return safe


def _open_regular_single_link_readonly(path: Path, label: str):
    _verify_no_symlink_chain(path, label)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as err:
        raise ValueError(f"open_failed:{label}:{err.__class__.__name__}") from err
    try:
        st = os.fstat(fd)
        _need(stat.S_ISREG(st.st_mode), f"not_regular_file:{label}")
        _need(st.st_nlink == 1, f"hardlink_alias_forbidden:{label}")
        return os.fdopen(fd, "rb"), st
    except Exception:
        os.close(fd)
        raise


def _read_bounded_bytes(path: Path, max_bytes: int, label: str) -> bytes:
    fh, st = _open_regular_single_link_readonly(path, label)
    with fh:
        _need(st.st_size <= max_bytes, f"file_too_large:{label}")
        raw = fh.read(max_bytes + 1)
        _need(len(raw) <= max_bytes, f"file_size_overflow:{label}")
        return raw


def _verify_file_exact(
    path: Path,
    expected_size: int,
    expected_sha256: str,
    label: str,
    expected_sha1: str | None = None,
    verified_files: dict[Path, tuple[int, str, str | None]] | None = None,
) -> tuple[int, str]:
    _need(
        isinstance(expected_size, int) and not isinstance(expected_size, bool) and expected_size > 0,
        f"invalid_expected_size:{label}",
    )
    _need(isinstance(expected_sha256, str) and bool(HEX64_RE.match(expected_sha256)), f"invalid_expected_sha256:{label}")
    safe_key = _verify_no_symlink_chain(path, label)
    if verified_files is not None and safe_key in verified_files:
        c_size, c_sha256, c_sha1 = verified_files[safe_key]
        if expected_sha1 is None or c_sha1 is not None:
            _need(c_size == expected_size, f"size_mismatch:{label}")
            _need(c_sha256 == expected_sha256, f"sha256_mismatch:{label}")
            if expected_sha1 is not None:
                _need(c_sha1 == expected_sha1, f"sha1_mismatch:{label}")
            return c_size, c_sha256

    fh, st = _open_regular_single_link_readonly(safe_key, label)
    with fh:
        _need(st.st_size == expected_size, f"size_mismatch:{label}")
        h256 = hashlib.sha256()
        h1 = hashlib.sha1() if expected_sha1 is not None else None
        total = 0
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            total += len(chunk)
            _need(total <= expected_size, f"size_overflow:{label}")
            h256.update(chunk)
            if h1 is not None:
                h1.update(chunk)
        _need(total == expected_size, f"size_mismatch:{label}")
        actual256 = h256.hexdigest()
        _need(actual256 == expected_sha256, f"sha256_mismatch:{label}")
        actual1 = h1.hexdigest() if h1 is not None else None
        if expected_sha1 is not None:
            _need(actual1 == expected_sha1, f"sha1_mismatch:{label}")
        if verified_files is not None:
            verified_files[safe_key] = (total, actual256, actual1)
        return total, actual256


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for k, v in pairs:
        _need(k not in out, f"duplicate_json_key:{k}")
        out[k] = v
    return out


def _reject_float(token: str):
    raise ValueError(f"float_not_allowed_in_strict_json:{token}")


def _reject_constant(token: str):
    raise ValueError(f"non_finite_json_constant:{token}")


def _strict_json_loads(raw: bytes, label: str) -> dict:
    try:
        text = raw.decode("utf-8")
        parsed = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_float=_reject_float,
            parse_constant=_reject_constant,
        )
    except ValueError:
        raise
    except Exception as err:
        raise ValueError(f"json_parse_failed:{label}") from err
    _need(isinstance(parsed, dict), f"json_root_not_object:{label}")
    return parsed


def _walk_fail_closed(err: OSError) -> None:
    raise ValueError(f"directory_walk_failed:{err.__class__.__name__}")


def _matches_forbidden_pattern(filename: str, patterns: list[str]) -> bool:
    lower = filename.lower()
    for pat in patterns:
        if fnmatch.fnmatch(lower, pat.lower()):
            return True
    return False


def _scan_dir_no_symlinks_or_secrets(
    root: Path,
    forbidden_patterns: list[str],
    label: str,
    max_depth: int = MAX_SCAN_DEPTH,
    max_entries: int = MAX_SCAN_ENTRIES,
) -> None:
    safe_root = _verify_no_symlink_chain(root, label)
    _need(safe_root.is_dir(), f"dir_missing:{label}")
    seen_entries = 0
    for cur_root, dirs, files in os.walk(safe_root, topdown=True, followlinks=False, onerror=_walk_fail_closed):
        cur_path = Path(cur_root)
        _need(not _is_symlink_or_reparse(cur_path), f"symlink_or_reparse_forbidden:{label}")
        rel_depth = 0 if cur_path == safe_root else len(cur_path.relative_to(safe_root).parts)
        _need(rel_depth <= max_depth, f"cache_walk_depth_exceeded:{label}")
        if rel_depth == max_depth and dirs:
            raise ValueError(f"cache_walk_depth_exceeded:{label}")
        for dname in dirs:
            seen_entries += 1
            _need(seen_entries <= max_entries, f"cache_walk_entries_exceeded:{label}")
            _need(not _matches_forbidden_pattern(dname, forbidden_patterns), f"forbidden_secret_entry:{label}:{dname}")
            _need(not _is_symlink_or_reparse(cur_path / dname), f"symlink_or_reparse_forbidden:{label}:{dname}")
        for fname in files:
            seen_entries += 1
            _need(seen_entries <= max_entries, f"cache_walk_entries_exceeded:{label}")
            _need(not _matches_forbidden_pattern(fname, forbidden_patterns), f"forbidden_secret_entry:{label}:{fname}")
            _need(not _is_symlink_or_reparse(cur_path / fname), f"symlink_or_reparse_forbidden:{label}:{fname}")


def validate_approved_https_url(url: str, approved_hosts: set[str]) -> str:
    parsed = urllib.parse.urlsplit(url)
    _need(parsed.scheme == "https", f"non_https_url_forbidden:{url}")
    _need(parsed.username is None and parsed.password is None, f"url_credentials_forbidden:{url}")
    _need(parsed.port in (None, 443), f"non_443_port_forbidden:{url}")
    host = (parsed.hostname or "").lower()
    _need(bool(host), f"empty_host:{url}")
    _need(host in approved_hosts, f"unapproved_host:{host}")
    return url


class StrictHttpsRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, approved_hosts: set[str], max_redirects: int = MAX_REDIRECTS):
        super().__init__()
        self._approved_hosts = set(approved_hosts)
        self._max_redirects = max_redirects

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        hops = getattr(req, "_meetkit_hops", 0) + 1
        _need(hops <= self._max_redirects, f"too_many_redirects:{hops}")
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        validate_approved_https_url(resolved, self._approved_hosts)
        new_req = super().redirect_request(req, fp, code, msg, headers, resolved)
        if new_req is not None:
            for sensitive in ("Authorization", "Cookie", "Proxy-Authorization"):
                new_req.remove_header(sensitive)
            new_req._meetkit_hops = hops
        return new_req


def _build_strict_opener(approved_hosts: set[str]):
    return urllib.request.build_opener(StrictHttpsRedirectHandler(approved_hosts=approved_hosts))


def _set_resp_socket_timeout(resp, timeout_seconds: float) -> None:
    clamped = max(0.05, float(timeout_seconds))
    raw = getattr(resp, "fp", None)
    sock = getattr(raw, "raw", None)
    sock = getattr(sock, "_sock", None) if sock is not None else None
    if sock is not None and hasattr(sock, "settimeout"):
        sock.settimeout(clamped)


def _download_verified_tool(
    urls: list[str],
    dest: Path,
    expected_size: int,
    expected_sha256: str,
    approved_hosts: set[str],
    label: str,
    verified_files: dict[Path, tuple[int, str, str | None]] | None = None,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    _verify_no_symlink_chain(dest.parent, label)
    if os.path.lexists(dest):
        _verify_file_exact(dest, expected_size, expected_sha256, label, verified_files=verified_files)
        return dest

    last_err: Exception | None = None
    for url in urls:
        validate_approved_https_url(url, approved_hosts)
        tmp = dest.parent / f".{dest.name}.tmp.{os.getpid()}.{secrets.token_hex(6)}"
        try:
            opener = _build_strict_opener(approved_hosts)
            req = urllib.request.Request(url, headers={"User-Agent": "MeetMeKit-ToolchainBootstrap/1.0"})
            deadline = time.monotonic() + MAX_DOWNLOAD_SECONDS
            rem_open = deadline - time.monotonic()
            _need(rem_open > 0.0, f"download_deadline_exceeded:{label}")
            h256 = hashlib.sha256()
            count = 0
            with opener.open(req, timeout=min(SOCKET_TIMEOUT_SECONDS, rem_open)) as resp, open(tmp, "wb") as out:
                final_url = resp.geturl()
                validate_approved_https_url(final_url, approved_hosts)
                while True:
                    remaining = deadline - time.monotonic()
                    _need(remaining > 0.0, f"download_deadline_exceeded:{label}")
                    _set_resp_socket_timeout(resp, min(SOCKET_TIMEOUT_SECONDS, remaining))
                    chunk = resp.read(65536)
                    # Reject late acceptance after blocking read, including EOF.
                    _need(time.monotonic() <= deadline, f"download_deadline_exceeded:{label}")
                    if not chunk:
                        break
                    count += len(chunk)
                    _need(count <= expected_size, f"download_size_overflow:{label}")
                    h256.update(chunk)
                    out.write(chunk)
            _need(time.monotonic() <= deadline, f"download_deadline_exceeded:{label}")
            _need(count == expected_size, f"download_size_mismatch:{label}")
            actual256 = h256.hexdigest()
            _need(actual256 == expected_sha256, f"download_sha256_mismatch:{label}")
            _verify_no_symlink_chain(dest.parent, label)
            _need(time.monotonic() <= deadline, f"download_deadline_exceeded:{label}")
            os.replace(tmp, dest)
            if verified_files is not None:
                verified_files[_verify_no_symlink_chain(dest, label)] = (count, actual256, None)
            return dest
        except Exception as err:
            last_err = err
            if tmp.exists():
                tmp.unlink(missing_ok=True)
    raise ValueError(f"download_failed:{label}:{last_err}")


def _validate_immutable_entry(entry: object, label: str, require_bytes: bool = True) -> None:
    _need(isinstance(entry, dict), f"lockfile_entry_not_object:{label}")
    _need(entry.get("immutable_pin") is True, f"immutable_pin_flag_required:{label}")
    sha = entry.get("sha256")
    _need(isinstance(sha, str) and bool(HEX64_RE.match(sha)), f"invalid_sha256:{label}")
    if require_bytes:
        sz = entry.get("bytes")
        _need(isinstance(sz, int) and not isinstance(sz, bool) and sz > 0, f"invalid_bytes:{label}")


def load_and_validate_lockfile(lockfile_path: Path = DEFAULT_LOCKFILE) -> tuple[dict, str]:
    raw = _read_bounded_bytes(lockfile_path, MAX_JSON_BYTES, "toolchain-pins.json")
    lock_sha256 = hashlib.sha256(raw).hexdigest()
    lock = _strict_json_loads(raw, "toolchain-pins.json")
    _need(set(lock.keys()) == EXPECTED_LOCKFILE_TOP_KEYS, "lockfile_top_keys_mismatch")
    _need(lock["schema_version"] == 1 and not isinstance(lock["schema_version"], bool), "lockfile_schema_version_invalid")

    rec = lock["recovery_scope"]
    _need(isinstance(rec, dict), "lockfile_recovery_scope_not_object")
    _need(rec.get("mode") == "partial_warm_cache_verifier_not_fresh_cloud_recovery", "lockfile_recovery_mode_invalid")
    _need(rec.get("fresh_cloud_recovery_complete") is False, "lockfile_cannot_claim_fresh_cloud_complete")
    gaps = rec.get("unverified_fresh_cloud_gaps")
    _need(isinstance(gaps, list) and len(gaps) >= 4 and all(isinstance(g, str) and g for g in gaps), "lockfile_gaps_invalid")

    policy = lock["security_policy"]
    _need(isinstance(policy, dict), "lockfile_policy_not_object")
    _need(policy.get("embed_sdk_licenses") is False, "sdk_license_embedding_forbidden")
    hosts = policy.get("approved_https_hosts")
    _need(isinstance(hosts, list) and len(hosts) > 0 and all(isinstance(h, str) and h for h in hosts), "invalid_approved_hosts")
    patterns = policy.get("forbidden_cache_patterns")
    _need(isinstance(patterns, list) and len(patterns) > 0 and all(isinstance(p, str) and p for p in patterns), "invalid_forbidden_patterns")

    # Ensure no mutable/host/plugin constraint is mislabeled as an immutable artifact pin.
    constraints = lock["declared_constraints"]
    _need(isinstance(constraints, dict) and len(constraints) >= 5, "lockfile_constraints_invalid")
    for cname in ("os_reference", "jdk", "python", "agp_plugin", "android_sdk_catalog_packages"):
        _need(cname in constraints, f"missing_declared_constraint:{cname}")
        cval = constraints[cname]
        _need(isinstance(cval, dict), f"constraint_not_object:{cname}")
        _need(cval.get("immutable_pin") is False, f"constraint_must_not_be_immutable:{cname}")
        _need(
            cval.get("pin_class") == "declared_constraint_not_immutable_artifact",
            f"constraint_pin_class_invalid:{cname}",
        )
    _need(
        constraints["android_sdk_catalog_packages"].get("license_policy")
        == "owner_interactive_acceptance_required_never_embedded",
        "sdk_license_policy_invalid",
    )

    imm = lock["immutable_artifacts"]
    _need(isinstance(imm, dict), "immutable_artifacts_not_object")
    _validate_immutable_entry(imm.get("gradle_wrapper_jar"), "gradle_wrapper_jar", require_bytes=True)
    _validate_immutable_entry(imm.get("gradle_distribution"), "gradle_distribution", require_bytes=False)
    _validate_immutable_entry(imm.get("android_platform_36_jar"), "android_platform_36_jar", require_bytes=True)
    _validate_immutable_entry(imm.get("bundletool_jar"), "bundletool_jar", require_bytes=True)

    approved_hosts = set(hosts)
    validate_approved_https_url(imm["gradle_distribution"]["url"], approved_hosts)
    for bt_url in imm["bundletool_jar"].get("urls", []):
        validate_approved_https_url(bt_url, approved_hosts)

    pack = imm.get("offline_hebrew_pack")
    _need(isinstance(pack, dict), "offline_hebrew_pack_not_object")
    _validate_immutable_entry(pack.get("aar"), "offline_hebrew_pack.aar", require_bytes=True)
    _validate_immutable_entry(pack.get("classes_jar"), "offline_hebrew_pack.classes_jar", require_bytes=True)
    _validate_immutable_entry(pack.get("notices"), "offline_hebrew_pack.notices", require_bytes=True)
    for group in ("native", "kotlin_jars", "assets"):
        grp = pack.get(group)
        _need(isinstance(grp, dict) and len(grp) > 0, f"offline_hebrew_pack_group_invalid:{group}")
        for name, spec in grp.items():
            _validate_immutable_entry(spec, f"offline_hebrew_pack.{group}.{name}", require_bytes=True)
            if group == "kotlin_jars":
                _need(isinstance(spec.get("sha1"), str) and bool(HEX40_RE.match(spec["sha1"])), f"invalid_sha1:{name}")

    return lock, lock_sha256


def _parse_properties(raw: bytes, label: str) -> dict[str, str]:
    props: dict[str, str] = {}
    for line in raw.decode("utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("!"):
            continue
        _need("=" in s, f"malformed_property_line:{label}")
        k, v = s.split("=", 1)
        props[k.strip()] = v.strip().replace("\\:", ":")
    return props


def verify_repo_pins(
    lock: dict,
    repo_root: Path = REPO_ROOT,
    verified_files: dict[Path, tuple[int, str, str | None]] | None = None,
) -> dict:
    safe_repo = _verify_no_symlink_chain(repo_root, "repo_root")
    imm = lock["immutable_artifacts"]
    constraints = lock["declared_constraints"]

    w_pin = imm["gradle_wrapper_jar"]
    _verify_file_exact(
        safe_repo / w_pin["repo_relpath"],
        w_pin["bytes"],
        w_pin["sha256"],
        "gradle-wrapper.jar",
        verified_files=verified_files,
    )

    dist_pin = imm["gradle_distribution"]
    props_raw = _read_bounded_bytes(
        safe_repo / "android/gradle/wrapper/gradle-wrapper.properties",
        65536,
        "gradle-wrapper.properties",
    )
    w_props = _parse_properties(props_raw, "gradle-wrapper.properties")
    _need(w_props.get("distributionSha256Sum") == dist_pin["sha256"], "gradle_dist_sha256_mismatch")
    _need(w_props.get("distributionUrl") == dist_pin["url"], "gradle_dist_url_mismatch")
    _need(w_props.get("validateDistributionUrl") == "true", "gradle_validate_url_disabled")

    agp = constraints["agp_plugin"]
    root_gradle_raw = _read_bounded_bytes(safe_repo / agp["declared_in"], 65536, "android/build.gradle").decode("utf-8")
    _need(f"id '{agp['plugin_id']}' version '{agp['version']}'" in root_gradle_raw, "agp_declared_version_mismatch")

    bc_raw = _read_bounded_bytes(safe_repo / "android/build-config.properties", 65536, "build-config.properties")
    bc_props = _parse_properties(bc_raw, "build-config.properties")
    _need(bc_props.get("javaRelease") == str(constraints["jdk"]["java_release_target"]), "java_release_mismatch")

    n_pin = imm["offline_hebrew_pack"]["notices"]
    _verify_file_exact(
        safe_repo / n_pin["repo_relpath"],
        n_pin["bytes"],
        n_pin["sha256"],
        "NOTICES.txt",
        verified_files=verified_files,
    )

    pack_mod = _load_sibling_module("_meetkit_pack_check", "offline_hebrew_pack.py")
    stage_mod = _load_sibling_module("_meetkit_stage_check", "stage_offline_hebrew_pack.py")
    p_lock = imm["offline_hebrew_pack"]

    _need((p_lock["aar"]["bytes"], p_lock["aar"]["sha256"]) == pack_mod.AAR, "pack_parity_aar_mismatch")
    _need(p_lock["classes_jar"]["sha256"] == pack_mod.CLASSES_SHA, "pack_parity_classes_sha_mismatch")
    _need(p_lock["classes_jar"]["bytes"] == stage_mod.CLASSES_JAR_SIZE, "pack_parity_classes_size_mismatch")
    _need((p_lock["notices"]["bytes"], p_lock["notices"]["sha256"]) == stage_mod.NOTICE_PIN, "pack_parity_notice_mismatch")

    _need(set(p_lock["native"].keys()) == set(pack_mod.NATIVE.keys()), "pack_parity_native_keys_mismatch")
    for so_name, (sz, sha) in pack_mod.NATIVE.items():
        ent = p_lock["native"][so_name]
        _need(ent["bytes"] == sz and ent["sha256"] == sha, f"pack_parity_native_mismatch:{so_name}")
        _need(ent["elf_load_segments_16k"] == stage_mod.EXPECTED_ELF_LOADS[so_name], f"pack_parity_elf_loads:{so_name}")

    _need(set(p_lock["assets"].keys()) == set(pack_mod.ASSETS.keys()), "pack_parity_asset_keys_mismatch")
    for rel, (sz, sha) in pack_mod.ASSETS.items():
        ent = p_lock["assets"][rel]
        _need(ent["bytes"] == sz and ent["sha256"] == sha, f"pack_parity_asset_mismatch:{rel}")

    _need(set(p_lock["kotlin_jars"].keys()) == set(stage_mod.KOTLIN_JARS.keys()), "pack_parity_kotlin_keys_mismatch")
    for jname, jspec in stage_mod.KOTLIN_JARS.items():
        ent = p_lock["kotlin_jars"][jname]
        _need(
            ent["bytes"] == jspec["size"] and ent["sha256"] == jspec["sha256"] and ent["sha1"] == jspec["sha1"],
            f"pack_parity_kotlin_mismatch:{jname}",
        )

    return {
        "gradle_wrapper_jar": {"bytes": w_pin["bytes"], "sha256": w_pin["sha256"]},
        "gradle_distribution_sha256": dist_pin["sha256"],
        "notices": {"bytes": n_pin["bytes"], "sha256": n_pin["sha256"]},
        "offline_pack_pin_parity": "EXACT_MATCH",
    }


def verify_sdk_root(
    sdk_root: Path,
    lock: dict,
    verified_files: dict[Path, tuple[int, str, str | None]] | None = None,
) -> dict:
    safe_sdk = _verify_no_symlink_chain(sdk_root, "sdk_root")
    _need(safe_sdk.is_dir(), "sdk_root_missing")

    p36 = lock["immutable_artifacts"]["android_platform_36_jar"]
    _verify_file_exact(
        safe_sdk / p36["sdk_relpath"],
        p36["bytes"],
        p36["sha256"],
        "platforms/android-36/android.jar",
        verified_files=verified_files,
    )

    sp_path = safe_sdk / "platforms/android-36/source.properties"
    sp_props = _parse_properties(_read_bounded_bytes(sp_path, 65536, "android-36/source.properties"), "android-36/source.properties")
    for k, expected_val in p36["source_properties"].items():
        _need(sp_props.get(k) == expected_val, f"android_36_source_prop_mismatch:{k}")

    bt_ver = lock["declared_constraints"]["android_sdk_catalog_packages"]["build_tools_version"]
    bt_dir = safe_sdk / "build-tools" / bt_ver
    _verify_no_symlink_chain(bt_dir, f"build-tools/{bt_ver}")
    _need(bt_dir.is_dir(), f"build_tools_missing:{bt_ver}")
    for tool_name in ("zipalign", "aapt2"):
        tpath = bt_dir / tool_name
        fh, _ = _open_regular_single_link_readonly(tpath, f"build-tools/{bt_ver}/{tool_name}")
        fh.close()
        _need(os.access(tpath, os.X_OK), f"tool_not_executable:{tool_name}")

    adb_path = safe_sdk / "platform-tools" / "adb"
    fh_adb, _ = _open_regular_single_link_readonly(adb_path, "platform-tools/adb")
    fh_adb.close()
    _need(os.access(adb_path, os.X_OK), "tool_not_executable:adb")

    return {
        "android_36_jar": {"bytes": p36["bytes"], "sha256": p36["sha256"]},
        "android_36_source_properties": dict(p36["source_properties"]),
        "build_tools_present": bt_ver,
        "build_tools_binaries_digest_verified": False,
        "platform_tools_adb": "PRESENT",
        "sdk_licenses_embedded": False,
    }


def verify_bundletool(
    tools_dir: Path,
    lock: dict,
    verified_files: dict[Path, tuple[int, str, str | None]] | None = None,
) -> dict:
    safe_tools = _verify_no_symlink_chain(tools_dir, "tools_dir")
    _scan_dir_no_symlinks_or_secrets(safe_tools, lock["security_policy"]["forbidden_cache_patterns"], "tools_dir")
    bt = lock["immutable_artifacts"]["bundletool_jar"]
    _verify_file_exact(
        safe_tools / bt["filename"],
        bt["bytes"],
        bt["sha256"],
        bt["filename"],
        verified_files=verified_files,
    )
    return {"filename": bt["filename"], "bytes": bt["bytes"], "sha256": bt["sha256"]}


def verify_pack_cache(
    pack_cache_dir: Path,
    lock: dict,
    verified_files: dict[Path, tuple[int, str, str | None]] | None = None,
) -> dict:
    safe_cache = _verify_no_symlink_chain(pack_cache_dir, "pack_cache_dir")
    _scan_dir_no_symlinks_or_secrets(safe_cache, lock["security_policy"]["forbidden_cache_patterns"], "pack_cache_dir")
    p_lock = lock["immutable_artifacts"]["offline_hebrew_pack"]
    verified = {}

    aar = p_lock["aar"]
    _verify_file_exact(
        safe_cache / aar["cache_relpath"],
        aar["bytes"],
        aar["sha256"],
        aar["cache_relpath"],
        verified_files=verified_files,
    )
    verified[aar["cache_relpath"]] = {"bytes": aar["bytes"], "sha256": aar["sha256"]}

    for _jname, jspec in sorted(p_lock["kotlin_jars"].items()):
        rel = jspec["cache_relpath"]
        _verify_file_exact(
            safe_cache / rel,
            jspec["bytes"],
            jspec["sha256"],
            rel,
            expected_sha1=jspec["sha1"],
            verified_files=verified_files,
        )
        verified[rel] = {"bytes": jspec["bytes"], "sha1": jspec["sha1"], "sha256": jspec["sha256"]}

    for rel, aspec in sorted(p_lock["assets"].items()):
        _verify_file_exact(
            safe_cache / rel,
            aspec["bytes"],
            aspec["sha256"],
            rel,
            verified_files=verified_files,
        )
        verified[rel] = {"bytes": aspec["bytes"], "sha256": aspec["sha256"]}

    return {"files_verified": len(verified), "entries": verified}


def _parse_java_major(output: str) -> int | None:
    m = re.search(r'version "(?:1\.)?(\d+)(?:\.\d+)*', output)
    if m:
        return int(m.group(1))
    return None


def _parse_javac_major(output: str) -> int | None:
    m = re.search(r"javac\s+(?:1\.)?(\d+)(?:\.\d+)*", output)
    if m:
        return int(m.group(1))
    return None


def detect_host_constraints(lock: dict, require_jdk: bool = True) -> dict:
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    min_py = tuple(int(x) for x in lock["declared_constraints"]["python"]["min_version"].split("."))
    _need((sys.version_info.major, sys.version_info.minor) >= min_py, f"python_version_too_old:{py_ver}")

    if not require_jdk:
        return {
            "immutable_pin": False,
            "pin_class": "declared_constraint_not_immutable_artifact",
            "python_version": py_ver,
            "jdk_checked": False,
        }

    java_bin = shutil.which("java")
    _need(bool(java_bin), "jdk_java_missing")
    proc = subprocess.run([java_bin, "-version"], capture_output=True, text=True, timeout=10)
    _need(proc.returncode == 0, "jdk_java_exec_failed")
    java_major = _parse_java_major((proc.stderr or "") + "\n" + (proc.stdout or ""))
    _need(java_major is not None, "jdk_version_unparseable")
    min_major = lock["declared_constraints"]["jdk"]["min_major"]
    _need(java_major >= min_major, f"jdk_major_too_old:{java_major}")

    javac_bin = shutil.which("javac")
    _need(bool(javac_bin), "jdk_javac_missing")
    cproc = subprocess.run([javac_bin, "-version"], capture_output=True, text=True, timeout=10)
    _need(cproc.returncode == 0, "jdk_javac_exec_failed")
    javac_major = _parse_javac_major((cproc.stderr or "") + "\n" + (cproc.stdout or ""))
    _need(javac_major is not None, "jdk_javac_version_unparseable")
    _need(javac_major == java_major, f"jdk_java_javac_major_mismatch:{java_major}:{javac_major}")

    return {
        "immutable_pin": False,
        "pin_class": "declared_constraint_not_immutable_artifact",
        "python_version": py_ver,
        "jdk_checked": True,
        "jdk_major": java_major,
        "javac_major": javac_major,
    }


def _expected_logical_entries(lock: dict) -> dict[str, dict]:
    imm = lock["immutable_artifacts"]
    p_lock = imm["offline_hebrew_pack"]
    wrapper_key = f"repo/{imm['gradle_wrapper_jar']['repo_relpath']}"
    notices_key = f"repo/{p_lock['notices']['repo_relpath']}"
    mapping: dict[str, dict] = {
        wrapper_key: {
            "bytes": imm["gradle_wrapper_jar"]["bytes"],
            "immutable_pin": True,
            "sha256": imm["gradle_wrapper_jar"]["sha256"],
        },
        notices_key: {
            "bytes": p_lock["notices"]["bytes"],
            "immutable_pin": True,
            "sha256": p_lock["notices"]["sha256"],
        },
        "sdk/platforms/android-36/android.jar": {
            "bytes": imm["android_platform_36_jar"]["bytes"],
            "immutable_pin": True,
            "sha256": imm["android_platform_36_jar"]["sha256"],
        },
        f"tools/{imm['bundletool_jar']['filename']}": {
            "bytes": imm["bundletool_jar"]["bytes"],
            "immutable_pin": True,
            "sha256": imm["bundletool_jar"]["sha256"],
        },
        f"pack-cache/{p_lock['aar']['cache_relpath']}": {
            "bytes": p_lock["aar"]["bytes"],
            "immutable_pin": True,
            "sha256": p_lock["aar"]["sha256"],
        },
    }
    for _jname, jspec in sorted(p_lock["kotlin_jars"].items()):
        mapping[f"pack-cache/{jspec['cache_relpath']}"] = {
            "bytes": jspec["bytes"],
            "immutable_pin": True,
            "sha1": jspec["sha1"],
            "sha256": jspec["sha256"],
        }
    for rel, aspec in sorted(p_lock["assets"].items()):
        mapping[f"pack-cache/{rel}"] = {
            "bytes": aspec["bytes"],
            "immutable_pin": True,
            "sha256": aspec["sha256"],
        }
    return mapping


def build_sanitized_cache_manifest(
    lock: dict,
    lock_sha256: str,
    repo_root: Path = REPO_ROOT,
    sdk_root: Path | None = None,
    tools_dir: Path | None = None,
    pack_cache_dir: Path | None = None,
    gradle_user_home: Path | None = None,
    verified_files: dict[Path, tuple[int, str, str | None]] | None = None,
) -> bytes:
    vcache = verified_files if verified_files is not None else {}
    verify_repo_pins(lock, repo_root=repo_root, verified_files=vcache)
    expected_map = _expected_logical_entries(lock)
    wrapper_key = f"repo/{lock['immutable_artifacts']['gradle_wrapper_jar']['repo_relpath']}"
    notices_key = f"repo/{lock['immutable_artifacts']['offline_hebrew_pack']['notices']['repo_relpath']}"
    entries: dict[str, dict] = {
        wrapper_key: expected_map[wrapper_key],
        notices_key: expected_map[notices_key],
    }
    if sdk_root is not None:
        verify_sdk_root(sdk_root, lock, verified_files=vcache)
        entries["sdk/platforms/android-36/android.jar"] = expected_map["sdk/platforms/android-36/android.jar"]
    if tools_dir is not None:
        verify_bundletool(tools_dir, lock, verified_files=vcache)
        bt_key = f"tools/{lock['immutable_artifacts']['bundletool_jar']['filename']}"
        entries[bt_key] = expected_map[bt_key]
    if pack_cache_dir is not None:
        verify_pack_cache(pack_cache_dir, lock, verified_files=vcache)
        for k, v in sorted(expected_map.items()):
            if k.startswith("pack-cache/"):
                entries[k] = v

    gradle_present = False
    if gradle_user_home is not None:
        safe_g = _verify_no_symlink_chain(gradle_user_home, "gradle_user_home")
        gradle_present = (safe_g / "caches").is_dir()

    manifest = {
        "schema_version": 1,
        "lockfile_sha256": lock_sha256,
        "immutable_entries": dict(sorted(entries.items())),
        "mutable_caches": {
            "gradle_user_home": {
                "immutable_pin": False,
                "pin_class": "mutable_local_cache_not_an_immutable_pin",
                "present": gradle_present,
            }
        },
    }
    return (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")


def verify_cache_manifest(
    manifest_path: Path,
    lock: dict,
    lock_sha256: str,
    repo_root: Path = REPO_ROOT,
    sdk_root: Path | None = None,
    tools_dir: Path | None = None,
    pack_cache_dir: Path | None = None,
    verified_files: dict[Path, tuple[int, str, str | None]] | None = None,
) -> dict:
    raw = _read_bounded_bytes(manifest_path, MAX_JSON_BYTES, "cache-manifest.json")
    manifest = _strict_json_loads(raw, "cache-manifest.json")
    _need(set(manifest.keys()) == EXPECTED_MANIFEST_TOP_KEYS, "cache_manifest_top_keys_mismatch")
    _need(manifest["schema_version"] == 1 and not isinstance(manifest["schema_version"], bool), "cache_manifest_schema_invalid")
    _need(manifest["lockfile_sha256"] == lock_sha256, "cache_manifest_lockfile_sha256_mismatch")

    mc = manifest["mutable_caches"]
    _need(isinstance(mc, dict) and set(mc.keys()) == {"gradle_user_home"}, "cache_manifest_mutable_keys_invalid")
    gh = mc["gradle_user_home"]
    _need(isinstance(gh, dict), "cache_manifest_gradle_entry_invalid")
    _need(gh.get("immutable_pin") is False, "cache_manifest_mutable_cache_cannot_be_immutable")
    _need(gh.get("pin_class") == "mutable_local_cache_not_an_immutable_pin", "cache_manifest_gradle_pin_class_invalid")
    _need(isinstance(gh.get("present"), bool), "cache_manifest_gradle_present_not_bool")

    entries = manifest["immutable_entries"]
    _need(isinstance(entries, dict) and len(entries) >= 2, "cache_manifest_entries_invalid")
    expected_map = _expected_logical_entries(lock)
    forbidden = lock["security_policy"]["forbidden_cache_patterns"]

    safe_repo = _verify_no_symlink_chain(repo_root, "repo_root")
    safe_sdk = _verify_no_symlink_chain(sdk_root, "sdk_root") if sdk_root is not None else None
    safe_tools = _verify_no_symlink_chain(tools_dir, "tools_dir") if tools_dir is not None else None
    safe_pack = _verify_no_symlink_chain(pack_cache_dir, "pack_cache_dir") if pack_cache_dir is not None else None

    for key, spec in sorted(entries.items()):
        _need(isinstance(key, str) and bool(SAFE_LOGICAL_KEY_RE.match(key)), f"cache_manifest_unsafe_key:{key}")
        _need(".." not in key.split("/"), f"cache_manifest_traversal_key:{key}")
        for seg in key.split("/"):
            _need(not _matches_forbidden_pattern(seg, forbidden), f"cache_manifest_forbidden_key:{key}")
        _need(key in expected_map, f"cache_manifest_unknown_entry:{key}")
        _need(spec == expected_map[key], f"cache_manifest_pin_mismatch:{key}")

        prefix, rel = key.split("/", 1)
        if prefix == "repo":
            target = safe_repo / rel
        elif prefix == "sdk":
            _need(safe_sdk is not None, f"cache_manifest_requires_sdk_root:{key}")
            target = safe_sdk / rel
        elif prefix == "tools":
            _need(safe_tools is not None, f"cache_manifest_requires_tools_dir:{key}")
            target = safe_tools / rel
        elif prefix == "pack-cache":
            _need(safe_pack is not None, f"cache_manifest_requires_pack_cache_dir:{key}")
            target = safe_pack / rel
        else:
            raise ValueError(f"cache_manifest_unknown_prefix:{key}")
        _verify_file_exact(
            target,
            spec["bytes"],
            spec["sha256"],
            key,
            expected_sha1=spec.get("sha1"),
            verified_files=verified_files,
        )

    return {"verified_entries": len(entries), "lockfile_sha256": lock_sha256}


def bootstrap_toolchain(
    lockfile_path: Path,
    repo_root: Path,
    sdk_root: Path | None,
    tools_dir: Path,
    pack_cache_dir: Path | None,
    stage_dir: Path | None,
    gradle_user_home: Path | None,
    manifest_out: Path | None,
    fetch: bool,
) -> dict:
    vcache: dict[Path, tuple[int, str, str | None]] = {}
    lock, lock_sha256 = load_and_validate_lockfile(lockfile_path)
    repo_res = verify_repo_pins(lock, repo_root=repo_root, verified_files=vcache)
    host_res = detect_host_constraints(lock, require_jdk=True)

    # Full warm-cache bootstrap MUST require an installed verified Android SDK.
    pkgs = " ".join(f'"{p}"' for p in lock["declared_constraints"]["android_sdk_catalog_packages"]["packages"])
    _need(
        sdk_root is not None,
        "sdk_root_required_for_bootstrap — Android SDK licenses are never embedded or auto-accepted; "
        f"pass --sdk-root or set ANDROID_HOME after interactive owner installation: sdkmanager {pkgs}",
    )
    try:
        sdk_res = verify_sdk_root(sdk_root, lock, verified_files=vcache)
    except ValueError as err:
        raise ValueError(
            f"sdk_missing_or_incomplete:{err} — Android SDK licenses are never embedded or auto-accepted; "
            f"install interactively as owner with: sdkmanager {pkgs}"
        ) from err

    safe_tools = _check_non_repo_path(tools_dir, repo_root, "tools_dir")
    safe_tools.mkdir(parents=True, exist_ok=True)
    _scan_dir_no_symlinks_or_secrets(safe_tools, lock["security_policy"]["forbidden_cache_patterns"], "tools_dir")

    bt = lock["immutable_artifacts"]["bundletool_jar"]
    bt_path = safe_tools / bt["filename"]
    if os.path.lexists(bt_path):
        _verify_file_exact(bt_path, bt["bytes"], bt["sha256"], bt["filename"], verified_files=vcache)
        bt_status = "reused_verified"
    else:
        _need(fetch, f"missing_artifact_offline:{bt['filename']}")
        _download_verified_tool(
            bt["urls"],
            bt_path,
            bt["bytes"],
            bt["sha256"],
            set(lock["security_policy"]["approved_https_hosts"]),
            bt["filename"],
            verified_files=vcache,
        )
        bt_status = "downloaded_verified"

    pack_res = None
    if pack_cache_dir is not None:
        safe_pack = _check_non_repo_path(pack_cache_dir, repo_root, "pack_cache_dir")
        if stage_dir is not None:
            stage_mod = _load_sibling_module("_meetkit_stage_exec", "stage_offline_hebrew_pack.py")
            stage_mod.stage_pack(safe_pack, stage_dir, fetch=fetch, scratch_root=safe_pack.parent)
        pack_res = verify_pack_cache(safe_pack, lock, verified_files=vcache)

    manifest_sha256 = None
    if manifest_out is not None:
        safe_manifest = _check_non_repo_path(manifest_out, repo_root, "manifest_out")
        _need(
            not _matches_forbidden_pattern(safe_manifest.name, lock["security_policy"]["forbidden_cache_patterns"]),
            f"forbidden_manifest_filename:{safe_manifest.name}",
        )
        safe_manifest.parent.mkdir(parents=True, exist_ok=True)
        # Reuses single-pass vcache: zero duplicate hashing of SDK/bundletool/model files.
        raw_manifest = build_sanitized_cache_manifest(
            lock,
            lock_sha256,
            repo_root=repo_root,
            sdk_root=sdk_root,
            tools_dir=safe_tools,
            pack_cache_dir=pack_cache_dir,
            gradle_user_home=gradle_user_home,
            verified_files=vcache,
        )
        tmp_m = safe_manifest.parent / f".{safe_manifest.name}.tmp.{os.getpid()}.{secrets.token_hex(6)}"
        try:
            tmp_m.write_bytes(raw_manifest)
            os.replace(tmp_m, safe_manifest)
        except Exception:
            tmp_m.unlink(missing_ok=True)
            raise
        verify_cache_manifest(
            safe_manifest,
            lock,
            lock_sha256,
            repo_root=repo_root,
            sdk_root=sdk_root,
            tools_dir=safe_tools,
            pack_cache_dir=pack_cache_dir,
            verified_files=vcache,
        )
        manifest_sha256 = hashlib.sha256(raw_manifest).hexdigest()

    return {
        "mode": "fetch_enabled" if fetch else "no_network_offline",
        **verification_status(True),
        "recovery_scope": lock["recovery_scope"],
        "lockfile_sha256": lock_sha256,
        "repo": repo_res,
        "host_constraints": host_res,
        "bundletool": {"status": bt_status, "filename": bt["filename"], "bytes": bt["bytes"], "sha256": bt["sha256"]},
        "sdk": sdk_res,
        "offline_hebrew_pack_verified": pack_res is not None,
        "pack_cache_scope": "with_offline_hebrew_pack" if pack_res is not None else "capture_only_pack_not_checked",
        "pack_cache": {"files_verified": pack_res["files_verified"]} if pack_res else None,
        "cache_manifest_sha256": manifest_sha256,
    }


def verification_status(warm_checks: bool) -> dict:
    """Scoped result only: never attest Gradle or a complete toolchain."""
    return {
        "full_toolchain_verified": False,
        "warm_cache_checks_passed": warm_checks,
        "gradle_distribution_verified": False,
        "gradle_dependency_closure_verified": False,
    }


def _resolve_default_sdk(arg_sdk: Path | None) -> Path | None:
    if arg_sdk is not None:
        return arg_sdk
    for env_key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        val = os.environ.get(env_key)
        if val:
            return Path(val)
    return None


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--lockfile", type=Path, default=DEFAULT_LOCKFILE)
    cli.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    sub = cli.add_subparsers(dest="cmd", required=True)

    p_verify = sub.add_parser(
        "verify",
        help="No-network fail-closed verification (--scope full requires SDK, JDK, and bundletool; --scope repo-only verifies repo pins only).",
    )
    p_verify.add_argument("--scope", choices=("full", "repo-only"), default="full")
    p_verify.add_argument("--sdk-root", type=Path, default=None)
    p_verify.add_argument("--tools-dir", type=Path, default=None)
    p_verify.add_argument("--pack-cache-dir", type=Path, default=None)
    p_verify.add_argument("--cache-manifest", type=Path, default=None)

    p_emit = sub.add_parser(
        "emit-cache-manifest",
        help="No-network deterministic generation of a sanitized local cache manifest JSON (zero paths/secrets).",
    )
    p_emit.add_argument("--output", type=Path, required=True)
    p_emit.add_argument("--sdk-root", type=Path, default=None)
    p_emit.add_argument("--tools-dir", type=Path, default=None)
    p_emit.add_argument("--pack-cache-dir", type=Path, default=None)
    p_emit.add_argument("--gradle-user-home", type=Path, default=None)

    p_boot = sub.add_parser(
        "bootstrap",
        help="Idempotent local warm-cache toolchain helper (requires installed SDK/JDK; defaults to offline reuse; pass --fetch to download pinned bundletool).",
    )
    p_boot.add_argument("--sdk-root", type=Path, default=None)
    p_boot.add_argument("--tools-dir", type=Path, required=True)
    p_boot.add_argument("--pack-cache-dir", type=Path, default=None)
    p_boot.add_argument("--stage-dir", type=Path, default=None)
    p_boot.add_argument("--gradle-user-home", type=Path, default=None)
    p_boot.add_argument("--manifest-out", type=Path, default=None)
    p_boot.add_argument("--fetch", action="store_true", help="Explicitly allow HTTPS downloads from approved hosts for missing pinned artifacts.")

    args = cli.parse_args()
    try:
        if args.cmd == "verify":
            vcache: dict[Path, tuple[int, str, str | None]] = {}
            lock, lock_sha256 = load_and_validate_lockfile(args.lockfile)
            repo_res = verify_repo_pins(lock, repo_root=args.repo_root, verified_files=vcache)

            if args.scope == "repo-only":
                _need(
                    args.sdk_root is None
                    and args.tools_dir is None
                    and args.pack_cache_dir is None
                    and args.cache_manifest is None,
                    "repo_only_scope_forbids_local_cache_args",
                )
                host_res = detect_host_constraints(lock, require_jdk=False)
                print(
                    json.dumps(
                        {
                            "state": "REPO_PINS_VERIFIED_ONLY",
                            "scope": "repo-only",
                            **verification_status(False),
                            "recovery_scope": lock["recovery_scope"],
                            "network": "NO_NETWORK",
                            "lockfile_sha256": lock_sha256,
                            "repo": repo_res,
                            "host_constraints": host_res,
                            "unverified_in_repo_only_scope": [
                                "jdk",
                                "sdk_root",
                                "bundletool",
                                "gradle_cache",
                                "offline_hebrew_pack_cache",
                            ],
                        },
                        sort_keys=True,
                    )
                )
                return 0

            # Full warm-cache verification requires JDK (java + javac), SDK, and bundletool.
            host_res = detect_host_constraints(lock, require_jdk=True)
            sdk_path = _resolve_default_sdk(args.sdk_root)
            _need(sdk_path is not None, "sdk_root_required_for_full_verification")
            _need(args.tools_dir is not None, "tools_dir_required_for_full_verification")
            sdk_res = verify_sdk_root(sdk_path, lock, verified_files=vcache)
            bt_res = verify_bundletool(args.tools_dir, lock, verified_files=vcache)
            pack_res = (
                verify_pack_cache(args.pack_cache_dir, lock, verified_files=vcache)
                if args.pack_cache_dir is not None
                else None
            )
            manifest_res = (
                verify_cache_manifest(
                    args.cache_manifest,
                    lock,
                    lock_sha256,
                    repo_root=args.repo_root,
                    sdk_root=sdk_path,
                    tools_dir=args.tools_dir,
                    pack_cache_dir=args.pack_cache_dir,
                    verified_files=vcache,
                )
                if args.cache_manifest is not None
                else None
            )
            print(
                json.dumps(
                    {
                        "state": "WARM_CACHE_TOOLCHAIN_VERIFIED",
                        "scope": "full",
                        **verification_status(True),
                        "recovery_scope": lock["recovery_scope"],
                        "network": "NO_NETWORK",
                        "lockfile_sha256": lock_sha256,
                        "repo": repo_res,
                        "host_constraints": host_res,
                        "sdk": sdk_res,
                        "bundletool": bt_res,
                        "offline_hebrew_pack_verified": pack_res is not None,
                        "pack_cache_scope": (
                            "with_offline_hebrew_pack" if pack_res is not None else "capture_only_pack_not_checked"
                        ),
                        "pack_cache": {"files_verified": pack_res["files_verified"]} if pack_res else None,
                        "cache_manifest": manifest_res,
                    },
                    sort_keys=True,
                )
            )
            return 0

        if args.cmd == "emit-cache-manifest":
            lock, lock_sha256 = load_and_validate_lockfile(args.lockfile)
            safe_out = _check_non_repo_path(args.output, args.repo_root, "output")
            _need(
                not _matches_forbidden_pattern(safe_out.name, lock["security_policy"]["forbidden_cache_patterns"]),
                f"forbidden_manifest_filename:{safe_out.name}",
            )
            sdk_path = _resolve_default_sdk(args.sdk_root)
            raw = build_sanitized_cache_manifest(
                lock,
                lock_sha256,
                repo_root=args.repo_root,
                sdk_root=sdk_path,
                tools_dir=args.tools_dir,
                pack_cache_dir=args.pack_cache_dir,
                gradle_user_home=args.gradle_user_home,
            )
            safe_out.parent.mkdir(parents=True, exist_ok=True)
            tmp_out = safe_out.parent / f".{safe_out.name}.tmp.{os.getpid()}.{secrets.token_hex(6)}"
            try:
                tmp_out.write_bytes(raw)
                os.replace(tmp_out, safe_out)
            except Exception:
                tmp_out.unlink(missing_ok=True)
                raise
            print(
                json.dumps(
                    {
                        "state": "CACHE_MANIFEST_EMITTED",
                        **verification_status(False),
                        "recovery_scope": lock["recovery_scope"],
                        "network": "NO_NETWORK",
                        "lockfile_sha256": lock_sha256,
                        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
                    },
                    sort_keys=True,
                )
            )
            return 0

        res = bootstrap_toolchain(
            lockfile_path=args.lockfile,
            repo_root=args.repo_root,
            sdk_root=_resolve_default_sdk(args.sdk_root),
            tools_dir=args.tools_dir,
            pack_cache_dir=args.pack_cache_dir,
            stage_dir=args.stage_dir,
            gradle_user_home=args.gradle_user_home,
            manifest_out=args.manifest_out,
            fetch=args.fetch,
        )
        print(json.dumps({"state": "WARM_CACHE_TOOLCHAIN_READY", "result": res}, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, RuntimeError) as err:
        print(json.dumps({"state": "HELD", "reason": str(err)}, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
