"""Opt-in private synthetic local raw-media retention and restart cleanup.

A managed file slot is reserved durably before bytes appear; journal terminal
deletion denies all reads and atomically marks those slots pending cleanup.
No arbitrary pathname input, real capture, hosted object store or egress.
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from . import event_journal as j
from .media import validate_media

MAX_SYNTHETIC_BYTES=4*1024**2
MAX_MEETING_BYTES=64*1024**2
MAX_MEETING_SLOTS=256
MAX_CLEANUP_BATCH=64
ROOT_MARKER=".meetkit-retention-id"

DDL="""
CREATE TABLE local_retention_schema(
 version INTEGER PRIMARY KEY CHECK(version=1), root_id TEXT NOT NULL, root_dev INTEGER NOT NULL, root_ino INTEGER NOT NULL
);
CREATE TABLE local_retention_meetings(
 tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, source_id TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('managed','pending','confirmed')), confirmed_objects INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(tenant_id,meeting_id),
 FOREIGN KEY(tenant_id,meeting_id) REFERENCES meetings(tenant_id,meeting_id)
) WITHOUT ROWID;
CREATE TABLE local_retention_objects(
 tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, media_id TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('original','staging')),
 state TEXT NOT NULL CHECK(state IN ('reserved','stored','pending')),
 expected_bytes INTEGER, expected_sha256 TEXT, mime TEXT,
 file_dev INTEGER, file_ino INTEGER, attempts INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(tenant_id,meeting_id,media_id,role),
 FOREIGN KEY(tenant_id,meeting_id) REFERENCES local_retention_meetings(tenant_id,meeting_id)
) WITHOUT ROWID;
CREATE TRIGGER local_retention_capture_deleted AFTER UPDATE OF deleted ON meetings
 WHEN NEW.deleted=1
 BEGIN
 UPDATE local_retention_meetings SET state='pending' WHERE tenant_id=NEW.tenant_id AND meeting_id=NEW.meeting_id;
 UPDATE local_retention_objects SET state='pending',expected_bytes=NULL,expected_sha256=NULL,mime=NULL
 WHERE tenant_id=NEW.tenant_id AND meeting_id=NEW.meeting_id;
 END;
