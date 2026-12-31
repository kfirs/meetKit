"""Explicit opt-in staging & fail-closed verification for the offline Hebrew pack.

No network access unless `--fetch` is explicitly passed to `stage`.
Never modifies tracked source files, never recursively deletes unverified
directories, rejects symlinks and Windows junctions/reparse points across all
path prefixes, enforces bounded HTTPS-only approved-host redirects and
operation deadlines, never signs, and never activates production ASR.
Reuses exact pins and ELF/ZIP checks from `android/tools/offline_hebrew_pack.py`.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import offline_hebrew_pack as PACK  # noqa: E402

ANDROID_DIR = HERE.parent
REPO_ROOT = ANDROID_DIR.parent
DEFAULT_STAGE_DIR = ANDROID_DIR / ".offline-hebrew-stage"
STAGE_MARKER_NAME = ".meetmekit-offline-hebrew-stage-marker"
STAGE_MARKER_BYTES = b"meetmekit-offline-hebrew-stage-v1\n"
OWNED_STAGE_TOP_ENTRIES = frozenset({
    STAGE_MARKER_NAME,
    "assets",
    "jniLibs",
    "libs",
    "stage-receipt.json",
})
EXPECTED_STAGE_SUBDIRS = frozenset({
    "assets",
    "assets/models",
    "assets/licenses",
    "jniLibs",
    "jniLibs/arm64-v8a",
    "libs",
})
NOTICE_PIN = (1020, "4dfa4599e0505cb52f5a526f1f542adba2699b91e519ab2f9ab44886e5c784e3")
MAX_CLASSES_JAR = 8 * 1024 * 1024
MAX_REDIRECTS = 5
SOCKET_TIMEOUT_SECONDS = 30
MAX_DOWNLOAD_SECONDS = 180.0
WIN_REPARSE_ATTR = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)

# Strict approved HTTPS-only host allowlist for upstream immutable fetches and redirects:
# - GitHub Releases + CDN: github.com, release-assets.githubusercontent.com, objects.githubusercontent.com
# - GitHub raw immutable commits/tags: raw.githubusercontent.com
# - HuggingFace immutable model revision + Xet/LFS CDN: huggingface.co, *.cdn.hf.co,
#   cas-bridge.xethub.hf.co, cdn-lfs.hf.co, cdn-lfs-us-1.hf.co, cdn-lfs.huggingface.co
# - Maven Central Kotlin 1.7.20: maven-central.storage-download.googleapis.com, repo1.maven.org
APPROVED_EXACT_HOSTS = frozenset({
    "github.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
    "raw.githubusercontent.com",
    "huggingface.co",
    "cas-bridge.xethub.hf.co",
    "cdn-lfs.hf.co",
    "cdn-lfs-us-1.hf.co",
    "cdn-lfs.huggingface.co",
    "maven-central.storage-download.googleapis.com",
    "repo1.maven.org",
})
APPROVED_HOST_SUFFIXES = (".cdn.hf.co",)
_DNS_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

# Pinned Kotlin 1.7.20 supporting jars from docs/OFFLINE_HEBREW_PRODUCT_PILOT.md.
KOTLIN_JARS = {
    "kotlin-stdlib-1.7.20.jar": {
        "size": 1537347,
        "sha1": "726594ea9ba2beb2ee113647fefa9a10f9fabe52",
        "sha256": "7779ec96b9acbf92ca023858ac04543f9d2c3bdf1722425fff42f25ff3acfc9b",
        "urls": [
            "https://maven-central.storage-download.googleapis.com/maven2/org/jetbrains/kotlin/kotlin-stdlib/1.7.20/kotlin-stdlib-1.7.20.jar",
            "https://repo1.maven.org/maven2/org/jetbrains/kotlin/kotlin-stdlib/1.7.20/kotlin-stdlib-1.7.20.jar",
        ],
    },
    "kotlin-stdlib-jdk7-1.7.20.jar": {
        "size": 45709,
        "sha1": "2a729aa8763306368e665e2b747abd1dfd29b9d5",
        "sha256": "524da3c1a2ad56fd52c4ae2272ef3de421de8d2047ab1c51fc306d351243f2f5",
        "urls": [
            "https://maven-central.storage-download.googleapis.com/maven2/org/jetbrains/kotlin/kotlin-stdlib-jdk7/1.7.20/kotlin-stdlib-jdk7-1.7.20.jar",
            "https://repo1.maven.org/maven2/org/jetbrains/kotlin/kotlin-stdlib-jdk7/1.7.20/kotlin-stdlib-jdk7-1.7.20.jar",
        ],
    },
    "kotlin-stdlib-jdk8-1.7.20.jar": {
        "size": 19805,
        "sha1": "0eac6656981d9d7156e838467d2d8d79093b1570",
        "sha256": "1da0d306c995945e1f807240ef64b5cd2dd5ac58612afb1a8596143d10b7ded5",
        "urls": [
            "https://maven-central.storage-download.googleapis.com/maven2/org/jetbrains/kotlin/kotlin-stdlib-jdk8/1.7.20/kotlin-stdlib-jdk8-1.7.20.jar",
            "https://repo1.maven.org/maven2/org/jetbrains/kotlin/kotlin-stdlib-jdk8/1.7.20/kotlin-stdlib-jdk8-1.7.20.jar",
        ],
    },
}

AAR_FILENAME = "sherpa-onnx-2.0.4.aar"
AAR_URLS = [
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.4/sherpa-onnx-2.0.4.aar",
]

HF_REV = "6c07526ebfdfc71d12ed4ce6aaebe32774a2613a"
ASSET_URLS = {
    "assets/models/encoder.int8.onnx": [
        f"https://huggingface.co/thewh1teagle/zipformer2-66m-streaming-he/resolve/{HF_REV}/sherpa-onnx/encoder.int8.onnx",
    ],
    "assets/models/decoder.int8.onnx": [
        f"https://huggingface.co/thewh1teagle/zipformer2-66m-streaming-he/resolve/{HF_REV}/sherpa-onnx/decoder.int8.onnx",
    ],
    "assets/models/joiner.int8.onnx": [
        f"https://huggingface.co/thewh1teagle/zipformer2-66m-streaming-he/resolve/{HF_REV}/sherpa-onnx/joiner.int8.onnx",
    ],
    "assets/models/tokens.txt": [
        f"https://huggingface.co/thewh1teagle/zipformer2-66m-streaming-he/resolve/{HF_REV}/sherpa-onnx/tokens.txt",
    ],
    "assets/licenses/zipformer-model-card.md": [
        f"https://huggingface.co/thewh1teagle/zipformer2-66m-streaming-he/resolve/{HF_REV}/README.md",
    ],
    "assets/licenses/CC-BY-4.0.txt": [
        "https://raw.githubusercontent.com/spdx/license-list-data/b8d6af45ad2fcfed61bb85a8ad068aa4a77eadf9/text/CC-BY-4.0.txt",
    ],
    "assets/licenses/icefall-Apache-2.0.txt": [
        "https://raw.githubusercontent.com/k2-fsa/icefall/b7c85968aee94bcb1f16a553e9850faa3fb0c25f/LICENSE",
    ],
    "assets/licenses/kotlin-Apache-2.0.txt": [
        "https://raw.githubusercontent.com/JetBrains/kotlin/v1.7.20/license/LICENSE.txt",
    ],
    "assets/licenses/sherpa-Apache-2.0.txt": [
        "https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/v2.0.4/LICENSE",
    ],
    "assets/licenses/onnxruntime-MIT.txt": [
        "https://raw.githubusercontent.com/microsoft/onnxruntime/v1.24.3/LICENSE",
    ],
    "assets/licenses/onnxruntime-third-party.txt": [
        "https://raw.githubusercontent.com/microsoft/onnxruntime/v1.24.3/ThirdPartyNotices.txt",
    ],
}


def _need(ok, reason="offline_hebrew_stage_unverified"):
    if not ok:
        raise ValueError(reason)


def _walk_fail_closed(err):
    raise ValueError(f"walk_error:{err}") from err


def _is_same_or_within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _paths_overlap(a: Path, b: Path) -> bool:
    return _is_same_or_within(a, b) or _is_same_or_within(b, a)


def _is_symlink_or_reparse(path: Path) -> bool:
    """Detect POSIX symlinks AND Windows NTFS junctions / reparse points."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    if getattr(st, "st_file_attributes", 0) & WIN_REPARSE_ATTR:
        return True
    if getattr(st, "st_reparse_tag", 0) != 0:
        return True
    return False


