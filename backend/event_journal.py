"""Canonical meeting-event journal: isolated local SQLite reference.

All media descriptors and capture outcomes are asserted by the trusted
caller; this module does not open a microphone/camera, inspect media bytes,
authenticate a device, execute an upload, or infer an exact replay link.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

SCHEMA_VERSION = 1
MAX_EVENTS = 10_000
MAX_SEQUENCE = MAX_EVENTS + 1  # one terminal deletion/revocation beyond cap
MAX_CLOCK = 2**53 - 1
MAX_MEDIA_BYTES = 1024**3
MAX_DESCRIPTOR_DURATION = 86_400_000
SCOPES = {"report", "transcript", "selected_photo", "selected_clip",
          "capture_manifest", "capture_audio", "capture_photo", "capture_note", "capture_transcript"}
AUDIO = {"audio/mp4", "audio/x-m4a", "audio/aac", "audio/mp4a-latm", "audio/mpeg", "audio/webm", "audio/wav"}
PHOTO = {"image/jpeg", "image/png", "image/webp"}
REASONS = {"process_restart", "permission_lost", "storage_full", "recorder_failure", "unknown"}
TERMINAL = {"meeting_deleted", "consent_revoked"}
EVENTS = {
    "meeting_created", "consent_confirmed", "sharing_selected", "segment_opened",
    "segment_closed", "capture_paused", "capture_resumed", "photo_requested",
    "photo_saved", "photo_canceled", "note_added", "bookmark_added", "interrupted",
    "recovery_accepted", "capture_sealed", "transfer_authorized", "postseal_transfer_authorized", "transfer_revoked",
    *TERMINAL,
}
ENVELOPE = {"schema_version", "tenant_id", "meeting_id", "event_id", "sequence",
            "expected_revision", "type", "capture_source_id", "clock_epoch",
            "monotonic_start_ms", "monotonic_end_ms", "display_utc", "consent_ref",
            "payload"}

class JournalError(ValueError):
    """Safe error code; never embed evidence, title, IDs or payload text."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)

def fail(code):
    raise JournalError(code)

def uid(value):
    if not isinstance(value, str): fail("invalid_uuid")
    try: result = str(UUID(value))
    except ValueError: fail("invalid_uuid")
    if result != value or result == str(UUID(int=0)): fail("invalid_uuid")
    return result

def number(value, upper=MAX_CLOCK, *, minimum=0):
    if type(value) is not int or not minimum <= value <= upper: fail("invalid_number")
    return value

def keys(value, required=(), optional=()):
    if not isinstance(value, dict) or set(required) - set(value) or set(value) - set(required) - set(optional):
        fail("invalid_schema")

