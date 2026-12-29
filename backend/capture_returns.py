"""Synthetic returned-insight history on the same canonical journal SQLite DB.

The personal agent supplies bounded structured insight text; MeetKit does not
create a report. This reference stores immutable result revisions and explicit
owner review receipts. No model, agent endpoint, publishing or external action.
Authenticated actors and current route checks are supplied by the coordinator;
this store independently fences the journal's exact ready grant in each write.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import re
import sqlite3

from . import event_journal as j
from .capture_ready import CaptureGrant, CaptureReadyStore
from .control_protocol import Actor, Role

MAX_RESULT_BYTES = 65536
MAX_INSIGHTS = 64
MAX_REVISION = 128
KINDS = {"decision", "action_draft", "question", "observation"}
DDL = """
CREATE TABLE capture_returns_schema(version INTEGER PRIMARY KEY CHECK(version=1));
INSERT INTO capture_returns_schema VALUES(1);
CREATE TABLE capture_return_results(
 tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, result_revision INTEGER NOT NULL CHECK(result_revision>=1),
 correlation_id TEXT NOT NULL, grant_key TEXT NOT NULL, agent_principal TEXT NOT NULL,
 sealed_revision INTEGER NOT NULL, sealed_digest TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('partial','complete')),
 result_id TEXT NOT NULL, result_digest TEXT NOT NULL, payload BLOB NOT NULL, processed_json TEXT NOT NULL,
 PRIMARY KEY(tenant_id,meeting_id,result_revision), UNIQUE(tenant_id,meeting_id,result_id),
 FOREIGN KEY(tenant_id,meeting_id) REFERENCES meetings(tenant_id,meeting_id)
) WITHOUT ROWID;
CREATE TABLE capture_return_confirmations(
 tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, result_revision INTEGER NOT NULL,
 PRIMARY KEY(tenant_id,meeting_id,result_revision),
 FOREIGN KEY(tenant_id,meeting_id,result_revision)
 REFERENCES capture_return_results(tenant_id,meeting_id,result_revision) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE TABLE capture_return_reviews(
 tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, result_revision INTEGER NOT NULL,
 PRIMARY KEY(tenant_id,meeting_id,result_revision),
 FOREIGN KEY(tenant_id,meeting_id,result_revision)
 REFERENCES capture_return_confirmations(tenant_id,meeting_id,result_revision) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE TRIGGER capture_returns_deleted AFTER UPDATE OF deleted ON meetings
 WHEN NEW.deleted=1
 BEGIN DELETE FROM capture_return_results WHERE tenant_id=NEW.tenant_id AND meeting_id=NEW.meeting_id; END;
CREATE TRIGGER capture_return_result_immutable BEFORE UPDATE ON capture_return_results
 BEGIN SELECT RAISE(ABORT,'immutable returned result'); END;
CREATE TRIGGER capture_return_confirmation_immutable BEFORE UPDATE ON capture_return_confirmations
 BEGIN SELECT RAISE(ABORT,'immutable result confirmation'); END;
CREATE TRIGGER capture_return_review_immutable BEFORE UPDATE ON capture_return_reviews
 BEGIN SELECT RAISE(ABORT,'immutable owner review'); END;
"""


class ReturnRejected(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def reject(code):
    raise ReturnRejected(code)


def _expected_schema():
    statements, buf = {}, ""
    for line in DDL.splitlines():
        if not line.strip(): continue
        buf += line+"\n"
        if sqlite3.complete_statement(buf):
            sql = buf.strip().rstrip(";").strip()
            if sql.startswith("CREATE "):
                statements[sql.split()[2].split("(")[0]] = sql
            buf = ""
    return statements


def _schema(c):
    rows = {r["name"]:r["sql"].strip().rstrip(";").strip() for r in c.execute(
        "SELECT name,sql FROM sqlite_master WHERE name LIKE 'capture_return_%' OR name LIKE 'capture_returns_%'"
    )}
    if c.execute("PRAGMA foreign_keys").fetchone()[0] != 1 or any(
            rows.get(name) != sql for name, sql in _expected_schema().items()):
        reject("capture_returns_schema_required")
    if [r[0] for r in c.execute("SELECT version FROM capture_returns_schema")] != [1]:
        reject("capture_returns_schema_required")


def initialize_capture_returns(journal: j.Journal):
    """Explicit additive migration. No startup DDL."""
    if not isinstance(journal, j.Journal):
        reject("existing_journal_required")
    try:
        with journal.connect() as c:
            c.executescript("BEGIN IMMEDIATE;\n" + DDL)
            _schema(c)
            c.commit()
    except sqlite3.Error:
        reject("capture_returns_setup_failed")


def _text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        reject("invalid_insight_text")
    try: value.encode("utf-8")
    except UnicodeError: reject("invalid_insight_text")


@dataclass(frozen=True)
class InsightEntry:
    kind: str
    text: str
    evidence_ids: tuple[str, ...]

    def __post_init__(self):
        if type(self.kind) is not str or self.kind not in KINDS:
            reject("invalid_insight_kind")
        _text(self.text, 2000)
        if (type(self.evidence_ids) is not tuple or not self.evidence_ids or len(self.evidence_ids)>64 or
                any(not isinstance(i,str) for i in self.evidence_ids) or
                self.evidence_ids != tuple(sorted(set(self.evidence_ids)))):
            reject("invalid_insight_evidence")
        for iid in self.evidence_ids:
            try: j.uid(iid)
            except j.JournalError: reject("invalid_insight_evidence")


@dataclass(frozen=True)
class InsightsPayload:
    summary: str
    entries: tuple[InsightEntry, ...] = ()

    def __post_init__(self):
        _text(self.summary, 4000)
        if (type(self.entries) is not tuple or len(self.entries) > MAX_INSIGHTS or
                any(not isinstance(e,InsightEntry) for e in self.entries)):
            reject("invalid_insight_entries")

    def raw(self):
        raw = j.canonical({"summary":self.summary, "entries":[
            {"kind":e.kind,"text":e.text,"evidence_ids":list(e.evidence_ids)} for e in self.entries],
            "review_required":True, "source":"external_agent_unverified"}).encode("utf-8")
        if len(raw)>MAX_RESULT_BYTES: reject("insight_size_limit")
        return raw

    @property
    def digest(self):
        return sha256(self.raw()).hexdigest()


@dataclass(frozen=True)
class StoredResult:
    meeting_id: str
    correlation_id: str
    sealed_revision: int
    sealed_digest: str
    agent_principal: str
    result_revision: int
    kind: str
    result_id: str
    result_digest: str
    payload: InsightsPayload
    confirmed: bool
    reviewed: bool


@dataclass(frozen=True)
class HistoryEntry:
    meeting_id: str
    journal_revision: int
    latest_result_revision: int | None
    result_status: str | None
    owner_reviewed: bool


def _payload(raw, expected_digest):
    try:
        if not isinstance(raw, bytes) or len(raw)>MAX_RESULT_BYTES or sha256(raw).hexdigest()!=expected_digest:
            reject("returned_result_integrity_failed")
        d = json.loads(raw)
        if set(d)!={"summary","entries","review_required","source"} or d["review_required"] is not True or d["source"]!="external_agent_unverified":
            reject("returned_result_integrity_failed")
        entries=tuple(InsightEntry(e["kind"],e["text"],tuple(e["evidence_ids"])) for e in d["entries"])
        result=InsightsPayload(d["summary"],entries)
        if result.raw()!=raw:reject("returned_result_integrity_failed")
        return result
    except ReturnRejected: raise
    except Exception: reject("returned_result_integrity_failed")


class CaptureReturnStore:
    """Local owner history; current cross-store route checks are external."""

    def __init__(self, journal:j.Journal):
        self.journal=journal
        with journal.connect() as c:_schema(c)

    @staticmethod
    def _owner(owner):
        if not isinstance(owner,Actor) or owner.role is not Role.OWNER:reject("owner_required")
        try:j.uid(owner.owner_id)
        except j.JournalError:reject("owner_required")

    def _ready(self,c,ready:CaptureReadyStore,g:CaptureGrant,correlation_id):
        # Same-journal final guard; backend's exact grant/manifest/outbox checks
        # are reused here, not a weaker reimplementation. This does not check
        # separate route/control authority or prove real agent authentication.
        if not isinstance(ready,CaptureReadyStore) or ready.journal is not self.journal:
            reject("capture_ready_boundary_required")
        ready._approved(c,g)
        row=c.execute("""SELECT event_id FROM capture_ready_outbox
                         WHERE tenant_id=? AND meeting_id=? AND job_key=? AND state='disabled'""",
                      (g.tenant_id,g.meeting_id,g.job_key)).fetchone()
        if row is None or row[0]!=correlation_id:reject("capture_return_correlation_denied")

    @staticmethod
    def _row(c,tenant,meeting,revision):
        return c.execute("""SELECT r.*, EXISTS(SELECT 1 FROM capture_return_confirmations f
            WHERE f.tenant_id=r.tenant_id AND f.meeting_id=r.meeting_id AND f.result_revision=r.result_revision) AS confirmed,
            EXISTS(SELECT 1 FROM capture_return_reviews w WHERE w.tenant_id=r.tenant_id
              AND w.meeting_id=r.meeting_id AND w.result_revision=r.result_revision) AS reviewed
            FROM capture_return_results r WHERE tenant_id=? AND meeting_id=? AND result_revision=?""",
            (tenant,meeting,revision)).fetchone()

    @staticmethod
    def _stored(row):
        return StoredResult(row["meeting_id"],row["correlation_id"],row["sealed_revision"],row["sealed_digest"],
                            row["agent_principal"],row["result_revision"],row["kind"],row["result_id"],row["result_digest"],
                            _payload(row["payload"],row["result_digest"]),bool(row["confirmed"]),bool(row["reviewed"]))

    def persist(self, ready:CaptureReadyStore,g:CaptureGrant,agent:Actor, *,
                correlation_id:str,result_revision:int,kind:str,result_id:str,result_digest:str,
                payload:InsightsPayload,processed_item_ids:tuple[str,...]) -> StoredResult:
        if (not isinstance(agent,Actor) or agent.role is not Role.AGENT or agent.owner_id!=g.tenant_id or
                type(result_revision) is not int or not 1<=result_revision<=MAX_REVISION or kind not in {"partial","complete"} or
                not isinstance(payload,InsightsPayload) or type(processed_item_ids) is not tuple or
                any(not isinstance(i,str) for i in processed_item_ids) or processed_item_ids!=tuple(sorted(set(processed_item_ids))) or
                not set(processed_item_ids)<=set(g.item_ids) or
                (kind=="complete" and processed_item_ids!=g.item_ids)):
            reject("invalid_capture_return")
        try:j.uid(correlation_id);j.uid(result_id)
        except j.JournalError:reject("invalid_capture_return")
        if payload.digest!=result_digest or any(not set(e.evidence_ids)<=set(processed_item_ids) for e in payload.entries):
            reject("returned_result_scope_or_digest_mismatch")
        raw=payload.raw()
        processed=j.canonical(list(processed_item_ids))
        values=(g.tenant_id,g.meeting_id,result_revision,correlation_id,g.job_key,agent.subject_id,
                g.sealed_revision,g.sealed_digest,kind,result_id,result_digest,raw,processed)
        try:
            with self.journal.connect() as c:
                c.execute("BEGIN IMMEDIATE");_schema(c);self._ready(c,ready,g,correlation_id)
                old=self._row(c,g.tenant_id,g.meeting_id,result_revision)
                if old:
                    actual=tuple(old[k] for k in ("tenant_id","meeting_id","result_revision","correlation_id","grant_key",
                                                 "agent_principal","sealed_revision","sealed_digest","kind","result_id",
                                                 "result_digest","payload","processed_json"))
                    if actual!=values:reject("returned_result_revision_conflict")
                    result=self._stored(old);c.commit();return result
                latest=c.execute("""SELECT result_revision,kind,agent_principal,grant_key,correlation_id FROM capture_return_results
                    WHERE tenant_id=? AND meeting_id=? ORDER BY result_revision DESC LIMIT 1""",
                    (g.tenant_id,g.meeting_id)).fetchone()
                if latest and (latest["result_revision"]>=result_revision or latest["kind"]=="complete" or
                               (latest["agent_principal"],latest["grant_key"],latest["correlation_id"])!=
                               (agent.subject_id,g.job_key,correlation_id)):
                    reject("returned_result_revision_conflict")
                c.execute("INSERT INTO capture_return_results VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",values)
                result=self._stored(self._row(c,g.tenant_id,g.meeting_id,result_revision));c.commit();return result
        except ReturnRejected:raise
        except Exception:reject("returned_result_commit_failed")

    def confirm(self,ready:CaptureReadyStore,g:CaptureGrant,stored:StoredResult,*,authorize)->StoredResult:
        """Mark visible at final local authorization point, inside journal transaction.

        The trusted local coordinator callback checks separate control/routing
        authority and monotonic deadline. It must not read the journal or call
        external services. This is not a cross-store atomic guarantee.
        """
        try:
            with self.journal.connect() as c:
                c.execute("BEGIN IMMEDIATE");_schema(c);self._ready(c,ready,g,stored.correlation_id)
                row=self._row(c,g.tenant_id,g.meeting_id,stored.result_revision)
                if row is None or row["grant_key"]!=g.job_key or self._stored(row)!=stored:
                    reject("returned_result_identity_mismatch")
                if not callable(authorize):
                    reject("returned_result_confirmation_authority_required")
                authorize()
                c.execute("INSERT OR IGNORE INTO capture_return_confirmations VALUES(?,?,?)",
                          (g.tenant_id,g.meeting_id,stored.result_revision))
                result=self._stored(self._row(c,g.tenant_id,g.meeting_id,stored.result_revision));c.commit();return result
        except ReturnRejected:raise
        except Exception:reject("returned_result_confirmation_failed")

    def _owner_meeting(self,c,owner,meeting):
        self._owner(owner)
        try:j.uid(meeting)
        except j.JournalError:reject("meeting_unavailable")
        row=c.execute("SELECT * FROM meetings WHERE tenant_id=? AND meeting_id=? AND deleted=0",
                      (owner.owner_id,meeting)).fetchone()
        if row is None:reject("meeting_unavailable")
        view=self.journal._reconstruct(c,j.CaptureContext(owner.owner_id,row["source_id"]),meeting,row).view()
        return view

    def owner_results(self,owner:Actor,meeting_id:str)->tuple[StoredResult,...]:
        """Only confirmed immutable owner-local results for this canonical meeting."""
        with self.journal.connect() as c:
            c.execute("BEGIN");_schema(c);view=self._owner_meeting(c,owner,meeting_id)
            rows=c.execute("""SELECT r.result_revision FROM capture_return_results r JOIN capture_return_confirmations f
                USING(tenant_id,meeting_id,result_revision) WHERE r.tenant_id=? AND r.meeting_id=? ORDER BY r.result_revision""",
                (owner.owner_id,meeting_id)).fetchall()
            results=[]
            for r in rows:
                result=self._stored(self._row(c,owner.owner_id,meeting_id,r[0]))
                if not view["sealed_manifest"] or (view["sealed_digest"],view["sealed_manifest"]["sealed_revision"])!=(result.sealed_digest,result.sealed_revision):
                    reject("returned_result_seal_mismatch")
                results.append(result)
            c.commit();return tuple(results)

    def history(self,owner:Actor,*,limit=50)->tuple[HistoryEntry,...]:
        self._owner(owner)
        if type(limit) is not int or not 1<=limit<=100:reject("invalid_history_limit")
        with self.journal.connect() as c:
            c.execute("BEGIN");_schema(c)
            rows=c.execute("""SELECT m.meeting_id,m.revision FROM meetings m
                WHERE m.tenant_id=? AND m.deleted=0 ORDER BY
                (SELECT json_extract(e.envelope,'$.display_utc') FROM events e WHERE e.tenant_id=m.tenant_id
                 AND e.meeting_id=m.meeting_id AND e.sequence=1) DESC, m.meeting_id LIMIT ?""",
                (owner.owner_id,limit)).fetchall()
            result=[]
            for m in rows:
                r=c.execute("""SELECT MAX(f.result_revision) FROM capture_return_confirmations f
                    WHERE f.tenant_id=? AND f.meeting_id=?""",(owner.owner_id,m["meeting_id"])).fetchone()[0]
                latest=self._row(c,owner.owner_id,m["meeting_id"],r) if r is not None else None
                if latest is not None:
                    valid=self._stored(latest)
                    view=self._owner_meeting(c,owner,m["meeting_id"])
                    manifest=view["sealed_manifest"]
                    if not manifest or (view["sealed_digest"],manifest["sealed_revision"])!=(valid.sealed_digest,valid.sealed_revision):
                        reject("returned_result_seal_mismatch")
                result.append(HistoryEntry(m["meeting_id"],m["revision"],r,
                                           latest["kind"] if latest else None,bool(latest["reviewed"]) if latest else False))
            c.commit();return tuple(result)

    def review(self,owner:Actor,meeting_id:str,*,revision:int,result_id:str,result_digest:str)->StoredResult:
        """Record owner review of exact confirmed complete result; no action grant."""
        self._owner(owner)
        if type(revision) is not int or not 1<=revision<=MAX_REVISION:reject("invalid_result_revision")
        try:
            with self.journal.connect() as c:
                c.execute("BEGIN IMMEDIATE");_schema(c);view=self._owner_meeting(c,owner,meeting_id)
                row=self._row(c,owner.owner_id,meeting_id,revision)
                if row is None or not row["confirmed"] or row["kind"]!="complete" or (
                        row["result_id"],row["result_digest"],row["sealed_digest"])!=(result_id,result_digest,view["sealed_digest"]):
                    reject("exact_complete_result_required")
                self._stored(row)
                c.execute("INSERT OR IGNORE INTO capture_return_reviews VALUES(?,?,?)",(owner.owner_id,meeting_id,revision))
                result=self._stored(self._row(c,owner.owner_id,meeting_id,revision));c.commit();return result
        except ReturnRejected:raise
        except Exception:reject("returned_result_review_failed")