def _reject_alias_chain(raw_path: Path, label: str, contained_within: Path | None = None) -> Path:
    """Reject symlinks, Windows junctions/reparse points, and canonical aliases along the entire path."""
    _need(not any(part == ".." for part in raw_path.parts), f"dotdot_not_allowed:{label}")
    abs_path = Path(os.path.abspath(str(raw_path)))
    cur = Path(abs_path.anchor)
    for part in abs_path.parts[1:]:
        cur = cur / part
        if os.path.lexists(cur):
            _need(not _is_symlink_or_reparse(cur), f"symlink_or_reparse_in_path:{label}:{cur}")
            real_cur = os.path.normcase(os.path.realpath(str(cur)))
            abs_cur = os.path.normcase(os.path.abspath(str(cur)))
            _need(real_cur == abs_cur, f"alias_mismatch_in_path:{label}:{cur}")
    if contained_within is not None:
        resolved_root = Path(os.path.realpath(str(contained_within)))
        resolved_target = Path(os.path.realpath(str(abs_path)))
        _need(
            resolved_target != resolved_root and resolved_root in resolved_target.parents,
            f"target_escapes_owned_root:{label}:{abs_path}",
        )
    return abs_path


def _open_regular_single_link_readonly(path: Path, label: str):
    """Open an existing regular, non-symlink, non-reparse, single-hardlink file with O_NOFOLLOW when available."""
    _need(not _is_symlink_or_reparse(path), f"symlink_or_reparse_file:{label}")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(path), flags)
    try:
        st = os.fstat(fd)
        _need(stat.S_ISREG(st.st_mode), f"not_regular_file:{label}")
        _need(st.st_nlink == 1, f"hardlink_alias_forbidden:{label}")
        return os.fdopen(fd, "rb"), st
    except Exception:
        os.close(fd)
        raise


