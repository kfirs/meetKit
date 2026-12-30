"""Disabled trusted synthetic transcript import seam. No device upload endpoint.

The native version remains authoritative; a trusted local fixture resolver must
return its exact verified canonical payload. The journal stores the immutable
selected payload only after owner opt-in and exact current seal verification.
"""
import json
import sqlite3
from dataclasses import dataclass
from . import event_journal as j
from .control_protocol import Actor, Role

DDL="""
CREATE TABLE capture_transcript_versions(
 tenant_id TEXT NOT NULL,meeting_id TEXT NOT NULL,version_id TEXT NOT NULL,
 source_id TEXT NOT NULL,sealed_revision INTEGER NOT NULL,sealed_digest TEXT NOT NULL,
 payload_digest TEXT NOT NULL,payload TEXT NOT NULL,
 PRIMARY KEY(tenant_id,meeting_id,version_id),
 FOREIGN KEY(tenant_id,meeting_id) REFERENCES meetings(tenant_id,meeting_id)
) WITHOUT ROWID;
CREATE TRIGGER capture_transcript_immutable BEFORE UPDATE ON capture_transcript_versions
 BEGIN SELECT RAISE(ABORT,'immutable transcript version'); END;
CREATE TRIGGER capture_transcript_deleted AFTER UPDATE OF deleted ON meetings WHEN NEW.deleted=1
 BEGIN DELETE FROM capture_transcript_versions WHERE tenant_id=NEW.tenant_id AND meeting_id=NEW.meeting_id; END;
"""
class TranscriptDenied(ValueError):pass
def deny():raise TranscriptDenied("transcript_reference_denied")

def _schema(c):
    expected={};buf=""
    for line in DDL.splitlines():
        if not line.strip():continue
        buf+=line+"\n"
        if sqlite3.complete_statement(buf):
            sql=buf.strip().rstrip(";").strip()
            expected[sql.split()[2].split("(")[0]]=sql
            buf=""
    actual={r["name"]:r["sql"].strip().rstrip(";").strip() for r in c.execute(
        "SELECT name,sql FROM sqlite_master WHERE name LIKE 'capture_transcript_%'")}
    if c.execute("PRAGMA foreign_keys").fetchone()[0]!=1 or any(actual.get(k)!=v for k,v in expected.items()):deny()

def initialize_capture_transcripts(journal):
    with journal.connect() as c:
        c.executescript("BEGIN IMMEDIATE;"+DDL);_schema(c);c.commit()

@dataclass(frozen=True)
class TranscriptRef:
    version_id:str
    payload_digest:str
    sealed_revision:int
    sealed_digest:str
    def __post_init__(self):
        j.uid(self.version_id);j.number(self.sealed_revision,j.MAX_EVENTS,minimum=1)
        for d in (self.payload_digest,self.sealed_digest):
            if type(d) is not str or len(d)!=64 or any(x not in "0123456789abcdef" for x in d):deny()