def content(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        fail("invalid_text")
    try: value.encode("utf-8")
    except UnicodeError: fail("invalid_text")
    return value

def affirmative(payload, key):
    if payload[key] is not True: fail("explicit_confirmation_required")

def ids(value, *, limit=64):
    if not isinstance(value,list) or len(value)>limit: fail("invalid_refs")
    result=[uid(x) for x in value]
    if len(set(result))!=len(result): fail("duplicate_reference")
    return result

def scopes(value):
    if not isinstance(value,list) or not 1<=len(value)<=len(SCOPES) or any(not isinstance(x,str) or x not in SCOPES for x in value):
        fail("invalid_scope")
    if len(set(value))!=len(value): fail("invalid_scope")
    # Raw capture consent is distinct from semantic report delivery consent.
    capture={"capture_manifest","capture_audio","capture_photo","capture_note","capture_transcript"}
    if set(value)&capture and (not set(value)<=capture or "capture_manifest" not in value): fail("invalid_scope")
    return sorted(value)

def utc(value):
    if not isinstance(value,str) or len(value)>80: fail("invalid_wall_time")
    try: parsed=datetime.fromisoformat(value)
    except ValueError: fail("invalid_wall_time")
    if parsed.utcoffset() is None: fail("invalid_wall_time")
    return parsed.astimezone(timezone.utc).isoformat()

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()

@dataclass(frozen=True)
class CaptureContext:
    """Must be constructed by authenticated local owner/device context.

    Opaque IDs are not credentials; this reference does not authenticate.
    """
    tenant_id: str
    capture_source_id: str
    def __post_init__(self):
        uid(self.tenant_id);uid(self.capture_source_id)

def descriptor(value, kind):
    base={"media_id","mime","size_bytes","sha256","validated"}
    keys(value,base | ({"duration_ms"} if kind=="audio" else set()))
    uid(value["media_id"]);number(value["size_bytes"],MAX_MEDIA_BYTES,minimum=1)
    if not isinstance(value["sha256"],str) or not re.fullmatch("[a-f0-9]{64}",value["sha256"]):
        fail("invalid_checksum")
    if not isinstance(value["mime"],str) or value["mime"] not in (AUDIO if kind=="audio" else PHOTO): fail("invalid_media_type")
    affirmative(value,"validated")
    if kind=="audio": number(value["duration_ms"],MAX_DESCRIPTOR_DURATION,minimum=1)
    return dict(value)

def parse_event(raw, expected_revision):
    """Strict shape and canonicalized typed payload. No model-controlled fields."""
    keys(raw,ENVELOPE,{"evidence_refs"})
    raw=copy.deepcopy(raw)
    if type(raw["schema_version"]) is not int or raw["schema_version"]!=SCHEMA_VERSION: fail("unsupported_schema")
    for k in ("tenant_id","meeting_id","event_id","capture_source_id","clock_epoch"): uid(raw[k])
    if raw["consent_ref"] is not None: uid(raw["consent_ref"])
    if number(raw["expected_revision"],MAX_EVENTS)!=number(expected_revision,MAX_EVENTS):
        fail("contradictory_revision")
    if number(raw["sequence"],MAX_SEQUENCE,minimum=1)!=expected_revision+1: fail("contradictory_sequence")
    typ=raw["type"]
    if not isinstance(typ,str) or typ not in EVENTS: fail("unknown_event")
    lo=number(raw["monotonic_start_ms"]);hi=number(raw["monotonic_end_ms"])
    if hi<lo or (typ!="photo_saved" and lo!=hi): fail("invalid_timing")
    payload=raw["payload"]
    refs=ids(raw.get("evidence_refs",[]))
    if typ=="meeting_created":
        keys(payload,(),{"title"})
        if "title" in payload: content(payload["title"],240)
    elif typ=="consent_confirmed":
        keys(payload,{"consent_id","participant_consent_confirmed"})
        uid(payload["consent_id"]);affirmative(payload,"participant_consent_confirmed")
    elif typ=="sharing_selected":
        keys(payload,{"mode"},{"destination_id","scopes"})
        if payload["mode"]=="local_only":
            if set(payload)!={"mode"}: fail("invalid_sharing")
        elif payload["mode"]=="selected_agent":
            if set(payload)!={"mode","destination_id","scopes"}: fail("invalid_sharing")
            uid(payload["destination_id"]);scopes(payload["scopes"])
        else: fail("invalid_sharing")
    elif typ in ("segment_opened","photo_requested"):
        keys(payload,{"segment_id" if typ=="segment_opened" else "photo_id","media_id"})
        uid(payload["segment_id" if typ=="segment_opened" else "photo_id"]);uid(payload["media_id"])
    elif typ=="segment_closed":
        keys(payload,{"segment_id","media"});uid(payload["segment_id"]);descriptor(payload["media"],"audio")
    elif typ=="photo_saved":
        keys(payload,{"photo_id","media"});uid(payload["photo_id"]);descriptor(payload["media"],"photo")
    elif typ=="photo_canceled":
        keys(payload,{"photo_id"});uid(payload["photo_id"])
    elif typ=="capture_paused":
        keys(payload,{"microphone_released"});affirmative(payload,"microphone_released")
    elif typ=="capture_resumed":
        keys(payload,{"foreground_confirmed"});affirmative(payload,"foreground_confirmed")
    elif typ=="note_added":
        keys(payload,{"item_id","text"});uid(payload["item_id"]);content(payload["text"],4000)
    elif typ=="bookmark_added":
        keys(payload,{"item_id"},{"label"});uid(payload["item_id"])
        if "label" in payload: content(payload["label"],240)
    elif typ=="interrupted":
        keys(payload,{"reason"})
        if not isinstance(payload["reason"],str) or payload["reason"] not in REASONS: fail("invalid_reason")
    elif typ=="recovery_accepted":
        keys(payload,{"discarded_media_ids","acknowledge_incomplete"})
        ids(payload["discarded_media_ids"]);affirmative(payload,"acknowledge_incomplete")
    elif typ=="capture_sealed":
        keys(payload,{"capture_stopped"});affirmative(payload,"capture_stopped")
    elif typ in {"transfer_authorized","postseal_transfer_authorized"}:
        keys(payload,{"sealed_revision","manifest_digest","destination_id","scopes","approved"})
        number(payload["sealed_revision"],MAX_EVENTS,minimum=1)
        uid(payload["destination_id"]);scopes(payload["scopes"]);affirmative(payload,"approved")
        if not isinstance(payload["manifest_digest"],str) or not re.fullmatch("[a-f0-9]{64}",payload["manifest_digest"]):
            fail("invalid_checksum")
    elif typ in ("transfer_revoked",*TERMINAL): keys(payload)
    # No refs on structural events that cannot substantiate evidence; a
    # photo/note/bookmark may cite previous complete in-scope evidence.
    if refs and typ not in {"photo_saved","note_added","bookmark_added"}: fail("unexpected_evidence_refs")
    event=raw
    event["display_utc"]=utc(raw["display_utc"])
    event["evidence_refs"]=refs
    if typ in {"sharing_selected","transfer_authorized","postseal_transfer_authorized"} and "scopes" in event["payload"]:
        event["payload"]["scopes"]=scopes(event["payload"]["scopes"])
    return event

@dataclass
class Projection:
    tenant_id: str
    meeting_id: str
    capture_source_id: str
    status: str = "CREATED"
    consent_id: str | None = None
    title: str | None = None
    revision: int = 0
    epoch: str | None = None
    watermark: int = 0
    epochs: set = field(default_factory=set)
    used: set = field(default_factory=set)
    evidence: set = field(default_factory=set)
    segments: list = field(default_factory=list)
    photos: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    breaks: list = field(default_factory=list)
    events: list = field(default_factory=list)
    pending_segment: dict | None = None
    pending_photo: dict | None = None
    pending_break: dict | None = None
    interrupted_media: list = field(default_factory=list)
    discarded_media: list = field(default_factory=list)
    recovered: bool = False
    active_ms: int = 0
    known_break_ms: int = 0
    unknown_break: bool = False
    selection: dict | None = None
    sealed: dict | None = None
    sealed_digest: str | None = None
    transfer_state: str = "local_only"
    transfer_generation: int = 0
    delivery_selection: dict | None = None

    def new_ids(self,*values):
        if len(set(values))!=len(values) or self.used.intersection(values): fail("duplicate_item")
        self.used.update(values)

    def require(self,*states):
        if self.status not in states: fail("invalid_transition")

    def close_break(self, event):
        if self.pending_break is None: return
        start=self.pending_break
        if start["epoch"]!=event["clock_epoch"]: fail("cross_epoch_break")
        elapsed=event["monotonic_end_ms"]-start["start_ms"]
        self.breaks.append({**start,"end_ms":event["monotonic_end_ms"],"duration_ms":elapsed,"status":"closed"})
        self.known_break_ms+=elapsed;self.pending_break=None

    def timing_quality(self, event):
        lo,hi,ep=event["monotonic_start_ms"],event["monotonic_end_ms"],event["clock_epoch"]
        intervals=[x for x in self.breaks if x["epoch"]==ep and x["end_ms"] is not None]
        if self.pending_break and self.pending_break["epoch"]==ep:
            intervals.append({**self.pending_break,"end_ms":hi+1})
        for b in intervals:
            if b["start_ms"]<=lo<=hi<b["end_ms"]: return "break"
            if lo<b["end_ms"] and b["start_ms"]<hi: return "approximate"
        return "exact" if lo==hi else "approximate"

    def apply(self,event):
        # Callers build this projection from the same immutable ordered events;
        # current state is a derived outcome, not a second persisted authority.
        typ=event["type"];p=event["payload"];epoch=event["clock_epoch"];lo=event["monotonic_start_ms"];hi=event["monotonic_end_ms"]
        control=typ in {"transfer_authorized","postseal_transfer_authorized","transfer_revoked",*TERMINAL}
        if (event["tenant_id"],event["meeting_id"],event["capture_source_id"])!=(self.tenant_id,self.meeting_id,self.capture_source_id):
            fail("foreign_event")
        if event["expected_revision"]!=self.revision or event["sequence"]!=self.revision+1: fail("revision_conflict")
        if not set(event["evidence_refs"])<=self.evidence: fail("unresolved_evidence")
        if typ=="meeting_created":
            if self.revision or event["consent_ref"] is not None: fail("invalid_transition")
            self.title=p.get("title");self.epoch=epoch;self.epochs.add(epoch)
        else:
            if not self.revision: fail("missing_creation")
            if typ=="consent_confirmed":
                self.require("CREATED")
                if event["consent_ref"]!=p["consent_id"]: fail("consent_mismatch")
            elif event["consent_ref"]!=self.consent_id:
                fail("consent_mismatch")
            if not control:
                if epoch!=self.epoch:
                    if typ!="interrupted" or epoch in self.epochs: fail("clock_epoch_conflict")
                    self.epoch=epoch;self.epochs.add(epoch);self.watermark=0
                if hi<self.watermark: fail("clock_order_conflict")
            if self.status=="CREATED" and typ not in {"consent_confirmed",*TERMINAL}: fail("consent_required")
        if typ=="consent_confirmed":
            self.consent_id=p["consent_id"];self.status="CAPTURE_READY"
        elif typ=="sharing_selected":
            self.require("CAPTURE_READY","OPEN_MEDIA","PAUSED")
            if self.selection is not None or self.transfer_state=="revoked": fail("sharing_already_fixed")
            self.selection=copy.deepcopy(p)
        elif typ=="segment_opened":
            self.require("CAPTURE_READY")
            if self.pending_segment is not None: fail("open_media")
            self.new_ids(p["segment_id"],p["media_id"])
            self.pending_segment={**p,"epoch":epoch,"start_ms":lo};self.status="OPEN_MEDIA"
        elif typ=="segment_closed":
            self.require("OPEN_MEDIA")
            opened=self.pending_segment;m=p["media"]
            if not opened or p["segment_id"]!=opened["segment_id"] or m["media_id"]!=opened["media_id"]:
                fail("media_identity_conflict")
            if epoch!=opened["epoch"] or hi-opened["start_ms"]<m["duration_ms"]: fail("invalid_media_duration")
            self.segments.append({**m,"segment_id":opened["segment_id"],"epoch":epoch,"start_ms":opened["start_ms"],
                                  "end_ms":hi,"active_start_ms":self.active_ms})
            self.active_ms+=m["duration_ms"];self.evidence.add(m["media_id"])
            self.pending_segment=None;self.status="CAPTURE_READY"
        elif typ=="capture_paused":
            self.require("CAPTURE_READY")
            if not self.segments or self.pending_segment: fail("no_closed_capture")
            self.pending_break={"epoch":epoch,"start_ms":lo};self.status="PAUSED"
        elif typ=="capture_resumed":
            # Recovery acknowledgement accepts incomplete evidence; it is
            # not permission to reopen the microphone or camera. A separate
            # current-consent foreground outcome is required to continue.
            self.require("PAUSED","RECOVERY_READY")
            self.close_break(event);self.status="CAPTURE_READY"
        elif typ=="photo_requested":
            self.require("CAPTURE_READY","OPEN_MEDIA","PAUSED")
            if self.pending_photo: fail("photo_pending")
            self.new_ids(p["photo_id"],p["media_id"])
            self.pending_photo={**p,"epoch":epoch,"requested_ms":lo}
        elif typ in ("photo_saved","photo_canceled"):
            self.require("CAPTURE_READY","OPEN_MEDIA","PAUSED")
            opened=self.pending_photo
            if not opened or p["photo_id"]!=opened["photo_id"]: fail("media_identity_conflict")
            if epoch!=opened["epoch"] or lo<opened["requested_ms"]: fail("invalid_photo_time")
            if typ=="photo_saved":
                m=p["media"]
                if m["media_id"]!=opened["media_id"]: fail("media_identity_conflict")
                self.photos.append({**m,"photo_id":opened["photo_id"],"epoch":epoch,"start_ms":lo,"end_ms":hi,
                                    "timing":self.timing_quality(event),"audio_link":None,"evidence_refs":list(event["evidence_refs"])})
                self.evidence.add(m["media_id"])
            self.pending_photo=None
        elif typ in ("note_added","bookmark_added"):
            self.require("CAPTURE_READY","OPEN_MEDIA","PAUSED")
            self.new_ids(p["item_id"]);self.notes.append({**copy.deepcopy(p),"kind":typ,"epoch":epoch,"monotonic_ms":lo,
                                                        "timing":self.timing_quality(event),"audio_link":None,
                                                        "evidence_refs":list(event["evidence_refs"])})
            self.evidence.add(p["item_id"])
        elif typ=="interrupted":
            self.require("CAPTURE_READY","OPEN_MEDIA","PAUSED","INTERRUPTED","RECOVERY_READY")
            for opened in (self.pending_segment,self.pending_photo):
                if opened: self.interrupted_media.append(opened["media_id"])
            self.pending_segment=None;self.pending_photo=None
            if self.pending_break:
                self.breaks.append({**self.pending_break,"end_ms":None,"duration_ms":None,"status":"interrupted"})
                self.pending_break=None;self.unknown_break=True
            self.recovered=True;self.status="INTERRUPTED"
        elif typ=="recovery_accepted":
            self.require("INTERRUPTED")
            if set(p["discarded_media_ids"])!=set(self.interrupted_media): fail("unresolved_interruption")
            self.discarded_media.extend(self.interrupted_media);self.interrupted_media.clear()
            self.status="RECOVERY_READY"
        elif typ=="capture_sealed":
            self.require("CAPTURE_READY","PAUSED","RECOVERY_READY")
            if self.pending_segment or self.pending_photo or self.interrupted_media: fail("open_media")
            if not self.evidence: fail("empty_capture")
            self.close_break(event);self.status="SEALED"
            # Freeze exactly the canonical capture event revision including seal.
            self.sealed={"schema_version":2,"tenant_id":self.tenant_id,"meeting_id":self.meeting_id,
                         "capture_source_id":self.capture_source_id,"sealed_revision":event["sequence"],
                         "capture_status":"SEALED_LOCAL","consent_ref":self.consent_id,"title":self.title,
                         "active_duration_ms":self.active_ms,"known_break_duration_ms":self.known_break_ms,
                         "break_duration_complete":not self.unknown_break,"recovered":self.recovered,
                         "sharing":copy.deepcopy(self.selection or {"mode":"local_only"}),
                         "segments":copy.deepcopy(self.segments),"photos":copy.deepcopy(self.photos),
                         "notes":copy.deepcopy(self.notes),"breaks":copy.deepcopy(self.breaks),
                         "discarded_media_ids":list(self.discarded_media),
                         "events":copy.deepcopy(self.events+[event])}
            self.sealed_digest=digest(self.sealed)
        elif typ in {"transfer_authorized","postseal_transfer_authorized"}:
            self.require("SEALED")
            if self.transfer_state!="local_only" or self.delivery_selection is not None: fail("transfer_not_allowed")
            if typ=="transfer_authorized":
                if not self.selection or self.selection["mode"]!="selected_agent": fail("transfer_not_allowed")
                if p["destination_id"]!=self.selection["destination_id"] or p["scopes"]!=self.selection["scopes"]:
                    fail("transfer_intent_conflict")
            else:
                # Explicit post-Finish Send to agent: only a local-only
                # capture may select its first destination now. This event
                # cannot retarget a capture that already fixed an agent.
                if self.selection and self.selection["mode"]!="local_only": fail("transfer_not_allowed")
            if p["sealed_revision"]!=self.sealed["sealed_revision"] or p["manifest_digest"]!=self.sealed_digest:
                fail("transfer_intent_conflict")
            self.delivery_selection={"destination_id":p["destination_id"],"scopes":list(p["scopes"]),
                                     "sealed_revision":p["sealed_revision"],"manifest_digest":p["manifest_digest"],
                                     "authorized_at_revision":event["sequence"],"selection":"postseal" if typ=="postseal_transfer_authorized" else "preseal"}
            self.transfer_state="authorized";self.transfer_generation+=1
        elif typ=="transfer_revoked":
            if self.status=="CREATED" or self.transfer_state=="revoked": fail("invalid_transition")
            self.transfer_state="revoked";self.transfer_generation+=1
        elif typ in TERMINAL:
            # The journal transaction discards this entire projection and all
            # earlier payloads immediately after accepting the terminal event.
            if typ=="consent_revoked" and not self.consent_id: fail("consent_required")
            self.status="DELETED";self.transfer_state="revoked";self.transfer_generation+=1
        self.revision=event["sequence"]
        if not control: self.watermark=hi
        self.events.append(event)

    def view(self):
        return {"tenant_id":self.tenant_id,"meeting_id":self.meeting_id,"capture_source_id":self.capture_source_id,
                "revision":self.revision,"status":self.status,"consent_ref":self.consent_id,
                "title":self.title,"clock_epoch":self.epoch,"active_duration_ms":self.active_ms,
                "known_break_duration_ms":self.known_break_ms,
                "break_duration_complete":not self.unknown_break and self.pending_break is None,
                "capture_indicator_verified":False,"recovered":self.recovered,
                "segments":copy.deepcopy(self.segments),"photos":copy.deepcopy(self.photos),"notes":copy.deepcopy(self.notes),
                "breaks":copy.deepcopy(self.breaks),"pending_segment":copy.deepcopy(self.pending_segment),
                "pending_photo":copy.deepcopy(self.pending_photo),"pending_break":copy.deepcopy(self.pending_break),
                "interrupted_media_ids":list(self.interrupted_media),"sealed_manifest":copy.deepcopy(self.sealed),
                "sealed_digest":self.sealed_digest,"transfer_state":self.transfer_state,
                "transfer_generation":self.transfer_generation,"delivery_selection":copy.deepcopy(self.delivery_selection)}

DDL = """
CREATE TABLE meetings(
    tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, source_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision >= 1),
    deleted INTEGER NOT NULL DEFAULT 0 CHECK(deleted IN (0,1)),
    delete_event_id TEXT, delete_key TEXT, delete_digest TEXT,
    PRIMARY KEY(tenant_id, meeting_id)
) WITHOUT ROWID;
CREATE TABLE events(
    tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence >= 1),
    event_id TEXT NOT NULL, idempotency_key TEXT NOT NULL, event_digest TEXT NOT NULL,
    envelope TEXT NOT NULL,
    PRIMARY KEY(tenant_id,meeting_id,sequence),
    UNIQUE(tenant_id,meeting_id,event_id),
    UNIQUE(tenant_id,meeting_id,idempotency_key),
    FOREIGN KEY(tenant_id,meeting_id) REFERENCES meetings(tenant_id,meeting_id)
) WITHOUT ROWID;
PRAGMA user_version=1;
"""

def initialize_store(path: Path):
    """Explicit create-once schema step, never called by Journal startup."""
    path=Path(path).resolve()
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        with sqlite3.connect(path) as c:
            c.execute("PRAGMA journal_mode=DELETE")
            c.execute("PRAGMA synchronous=FULL")
            c.execute("PRAGMA secure_delete=ON")
            c.executescript("BEGIN IMMEDIATE;\n"+DDL+"\nCOMMIT;")
    except BaseException:
        path.unlink(missing_ok=True)
        raise

class Journal:
    """Durable single-host/one-device reference; SQLite serializes appends."""
    def __init__(self,path):
        self.path=Path(path).resolve()
        with self.connect() as c:
            if c.execute("PRAGMA user_version").fetchone()[0]!=1: fail("schema_not_initialized")

    def connect(self):
        # rw prevents startup from implicitly creating a DB/schema.
        try: c=sqlite3.connect(self.path.as_uri()+"?mode=rw",uri=True,isolation_level=None,timeout=5)
        except sqlite3.OperationalError: fail("schema_not_initialized")
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON");c.execute("PRAGMA secure_delete=ON");c.execute("PRAGMA synchronous=FULL")
        # sqlite Connection context managers commit/rollback but do not close;
        # the caller uses a close-on-exit wrapper below.
        return _Connection(c)

    @staticmethod
    def _scope(ctx,event):
        if (ctx.tenant_id,ctx.capture_source_id)!=(event["tenant_id"],event["capture_source_id"]):
            fail("scope_denied")

    @staticmethod
    def _row(c,ctx,mid):
        row=c.execute("SELECT * FROM meetings WHERE tenant_id=? AND meeting_id=?",(ctx.tenant_id,mid)).fetchone()
        if row is not None and row["source_id"]!=ctx.capture_source_id: fail("not_found")
        return row

    @staticmethod
    def _reconstruct(c,ctx,mid,row):
        p=Projection(ctx.tenant_id,mid,ctx.capture_source_id)
        rows=c.execute("SELECT * FROM events WHERE tenant_id=? AND meeting_id=? ORDER BY sequence",
                       (ctx.tenant_id,mid))
        for r in rows:
            try:
                event=parse_event(json.loads(r["envelope"]),p.revision)
                uid(r["idempotency_key"])
                if event["type"] in TERMINAL: fail("journal_corrupt")
                if event["sequence"]!=r["sequence"] or event["event_id"]!=r["event_id"] or digest(event)!=r["event_digest"]:
                    fail("journal_corrupt")
                p.apply(event)
            except (ValueError,KeyError,TypeError): fail("journal_corrupt")
        if p.revision!=row["revision"]: fail("journal_corrupt")
        return p

    def append(self,ctx:CaptureContext,raw:dict,expected_revision:int,idempotency_key:str):
        event=parse_event(raw,expected_revision);self._scope(ctx,event)
        mid=event["meeting_id"];uid(idempotency_key)
        event_hash=digest(event)
        receipt={"meeting_id":mid,"event_id":event["event_id"],"revision":event["sequence"],"event_digest":event_hash}
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=self._row(c,ctx,mid)
            if row and row["deleted"]:
                if (row["delete_key"],row["delete_event_id"],row["delete_digest"],row["revision"])==(idempotency_key,event["event_id"],event_hash,event["sequence"]):
                    c.commit();return receipt
                fail("meeting_deleted")
            if row:
                old=c.execute("SELECT * FROM events WHERE tenant_id=? AND meeting_id=? AND idempotency_key=?",
                              (ctx.tenant_id,mid,idempotency_key)).fetchone()
                if old:
                    if old["event_digest"]!=event_hash or old["event_id"]!=event["event_id"]: fail("idempotency_conflict")
                    if old["sequence"]!=event["sequence"] or old["envelope"]!=canonical(event): fail("journal_corrupt")
                    c.commit();return receipt
                if c.execute("SELECT 1 FROM events WHERE tenant_id=? AND meeting_id=? AND event_id=?",
                             (ctx.tenant_id,mid,event["event_id"])).fetchone(): fail("duplicate_event_id")
                if row["revision"]!=expected_revision: fail("revision_conflict")
                # Privacy terminal operations authenticate against the scoped
                # registry and expected revision, without reconstructing raw
                # content. Even an inconsistent/corrupt event history must
                # not prevent its owner from erasing the payload.
                p=None if event["type"] in TERMINAL else self._reconstruct(c,ctx,mid,row)
            else:
                if event["type"]!="meeting_created" or expected_revision!=0: fail("not_found")
                p=Projection(ctx.tenant_id,mid,ctx.capture_source_id)
            if event["type"] in TERMINAL:
                # Privacy-first local retention policy: purge canonical payloads
                # and idempotency receipts; preserve only the fence and terminal
                # operation receipt. Never permit recreation of the same UUID.
                c.execute("DELETE FROM events WHERE tenant_id=? AND meeting_id=?",(ctx.tenant_id,mid))
                c.execute("UPDATE meetings SET revision=?,deleted=1,delete_event_id=?,delete_key=?,delete_digest=? WHERE tenant_id=? AND meeting_id=?",
                          (event["sequence"],event["event_id"],idempotency_key,event_hash,ctx.tenant_id,mid))
            else:
                if p.revision>=MAX_EVENTS: fail("journal_limit")
                p.apply(event)
                if row is None:
                    c.execute("INSERT INTO meetings(tenant_id,meeting_id,source_id,revision) VALUES(?,?,?,?)",
                              (ctx.tenant_id,mid,ctx.capture_source_id,event["sequence"]))
                c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)",
                          (ctx.tenant_id,mid,event["sequence"],event["event_id"],idempotency_key,event_hash,canonical(event)))
                c.execute("UPDATE meetings SET revision=? WHERE tenant_id=? AND meeting_id=?",
                          (event["sequence"],ctx.tenant_id,mid))
            c.commit();return receipt

    def project(self,ctx:CaptureContext,mid:str):
        uid(mid)
        with self.connect() as c:
            c.execute("BEGIN")
            row=self._row(c,ctx,mid)
            if row is None: fail("not_found")
            if row["deleted"]: fail("meeting_deleted")
            view=self._reconstruct(c,ctx,mid,row).view()
            c.commit();return view

class _Connection:
    def __init__(self,c): self.c=c
    def __enter__(self): return self.c
    def __exit__(self,typ,value,tb):
        try:
            if self.c.in_transaction: self.c.rollback()
        finally: self.c.close()