def _check_safe_cache_dir(cache_dir: Path, scratch_root: Path | None = None) -> Path:
    abs_cache = _reject_alias_chain(cache_dir, "cache_dir")
    repo = REPO_ROOT.resolve()
    _need(not _paths_overlap(abs_cache, repo), "refuse_cache_overlap_with_repo")
    allowed_root = _reject_alias_chain(
        scratch_root if scratch_root is not None else Path(tempfile.gettempdir()),
        "scratch_root",
    )
    _need(not _paths_overlap(allowed_root, repo), "refuse_scratch_root_in_repo")
    _need(abs_cache != allowed_root and allowed_root in abs_cache.parents, "refuse_cache_outside_scratch_root")
    _need(abs_cache != Path.home().resolve() and abs_cache != Path(abs_cache.anchor), "refuse_root_or_home_cache")
    return abs_cache


def _check_safe_stage_dir(stage_dir: Path, cache_dir: Path | None = None, scratch_root: Path | None = None) -> Path:
    """Allow only the exact dedicated gitignored leaf or a child under a verified disposable scratch root."""
    abs_stage = _reject_alias_chain(stage_dir, "stage_dir")
    repo = REPO_ROOT.resolve()
    default_leaf = DEFAULT_STAGE_DIR.resolve()

    if abs_stage == default_leaf:
        safe = abs_stage
    else:
        _need(not _paths_overlap(abs_stage, repo), "refuse_non_default_stage_in_repo")
        allowed_root = _reject_alias_chain(
            scratch_root if scratch_root is not None else Path(tempfile.gettempdir()),
            "scratch_root",
        )
        _need(not _paths_overlap(allowed_root, repo), "refuse_scratch_root_in_repo")
        _need(abs_stage != allowed_root and allowed_root in abs_stage.parents, "refuse_stage_outside_scratch_root")
        _need(abs_stage != Path.home().resolve() and abs_stage != Path(abs_stage.anchor), "refuse_root_or_home_stage")
        safe = abs_stage

    if cache_dir is not None:
        abs_cache = _reject_alias_chain(cache_dir, "cache_dir")
        _need(not _paths_overlap(safe, abs_cache), "refuse_stage_cache_overlap")
    return safe


def _verify_fixed_cache_leaf(safe_cache: Path, rel_parts: tuple[str, ...]) -> Path:
    """Verify every fixed prefix under cache_dir and the leaf path contain no symlinks/junctions/aliases."""
    cur = safe_cache
    for part in rel_parts[:-1]:
        cur = cur / part
        _reject_alias_chain(cur, f"cache_prefix:{part}", contained_within=safe_cache)
        if os.path.lexists(cur):
            st = os.lstat(cur)
            _need(stat.S_ISDIR(st.st_mode), f"cache_prefix_not_dir:{cur}")
    leaf = cur / rel_parts[-1]
    _reject_alias_chain(leaf, f"cache_leaf:{rel_parts[-1]}", contained_within=safe_cache)
    return leaf


def _is_approved_host(host: str) -> bool:
    if host in APPROVED_EXACT_HOSTS:
        return True
    for suffix in APPROVED_HOST_SUFFIXES:
        if host.endswith(suffix) and len(host) > len(suffix):
            prefix = host[: -len(suffix)]
            labels = prefix.split(".")
            if labels and all(_DNS_LABEL_RE.match(lbl) for lbl in labels):
                return True
    return False