def _validate(p,ctx,mid,m,ref):
    if (type(p) is not dict or set(p)!={"schema_version","transcript_version_id","source_identity","request_key","scope","quality","review_required","content_state","text","token_timing","unknown_token_starts","tokens"} or j.digest(p)!=ref.payload_digest or
        p.get("schema_version")!=1 or p.get("transcript_version_id")!=ref.version_id or
        p.get("scope")!="local_lab_only" or p.get("quality")!="unqualified" or p.get("review_required") is not True or
        type(p.get("text")) is not str or len(p["text"].encode("utf8"))>128*1024 or
        p.get("content_state") not in {"no_speech","transcribed_unverified"} or
        bool(p["text"].strip())!=(p["content_state"]=="transcribed_unverified")):deny()
    s=p["source_identity"]
    if (type(s) is not dict or set(s)!={"contract","tenant_id","meeting_id","capture_source_id","sealed_revision","sealed_digest","selected_original_media","model","selected_pcm_samples","fixture_kind"} or p["token_timing"] not in {"start_only","unavailable","count_mismatch"} or type(p["tokens"]) is not list or
        p["request_key"]!=j.digest(s) or s["fixture_kind"]!="host_test_only" or
        (s["tenant_id"],s["meeting_id"],s["capture_source_id"],s["sealed_revision"],s["sealed_digest"])!=
        (ctx.tenant_id,mid,ctx.capture_source_id,ref.sealed_revision,ref.sealed_digest)):deny()
    known={e["media_id"]:e for e in m["segments"]}
    if ref.version_id in {e["media_id"] for e in m["segments"]+m["photos"]} | {e["item_id"] for e in m["notes"]}:deny()
    seen=set();offset=0;end=0
    for x in s["selected_original_media"]:
        e=known[x["media_id"]]
        if x["media_id"] in seen:deny()
        seen.add(x["media_id"])
        for k in ("segment_id","media_id","sha256","size_bytes","duration_ms","active_start_ms"):
            if x[k]!=e[k]:deny()
        if (x["clock_epoch"],x["observed_clock_start_ms"],x["observed_clock_end_ms"])!=(e["epoch"],e["start_ms"],e["end_ms"]):deny()
        if x["active_start_ms"]<end or x["selected_pcm_start_sample"]!=offset:deny()
        end=x["active_start_ms"]+x["duration_ms"];offset+=16*x["duration_ms"]
        if x["selected_pcm_end_sample"]!=offset:deny()
    if not seen or s["selected_pcm_samples"]!=offset or len(j.canonical(p).encode())>512*1024:deny()

def import_transcript_fixture(journal,owner,ctx,mid,ref,*,resolve_verified_native,owner_confirmed=False,enabled=False):
    """Trusted fixture boundary only; resolver verifies native READY & model/token
    provenance. No HTTP upload or caller-supplied text/attestation exposed."""
    if (enabled is not True or owner_confirmed is not True or not isinstance(owner,Actor) or
        owner.role is not Role.OWNER or owner.owner_id!=ctx.tenant_id or not isinstance(ref,TranscriptRef) or
        not callable(resolve_verified_native)):deny()
    try:
        raw=resolve_verified_native(ref)
        p=json.loads(j.canonical(raw))
        with journal.connect() as c:
            c.execute("BEGIN IMMEDIATE");_schema(c)
            row=journal._row(c,ctx,mid)
            if not row or row["deleted"]:deny()
            view=journal._reconstruct(c,ctx,mid,row).view();m=view["sealed_manifest"]
            if (view["status"]!="SEALED" or view["transfer_state"]!="local_only" or not m or
                m["sealed_revision"]!=ref.sealed_revision or view["sealed_digest"]!=ref.sealed_digest or
                m["sharing"]!={"mode":"local_only"}):deny()
            _validate(p,ctx,mid,m,ref)
            values=(ctx.tenant_id,mid,ref.version_id,ctx.capture_source_id,ref.sealed_revision,ref.sealed_digest,ref.payload_digest,j.canonical(p))
            old=c.execute("SELECT * FROM capture_transcript_versions WHERE tenant_id=? AND meeting_id=? AND version_id=?",values[:3]).fetchone()
            if old and tuple(old)!=values:deny()
            if not old:c.execute("INSERT INTO capture_transcript_versions VALUES(?,?,?,?,?,?,?,?)",values)
            c.commit()
    except Exception:raise TranscriptDenied("transcript_reference_denied") from None

def read_selected_transcript(c,ctx,mid,m,ref):
    try:
        _schema(c)
        row=c.execute("SELECT * FROM capture_transcript_versions WHERE tenant_id=? AND meeting_id=? AND version_id=?",(ctx.tenant_id,mid,ref.version_id)).fetchone()
        if not row or (row["source_id"],row["sealed_revision"],row["sealed_digest"],row["payload_digest"])!=(ctx.capture_source_id,ref.sealed_revision,ref.sealed_digest,ref.payload_digest):deny()
        p=json.loads(row["payload"]);_validate(p,ctx,mid,m,ref)
        return {"item_id":ref.version_id,"kind":"transcript","text":p["text"],"payload_digest":ref.payload_digest,
                "quality":"unqualified","review_required":True}
    except Exception:raise TranscriptDenied("transcript_reference_denied") from None
