"""Opt-in pending capture-only recovery; no egress, no invented ACK or delivery.

Existing journal/ready/result rows and routing/control remain authoritative.
Only immutable recovery metadata and a one-way claim fence are persisted.
"""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import asdict
from uuid import uuid4

from . import event_journal as j
from .agent_routing import Origin
from .capture_handoff import (CaptureHandoffCoordinator, CaptureHandoffRejected, CaptureConsent,
    CaptureGrant, CaptureCapability, Doorbell, Phase, _Session, _StartBinding, reject)
from .control_protocol import Actor, Role, Action, CaptureState

DDL="""
CREATE TABLE capture_recovery_schema(version INTEGER PRIMARY KEY CHECK(version=1));
INSERT INTO capture_recovery_schema VALUES(1);
CREATE TABLE capture_pending_recovery(
 tenant_id TEXT NOT NULL, meeting_id TEXT NOT NULL, job_key TEXT NOT NULL,
 correlation_id TEXT NOT NULL UNIQUE, manifest_digest TEXT NOT NULL,
 consent_json TEXT NOT NULL, route_json TEXT NOT NULL, finish_command_id TEXT,
 clock_epoch TEXT NOT NULL, issued_ms INTEGER NOT NULL, deadline_ms INTEGER NOT NULL,
 runtime_token TEXT NOT NULL, claimed INTEGER NOT NULL DEFAULT 0 CHECK(claimed IN (0,1)),
 PRIMARY KEY(tenant_id,meeting_id),
 FOREIGN KEY(tenant_id,meeting_id,job_key) REFERENCES capture_ready_jobs(tenant_id,meeting_id,job_key) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE TRIGGER capture_recovery_immutable BEFORE UPDATE OF tenant_id,meeting_id,job_key,correlation_id,manifest_digest,consent_json,route_json,finish_command_id,clock_epoch,issued_ms,deadline_ms ON capture_pending_recovery
 BEGIN SELECT RAISE(ABORT,'immutable recovery identity'); END;
CREATE TRIGGER capture_recovery_claim_forward BEFORE UPDATE OF claimed ON capture_pending_recovery
 WHEN OLD.claimed=1 AND NEW.claimed=0
 BEGIN SELECT RAISE(ABORT,'claim cannot be reset'); END;
"""

def _expected():
    out={};buf=""
    for line in DDL.splitlines():
        if not line.strip():continue
        buf+=line+"\n"
        if sqlite3.complete_statement(buf):
            sql=buf.strip().rstrip(";").strip()
            if sql.startswith("CREATE "):out[sql.split()[2].split("(")[0]]=sql
            buf=""
    return out

def _schema(c):
    rows={r["name"]:r["sql"].strip().rstrip(";").strip() for r in c.execute("SELECT name,sql FROM sqlite_master WHERE name LIKE 'capture_recovery_%' OR name='capture_pending_recovery'")}
    if c.execute("PRAGMA foreign_keys").fetchone()[0]!=1 or any(rows.get(k)!=v for k,v in _expected().items()):reject("capture_recovery_schema_required")
    if [r[0] for r in c.execute("SELECT version FROM capture_recovery_schema")]!=[1]:reject("capture_recovery_schema_required")

def initialize_capture_recovery(journal:j.Journal):
    """Explicit extension of same existing ready journal; no startup DDL."""
    try:
        with journal.connect() as c:
            c.executescript("BEGIN IMMEDIATE;\n"+DDL);_schema(c);c.commit()
    except sqlite3.Error:raise CaptureHandoffRejected("capture_recovery_setup_failed") from None

def _ms(clock):
    n=clock()
    if type(n) not in (int,float) or not math.isfinite(n) or not 0<=n<2**53/1000:reject("capture_clock_unavailable")
    return int(n*1000)

def _route_record(route):
    return {"origin":route.origin.value,"device_id":route.device_id,"config_id":route.selected_config_id,
            "principal_id":route.initiating_principal_id,"pairing_id":route.initiating_pairing_id,
            "start_command_id":route.initiating_request_id}

