"""Local capture-only handoff reference. No model, send or live agent endpoint."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from . import event_journal as j
from .media import validate_media

from .capture_transcript import TranscriptRef, read_selected_transcript

CAPTURE_SCOPES={"capture_manifest","capture_audio","capture_photo","capture_note","capture_transcript"}
KIND_SCOPE={"audio":"capture_audio","photo":"capture_photo","note":"capture_note","highlight":"capture_note","transcript":"capture_transcript"}
MAX_ITEMS=1000
MAX_TOTAL_MEDIA=256*1024**2
MAX_MANIFEST_BYTES=2*1024**2
MAX_CHUNK=1024**2

DDL="""
CREATE TABLE capture_ready_schema(version INTEGER PRIMARY KEY CHECK(version=1));
INSERT INTO capture_ready_schema VALUES(1);
CREATE TABLE capture_ready_jobs(
 tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, job_key TEXT NOT NULL,
 grant_json TEXT NOT NULL, manifest_json BLOB NOT NULL, manifest_digest TEXT NOT NULL,
 fingerprints TEXT NOT NULL, state TEXT NOT NULL CHECK(state='capture_ready'),
 PRIMARY KEY(tenant_id,meeting_id), UNIQUE(tenant_id,meeting_id,job_key),
 FOREIGN KEY(tenant_id,meeting_id) REFERENCES meetings(tenant_id,meeting_id)
) WITHOUT ROWID;
CREATE TABLE capture_ready_outbox(
 tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, job_key TEXT NOT NULL,
 event_id TEXT NOT NULL UNIQUE, event_type TEXT NOT NULL CHECK(event_type='capture.ready'),
 schema_version INTEGER NOT NULL CHECK(schema_version=1), state TEXT NOT NULL CHECK(state='disabled'),
 PRIMARY KEY(tenant_id,meeting_id,job_key),
 FOREIGN KEY(tenant_id,meeting_id,job_key) REFERENCES capture_ready_jobs(tenant_id,meeting_id,job_key) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE TRIGGER capture_ready_transfer_revoked AFTER INSERT ON events
 WHEN json_extract(NEW.envelope,'$.type')='transfer_revoked'
 BEGIN DELETE FROM capture_ready_jobs WHERE tenant_id=NEW.tenant_id AND meeting_id=NEW.meeting_id; END;
CREATE TRIGGER capture_ready_meeting_deleted AFTER UPDATE OF deleted ON meetings
 WHEN NEW.deleted=1
 BEGIN DELETE FROM capture_ready_jobs WHERE tenant_id=NEW.tenant_id AND meeting_id=NEW.meeting_id; END;
CREATE TRIGGER capture_ready_job_immutable BEFORE UPDATE ON capture_ready_jobs
 BEGIN SELECT RAISE(ABORT,'immutable capture-ready grant'); END;
CREATE TRIGGER capture_ready_outbox_immutable BEFORE UPDATE ON capture_ready_outbox
 BEGIN SELECT RAISE(ABORT,'immutable disabled outbox'); END;
"""

class CaptureRejected(ValueError):
    def __init__(self,code):self.code=code;super().__init__(code)

def reject(code):raise CaptureRejected(code)


def _expected_schema():
    statements={};buf=""
    for line in DDL.splitlines():
        if not line.strip():continue
        buf+=line+"\n"
        if sqlite3.complete_statement(buf):
            sql=buf.strip().rstrip(";").strip()
            if sql.startswith("CREATE "):statements[sql.split()[2].split("(")[0]]=sql
            buf=""
    return statements


def _schema(c):
    rows={r["name"]:r["sql"].strip().rstrip(";").strip() for r in c.execute("SELECT name,sql FROM sqlite_master WHERE name LIKE 'capture_ready_%'")}
    if c.execute("PRAGMA foreign_keys").fetchone()[0]!=1 or any(rows.get(name)!=sql for name,sql in _expected_schema().items()):reject("capture_ready_schema_missing")
    if [r[0] for r in c.execute("SELECT version FROM capture_ready_schema")]!=[1]:reject("capture_ready_schema_missing")


def initialize_capture_ready(journal:j.Journal):
    """Explicit one-time additive migration on existing canonical journal file."""
    if not isinstance(journal,j.Journal):reject("existing_journal_required")
    try:
        with journal.connect() as c:
            c.executescript("BEGIN IMMEDIATE;\n"+DDL);_schema(c);c.commit()
    except sqlite3.Error:raise CaptureRejected("capture_ready_schema_install_failed") from None


@dataclass(frozen=True)
class CaptureGrant:
    """Trusted owner-approved EXACT raw artifact selection, not credentials."""
    tenant_id:str
    meeting_id:str
    capture_source_id:str
    sealed_revision:int
    sealed_digest:str
    transfer_generation:int
    destination_id:str
    scopes:tuple[str,...]
    item_ids:tuple[str,...]
    transcript:TranscriptRef|None=None

    def __post_init__(self):
        for val in (self.tenant_id,self.meeting_id,self.capture_source_id,self.destination_id):j.uid(val)
        j.number(self.sealed_revision,j.MAX_EVENTS,minimum=1);j.number(self.transfer_generation,j.MAX_EVENTS,minimum=1)
        if not isinstance(self.sealed_digest,str) or len(self.sealed_digest)!=64 or any(ch not in "0123456789abcdef" for ch in self.sealed_digest):reject("invalid_seal")
        if (type(self.scopes) is not tuple or any(not isinstance(s,str) for s in self.scopes) or self.scopes!=tuple(sorted(set(self.scopes))) or
                not set(self.scopes)<=CAPTURE_SCOPES or "capture_manifest" not in self.scopes):reject("capture_scope_required")
        if type(self.item_ids) is not tuple or not 1<=len(self.item_ids)<=MAX_ITEMS:reject("invalid_artifact_selection")
        for val in self.item_ids:j.uid(val)
        if self.item_ids!=tuple(sorted(set(self.item_ids))):reject("invalid_artifact_selection")
        if ("capture_transcript" in self.scopes)!=(self.transcript is not None):reject("transcript_scope_required")
        if self.transcript is not None and (not isinstance(self.transcript,TranscriptRef) or self.transcript.version_id not in self.item_ids or (self.transcript.sealed_revision,self.transcript.sealed_digest)!=(self.sealed_revision,self.sealed_digest)):reject("transcript_scope_required")

    def wire(self):
        from dataclasses import asdict
        value=asdict(self)
        if self.transcript is None:value.pop("transcript")
        return value

    @property
    def job_key(self):return j.digest({"contract":"capture-ready-v1",**self.wire()})


@dataclass(frozen=True)
class CaptureReadyReceipt:
    meeting_id:str
    event_id:str
    manifest_digest:str  # filtered capture-manifest receipt, not original seal
    state:str="capture_ready"
    delivery:str="disabled"


def _fingerprint(st):
    return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]


def _open_regular(path):
    # Resolver is trusted private local storage; never a client path/URL.
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):reject("media_unverified")
        return os.fdopen(fd,"rb"),_fingerprint(st)
    except BaseException:
        os.close(fd);raise


class CaptureReadyStore:
    """Single canonical SQLite file, trusted local resolver/owner context.

    No agent auth or route; read calls are test seam only. This store is not
    wired to external control/route authority or real object retention.
    """
    def __init__(self,journal:j.Journal,context:j.CaptureContext,media_path):
        self.journal=journal;self.context=context;self.media_path=media_path
        with journal.connect() as c:_schema(c)

    def _project(self,c,g):
        if not isinstance(g,CaptureGrant) or (g.tenant_id,g.capture_source_id)!=(self.context.tenant_id,self.context.capture_source_id):reject("scope_denied")
        try:
            row=self.journal._row(c,self.context,g.meeting_id)
            if not row or row["deleted"]:reject("meeting_unavailable")
            p=self.journal._reconstruct(c,self.context,g.meeting_id,row).view();m=p["sealed_manifest"];d=p["delivery_selection"]
            if (not m or not d or p["status"]!="SEALED" or p["transfer_state"]!="authorized" or p["transfer_generation"]!=g.transfer_generation or
                p["sealed_digest"]!=g.sealed_digest or j.digest(m)!=g.sealed_digest or m["sealed_revision"]!=g.sealed_revision or
                (m["tenant_id"],m["meeting_id"],m["capture_source_id"])!=(g.tenant_id,g.meeting_id,g.capture_source_id) or
                d["sealed_revision"]!=g.sealed_revision or d["manifest_digest"]!=g.sealed_digest or d["destination_id"]!=g.destination_id or tuple(d["scopes"])!=g.scopes):
                reject("seal_or_transfer_changed")
        except CaptureRejected:raise
        except Exception:raise CaptureRejected("capture_authorization_unavailable") from None
        lookup={}
        for key,kind,id_key in (("segments","audio","media_id"),("photos","photo","media_id"),("notes","note","item_id")):
            for item in m[key]:
                iid=item[id_key]
                if iid in lookup:reject("duplicate_artifact")
                lookup[iid]=(kind if kind!="note" or item["kind"]!="bookmark_added" else "highlight",item)
        selected_ids=set(g.item_ids)-({g.transcript.version_id} if g.transcript else set())
        if not selected_ids<=lookup.keys():reject("artifact_outside_seal")
        chosen={};order=[]
        for event in m["events"]:
            typ=event["type"];p=event["payload"]
            if typ in ("segment_closed","photo_saved"):iid=p["media"]["media_id"]
            elif typ in ("note_added","bookmark_added"):iid=p["item_id"]
            else:continue
            if iid not in g.item_ids:continue
            kind,item=lookup[iid]
            if KIND_SCOPE[kind] not in g.scopes:reject("artifact_scope_denied")
            entry={"item_id":iid,"kind":kind,"captured_at":event["display_utc"],"clock_epoch":item["epoch"]}
            if kind in ("audio","photo"):
                entry.update({k:item[k] for k in ("mime","size_bytes","sha256","start_ms","end_ms")})
                if kind=="audio":entry["duration_ms"]=item["duration_ms"]
                else:entry["timing"]=item["timing"]
            else:
                entry.update({"monotonic_ms":item["monotonic_ms"],"timing":item["timing"],"text":item.get("text",item.get("label"))})
            # Excluded evidence and references to other items are not exposed.
            chosen[iid]=entry;order.append(entry)
        if g.transcript:
            entry=read_selected_transcript(c,self.context,g.meeting_id,m,g.transcript)
            chosen[g.transcript.version_id]=entry;order.append(entry)
        if len(order)!=len(g.item_ids) or len(chosen)!=len(g.item_ids):reject("incomplete_artifact_selection")
        output={"schema_version":1,"meeting_id":g.meeting_id,"sealed_revision":g.sealed_revision,"sealed_digest":g.sealed_digest,"items":order,
                "timing_note":("original capture clock only; selected derived transcript text is unqualified and review-required; native model and token timing verification depends on the trusted fixture resolver, not independent backend inference" if g.transcript else "capture clock only; no decoded replay or inferred speech")}
        raw=j.canonical(output).encode("utf-8")
        if len(raw)>MAX_MANIFEST_BYTES:reject("manifest_budget")
        if sum(x.get("size_bytes",0) for x in order)>MAX_TOTAL_MEDIA:reject("media_budget")
        return chosen,raw

    def _row(self,c,g):
        return c.execute("SELECT * FROM capture_ready_jobs WHERE tenant_id=? AND meeting_id=?",(g.tenant_id,g.meeting_id)).fetchone()

    def _receipt(self,c,g,row,raw):
        if (row["job_key"]!=g.job_key or row["grant_json"]!=j.canonical(g.wire())):reject("capture_allowlist_conflict")
        digest=hashlib.sha256(raw).hexdigest()
        if row["manifest_json"]!=raw or row["manifest_digest"]!=digest:reject("capture_manifest_integrity_failed")
        event_id=str(uuid5(NAMESPACE_URL,"inpersonmeetkit:capture.ready:"+g.job_key))
        out=c.execute("SELECT event_id,event_type,schema_version,state FROM capture_ready_outbox WHERE tenant_id=? AND meeting_id=? AND job_key=?",(g.tenant_id,g.meeting_id,g.job_key)).fetchone()
        if not out or out["event_id"]!=event_id or out["event_type"]!="capture.ready" or out["schema_version"]!=1 or out["state"]!="disabled":reject("capture_outbox_incomplete")
        return CaptureReadyReceipt(g.meeting_id,event_id,digest)

    def _verify(self,g,entry):
        f=None
        try:
            path=Path(self.media_path(g,entry["item_id"]))
            f,fp=_open_regular(path)
            if fp[2]!=entry["size_bytes"]:reject("media_size_mismatch")
            h=hashlib.sha256();n=0
            while chunk:=f.read(1024**2):
                n+=len(chunk)
                if n>entry["size_bytes"]:reject("media_size_mismatch")
                h.update(chunk)
            if n!=entry["size_bytes"] or h.hexdigest()!=entry["sha256"]:reject("media_digest_mismatch")
            # Existing actual-format verifier reads the local path. Tie it
            # back to same fingerprint before/after; trusted resolver only.
            if _fingerprint(path.stat())!=fp:reject("media_changed")
            validate_media(path,entry["mime"])
            if _fingerprint(os.fstat(f.fileno()))!=fp or _fingerprint(path.stat())!=fp:reject("media_changed")
            return fp
        except CaptureRejected:raise
        except Exception:raise CaptureRejected("media_unverified") from None
        finally:
            if f is not None:f.close()

    def _check_files(self,g,items,fps):
        expected={iid for iid,e in items.items() if e["kind"] in ("audio","photo")}
        if set(fps)!=expected:reject("media_receipt_missing")
        for iid in expected:
            try:
                f,fp=_open_regular(Path(self.media_path(g,iid)))
                with f:
                    if fp!=fps[iid]:reject("media_changed")
            except CaptureRejected:raise
            except Exception:raise CaptureRejected("media_unavailable") from None

    def prepare_ready(self,g:CaptureGrant,*,owner_approved):
        """Explicit raw allowlist approval, verify originals, atomically ready.

        Recheck the seal/transfer inside final write txn. Revocation that won
        the race blocks ready. No model/delivery and no startup DDL.
        """
        if owner_approved is not True:reject("explicit_artifact_approval_required")
        with self.journal.connect() as c:
            c.execute("BEGIN");_schema(c);items,raw=self._project(c,g);row=self._row(c,g)
            if row:
                receipt=self._receipt(c,g,row,raw);self._check_files(g,items,json.loads(row["fingerprints"]));c.commit();return receipt
            c.commit()
        fps={iid:self._verify(g,e) for iid,e in items.items() if e["kind"] in ("audio","photo")}
        try:
            with self.journal.connect() as c:
                c.execute("BEGIN IMMEDIATE");_schema(c);items2,raw2=self._project(c,g)
                if raw2!=raw:reject("capture_manifest_conflict")
                self._check_files(g,items2,fps);row=self._row(c,g)
                if row:
                    receipt=self._receipt(c,g,row,raw);self._check_files(g,items2,json.loads(row["fingerprints"]));c.commit();return receipt
                digest=hashlib.sha256(raw).hexdigest();event_id=str(uuid5(NAMESPACE_URL,"inpersonmeetkit:capture.ready:"+g.job_key))
                c.execute("INSERT INTO capture_ready_jobs VALUES(?,?,?,?,?,?,?,?)",(g.tenant_id,g.meeting_id,g.job_key,j.canonical(g.wire()),raw,digest,j.canonical(fps),"capture_ready"))
                c.execute("INSERT INTO capture_ready_outbox VALUES(?,?,?,?,?,?,?)",(g.tenant_id,g.meeting_id,g.job_key,event_id,"capture.ready",1,"disabled"));c.commit()
                return CaptureReadyReceipt(g.meeting_id,event_id,digest)
        except sqlite3.Error:raise CaptureRejected("capture_ready_transaction_failed") from None

    def _approved(self,c,g):
        _schema(c);items,raw=self._project(c,g);row=self._row(c,g)
        if not row:reject("capture_not_ready")
        self._receipt(c,g,row,raw)
        return items,raw,json.loads(row["fingerprints"])

    def read_manifest(self,g):
        with self.journal.connect() as c:
            c.execute("BEGIN");items,raw,fps=self._approved(c,g);self._check_files(g,items,fps);c.commit();return raw

    def read_media(self,g,item_id,offset=0,limit=MAX_CHUNK):
        """Bounded selected-original read for trusted local test harness only."""
        try:j.uid(item_id)
        except j.JournalError:reject("artifact_scope_denied")
        if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=MAX_CHUNK:reject("invalid_range")
        with self.journal.connect() as c:
            c.execute("BEGIN");items,_,fps=self._approved(c,g)
            if item_id not in items or items[item_id]["kind"] not in ("audio","photo"):reject("artifact_scope_denied")
            e=items[item_id]
            if offset>=e["size_bytes"]:reject("invalid_range")
            try:
                f,fp=_open_regular(Path(self.media_path(g,item_id)))
                with f:
                    if fp!=fps.get(item_id):reject("media_changed")
                    f.seek(offset);result=f.read(min(limit,e["size_bytes"]-offset))
                    if len(result)!=min(limit,e["size_bytes"]-offset) or _fingerprint(os.fstat(f.fileno()))!=fp:reject("media_changed")
                c.commit();return result
            except CaptureRejected:raise
            except Exception:raise CaptureRejected("media_unavailable") from None