"""

class RetentionRejected(ValueError):
    def __init__(self,code):self.code=code;super().__init__(code)

def reject(code):raise RetentionRejected(code)


def _expected():
    result={};buf=""
    for line in DDL.splitlines():
        if not line.strip():continue
        buf+=line+"\n"
        if sqlite3.complete_statement(buf):
            sql=buf.strip().rstrip(";").strip()
            if sql.startswith("CREATE "):result[sql.split()[2].split("(")[0]]=sql
            buf=""
    return result


def _schema(c):
    actual={r["name"]:r["sql"].strip().rstrip(";").strip() for r in c.execute("SELECT name,sql FROM sqlite_master WHERE name LIKE 'local_retention_%'")}
    if c.execute("PRAGMA foreign_keys").fetchone()[0]!=1 or any(actual.get(k)!=v for k,v in _expected().items()):reject("retention_schema_missing")
    rows=c.execute("SELECT * FROM local_retention_schema").fetchall()
    if len(rows)!=1 or rows[0]["version"]!=1:reject("retention_schema_missing")
    return rows[0]


def _root_fd(root):
    try:
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            st=os.fstat(fd)
            if st.st_uid!=os.getuid() or st.st_mode&0o077:reject("retention_root_not_private")
            return fd,st
        except BaseException:
            os.close(fd);raise
    except RetentionRejected:raise
    except OSError:raise RetentionRejected("retention_root_unavailable") from None


def _read_marker(fd):
    try:
        m=os.open(ROOT_MARKER,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(m,"rb") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.getuid() or st.st_mode&0o077:reject("retention_root_marker_invalid")
            value=f.read(64).decode("ascii")
            j.uid(value);return value
    except RetentionRejected:raise
    except Exception:raise RetentionRejected("retention_root_marker_invalid") from None


def initialize_retention(journal:j.Journal,root:Path):
    """Create new private managed root and explicit schema, never at startup.

    A failed install may leave a marker-only root; deliberately no automatic
    adoption or cleanup of an existing directory.
    """
    if not isinstance(journal,j.Journal):reject("existing_journal_required")
    root=Path(root).absolute()
    try:root.mkdir(mode=0o700,parents=False,exist_ok=False)
    except OSError:raise RetentionRejected("retention_root_create_failed") from None
    fd,st=_root_fd(root);root_id=str(uuid4())
    try:
        marker=os.open(ROOT_MARKER,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(marker,"wb") as f:f.write(root_id.encode("ascii"));f.flush();os.fsync(f.fileno())
        os.fsync(fd)
        with journal.connect() as c:
            c.executescript("BEGIN IMMEDIATE;\n"+DDL)
            c.execute("INSERT INTO local_retention_schema VALUES(1,?,?,?)",(root_id,st.st_dev,st.st_ino))
            _schema(c);c.commit()
    except (OSError,sqlite3.Error):raise RetentionRejected("retention_install_failed") from None
    finally:os.close(fd)


@dataclass(frozen=True)
class Slot:
    tenant_id:str
    meeting_id:str
    source_id:str
    media_id:str
    role:str
    def __post_init__(self):
        for value in (self.tenant_id,self.meeting_id,self.source_id,self.media_id):j.uid(value)
        if self.role not in ("original","staging"):reject("invalid_role")
    @property
    def name(self):
        # Fixed UUID components only; no caller filename or path.
        return ".".join((self.tenant_id,self.meeting_id,self.source_id,self.media_id,self.role))


class LocalRetention:
    """Trusted local owner/service context only, no client API/auth here."""
    def __init__(self,journal:j.Journal,context:j.CaptureContext,root:Path):
        self.journal=journal;self.context=context;self.root=Path(root).absolute()
        with journal.connect() as c:
            fd=self._open_root(c);os.close(fd)

    def _open_root(self,c):
        schema=_schema(c);fd,st=_root_fd(self.root)
        try:
            if (st.st_dev,st.st_ino)!=(schema["root_dev"],schema["root_ino"]) or _read_marker(fd)!=schema["root_id"]:
                reject("retention_root_identity_changed")
            return fd
        except BaseException:os.close(fd);raise

    def _meeting(self,c,mid,*,deleted=False):
        j.uid(mid)
        try:r=self.journal._row(c,self.context,mid)
        except Exception:raise RetentionRejected("meeting_unavailable") from None
        if not r or bool(r["deleted"])!=deleted:reject("meeting_unavailable")
        return r

    def _managed(self,c,mid):
        r=c.execute("SELECT * FROM local_retention_meetings WHERE tenant_id=? AND meeting_id=?",(self.context.tenant_id,mid)).fetchone()
        if not r or r["source_id"]!=self.context.capture_source_id:reject("retention_not_enrolled")
        return r

    def enroll(self,mid):
        """Trusted capture owner enrolls before any managed-byte operation."""
        with self.journal.connect() as c:
            c.execute("BEGIN IMMEDIATE");fd=self._open_root(c)
            try:
                self._meeting(c,mid)
                c.execute("INSERT OR IGNORE INTO local_retention_meetings(tenant_id,meeting_id,source_id,state) VALUES(?,?,?,?)",(self.context.tenant_id,mid,self.context.capture_source_id,"managed"))
                self._managed(c,mid);c.commit()
            finally:os.close(fd)

    def _slot(self,mid,iid,role):
        return Slot(self.context.tenant_id,mid,self.context.capture_source_id,iid,role)

    def _row(self,c,s):
        return c.execute("SELECT * FROM local_retention_objects WHERE tenant_id=? AND meeting_id=? AND media_id=? AND role=?",(s.tenant_id,s.meeting_id,s.media_id,s.role)).fetchone()

    def _eligible(self,c,s,*,expected_bytes,expected_sha):
        r=self._meeting(c,s.meeting_id);self._managed(c,s.meeting_id)
        try:p=self.journal._reconstruct(c,self.context,s.meeting_id,r).view()
        except Exception:raise RetentionRejected("journal_unavailable") from None
        matches=[x for x in p["segments"]+p["photos"] if x["media_id"]==s.media_id]
        if s.role=="original":
            if len(matches)!=1:reject("closed_media_required")
            m=matches[0]
            if (m["size_bytes"],m["sha256"])!=(expected_bytes,expected_sha):reject("original_descriptor_mismatch")
            return m["mime"]
        pending=[x for x in (p["pending_segment"],p["pending_photo"]) if x and x["media_id"]==s.media_id]
        if not pending and not matches:reject("media_not_in_capture")
        return None

    def reserve(self,mid,iid,role,*,expected_bytes,expected_sha):
        """Durable reservation before bytes. Synthetic object budget only."""
        s=self._slot(mid,iid,role)
        if type(expected_bytes) is not int or not 1<=expected_bytes<=MAX_SYNTHETIC_BYTES or not isinstance(expected_sha,str) or len(expected_sha)!=64 or any(ch not in "0123456789abcdef" for ch in expected_sha):reject("invalid_synthetic_descriptor")
        with self.journal.connect() as c:
            c.execute("BEGIN IMMEDIATE");fd=self._open_root(c)
            try:
                mime=self._eligible(c,s,expected_bytes=expected_bytes,expected_sha=expected_sha)
                row=self._row(c,s)
                if row:
                    if (row["expected_bytes"],row["expected_sha256"],row["mime"])!=(expected_bytes,expected_sha,mime):reject("reservation_conflict")
                else:
                    count,total=c.execute("SELECT count(*),coalesce(sum(expected_bytes),0) FROM local_retention_objects WHERE tenant_id=? AND meeting_id=?",(s.tenant_id,s.meeting_id)).fetchone()
                    if count>=MAX_MEETING_SLOTS or total+expected_bytes>MAX_MEETING_BYTES:reject("synthetic_meeting_budget")
                    # A new reservation must not adopt a pre-existing file.
                    try:os.stat(s.name,dir_fd=fd,follow_symlinks=False)
                    except FileNotFoundError:pass
                    else:reject("unmanaged_slot_exists")
                    c.execute("INSERT INTO local_retention_objects(tenant_id,meeting_id,media_id,role,state,expected_bytes,expected_sha256,mime) VALUES(?,?,?,?,?,?,?,?)",(s.tenant_id,s.meeting_id,s.media_id,s.role,"reserved",expected_bytes,expected_sha,mime))
                c.commit();return s
            finally:os.close(fd)

    @staticmethod
    def _stat_regular(st):
        return stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid() and not st.st_mode&0o077

    def write_synthetic(self,mid,iid,role,data:bytes):
        """Only bounded fixture bytes. Durable row precedes crashable write.

        File creation/verification is bounded and serialized with journal
        deletion. Recovery accepts intact matching reserved bytes, rejects
        partial/mismatched bytes; terminal cleanup later removes reserved slots.
        """
        s=self._slot(mid,iid,role)
        if type(data) is not bytes or not 1<=len(data)<=MAX_SYNTHETIC_BYTES:reject("invalid_synthetic_bytes")
        h=hashlib.sha256(data).hexdigest()
        with self.journal.connect() as c:
            c.execute("BEGIN IMMEDIATE");fd=self._open_root(c)
            try:
                mime=self._eligible(c,s,expected_bytes=len(data),expected_sha=h);row=self._row(c,s)
                if not row or row["state"] not in ("reserved","stored") or (row["expected_bytes"],row["expected_sha256"])!=(len(data),h):reject("reservation_required")
                try:
                    if row["state"]=="stored":
                        # A missing committed object is not a new writable slot.
                        os.stat(s.name,dir_fd=fd,follow_symlinks=False)
                        raise FileExistsError()
                    f=os.open(s.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
                    with os.fdopen(f,"wb") as out:out.write(data);out.flush();os.fsync(out.fileno())
                    os.fsync(fd)
                except FileExistsError:pass
                f=os.open(s.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
                with os.fdopen(f,"rb") as src:
                    st=os.fstat(src.fileno())
                    if not self._stat_regular(st) or st.st_size!=len(data) or hashlib.sha256(src.read(MAX_SYNTHETIC_BYTES+1)).hexdigest()!=h:reject("reserved_bytes_unverified")
                    if row["state"]=="stored" and (st.st_dev,st.st_ino)!=(row["file_dev"],row["file_ino"]):reject("stored_identity_changed")
                    if mime:
                        # Trusted private root; verify current root identity and
                        # file inode around the existing path-based format check.
                        validate_media(self.root/s.name,mime)
                        check=os.stat(s.name,dir_fd=fd,follow_symlinks=False)
                        if (check.st_dev,check.st_ino,check.st_size,check.st_mtime_ns,check.st_ctime_ns)!=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns):reject("stored_identity_changed")
                    c.execute("UPDATE local_retention_objects SET state='stored',file_dev=?,file_ino=? WHERE tenant_id=? AND meeting_id=? AND media_id=? AND role=?",(st.st_dev,st.st_ino,s.tenant_id,s.meeting_id,s.media_id,s.role))
                c.commit()
            except RetentionRejected:raise
            except Exception:raise RetentionRejected("synthetic_write_failed") from None
            finally:os.close(fd)

    def resolve_original(self,g,iid):
        """Trusted capture-ready resolver; never hand the path to an agent.

        Capture-ready performs separate current grant + receipt + bounded read
        checks. Resolver itself cannot establish recipient authorization.
        """
        if (g.tenant_id,g.capture_source_id)!=(self.context.tenant_id,self.context.capture_source_id) or iid not in g.item_ids:reject("scope_denied")
        s=self._slot(g.meeting_id,iid,"original")
        with self.journal.connect() as c:
            c.execute("BEGIN");fd=self._open_root(c)
            try:
                self._meeting(c,s.meeting_id);self._managed(c,s.meeting_id);row=self._row(c,s)
                if not row or row["state"]!="stored":reject("original_unverified")
                st=os.stat(s.name,dir_fd=fd,follow_symlinks=False)
                if not self._stat_regular(st) or (st.st_dev,st.st_ino)!=(row["file_dev"],row["file_ino"]) or st.st_size!=row["expected_bytes"]:reject("stored_identity_changed")
                c.commit();return self.root/s.name
            except RetentionRejected:raise
            except OSError:raise RetentionRejected("original_unavailable") from None
            finally:os.close(fd)

    def status(self,mid):
        """Content-free managed cleanup receipt. Only after terminal deletion."""
        with self.journal.connect() as c:
            c.execute("BEGIN");_schema(c);self._meeting(c,mid,deleted=True);r=self._managed(c,mid)
            rows=c.execute("SELECT state,count(*) FROM local_retention_objects WHERE tenant_id=? AND meeting_id=? GROUP BY state",(self.context.tenant_id,mid)).fetchall()
            counts={x[0]:x[1] for x in rows};c.commit()
            return {"state":r["state"],"pending":counts.get("pending",0),"confirmed":r["confirmed_objects"]}

    def cleanup(self,mid,*,limit=MAX_CLEANUP_BATCH):
        """Bounded, repeatable terminal cleanup. Retry pending after restart.

        SQLite and filesystem do not commit atomically. Durable pending row
        precedes unlink. Confirm only after exact managed slot is absent and
        the private directory fsync succeeds; a crash leaves pending for retry.
        Nonregular/replaced/hardlinked/unavailable slots remain pending.
        """
        if type(limit) is not int or not 1<=limit<=MAX_CLEANUP_BATCH:reject("invalid_cleanup_limit")
        with self.journal.connect() as c:
            c.execute("BEGIN IMMEDIATE");self._meeting(c,mid,deleted=True);self._managed(c,mid);fd=self._open_root(c)
            try:
                rows=c.execute("SELECT * FROM local_retention_objects WHERE tenant_id=? AND meeting_id=? AND state='pending' ORDER BY attempts,media_id,role LIMIT ?",(self.context.tenant_id,mid,limit)).fetchall()
                for row in rows:
                    s=self._slot(mid,row["media_id"],row["role"]);confirmed=False
                    try:
                        try:st=os.stat(s.name,dir_fd=fd,follow_symlinks=False)
                        except FileNotFoundError:st=None
                        if st is not None:
                            if not self._stat_regular(st):reject("cleanup_identity_unverified")
                            if row["file_ino"] is not None and (st.st_dev,st.st_ino)!=(row["file_dev"],row["file_ino"]):reject("cleanup_identity_unverified")
                            os.unlink(s.name,dir_fd=fd)
                        os.fsync(fd)
                        try:os.stat(s.name,dir_fd=fd,follow_symlinks=False)
                        except FileNotFoundError:confirmed=True
                    except (OSError,RetentionRejected):pass
                    if confirmed:
                        # Erase scoped object identifiers once no longer needed.
                        c.execute("DELETE FROM local_retention_objects WHERE tenant_id=? AND meeting_id=? AND media_id=? AND role=?",(s.tenant_id,s.meeting_id,s.media_id,s.role))
                        c.execute("UPDATE local_retention_meetings SET confirmed_objects=confirmed_objects+1 WHERE tenant_id=? AND meeting_id=?",(s.tenant_id,s.meeting_id))
                    else:
                        c.execute("UPDATE local_retention_objects SET attempts=attempts+1 WHERE tenant_id=? AND meeting_id=? AND media_id=? AND role=?",(s.tenant_id,s.meeting_id,s.media_id,s.role))
                pending=c.execute("SELECT count(*) FROM local_retention_objects WHERE tenant_id=? AND meeting_id=?",(self.context.tenant_id,mid)).fetchone()[0]
                c.execute("UPDATE local_retention_meetings SET state=? WHERE tenant_id=? AND meeting_id=?",("pending" if pending else "confirmed",self.context.tenant_id,mid));c.commit()
            finally:os.close(fd)
        return self.status(mid)