class RecoverableCaptureHandoffCoordinator(CaptureHandoffCoordinator):
    """Explicit opt-in same-boot recovery of an *unclaimed* pending session.

    Re-authenticate both principals (and agent-origin device/finish proof)
    before creating a fresh READY session with original deadline/correlation.
    Already claimed or any result persisted => reconciliation, never replay.
    Clock epoch is a trusted host monotonic epoch, not an arbitrary user value.
    """
    def __init__(self,*args,clock_epoch,**kwargs):
        j.uid(clock_epoch)
        super().__init__(*args,**kwargs)
        self._clock_epoch=clock_epoch;self._runtime=str(uuid4());self._admitting=False
        self._recovery_capabilities={}
        with self._journal.connect() as c:_schema(c)

    def _row(self,c,tenant,mid):
        return c.execute("SELECT * FROM capture_pending_recovery WHERE tenant_id=? AND meeting_id=?",(tenant,mid)).fetchone()

    def _runtime_ok(self,s):
        try:
            with self._journal.connect() as c:
                _schema(c);r=self._row(c,s.grant.tenant_id,s.grant.meeting_id)
                if not r or r["job_key"]!=s.grant.job_key or r["correlation_id"]!=s.doorbell.correlation_id or r["runtime_token"]!=self._runtime:reject("capture_recovery_fenced")
                if r["clock_epoch"]!=self._clock_epoch or _ms(self._clock)<r["issued_ms"]:reject("capture_recovery_expired_or_clock_changed")
        except CaptureHandoffRejected:raise
        except Exception:raise CaptureHandoffRejected("capture_recovery_unavailable") from None

    def _capture_capability_for_route(self,owner,meeting_id,config_id):
        # Fresh recovery approval belongs to this exact meeting and original
        # scopes, not a configuration-wide capability mutation. An existing
        # ordinary configuration ceiling, if present, still restricts it.
        ordinary=super()._capture_capability_for_route(owner,meeting_id,config_id)
        approval=self._recovery_capabilities.get((owner.owner_id,meeting_id,config_id))
        if approval is None:return ordinary
        if ordinary is not None and not set(approval.scopes)<=set(ordinary.scopes):return None
        return approval

    def _owner_session_not_deleted(self,owner,s):
        try:return super()._owner_session_not_deleted(owner,s)
        except CaptureHandoffRejected:
            self._recovery_capabilities.pop((owner.owner_id,s.grant.meeting_id,s.grant.destination_id),None)
            raise

    def revoke_capture_consent(self,owner,meeting_id):
        with self._lock:
            try:return super().revoke_capture_consent(owner,meeting_id)
            finally:
                if isinstance(owner,Actor) and owner.role is Role.OWNER:
                    for key in list(self._recovery_capabilities):
                        if key[:2]==(owner.owner_id,meeting_id):self._recovery_capabilities.pop(key,None)

    def _current_route_authority(self,s):
        if not self._admitting:self._runtime_ok(s)
        return super()._current_route_authority(s)

    def _record(self,s,route):
        g=s.grant;ready=self._ready_store(g)
        try:
            with self._journal.connect() as c:
                c.execute("BEGIN IMMEDIATE");_schema(c);ready._approved(c,g)
                row=self._row(c,g.tenant_id,g.meeting_id)
                if row:reject("capture_recovery_checkpoint_exists")
                issued=_ms(self._clock);deadline=int(s.deadline*1000)
                if deadline<=issued:reject("capture_handoff_terminal")
                c.execute("INSERT INTO capture_pending_recovery VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
                          (g.tenant_id,g.meeting_id,g.job_key,s.doorbell.correlation_id,s.ready.manifest_digest,j.canonical(asdict(s.consent)),j.canonical(_route_record(route)),s.finish_command_id,self._clock_epoch,issued,deadline,self._runtime))
                c.commit()
        except CaptureHandoffRejected:raise
        except Exception:raise CaptureHandoffRejected("capture_recovery_checkpoint_failed") from None

    def _prepare(self,owner,meeting_id,*args,**kwargs):
        # Original same-process prepare semantics. New session cannot escape
        # until checkpoint is committed; failed checkpoint requires reconcile.
        with self._lock:
            key=(owner.owner_id,meeting_id) if isinstance(owner,Actor) else None
            if key in self._by_meeting:return super()._prepare(owner,meeting_id,*args,**kwargs)
            self._admitting=True
            try:
                d=super()._prepare(owner,meeting_id,*args,**kwargs);s=self._by_meeting[key]
                route=self.routing.view(owner,meeting_id).route
                self._record(s,route)
                return d
            except Exception:
                session=self._by_meeting.pop(key,None)
                if session:self._by_event.pop((owner.owner_id,session.doorbell.correlation_id),None)
                raise
            finally:self._admitting=False

    def claim(self,agent,correlation_id,*,sealed_revision,sealed_digest):
        # Durable claim intent BEFORE returning any claim receipt or allowing
        # read. A crash after this point is ambiguous and blocks auto resume.
        with self._lock:
            s=self._agent_session(agent,correlation_id,sealed_revision,sealed_digest)
            if not s.claimed:
                if s.phase is not Phase.ACKNOWLEDGED:reject("capture_ack_required")
                g=s.grant
                try:
                    with self._journal.connect() as c:
                        c.execute("BEGIN IMMEDIATE");_schema(c);self._ready_store(g)._approved(c,g)
                        r=self._row(c,g.tenant_id,g.meeting_id)
                        if not r or r["runtime_token"]!=self._runtime or r["claimed"]:reject("capture_recovery_fenced")
                        if not r["issued_ms"]<=_ms(self._clock)<r["deadline_ms"]:reject("capture_handoff_terminal")
                        c.execute("UPDATE capture_pending_recovery SET claimed=1 WHERE tenant_id=? AND meeting_id=?",(g.tenant_id,g.meeting_id));c.commit()
                except CaptureHandoffRejected:raise
                except Exception:raise CaptureHandoffRejected("capture_recovery_claim_failed") from None
            return super().claim(agent,correlation_id,sealed_revision=sealed_revision,sealed_digest=sealed_digest)

    def _load(self,c,owner,correlation):
        _schema(c)
        row=c.execute("SELECT * FROM capture_pending_recovery WHERE tenant_id=? AND correlation_id=?",(owner.owner_id,correlation)).fetchone()
        if not row:reject("capture_recovery_not_found")
        if row["claimed"]:reject("capture_reconciliation_required")
        now=_ms(self._clock)
        if row["clock_epoch"]!=self._clock_epoch or not row["issued_ms"]<=now<row["deadline_ms"]:reject("capture_recovery_expired_or_clock_changed")
        # Existing result rows are authoritative, including hidden/unconfirmed.
        if c.execute("SELECT 1 FROM capture_return_results WHERE tenant_id=? AND meeting_id=?",(owner.owner_id,row["meeting_id"])).fetchone():reject("capture_reconciliation_required")
        item=c.execute("SELECT grant_json FROM capture_ready_jobs WHERE tenant_id=? AND meeting_id=? AND job_key=?",(owner.owner_id,row["meeting_id"],row["job_key"])).fetchone()
        if not item:reject("capture_recovery_not_found")
        raw=json.loads(item["grant_json"]);raw["scopes"]=tuple(raw["scopes"]);raw["item_ids"]=tuple(raw["item_ids"])

        if raw.get("transcript") is not None:
            from .capture_transcript import TranscriptRef
            raw["transcript"]=TranscriptRef(**raw["transcript"])
        g=CaptureGrant(**raw);ready=self._ready_store(g);_,manifest,_=ready._approved(c,g)
        rr=ready._row(c,g);receipt=ready._receipt(c,g,rr,manifest)
        if (receipt.event_id,receipt.manifest_digest)!=(correlation,row["manifest_digest"]):reject("capture_recovery_identity_changed")
        raw=json.loads(row["consent_json"]);raw["scopes"]=tuple(raw["scopes"]);consent=CaptureConsent(**raw)
        if (consent.owner_id,consent.meeting_id,consent.device_id,consent.config_id,consent.scopes)!=(g.tenant_id,g.meeting_id,g.capture_source_id,g.destination_id,g.scopes):reject("capture_recovery_identity_changed")
        ev=c.execute("SELECT sequence,event_digest FROM events WHERE tenant_id=? AND meeting_id=? AND event_id=?",(g.tenant_id,g.meeting_id,consent.event_id)).fetchone()
        if not ev or (ev["sequence"],ev["event_digest"])!=(consent.revision,consent.event_digest):reject("capture_recovery_identity_changed")
        return row,g,receipt,consent,json.loads(row["route_json"])

    def recover_pending(self,owner:Actor,device:Actor,agent:Actor,correlation_id:str,*,owner_reauthenticated,agent_reauthenticated,owner_confirmed,capability_confirmed):
        """Fresh explicit authorization; no re-notify and no prior ACK restored."""
        self._validate_actors(owner,device,agent)
        if any(v is not True for v in (owner_reauthenticated,agent_reauthenticated,owner_confirmed,capability_confirmed)):reject("explicit_capture_reauthentication_required")
        with self._lock:
            if (owner.owner_id,correlation_id) in self._by_event:reject("capture_recovery_already_active")
            approval_key=None;admitted=False
            try:
                with self._journal.connect() as c:
                    c.execute("BEGIN");row,g,receipt,consent,fixed=self._load(c,owner,correlation_id);c.commit()
                if (device.subject_id,agent.subject_id)!=(g.capture_source_id,consent.principal_id):reject("capture_recovery_identity_changed")
                route=self.routing.view(owner,g.meeting_id).route
                if _route_record(route)!=fixed:reject("capture_recovery_route_changed")
                # Record fresh explicit approval solely for this original
                # meeting/grant scope. Never mutate global capability, whose
                # existing ceiling is still checked by route admission.
                approval_key=(owner.owner_id,g.meeting_id,g.destination_id)
                self._recovery_capabilities[approval_key]=CaptureCapability(g.destination_id,g.scopes)
                # Agent-origin must prove old ACKs and fresh exact sealed
                # observation; never create control ACK.
                if route.origin is Origin.AGENT:
                    start=self._command_for_all(owner,device,agent,fixed["start_command_id"])
                    if (start.action is not Action.START or start.grant_id!=fixed["pairing_id"] or start.receipt.meeting_id!=g.meeting_id or
                        start.receipt.state is not CaptureState.RECORDING or not start.receipt.visible_owner_confirmation or not start.receipt.consent_confirmed):reject("capture_recovery_start_proof_missing")
                    binding=_StartBinding(owner,device,agent,start.command_id,start.grant_id,g.meeting_id,start.receipt.revision,start._expires_tick)
                    self._finish(binding,row["finish_command_id"],fresh=True)
                    with self._binding_lock:self._bindings[(owner.owner_id,device.subject_id,start.command_id)]=binding
                elif row["finish_command_id"] is not None:reject("capture_recovery_route_changed")
                d=Doorbell("capture.ready",correlation_id,g.meeting_id,g.sealed_revision)
                s=_Session(consent,g,receipt,d,row["deadline_ms"]/1000,row["finish_command_id"])
                self._admitting=True
                try:self._live(s)
                finally:self._admitting=False
                # Fence previous coordinator only after revalidating exact
                # checkpoint + current journal under one write transaction.
                with self._journal.connect() as c:
                    c.execute("BEGIN IMMEDIATE");r2,g2,receipt2,consent2,fixed2=self._load(c,owner,correlation_id)
                    if (g2,receipt2,consent2,fixed2)!=(g,receipt,consent,fixed):reject("capture_recovery_identity_changed")
                    c.execute("UPDATE capture_pending_recovery SET runtime_token=? WHERE tenant_id=? AND meeting_id=?",(self._runtime,g.tenant_id,g.meeting_id));c.commit()
                self._live(s)
                self._consents[(owner.owner_id,g.meeting_id)]=consent
                self._by_meeting[(owner.owner_id,g.meeting_id)]=s;self._by_event[(owner.owner_id,correlation_id)]=s
                admitted=True
                return self._state(s)
            except CaptureHandoffRejected:raise
            except Exception:raise CaptureHandoffRejected("capture_recovery_requires_reconciliation") from None
            finally:
                if approval_key is not None and not admitted:self._recovery_capabilities.pop(approval_key,None)
