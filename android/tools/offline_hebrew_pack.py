"""Read-only component verification. No download/install/sign/activation."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import struct
import zipfile

ALIGN = 16384
MAX_ARCHIVE = 512 * 1024 * 1024
HERE = Path(__file__).resolve().parent
NOTICE = HERE / "offline-hebrew-NOTICES.txt"


def pin(size, sha):
    return size, sha


AAR = pin(58117176, "1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc")
CLASSES_SHA = "9a265f3a7f9e3c28aaa2f7922f4725d33b4b0b7e72f565851b841e0333dfd4b3"
ASSETS = {
    "assets/models/encoder.int8.onnx": pin(70478964, "6c6febcb74a09435315a1d872a6539f6e7fc2c333533f14c74edc0e85c49ffcd"),
    "assets/models/decoder.int8.onnx": pin(1049105, "feb03e7c8aa761593a9284a6fa1e91259be3702de75f630062256c1a59c5a906"),
    "assets/models/joiner.int8.onnx": pin(771805, "1d2c6d8e6dabc5eb52de52e95718e9bdfbffbfe7ead3808fb5ffd74e83bd9cae"),
    "assets/models/tokens.txt": pin(17086, "e4ebb5e72a6aeef47437a55fa2308ebbedb7c51c557de7a89bf965c23ea9af4a"),
    "assets/licenses/CC-BY-4.0.txt": pin(17023, "d557539df68e771cc1eedcc91d13f70fca930e508d11eedcafa4b15db49e3744"),
    "assets/licenses/icefall-Apache-2.0.txt": pin(11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "assets/licenses/kotlin-Apache-2.0.txt": pin(11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "assets/licenses/onnxruntime-MIT.txt": pin(1073, "2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c"),
    "assets/licenses/onnxruntime-third-party.txt": pin(325054, "0e07b95f3a8d6230037707c5c4a2b554d12c4cb67369669ac255635528ffcee2"),
    "assets/licenses/sherpa-Apache-2.0.txt": pin(11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "assets/licenses/zipformer-model-card.md": pin(5003, "22682db4469f60a4da510fc6ee552696890f8dc8ef11c8b408df6f2813a8a9fa"),
}
NATIVE = {
    "libonnxruntime.so": pin(22249560, "33847ad43bffe204699fd4a27f7f3603452a8cdaf2f9a44983a0bc31ffcf2da1"),
    "libsherpa-onnx-jni.so": pin(6957408, "1df70a2f964d0a5d0ecc91c68fb989c2d3e65a012da20d64e7118994dac49853"),
}


def need(ok):
    if not ok:
        raise ValueError("component_contract_unverified")


def hash_read(stream, expected, collect=False):
    length, sha = expected
    need(0 < length <= MAX_ARCHIVE)
    h, count, buffer = hashlib.sha256(), 0, bytearray() if collect else None
    while chunk := stream.read(65536):
        count += len(chunk)
        need(count <= length)
        h.update(chunk)
        if buffer is not None:
            buffer.extend(chunk)
    need(count == length and h.hexdigest() == sha)
    return buffer


def bounded_zip_directory(stream):
    # The reviewed APK/AAB/AAR scope is a normal single-disk ZIP below
    # 512 MiB, not ZIP64. Bound metadata before ZipFile allocates it.
    stream.seek(0, 2)
    size = stream.tell()
    need(22 <= size <= MAX_ARCHIVE)
    start = max(0, size - 65557)
    stream.seek(start)
    tail = stream.read(size - start)
    end = tail.rfind(b"PK\x05\x06")
    need(end >= 0 and len(tail) - end >= 22)
    _, disk, first_disk, disk_count, count, central_size, central_start, comment = struct.unpack_from("<4s4H2IH", tail, end)
    need(disk == first_disk == 0 and disk_count == count and 0 < count <= 8192)
    need(comment == len(tail) - end - 22 and 0 < central_size <= 8 * 1024 * 1024)
    need(central_start + central_size == start + end)
    stream.seek(0)
    return count


def members(z, expected_count=None):
    rows = z.infolist()
    need(len(rows) <= 8192 and (expected_count is None or len(rows) == expected_count))
    m, normalized = {}, {}
    for i in rows:
        n = i.filename
        # zipfile truncates NUL and can normalize platform separators.
        need(len(n)<=1024 and i.orig_filename == n and all(32 <= ord(c) < 127 and c != ":" for c in n))
        need(n not in m and not i.flag_bits & 1)
        directory = i.is_dir()
        bare = n[:-1] if directory else n
        parts = bare.split("/")
        need(len(parts)<=32 and all(p not in ("", ".", "..") and "\\" not in p for p in parts))
        mode = stat.S_IFMT(i.external_attr >> 16)
        need(mode in (0, stat.S_IFDIR if directory else stat.S_IFREG))
        need(not directory or i.file_size == 0)
        need(bare not in normalized)
        normalized[bare] = directory
        m[n] = i
    # Reject files masquerading as any member's parent, regardless of order.
    for bare in normalized:
        parents = bare.split("/")[:-1]
        for i in range(1, len(parents)+1):
            prefix = "/".join(parents[:i])
            need(prefix not in normalized or normalized[prefix])
    return m


def member(z, info, expected, collect=False):
    need(not info.is_dir() and info.file_size == expected[0])
    with z.open(info) as stream:
        return hash_read(stream, expected, collect)


def elf_arm64(data):
    need(len(data) >= 64 and data[:6] == b"\x7fELF\x02\x01")
    need(struct.unpack_from("<HHI", data, 16) == (3, 183, 1))
    off, = struct.unpack_from("<Q", data, 32)
    eh, ph, count = struct.unpack_from("<HHH", data, 52)
    need(eh == 64 and ph == 56 and 0 < count <= 128 and off >= 64 and off + ph * count <= len(data))
    loads = 0
    for i in range(count):
        typ, _, position, address, _, filesz, memsz, alignment = struct.unpack_from("<IIQQQQQQ", data, off+i*ph)
        if typ == 1:
            loads += 1
            need(alignment >= ALIGN and alignment & (alignment-1) == 0 and position % alignment == address % alignment)
            need(filesz <= memsz and position + filesz <= len(data))
    need(loads > 0)
    return loads


def apk_offset(stream, info):
    need(info.compress_type == zipfile.ZIP_STORED)
    stream.seek(info.header_offset)
    h = stream.read(30)
    need(len(h) == 30 and h[:4] == b"PK\x03\x04")
    flags, method = struct.unpack_from("<HH", h, 6)
    need(not flags & 1 and method == zipfile.ZIP_STORED)
    name, extra = struct.unpack_from("<HH", h, 26)
    need(stream.read(name) == info.filename.encode("utf-8"))
    offset = info.header_offset + 30 + name + extra
    need(offset % ALIGN == 0)
    return offset


def verify_aar(stream, aar=AAR, classes_sha=CLASSES_SHA, native=NATIVE):
    hash_read(stream, aar)
    stream.seek(0)
    count = bounded_zip_directory(stream)
    out = {}
    with zipfile.ZipFile(stream) as z:
        m = members(z,count)
        c = m["classes.jar"]
        need(0 < c.file_size <= 8 * 1024 * 1024)
        member(z, c, (c.file_size, classes_sha))
        for name, expected in native.items():
            raw = member(z, m["jni/arm64-v8a/" + name], expected, True)
            out[name] = elf_arm64(raw)
    # Check exact archive again after extracting its verified members.
    stream.seek(0)
    hash_read(stream, aar)
    return out


def verify_package(stream, bundle=False, assets=ASSETS, native=NATIVE):
    prefix = "base/" if bundle else ""
    expected_assets = {prefix + n: p for n, p in assets.items()}
    notice = NOTICE.read_bytes()
    need((len(notice),hashlib.sha256(notice).hexdigest()) == (1020, "4dfa4599e0505cb52f5a526f1f542adba2699b91e519ab2f9ab44886e5c784e3"))
    expected_assets[prefix+"assets/NOTICES.txt"] = (1020, "4dfa4599e0505cb52f5a526f1f542adba2699b91e519ab2f9ab44886e5c784e3")
    expected_libs = {prefix+"lib/arm64-v8a/"+n:p for n,p in native.items()}
    count = bounded_zip_directory(stream)
    out = {}
    with zipfile.ZipFile(stream) as z:
        m = members(z,count)
        scoped = {n for n,i in m.items() if not i.is_dir() and
                  (n.startswith(("assets/","lib/")) or "/assets/" in n or "/lib/" in n)}
        need(scoped == set(expected_assets) | set(expected_libs))
        for name,p in expected_assets.items():
            member(z,m[name],p)
        for name,p in expected_libs.items():
            raw = member(z,m[name],p,True)
            out[name] = {"load_segments":elf_arm64(raw)}
            if not bundle:
                out[name]["zip_offset"] = apk_offset(stream,m[name])
    return {"assets_verified":len(expected_assets),"native":out,
            "alignment":"REQUIRES_BUNDLETOOL_AND_GENERATED_APK" if bundle else "NATIVE_APK_MEMBERS_16K_ONLY"}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind",choices=("aar","apk","aab"))
    cli.add_argument("input",type=Path)
    args=cli.parse_args()
    try:
        st=args.input.lstat()
        need(stat.S_ISREG(st.st_mode) and not args.input.is_symlink() and 0<st.st_size<=MAX_ARCHIVE)
        with args.input.open("rb") as stream:
            data=verify_aar(stream) if args.kind=="aar" else verify_package(stream,args.kind=="aab")
        print(json.dumps({"state":"COMPONENT_BYTES_VERIFIED_ONLY","kind":args.kind,"result":data},sort_keys=True))
        return 0
    except (OSError,ValueError,KeyError,RuntimeError,zipfile.BadZipFile,struct.error):
        print(json.dumps({"state":"HELD","kind":args.kind,"reason":"INPUT_COMPONENTS_OR_ALIGNMENT_UNVERIFIED"}))
        return 1


if __name__=="__main__":
    raise SystemExit(main())