def validate_approved_https_url(url: str) -> str:
    """Enforce HTTPS-only, no credentials/userinfo, default port 443, approved host allowlist."""
    _need(isinstance(url, str) and 0 < len(url) <= 2048, "invalid_url_length")
    parsed = urllib.parse.urlsplit(url)
    _need(parsed.scheme == "https", f"non_https_url:{parsed.scheme}")
    _need(parsed.username is None and parsed.password is None, "url_userinfo_forbidden")
    _need(parsed.port in (None, 443), f"non_default_port_forbidden:{parsed.port}")
    host = (parsed.hostname or "").lower()
    _need(bool(host) and host.isascii(), "invalid_url_host")
    _need(_is_approved_host(host), f"unapproved_host:{host}")
    return url


class StrictHttpsRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Bounded HTTPS-only redirect handler restricted to approved immutable upstream hosts."""

    def __init__(self, max_redirects: int = MAX_REDIRECTS):
        super().__init__()
        self.max_redirects = max_redirects

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        hops = getattr(req, "_meetkit_redirect_hops", 0) + 1
        _need(hops <= self.max_redirects, f"redirect_limit_exceeded:{hops}")
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        validate_approved_https_url(resolved)
        next_req = super().redirect_request(req, fp, code, msg, headers, resolved)
        if next_req is not None:
            next_req._meetkit_redirect_hops = hops
            # Never forward auth/cookie headers across redirects.
            for h in ("Authorization", "Cookie"):
                next_req.remove_header(h)
        return next_req


def _build_strict_opener():
    return urllib.request.build_opener(StrictHttpsRedirectHandler(MAX_REDIRECTS))


def _verify_file(path: Path, expected_size: int, expected_sha256: str, expected_sha1: str | None = None, collect: bool = False):
    _need(0 < expected_size <= PACK.MAX_ARCHIVE, f"invalid_expected_size:{path.name}")
    fh, st = _open_regular_single_link_readonly(path, path.name)
    with fh:
        _need(st.st_size == expected_size, f"size_mismatch:{path.name}")
        h256 = hashlib.sha256()
        h1 = hashlib.sha1() if expected_sha1 else None
        buf = bytearray() if collect else None
        count = 0
        while chunk := fh.read(65536):
            count += len(chunk)
            _need(count <= expected_size, f"size_overflow:{path.name}")
            h256.update(chunk)
            if h1 is not None:
                h1.update(chunk)
            if buf is not None:
                buf.extend(chunk)
    _need(count == expected_size, f"size_mismatch:{path.name}")
    _need(h256.hexdigest() == expected_sha256, f"sha256_mismatch:{path.name}")
    if h1 is not None:
        _need(h1.hexdigest() == expected_sha1, f"sha1_mismatch:{path.name}")
    return buf


def _verify_classes_jar(path: Path):
    fh, st = _open_regular_single_link_readonly(path, "sherpa-onnx-classes.jar")
    with fh:
        _need(0 < st.st_size <= MAX_CLASSES_JAR, "size_out_of_bounds:sherpa-onnx-classes.jar")
        h256 = hashlib.sha256()
        count = 0
        while chunk := fh.read(65536):
            count += len(chunk)
            _need(count <= MAX_CLASSES_JAR, "size_overflow:sherpa-onnx-classes.jar")
            h256.update(chunk)
    _need(count == st.st_size and h256.hexdigest() == PACK.CLASSES_SHA, "sha256_mismatch:sherpa-onnx-classes.jar")
    return count, PACK.CLASSES_SHA


CLASSES_JAR_SIZE = 263418
EXPECTED_ELF_LOADS = {
    "libonnxruntime.so": 4,
    "libsherpa-onnx-jni.so": 3,
}


def _set_resp_socket_timeout(resp, timeout_seconds: float):
    """Best-effort clamp of underlying response socket timeout to remaining outer deadline."""
    raw = getattr(getattr(resp, "fp", None), "raw", None)
    sock = getattr(raw, "_sock", None)
    if sock is not None and hasattr(sock, "settimeout"):
        try:
            sock.settimeout(max(0.001, float(timeout_seconds)))
        except OSError:
            pass


def _expected_stage_receipt_dict():
    expected_assets = dict(PACK.ASSETS)
    expected_assets["assets/NOTICES.txt"] = NOTICE_PIN
    assets_receipt = {
        rel: {"bytes": size, "sha256": sha}
        for rel, (size, sha) in sorted(expected_assets.items())
    }
    jni_receipt = {
        f"lib/arm64-v8a/{name}": {
            "bytes": size,
            "sha256": sha,
            "elf_load_segments_16k": EXPECTED_ELF_LOADS[name],
        }
        for name, (size, sha) in sorted(PACK.NATIVE.items())
    }
    libs_receipt = {
        "sherpa-onnx-classes.jar": {"bytes": CLASSES_JAR_SIZE, "sha256": PACK.CLASSES_SHA},
    }
    for name, spec in sorted(KOTLIN_JARS.items()):
        libs_receipt[name] = {
            "bytes": spec["size"],
            "sha1": spec["sha1"],
            "sha256": spec["sha256"],
        }
    return {
        "aar": {
            "bytes": PACK.AAR[0],
            "sha256": PACK.AAR[1],
            "elf_load_segments_16k": dict(EXPECTED_ELF_LOADS),
        },
        "assets": assets_receipt,
        "assets_verified": len(assets_receipt),
        "libs": libs_receipt,
        "libs_verified": len(libs_receipt),
        "native": jni_receipt,
        "native_verified": len(jni_receipt),
    }


def _expected_stage_receipt_bytes() -> bytes:
    return (json.dumps(_expected_stage_receipt_dict(), indent=2, sort_keys=True) + "\n").encode("utf-8")


def _verify_stage_receipt_file(path: Path):
    expected_bytes = _expected_stage_receipt_bytes()
    fh, st = _open_regular_single_link_readonly(path, "stage-receipt.json")
    with fh:
        _need(st.st_size == len(expected_bytes), "stage_receipt_size_mismatch")
        actual = fh.read(len(expected_bytes) + 1)
    _need(actual == expected_bytes, "stage_receipt_bytes_mismatch")


def _download_verified(urls, safe_cache: Path, rel_parts: tuple[str, ...], expected_size: int, expected_sha256: str, expected_sha1: str | None = None):
    dest = _verify_fixed_cache_leaf(safe_cache, rel_parts)
    # Create parent prefixes one component at a time while checking for aliases.
    cur = safe_cache
    for part in rel_parts[:-1]:
        cur = cur / part
        _reject_alias_chain(cur, f"cache_mkdir:{part}", contained_within=safe_cache)
        cur.mkdir(exist_ok=True)
        _need(not _is_symlink_or_reparse(cur) and stat.S_ISDIR(os.lstat(cur).st_mode), f"cache_mkdir_invalid:{cur}")

    opener = _build_strict_opener()
    last_err = None
    for url in urls:
        validate_approved_https_url(url)
        fd, tmp_name = tempfile.mkstemp(prefix=".dl-", dir=str(dest.parent))
        tmp = Path(tmp_name)
        deadline = time.monotonic() + MAX_DOWNLOAD_SECONDS
        try:
            os.close(fd)
            remaining = deadline - time.monotonic()
            _need(remaining > 0.0, f"download_deadline_exceeded:{dest.name}")
            req = urllib.request.Request(url, headers={"User-Agent": "MeetMeKit-OfflineHebrewStager/1.0"})
            h256 = hashlib.sha256()
            h1 = hashlib.sha1() if expected_sha1 else None
            count = 0
            open_timeout = min(SOCKET_TIMEOUT_SECONDS, remaining)
            with opener.open(req, timeout=open_timeout) as resp, tmp.open("wb") as out:
                _need(time.monotonic() <= deadline, f"download_deadline_exceeded:{dest.name}")
                validate_approved_https_url(resp.geturl())
                while True:
                    remaining = deadline - time.monotonic()
                    _need(remaining > 0.0, f"download_deadline_exceeded:{dest.name}")
                    _set_resp_socket_timeout(resp, min(SOCKET_TIMEOUT_SECONDS, remaining))
                    chunk = resp.read(65536)
                    # Enforce deadline AFTER every blocking read, including EOF.
                    _need(time.monotonic() <= deadline, f"download_deadline_exceeded:{dest.name}")
                    if not chunk:
                        break
                    count += len(chunk)
                    _need(count <= expected_size, f"download_overflow:{dest.name}")
                    h256.update(chunk)
                    if h1 is not None:
                        h1.update(chunk)
                    out.write(chunk)
            _need(time.monotonic() <= deadline, f"download_deadline_exceeded:{dest.name}")
            _need(count == expected_size, f"download_size_mismatch:{dest.name}")
            _need(h256.hexdigest() == expected_sha256, f"download_sha256_mismatch:{dest.name}")
            if h1 is not None:
                _need(h1.hexdigest() == expected_sha1, f"download_sha1_mismatch:{dest.name}")
            _verify_fixed_cache_leaf(safe_cache, rel_parts)
            _need(time.monotonic() <= deadline, f"download_deadline_exceeded:{dest.name}")
            os.replace(tmp, dest)
            return dest
        except Exception as err:
            last_err = err
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    raise ValueError(f"download_failed:{dest.name}:{last_err}")


def _ensure_cached(safe_cache: Path, rel_parts: tuple[str, ...], urls, expected_size: int, expected_sha256: str, fetch: bool, expected_sha1: str | None = None) -> Path:
    cache_path = _verify_fixed_cache_leaf(safe_cache, rel_parts)
    if os.path.lexists(cache_path):
        _verify_file(cache_path, expected_size, expected_sha256, expected_sha1)
        return cache_path
    _need(fetch, f"missing_cached_input:{cache_path}")
    return _download_verified(urls, safe_cache, rel_parts, expected_size, expected_sha256, expected_sha1)


def _walk_strict_tree(stage_root: Path):
    """Fail-closed walk of every directory and file under stage_root; rejects walk errors, symlinks/junctions, hardlinks, and unexpected dirs."""
    _reject_alias_chain(stage_root, "stage_root")
    st = os.lstat(stage_root)
    _need(stat.S_ISDIR(st.st_mode) and not _is_symlink_or_reparse(stage_root), "stage_dir_missing")

    top_entries = {p.name for p in stage_root.iterdir()}
    _need(STAGE_MARKER_NAME in top_entries, "existing_dir_missing_owned_marker")
    _need(top_entries <= OWNED_STAGE_TOP_ENTRIES, "existing_dir_contains_unrelated_entries")

    marker = stage_root / STAGE_MARKER_NAME
    fh, mst = _open_regular_single_link_readonly(marker, STAGE_MARKER_NAME)
    with fh:
        _need(mst.st_size == len(STAGE_MARKER_BYTES) and fh.read() == STAGE_MARKER_BYTES, "owned_marker_content_mismatch")

    found_dirs = set()
    found_files = {}
    for dirpath, dirnames, filenames in os.walk(stage_root, followlinks=False, onerror=_walk_fail_closed):
        dp = Path(dirpath)
        for d in dirnames:
            child = dp / d
            _need(not _is_symlink_or_reparse(child), f"symlink_or_reparse_dir:{child}")
            cst = os.lstat(child)
            _need(stat.S_ISDIR(cst.st_mode), f"not_dir:{child}")
            rel = child.relative_to(stage_root).as_posix()
            _need("\\" not in rel and rel not in found_dirs, f"invalid_or_dup_dir:{rel}")
            found_dirs.add(rel)
        for f in filenames:
            child = dp / f
            _need(not _is_symlink_or_reparse(child), f"symlink_or_reparse_file:{child}")
            cst = os.lstat(child)
            _need(stat.S_ISREG(cst.st_mode) and cst.st_nlink == 1, f"invalid_or_hardlinked_file:{child}")
            rel = child.relative_to(stage_root).as_posix()
            _need("\\" not in rel and rel not in found_files, f"invalid_or_dup_file:{rel}")
            found_files[rel] = child

    _need(found_dirs == EXPECTED_STAGE_SUBDIRS, f"stage_subdirs_mismatch:{sorted(found_dirs ^ EXPECTED_STAGE_SUBDIRS)}")
    return found_files


def verify_stage(stage_dir: Path, require_receipt: bool = False):
    """Strict fail-closed verification of EVERY directory and file under stage_dir, including canonical stage-receipt.json bytes."""
    found_files = _walk_strict_tree(stage_dir)

    expected_assets = dict(PACK.ASSETS)
    expected_assets["assets/NOTICES.txt"] = NOTICE_PIN
    expected_jni = {f"jniLibs/arm64-v8a/{name}": pin for name, pin in PACK.NATIVE.items()}
    expected_libs = {f"libs/{name}" for name in KOTLIN_JARS} | {"libs/sherpa-onnx-classes.jar"}

    required_files = set(expected_assets) | set(expected_jni) | expected_libs | {STAGE_MARKER_NAME}
    if require_receipt:
        required_files.add("stage-receipt.json")
        optional_files = set()
    else:
        optional_files = {"stage-receipt.json"}
    _need(required_files <= set(found_files), "stage_missing_required_files")
    _need(set(found_files) <= (required_files | optional_files), "stage_contains_unexpected_files")

    assets_receipt = {}
    for rel, (size, sha) in sorted(expected_assets.items()):
        _verify_file(found_files[rel], size, sha)
        assets_receipt[rel] = {"bytes": size, "sha256": sha}

    jni_receipt = {}
    for rel, (size, sha) in sorted(expected_jni.items()):
        raw = _verify_file(found_files[rel], size, sha, collect=True)
        loads = PACK.elf_arm64(raw)
        so_name = rel.split("/")[-1]
        _need(loads == EXPECTED_ELF_LOADS[so_name], f"elf_loads_mismatch:{so_name}")
        lib_key = "lib/" + rel.removeprefix("jniLibs/")
        jni_receipt[lib_key] = {"bytes": size, "sha256": sha, "elf_load_segments_16k": loads}

    libs_receipt = {}
    c_size, c_sha = _verify_classes_jar(found_files["libs/sherpa-onnx-classes.jar"])
    _need(c_size == CLASSES_JAR_SIZE, "classes_jar_exact_size_mismatch")
    libs_receipt["sherpa-onnx-classes.jar"] = {"bytes": c_size, "sha256": c_sha}
    for name, spec in sorted(KOTLIN_JARS.items()):
        _verify_file(found_files[f"libs/{name}"], spec["size"], spec["sha256"], spec["sha1"])
        libs_receipt[name] = {"bytes": spec["size"], "sha1": spec["sha1"], "sha256": spec["sha256"]}

    if "stage-receipt.json" in found_files:
        _verify_stage_receipt_file(found_files["stage-receipt.json"])

    return _expected_stage_receipt_dict()


def _remove_verified_owned_stage(backup_stage: Path):
    """Delete ONLY a previously full-verified owned stage generation (including byte-exact stage-receipt.json) without following symlinks."""
    verify_stage(backup_stage, require_receipt=True)
    for rel in sorted(
        list(PACK.ASSETS)
        + ["assets/NOTICES.txt"]
        + [f"jniLibs/arm64-v8a/{n}" for n in PACK.NATIVE]
        + ["libs/sherpa-onnx-classes.jar"]
        + [f"libs/{n}" for n in KOTLIN_JARS]
        + [STAGE_MARKER_NAME, "stage-receipt.json"]
    ):
        p = backup_stage / rel
        if os.path.lexists(p):
            _need(not _is_symlink_or_reparse(p), f"refuse_unlink_symlink:{p}")
            p.unlink()
    for d in sorted(EXPECTED_STAGE_SUBDIRS, key=lambda x: x.count("/"), reverse=True):
        dp = backup_stage / d
        _need(not _is_symlink_or_reparse(dp), f"refuse_rmdir_symlink:{dp}")
        dp.rmdir()
    backup_stage.rmdir()


def stage_pack(cache_dir: Path, stage_dir: Path, fetch: bool, scratch_root: Path | None = None, replace_existing: bool = True):
    safe_cache = _check_safe_cache_dir(cache_dir, scratch_root)
    safe_stage = _check_safe_stage_dir(stage_dir, safe_cache, scratch_root)

    # Never touch or delete any pre-existing directory unless EVERY single descendant
    # file, subdirectory, and byte-exact canonical stage-receipt.json pass full verification.
    if os.path.lexists(safe_stage):
        _need(replace_existing, "existing_stage_replace_disabled")
        verify_stage(safe_stage, require_receipt=True)

    safe_cache.mkdir(parents=True, exist_ok=True)

    # 1. Ensure and verify pinned Sherpa-ONNX 2.0.4 AAR
    aar_path = _ensure_cached(safe_cache, (AAR_FILENAME,), AAR_URLS, PACK.AAR[0], PACK.AAR[1], fetch)
    fh_aar, _ = _open_regular_single_link_readonly(aar_path, AAR_FILENAME)
    with fh_aar:
        aar_loads = PACK.verify_aar(fh_aar)
    _need(aar_loads == EXPECTED_ELF_LOADS, "aar_elf_loads_mismatch")

    # 2. Ensure and verify pinned Kotlin 1.7.20 jars
    kotlin_paths = {}
    for name, spec in sorted(KOTLIN_JARS.items()):
        kotlin_paths[name] = _ensure_cached(
            safe_cache, ("kotlin", name), spec["urls"], spec["size"], spec["sha256"], fetch, spec["sha1"]
        )

    # 3. Ensure and verify pinned models and license texts
    asset_paths = {}
    for asset_rel, (size, sha) in sorted(PACK.ASSETS.items()):
        rel_parts = tuple(asset_rel.split("/"))
        asset_paths[asset_rel] = _ensure_cached(safe_cache, rel_parts, ASSET_URLS[asset_rel], size, sha, fetch)

    # 4. Verify tracked NOTICES.txt
    _verify_file(PACK.NOTICE, NOTICE_PIN[0], NOTICE_PIN[1])

    # 5. Build clean staging tree in sibling temp dir; retain existing good stage on any failure.
    safe_stage.parent.mkdir(parents=True, exist_ok=True)
    tmp_stage = Path(tempfile.mkdtemp(prefix=".offline-hebrew-stage-tmp-", dir=str(safe_stage.parent)))
    backup_stage = None
    try:
        (tmp_stage / STAGE_MARKER_NAME).write_bytes(STAGE_MARKER_BYTES)
        (tmp_stage / "assets" / "models").mkdir(parents=True)
        (tmp_stage / "assets" / "licenses").mkdir(parents=True)
        (tmp_stage / "jniLibs" / "arm64-v8a").mkdir(parents=True)
        (tmp_stage / "libs").mkdir(parents=True)

        # Extract verified classes.jar and arm64-v8a/*.so from verified AAR
        fh_aar2, _ = _open_regular_single_link_readonly(aar_path, AAR_FILENAME)
        with fh_aar2:
            count = PACK.bounded_zip_directory(fh_aar2)
            with zipfile.ZipFile(fh_aar2) as z:
                m = PACK.members(z, count)
                classes_info = m["classes.jar"]
                _need(classes_info.file_size == CLASSES_JAR_SIZE, "classes_jar_size_bounds")
                classes_raw = PACK.member(z, classes_info, (classes_info.file_size, PACK.CLASSES_SHA), collect=True)
                (tmp_stage / "libs" / "sherpa-onnx-classes.jar").write_bytes(classes_raw)
                for so_name, so_pin in sorted(PACK.NATIVE.items()):
                    so_raw = PACK.member(z, m["jni/arm64-v8a/" + so_name], so_pin, collect=True)
                    _need(PACK.elf_arm64(so_raw) == EXPECTED_ELF_LOADS[so_name], f"elf_loads_mismatch:{so_name}")
                    (tmp_stage / "jniLibs" / "arm64-v8a" / so_name).write_bytes(so_raw)

        # Copy verified Kotlin jars
        for name, src in sorted(kotlin_paths.items()):
            shutil.copyfile(src, tmp_stage / "libs" / name)

        # Copy verified model/license assets + NOTICES.txt
        for asset_rel, src in sorted(asset_paths.items()):
            dst = tmp_stage / asset_rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        shutil.copyfile(PACK.NOTICE, tmp_stage / "assets" / "NOTICES.txt")

        (tmp_stage / "stage-receipt.json").write_bytes(_expected_stage_receipt_bytes())
        receipt = verify_stage(tmp_stage, require_receipt=True)

        # Safe transactional swap: re-verify every descendant + canonical receipt of existing stage before
        # moving aside; restore old owned stage on any promotion error; remove backup strictly by verified path list.
        if os.path.lexists(safe_stage):
            _need(replace_existing, "existing_stage_replace_disabled")
            verify_stage(safe_stage, require_receipt=True)
            backup_stage = safe_stage.parent / (tmp_stage.name + ".prev")
            os.rename(safe_stage, backup_stage)
            try:
                os.rename(tmp_stage, safe_stage)
            except Exception:
                os.rename(backup_stage, safe_stage)
                backup_stage = None
                raise
            _remove_verified_owned_stage(backup_stage)
            backup_stage = None
        else:
            os.rename(tmp_stage, safe_stage)
        return receipt
    except Exception:
        if tmp_stage.exists():
            shutil.rmtree(tmp_stage, ignore_errors=True)
        if backup_stage is not None and backup_stage.exists() and not os.path.lexists(safe_stage):
            os.rename(backup_stage, safe_stage)
        raise


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="cmd", required=True)

    p_stage = sub.add_parser("stage", help="Stage verified offline Hebrew pack outside tracked source.")
    p_stage.add_argument("--cache-dir", type=Path, required=True, help="Disposable cache directory under --scratch-root (outside repo).")
    p_stage.add_argument("--stage-dir", type=Path, default=DEFAULT_STAGE_DIR, help="Output stage directory (default gitignored leaf or child of --scratch-root).")
    p_stage.add_argument("--scratch-root", type=Path, default=None, help="Owned disposable scratch root outside repo (defaults to system temp dir).")
    p_stage.add_argument("--no-replace", action="store_true", help="Refuse staging if --stage-dir already exists.")
    p_stage.add_argument("--fetch", action="store_true", help="Download missing pinned files from approved immutable HTTPS URLs.")

    p_verify = sub.add_parser("verify", help="Read-only fail-closed verification of a staged offline Hebrew pack directory.")
    p_verify.add_argument("stage_dir", type=Path, nargs="?", default=DEFAULT_STAGE_DIR)

    args = cli.parse_args()
    try:
        if args.cmd == "stage":
            receipt = stage_pack(args.cache_dir, args.stage_dir, args.fetch, args.scratch_root, replace_existing=not args.no_replace)
            print(json.dumps({"state": "STAGE_VERIFIED", "stage_dir": str(args.stage_dir), "result": receipt}, sort_keys=True))
            return 0
        receipt = verify_stage(args.stage_dir)
        print(json.dumps({"state": "STAGE_VERIFIED", "stage_dir": str(args.stage_dir), "result": receipt}, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as err:
        print(json.dumps({"state": "HELD", "reason": str(err)}, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
