"""Host-only D1 oracle for a fresh, isolated, synthetic-silence Android run.

No Android commands or mutations. Read-only callbacks MUST themselves enforce
exact package, isolated host/guest boundary, bounded same-byte read and no active
microphone/service. Never fabricate or write a witness.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import uuid
import xml.etree.ElementTree as ET

DOMAIN = "meetmekit.legacy.verified-audio-completion.v1"
WITNESS_DIR = "no_backup/legacy-audio-proof-v1"
INSTALL = "no_backup/legacy-audio-installation-v1"
OWNER = "files/capture-owner-v1.json"
PREF = "shared_prefs/state.xml"
MAX_MANIFEST = 128 * 1024
MAX_AUDIO = 4 * 1024 * 1024
ROW_FIELDS = {"id", "filename", "sha256", "size_bytes", "decoded_frames", "sample_rate", "channels"}
RECEIPT_FIELDS = {"schema_version", "domain", "installation_id", "meeting_id", "ordered_audio", "audio_seal_sha256"}

class Hold(Exception): pass

def need(test, code):
    if not test:
        raise Hold(code)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def is_uuid(value):
    try:
        return type(value) is str and str(uuid.UUID(value)) == value and uuid.UUID(value).version == 4
    except (ValueError, TypeError, AttributeError):
        return False

def digest(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None

def strict(raw, limit):
    need(type(raw) is bytes and 0 < len(raw) <= limit, "JSON_BOUND")
    def object_pairs(items):
        out = {}
        for key, val in items:
            need(key not in out, "JSON_DUPLICATE")
            out[key] = val
        return out
    def invalid(_):
        raise Hold("JSON_CONSTANT")
    try:
        value = json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=object_pairs, parse_constant=invalid)
    except (ValueError, UnicodeError, RecursionError):
        raise Hold("JSON_FORMAT") from None
    need(type(value) is dict, "JSON_OBJECT")
    return value

def integer(v):
    return type(v) is int

def installation(raw):
    try: s = raw.decode("ascii", "strict")
    except (AttributeError, UnicodeError): raise Hold("INSTALLATION_SCOPE") from None
    need(len(raw) == 36 and is_uuid(s), "INSTALLATION_SCOPE")
    return s

def exact_inventory(names, expected, reason):
    need(type(names) is list and all(type(n) is str for n in names)
         and len(names) == len(expected) and len(set(names)) == len(expected)
         and set(names) == set(expected), reason)

@dataclass(frozen=True)
class Receipt:
    manifest: bytes
    witness: bytes
    owner: bytes
    installation: bytes
    rows: tuple
    audio: tuple

def inspect(read, inventory, boundary, meeting, install_before, native_frame_checks, owner_kind):
    """Read callbacks fixed to isolated package. Native frame checks are independently
    host-decoded AAC evidence tuples (SHA256, byte size, sample count) indexed by exact segment ID, not manifest values.

    Android MediaCodec and ffmpeg may differ by AAC priming/padding; permit only
    the 3072-frame tolerance already used by LegacyAacValidator.
    """
    need(is_uuid(meeting) and callable(boundary) and boundary() is True, "BOUNDARY")
    prefix = "files/meetings/" + meeting
    install_raw = read(INSTALL, 36)
    install = installation(install_raw)
    need(install_raw == install_before, "INSTALL_CHANGED")
    exact_inventory(inventory("files/meetings"), [meeting], "MEETING_INVENTORY")
    raw = read(prefix + "/meeting.json", MAX_MANIFEST)
    obj = strict(raw, MAX_MANIFEST)
    need(obj.get("meeting_id") == meeting and obj.get("title") == "Synthetic product capture A"
         and obj.get("state") == "finished" and obj.get("consent") is True
         and obj.get("automatic_upload") is False and obj.get("delivery") == "local"
         and not obj.get("recovery_required") and not obj.get("endpoint") and not obj.get("token_key")
         and not obj.get("manifest_accepted")
         and not {"open_segment", "open_photo"}.intersection(obj), "MANIFEST_TERMINAL")
    items = obj.get("items")
    need(type(items) is list and len(items) == 4 and all(type(i) is dict for i in items)
         and [i.get("kind") for i in items] == ["audio", "break", "break", "audio"]
         and [items[1].get("text"), items[2].get("text")] == ["Pause", "Resume"]
         and all(is_uuid(i.get("id")) for i in items)
         and len({i["id"] for i in items}) == len(items), "MANIFEST_ORDER")
    rows = obj.get("audio_completion_v1")
    need(type(rows) is dict and set(rows) == RECEIPT_FIELDS
         and integer(rows["schema_version"]) and rows["schema_version"] == 1
         and rows["domain"] == DOMAIN and rows["installation_id"] == install and rows["meeting_id"] == meeting
         and digest(rows["audio_seal_sha256"]), "RECEIPT_SCOPE")
    ordered = rows["ordered_audio"]
    need(type(ordered) is list and len(ordered) == 2, "RECEIPT_COUNT")
    material = [DOMAIN, install, meeting]
    files = []
    results = []
    need(type(native_frame_checks) is dict and set(native_frame_checks) == {items[0]["id"], items[3]["id"]}, "DECODE_SCOPE")
    for r, item in zip(ordered, (items[0], items[3])):
        need(type(r) is dict and set(r) == ROW_FIELDS and r["id"] == item["id"]
             and r["filename"] == r["id"] + ".m4a" and item.get("filename") == r["filename"]
             and digest(r["sha256"]) and item.get("sha256") == r["sha256"]
             and item.get("mime") == "audio/mp4" and integer(item.get("size_bytes"))
             and integer(r["size_bytes"]) and item["size_bytes"] == r["size_bytes"] and 0 < r["size_bytes"] <= MAX_AUDIO
             and integer(r["decoded_frames"]) and 0 < r["decoded_frames"] <= 180 * 44100
             and integer(r["sample_rate"]) and r["sample_rate"] == 44100
             and integer(r["channels"]) and r["channels"] == 1, "RECEIPT_ROW")
        observed = native_frame_checks[r["id"]]
        need(type(observed) is tuple and len(observed) == 3
             and observed[0] == r["sha256"] and integer(observed[1]) and observed[1] == r["size_bytes"],
             "DECODE_SOURCE_CHANGED")
        count = observed[2]
        need(integer(count) and 0 < count <= 180 * 44100
             and abs(count - r["decoded_frames"]) <= 3072, "DECODE_FRAME_MISMATCH")
        path = prefix + "/" + r["filename"]
        data = read(path, MAX_AUDIO)
        need(type(data) is bytes and len(data) == r["size_bytes"] and sha(data) == r["sha256"], "AUDIO_DIGEST")
        files.append((path, sha(data), len(data)))
        results.append((r["id"], r["decoded_frames"], count))
        material.extend(str(r[k]) for k in ("id", "filename", "sha256", "size_bytes", "decoded_frames", "sample_rate", "channels"))
    seal = sha(("\n".join(material) + "\n").encode("utf-8"))
    need(rows["audio_seal_sha256"] == seal, "RECEIPT_DIGEST")
    exact_inventory(inventory(prefix), ["meeting.json"] + [r["filename"] for r in ordered], "PRIVATE_INVENTORY")
    exact_inventory(inventory(WITNESS_DIR), [meeting + ".json"], "WITNESS_INVENTORY")
    witness = read(WITNESS_DIR + "/" + meeting + ".json", 16384)
    need(strict(witness, 16384) == {"schema": 1, "installation": install, "meeting": meeting,
         "manifest_sha256": sha(raw), "audio_seal_sha256": seal}
         and integer(strict(witness, 16384)["schema"]), "WITNESS_BINDING")
    roots = inventory("files")
    need(type(roots) is list and all(type(n) is str for n in roots)
         and len(roots) <= 32 and len(set(roots)) == len(roots)
         and "meetings" in roots
         and not {"canonical-meetings-v1", "canonical-media-v1", "capture-owner-v1.json.bak", "capture-owner-v1.json.new"}.intersection(roots), "OWNER_INVENTORY")
    if owner_kind == "provisioned":
        need("capture-owner-v1.json" in roots, "OWNER_MODE_CHANGED")
        owner = read(OWNER, 16384)
        owner_obj = strict(owner, 16384)
        need(owner_obj == {"schema_version": 1, "mode": "NONE", "meeting": "", "abandoned": []}
             and integer(owner_obj["schema_version"]), "OWNER_STILL_ACTIVE")
    else:
        need(owner_kind == "legacy_preference" and "capture-owner-v1.json" not in roots, "OWNER_MODE_CHANGED")
        prefs = inventory("shared_prefs")
        need(type(prefs) is list and len(prefs) <= 32 and len(set(prefs)) == len(prefs)
             and "state.xml" in prefs and "state.xml.bak" not in prefs, "OWNER_INVENTORY")
        owner = read(PREF, 16384)
        need(type(owner) is bytes and 0 < len(owner) <= 16384
             and b"<!DOCTYPE" not in owner.upper() and b"<!ENTITY" not in owner.upper(), "OWNER_PREF_FORMAT")
        try: tree = ET.fromstring(owner)
        except ET.ParseError: raise Hold("OWNER_PREF_FORMAT") from None
        active = [n for n in tree if n.get("name") == "active"]
        need(tree.tag == "map" and len(active) == 1 and active[0].tag == "string"
             and len(active[0]) == 0 and not (active[0].text or ""), "OWNER_STILL_ACTIVE")
        # Other preferences are not capture authority; compare only exact active
        # evidence at cold read. Do not expose or preserve unrelated settings.
        owner = b"legacy:active-empty"
    need(boundary() is True, "BOUNDARY")
    return Receipt(raw, witness, owner, install_raw, tuple(results), tuple(files))

def cold_identical(first, reopened):
    need(type(first) is Receipt and first == reopened, "COLD_CHANGED")
    return True
