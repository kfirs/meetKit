"""Isolated local reference for configured-agent selection and meeting routing.

No transport, auth implementation, microphone, media, external wake or delivery.
Actor objects, visible capture/consent facts, sealed-result metadata and the
initiation/pairing verifier must come from trusted application boundaries. They
are synthetic inputs here, not claims from arbitrary HTTP bodies.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
import json
import math
import re
import sqlite3
from threading import RLock
from time import monotonic
from typing import Callable
from uuid import uuid4

from .control_protocol import Actor, Role


class RoutingError(ValueError):
    """Controlled rejection; no credentials or content in errors."""


class Origin(str, Enum):
    OWNER = "owner"
    AGENT = "agent"


class ConsentMode(str, Enum):
    AUTO = "auto"
    MANUAL = "manual"


class ArtifactKind(str, Enum):
    PHOTO = "photo"
    AUDIO_CLIP = "audio_clip"
    TRANSCRIPT_EXCERPT = "transcript_excerpt"
    NOTE = "note"


class ConnectionState(str, Enum):
    SETUP_REQUIRED = "setup_required"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    REVOKED = "revoked"
    PAIRING_UNAVAILABLE = "pairing_unavailable"


_ID = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z", re.ASCII)
_MAX_ARTIFACTS = 128
_MAX_ACTIVE_AGENTS = 32


def _id(value: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise RoutingError("invalid identifier")
    return value


def _role(actor: Actor, expected: Role) -> None:
    if not isinstance(actor, Actor) or actor.role is not expected:
        raise RoutingError("not authorized")


def _label(value: str) -> str:
    if (not isinstance(value, str) or not 1 <= len(value) <= 80 or value.strip() != value
            or not all(c.isprintable() for c in value)):
        raise RoutingError("invalid display label")
    return value


@dataclass(frozen=True, order=True)
class EvidenceRef:
    kind: ArtifactKind
    item_id: str

    def __post_init__(self):
        if not isinstance(self.kind, ArtifactKind):
            raise RoutingError("invalid artifact kind")
        _id(self.item_id)


@dataclass(frozen=True)
class ShareScope:
    """Always the exact report; optional explicitly selected evidence IDs.

    No blanket raw-media permission. Audio clip IDs are descriptors of approved
    excerpts, not full recordings; this module stores no media or clip content.
    """
    evidence: tuple[EvidenceRef, ...] = ()

    def __post_init__(self):
        if (not isinstance(self.evidence, tuple) or len(self.evidence) > _MAX_ARTIFACTS or
                any(not isinstance(x, EvidenceRef) for x in self.evidence) or
                len(set(self.evidence)) != len(self.evidence)):
            raise RoutingError("invalid evidence scope")
        object.__setattr__(self, "evidence", tuple(sorted(self.evidence)))


@dataclass(frozen=True)
class AgentConfig:
    config_id: str
    principal_id: str
    display_name: str
    allowed_artifacts: tuple[ArtifactKind, ...]
    available: bool
    revoked: bool


@dataclass(frozen=True)
class InitiatingProof:
    """Trusted lookup result for an owner-requested agent start.

    request_deadline is an elapsed-time deadline valid only in this runtime;
    verification_epoch is the current local adapter runtime marker. Neither is
    persisted. The underlying control grant is checked independently
    at route creation and every later handoff (meeting may outlast start TTL).
    """
    owner_id: str
    device_id: str
    meeting_id: str
    request_id: str
    principal_id: str
    pairing_id: str
    verification_epoch: str
    request_deadline: float


@dataclass(frozen=True)
class MeetingRoute:
    meeting_id: str
    device_id: str
    origin: Origin
    selected_config_id: str | None
    initiating_principal_id: str | None
    initiating_pairing_id: str | None
    initiating_request_id: str | None
    manifest_id: str | None
    report_id: str | None
    sealed_evidence: tuple[EvidenceRef, ...]
    consent_id: str | None
    consent_mode: ConsentMode | None
    destination_config_id: str | None
    scope: ShareScope | None
    consent_revoked: bool


@dataclass(frozen=True)
class RoutingView:
    route: MeetingRoute
    action_label: str
    selected_agent: AgentConfig | None
    connection: ConnectionState


@dataclass(frozen=True)
class AuthorizationReceipt:
    """Local metadata decision only; not an upload/notification/agent receipt."""
    meeting_id: str
    consent_id: str
    destination_config_id: str
    destination_principal_id: str
    manifest_id: str
    report_id: str
    scope: ShareScope


def _pack_evidence(evidence: tuple[EvidenceRef, ...]) -> str:
    return json.dumps([[x.kind.value, x.item_id] for x in ShareScope(evidence).evidence],
                      separators=(",", ":"), ensure_ascii=True)


def _unpack_evidence(raw: str) -> tuple[EvidenceRef, ...]:
    try:
        return ShareScope(tuple(EvidenceRef(ArtifactKind(k), i) for k, i in json.loads(raw))).evidence
    except (ValueError, TypeError, AttributeError):
        raise RoutingError("invalid routing metadata") from None


def setup_routing_schema(connection: sqlite3.Connection) -> None:
    """Explicit v1 local migration for an empty routing schema; never on open."""
    if connection.in_transaction:
        raise RoutingError("connection has active transaction")
    try:
        connection.execute("BEGIN IMMEDIATE")
        for sql in (
            """CREATE TABLE meetkit_agent_routing_schema (
                 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                 version INTEGER NOT NULL CHECK(version=1))""",
            """INSERT INTO meetkit_agent_routing_schema VALUES(1,1)""",
            """CREATE TABLE meetkit_agent_routing_configs (
                 owner_id TEXT NOT NULL, config_id TEXT NOT NULL, principal_id TEXT NOT NULL,
                 display_name TEXT NOT NULL, allowed_artifacts TEXT NOT NULL,
                 available INTEGER NOT NULL CHECK(available IN (0,1)),
                 revoked INTEGER NOT NULL CHECK(revoked IN (0,1)),
                 PRIMARY KEY(owner_id,config_id))""",
            """CREATE UNIQUE INDEX meetkit_agent_routing_active_principal
                 ON meetkit_agent_routing_configs(owner_id,principal_id) WHERE revoked=0""",
            """CREATE TABLE meetkit_agent_routing_defaults (
                 owner_id TEXT PRIMARY KEY, config_id TEXT NOT NULL)""",
            """CREATE TABLE meetkit_agent_routing_meetings (
                 owner_id TEXT NOT NULL, meeting_id TEXT NOT NULL, device_id TEXT NOT NULL,
                 origin TEXT NOT NULL CHECK(origin IN ('owner','agent')),
                 selected_config_id TEXT,
                 initiating_principal_id TEXT, initiating_pairing_id TEXT, initiating_request_id TEXT,
                 manifest_id TEXT, report_id TEXT, sealed_evidence TEXT NOT NULL DEFAULT '[]',
                 consent_id TEXT, consent_mode TEXT CHECK(consent_mode IN ('auto','manual')),
                 destination_config_id TEXT, scope TEXT,
                 consent_revoked INTEGER NOT NULL DEFAULT 0 CHECK(consent_revoked IN (0,1)),
                 PRIMARY KEY(owner_id,meeting_id), UNIQUE(owner_id,initiating_request_id),
                 CHECK((origin='owner' AND initiating_principal_id IS NULL AND initiating_pairing_id IS NULL
                        AND initiating_request_id IS NULL) OR
                       (origin='agent' AND initiating_principal_id IS NOT NULL AND initiating_pairing_id IS NOT NULL
                        AND initiating_request_id IS NOT NULL AND selected_config_id IS NOT NULL)),
                 CHECK((manifest_id IS NULL AND report_id IS NULL) OR
                       (manifest_id IS NOT NULL AND report_id IS NOT NULL)),
                 CHECK((consent_id IS NULL AND consent_mode IS NULL AND destination_config_id IS NULL
                        AND scope IS NULL AND consent_revoked=0) OR
                       (consent_id IS NOT NULL AND consent_mode IS NOT NULL AND destination_config_id IS NOT NULL
                        AND scope IS NOT NULL AND selected_config_id IS NOT NULL AND destination_config_id=selected_config_id)))""",
        ):
            connection.execute(sql)
        connection.commit()
    except sqlite3.Error:
        connection.rollback()
        raise RoutingError("explicit routing schema setup failed") from None


class AgentRoutingStore:
    """Small local metadata reference; owns a private SQLite connection.

    The injected verifier is a trusted, pure local lookup (no networking in a
    transaction). It is deliberately not implemented by accepting remote JSON.
    Real authentication, pairing verification and delivery must recheck the
    same invariants transactionally at their own boundaries; no cross-system
    atomicity or hardware attestation is claimed by this module.
    """

    def __init__(self, connection: sqlite3.Connection, *,
                 initiation_lookup: Callable[[str, str, str], InitiatingProof | None],
                 pairing_current: Callable[[str, str, str, str], bool],
                 clock: Callable[[], float] = monotonic):
        if connection.in_transaction:
            raise RoutingError("connection has active transaction")
        if not callable(initiation_lookup) or not callable(pairing_current):
            raise RoutingError("trusted verifier required")
        self._conn = connection
        self._conn.row_factory = sqlite3.Row
        self._lookup = initiation_lookup
        self._pairing_current = pairing_current
        self._clock = clock
        self._verification_epoch = str(uuid4())
        self._lock = RLock()
        self._poisoned = False
        try:
            row = connection.execute(
                "SELECT version FROM meetkit_agent_routing_schema WHERE singleton=1"
            ).fetchone()
        except sqlite3.Error:
            raise RoutingError("explicit routing schema setup required") from None
        if not row or row["version"] != 1:
            raise RoutingError("unsupported routing schema")

    @property
    def verification_epoch(self) -> str:
        """Non-secret runtime marker for the trusted fixture verifier only."""
        return self._verification_epoch

    @contextmanager
    def _tx(self):
        with self._lock:
            if self._poisoned or self._conn.in_transaction:
                raise RoutingError("routing store unavailable")
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                yield
                self._conn.commit()
            except RoutingError:
                try:
                    self._conn.rollback()
                except sqlite3.Error:
                    self._poisoned = True
                    raise RoutingError("routing store unavailable") from None
                raise
            except sqlite3.Error:
                self._poisoned = True
                try:
                    self._conn.rollback()
                except sqlite3.Error:
                    pass
                raise RoutingError("routing store unavailable") from None
            except BaseException:
                try:
                    self._conn.rollback()
                except sqlite3.Error:
                    self._poisoned = True
                raise

    @staticmethod
    def _config(row) -> AgentConfig:
        return AgentConfig(row["config_id"], row["principal_id"], row["display_name"],
                           tuple(ArtifactKind(k) for k in json.loads(row["allowed_artifacts"])),
                           bool(row["available"]), bool(row["revoked"]))

    def _get_config(self, owner_id, config_id) -> AgentConfig:
        row = self._conn.execute(
            "SELECT * FROM meetkit_agent_routing_configs WHERE owner_id=? AND config_id=?",
            (owner_id, config_id),
        ).fetchone()
        if not row:
            raise RoutingError("agent not configured")
        return self._config(row)

    def _active_config(self, owner_id, config_id) -> AgentConfig:
        config = self._get_config(owner_id, config_id)
        if config.revoked:
            raise RoutingError("agent connection revoked")
        return config

    def _get_route(self, owner_id, meeting_id) -> MeetingRoute:
        r = self._conn.execute(
            "SELECT * FROM meetkit_agent_routing_meetings WHERE owner_id=? AND meeting_id=?",
            (owner_id, meeting_id),
        ).fetchone()
        if not r:
            raise RoutingError("meeting not authorized")
        return MeetingRoute(
            r["meeting_id"], r["device_id"], Origin(r["origin"]), r["selected_config_id"],
            r["initiating_principal_id"], r["initiating_pairing_id"], r["initiating_request_id"],
            r["manifest_id"], r["report_id"], _unpack_evidence(r["sealed_evidence"]),
            r["consent_id"], ConsentMode(r["consent_mode"]) if r["consent_mode"] else None,
            r["destination_config_id"], ShareScope(_unpack_evidence(r["scope"])) if r["scope"] else None,
            bool(r["consent_revoked"]),
        )

    def configure_agent(self, owner: Actor, *, principal_id: str, display_name: str,
                        allowed_artifacts: tuple[ArtifactKind, ...] = ()) -> AgentConfig:
        """Explicit owner-approved configured recipient, not credential enrollment."""
        _role(owner, Role.OWNER)
        _id(principal_id)
        _label(display_name)
        if (not isinstance(allowed_artifacts, tuple) or
                any(not isinstance(k, ArtifactKind) for k in allowed_artifacts) or
                len(set(allowed_artifacts)) != len(allowed_artifacts)):
            raise RoutingError("invalid artifact permissions")
        with self._tx():
            if self._conn.execute(
                "SELECT 1 FROM meetkit_agent_routing_configs WHERE owner_id=? AND principal_id=? AND revoked=0",
                (owner.owner_id, principal_id),
            ).fetchone():
                raise RoutingError("agent already configured")
            count = self._conn.execute(
                "SELECT COUNT(*) FROM meetkit_agent_routing_configs WHERE owner_id=? AND revoked=0",
                (owner.owner_id,),
            ).fetchone()[0]
            if count >= _MAX_ACTIVE_AGENTS:
                raise RoutingError("too many configured agents")
            config_id = str(uuid4())
            self._conn.execute(
                "INSERT INTO meetkit_agent_routing_configs VALUES(?,?,?,?,?,0,0)",
                (owner.owner_id, config_id, principal_id, display_name,
                 json.dumps(sorted(k.value for k in allowed_artifacts))),
            )
            # Initially unavailable until a trusted owner-facing configuration
            # boundary records a successful synthetic connection check.
            return self._get_config(owner.owner_id, config_id)

    def list_agents(self, owner: Actor) -> tuple[AgentConfig, ...]:
        _role(owner, Role.OWNER)
        with self._tx():
            return tuple(self._config(row) for row in self._conn.execute(
                "SELECT * FROM meetkit_agent_routing_configs WHERE owner_id=? ORDER BY config_id", (owner.owner_id,)
            ))

    def owner_configuration_snapshot(self, owner: Actor):
        """Bounded active settings + default in one routing transaction."""
        _role(owner,Role.OWNER)
        with self._tx():
            active=tuple(self._config(row) for row in self._conn.execute(
                "SELECT * FROM meetkit_agent_routing_configs WHERE owner_id=? AND revoked=0 ORDER BY config_id",
                (owner.owner_id,)))
            if len(active)>_MAX_ACTIVE_AGENTS:raise RoutingError("invalid configuration registry")
            default=self._conn.execute("SELECT config_id FROM meetkit_agent_routing_defaults WHERE owner_id=?",
                                       (owner.owner_id,)).fetchone()
            config_id=default[0] if default else None
            if config_id is not None and all(a.config_id!=config_id for a in active):
                raise RoutingError("invalid default configuration")
            return active,config_id

    def set_availability(self, owner: Actor, config_id: str, *, available: bool) -> AgentConfig:
        """Synthetic trusted linkage observation, NOT a remote health probe."""
        _role(owner, Role.OWNER)
        _id(config_id)
        if type(available) is not bool:
            raise RoutingError("invalid connection state")
        with self._tx():
            self._active_config(owner.owner_id, config_id)
            self._conn.execute(
                "UPDATE meetkit_agent_routing_configs SET available=? WHERE owner_id=? AND config_id=?",
                (available, owner.owner_id, config_id),
            )
            return self._get_config(owner.owner_id, config_id)

    def set_default(self, owner: Actor, config_id: str | None, *, expected_config_id=...) -> None:
        _role(owner, Role.OWNER)
        with self._tx():
            if expected_config_id is not ...:
                if expected_config_id is not None:_id(expected_config_id)
                current=self._conn.execute("SELECT config_id FROM meetkit_agent_routing_defaults WHERE owner_id=?",(owner.owner_id,)).fetchone()
                if (current[0] if current else None)!=expected_config_id:
                    raise RoutingError("default selection changed")
            if config_id is None:
                self._conn.execute("DELETE FROM meetkit_agent_routing_defaults WHERE owner_id=?", (owner.owner_id,))
            else:
                _id(config_id)
                self._active_config(owner.owner_id, config_id)
                self._conn.execute(
                    """INSERT INTO meetkit_agent_routing_defaults VALUES(?,?)
                       ON CONFLICT(owner_id) DO UPDATE SET config_id=excluded.config_id""",
                    (owner.owner_id, config_id),
                )

    def default_config(self, owner: Actor) -> AgentConfig | None:
        _role(owner, Role.OWNER)
        with self._tx():
            row = self._conn.execute(
                "SELECT config_id FROM meetkit_agent_routing_defaults WHERE owner_id=?", (owner.owner_id,)
            ).fetchone()
            return self._active_config(owner.owner_id, row[0]) if row else None

    def revoke_agent(self, owner: Actor, config_id: str) -> None:
        _role(owner, Role.OWNER)
        _id(config_id)
        with self._tx():
            self._get_config(owner.owner_id, config_id)
            self._conn.execute(
                "UPDATE meetkit_agent_routing_configs SET revoked=1,available=0 WHERE owner_id=? AND config_id=?",
                (owner.owner_id, config_id),
            )
            # Clear only this exact default; never choose a replacement.
            self._conn.execute(
                "DELETE FROM meetkit_agent_routing_defaults WHERE owner_id=? AND config_id=?",
                (owner.owner_id, config_id),
            )

    def _route_exists(self, owner_id, meeting_id):
        return self._conn.execute(
            "SELECT 1 FROM meetkit_agent_routing_meetings WHERE owner_id=? AND meeting_id=?",
            (owner_id, meeting_id),
        ).fetchone() is not None

    def start_owner(self, owner: Actor, *, device_id: str, meeting_id: str,
                    capture_confirmed: bool, selected_config_id: str | None = None) -> MeetingRoute:
        _role(owner, Role.OWNER)
        _id(device_id)
        _id(meeting_id)
        if capture_confirmed is not True:
            raise RoutingError("visible owner capture confirmation required")
        with self._tx():
            if self._route_exists(owner.owner_id, meeting_id):
                route = self._get_route(owner.owner_id, meeting_id)
                if (route.origin is not Origin.OWNER or route.device_id != device_id or
                        (selected_config_id is not None and route.selected_config_id != selected_config_id)):
                    raise RoutingError("meeting origin conflict")
                return route
            if selected_config_id is not None:
                _id(selected_config_id)
                self._active_config(owner.owner_id, selected_config_id)
            else:
                row = self._conn.execute(
                    "SELECT config_id FROM meetkit_agent_routing_defaults WHERE owner_id=?", (owner.owner_id,)
                ).fetchone()
                selected_config_id = row[0] if row else None
            # Suggested default is frozen as the initial selection; not consent.
            self._conn.execute(
                """INSERT INTO meetkit_agent_routing_meetings
                   (owner_id,meeting_id,device_id,origin,selected_config_id) VALUES(?,?,?,'owner',?)""",
                (owner.owner_id, meeting_id, device_id, selected_config_id),
            )
            return self._get_route(owner.owner_id, meeting_id)

    def _verified_initiation(self, owner, device_id, meeting_id, request_id) -> InitiatingProof:
        try:
            proof = self._lookup(owner.owner_id, device_id, request_id)
            now = self._clock()
            if (not isinstance(proof, InitiatingProof) or
                    (proof.owner_id, proof.device_id, proof.meeting_id, proof.request_id) !=
                    (owner.owner_id, device_id, meeting_id, request_id) or
                    proof.verification_epoch != self._verification_epoch or
                    not isinstance(proof.request_deadline, (int, float)) or
                    isinstance(proof.request_deadline, bool) or not math.isfinite(proof.request_deadline) or
                    not now < proof.request_deadline <= now + 120):
                raise RoutingError("unverified or expired agent request")
            _id(proof.principal_id)
            _id(proof.pairing_id)
            return proof
        except Exception:
            raise RoutingError("unverified or expired agent request") from None

    def _pairing_valid(self, owner_id, device_id, principal_id, pairing_id) -> bool:
        try:
            return self._pairing_current(owner_id, device_id, principal_id, pairing_id) is True
        except Exception:
            return False

    def start_agent(self, owner: Actor, *, device_id: str, meeting_id: str, request_id: str,
                    capture_confirmed: bool) -> MeetingRoute:
        """Preselection comes ONLY from a trusted verified initiation lookup."""
        _role(owner, Role.OWNER)
        _id(device_id)
        _id(meeting_id)
        _id(request_id)
        if capture_confirmed is not True:
            raise RoutingError("visible owner capture confirmation required")
        with self._tx():
            proof = self._verified_initiation(owner, device_id, meeting_id, request_id)
            if not self._pairing_valid(owner.owner_id, device_id, proof.principal_id, proof.pairing_id):
                raise RoutingError("initiating agent pairing unavailable")
            row = self._conn.execute(
                """SELECT * FROM meetkit_agent_routing_configs
                   WHERE owner_id=? AND principal_id=? AND revoked=0""",
                (owner.owner_id, proof.principal_id),
            ).fetchone()
            if not row or not row["available"]:
                raise RoutingError("initiating agent connection unavailable")
            config = self._config(row)
            if self._route_exists(owner.owner_id, meeting_id):
                route = self._get_route(owner.owner_id, meeting_id)
                if (route.origin, route.device_id, route.selected_config_id,
                        route.initiating_principal_id, route.initiating_pairing_id,
                        route.initiating_request_id) != (Origin.AGENT, device_id, config.config_id,
                                                          proof.principal_id, proof.pairing_id, request_id):
                    raise RoutingError("meeting origin conflict")
                return route
            if self._conn.execute(
                "SELECT 1 FROM meetkit_agent_routing_meetings WHERE owner_id=? AND initiating_request_id=?",
                (owner.owner_id, request_id),
            ).fetchone():
                raise RoutingError("agent request already used")
            self._conn.execute(
                """INSERT INTO meetkit_agent_routing_meetings
                   (owner_id,meeting_id,device_id,origin,selected_config_id,
                    initiating_principal_id,initiating_pairing_id,initiating_request_id)
                   VALUES(?,?,?,'agent',?,?,?,?)""",
                (owner.owner_id, meeting_id, device_id, config.config_id, proof.principal_id, proof.pairing_id, request_id),
            )
            return self._get_route(owner.owner_id, meeting_id)

    def _connection(self, owner_id, route, config) -> ConnectionState:
        if config is None:
            return ConnectionState.SETUP_REQUIRED
        if config.revoked:
            return ConnectionState.REVOKED
        if not config.available:
            return ConnectionState.UNAVAILABLE
        if route.origin is Origin.AGENT and (
                config.principal_id != route.initiating_principal_id or
                config.config_id != route.selected_config_id or
                not self._pairing_valid(owner_id, route.device_id, route.initiating_principal_id,
                                        route.initiating_pairing_id)):
            return ConnectionState.PAIRING_UNAVAILABLE
        return ConnectionState.AVAILABLE

    def view(self, owner: Actor, meeting_id: str) -> RoutingView:
        _role(owner, Role.OWNER)
        _id(meeting_id)
        with self._tx():
            route = self._get_route(owner.owner_id, meeting_id)
            config = (self._get_config(owner.owner_id, route.selected_config_id)
                      if route.selected_config_id is not None else None)
            return RoutingView(route, "Send back to agent" if route.origin is Origin.AGENT else "Send to agent",
                               config, self._connection(owner.owner_id, route, config))

    def select_agent(self, owner: Actor, meeting_id: str, config_id: str | None, *, expected_config_id=...) -> MeetingRoute:
        """Explicit local selection before consent; cannot retarget agent-origin."""
        _role(owner, Role.OWNER)
        _id(meeting_id)
        with self._tx():
            route = self._get_route(owner.owner_id, meeting_id)
            if expected_config_id is not ... and route.selected_config_id!=expected_config_id:
                raise RoutingError("meeting selection changed")
            if route.origin is Origin.AGENT or route.consent_id is not None:
                if route.selected_config_id == config_id:
                    return route
                raise RoutingError("destination frozen")
            if config_id is not None:
                _id(config_id)
                self._active_config(owner.owner_id, config_id)
            self._conn.execute(
                "UPDATE meetkit_agent_routing_meetings SET selected_config_id=? WHERE owner_id=? AND meeting_id=?",
                (config_id, owner.owner_id, meeting_id),
            )
            return self._get_route(owner.owner_id, meeting_id)

    @staticmethod
    def _validate_scope(config: AgentConfig, scope: ShareScope, route: MeetingRoute) -> None:
        if not isinstance(scope, ShareScope):
            raise RoutingError("explicit evidence scope required")
        if any(x.kind not in config.allowed_artifacts for x in scope.evidence):
            raise RoutingError("scope exceeds configured agent permission")
        if route.manifest_id is not None and not set(scope.evidence) <= set(route.sealed_evidence):
            raise RoutingError("evidence outside sealed manifest")

    def _consent(self, owner, meeting_id, config_id, mode, scope, consent_confirmed,
                 *, manifest_id=None, report_id=None):
        _role(owner, Role.OWNER)
        _id(meeting_id)
        _id(config_id)
        if consent_confirmed is not True:
            raise RoutingError("explicit transfer consent required")
        if not isinstance(scope, ShareScope):
            raise RoutingError("explicit evidence scope required")
        with self._tx():
            route = self._get_route(owner.owner_id, meeting_id)
            config = self._active_config(owner.owner_id, config_id)
            if route.origin is Origin.AGENT and route.selected_config_id != config_id:
                raise RoutingError("initiating destination frozen")
            if self._connection(owner.owner_id, route, config) is not ConnectionState.AVAILABLE:
                raise RoutingError("selected agent unavailable")
            self._validate_scope(config, scope, route)
            if route.consent_id is not None:
                if (route.consent_revoked or route.consent_mode is not mode or
                        route.destination_config_id != config_id or route.scope != scope):
                    raise RoutingError("existing consent is immutable or revoked")
                if mode is ConsentMode.MANUAL and (
                        manifest_id, report_id) != (route.manifest_id, route.report_id):
                    raise RoutingError("sealed result mismatch")
                return route
            if mode is ConsentMode.AUTO:
                if route.manifest_id is not None:
                    raise RoutingError("automatic handoff consent must precede sealed result")
            elif (manifest_id is None or report_id is None or
                  (manifest_id, report_id) != (route.manifest_id, route.report_id)):
                raise RoutingError("manual consent requires exact sealed result")
            self._conn.execute(
                """UPDATE meetkit_agent_routing_meetings
                   SET selected_config_id=?, consent_id=?, consent_mode=?, destination_config_id=?, scope=?
                   WHERE owner_id=? AND meeting_id=?""",
                (config_id, str(uuid4()), mode.value, config_id, _pack_evidence(scope.evidence),
                 owner.owner_id, meeting_id),
            )
            return self._get_route(owner.owner_id, meeting_id)

    def consent_auto(self, owner: Actor, meeting_id: str, *, config_id: str,
                     scope: ShareScope, consent_confirmed: bool) -> MeetingRoute:
        return self._consent(owner, meeting_id, config_id, ConsentMode.AUTO, scope, consent_confirmed)

    def consent_manual(self, owner: Actor, meeting_id: str, *, config_id: str, manifest_id: str,
                       report_id: str, scope: ShareScope, consent_confirmed: bool) -> MeetingRoute:
        _id(manifest_id)
        _id(report_id)
        return self._consent(owner, meeting_id, config_id, ConsentMode.MANUAL, scope, consent_confirmed,
                             manifest_id=manifest_id, report_id=report_id)

    def record_sealed_result(self, owner: Actor, meeting_id: str, *, manifest_id: str, report_id: str,
                             evidence: tuple[EvidenceRef, ...]) -> MeetingRoute:
        """Trusted synthetic ready-result metadata, not report generation.

        A future adapter supplies authoritative sealed manifest + ready report
        identity after verifying actual processing; never expose as a public
        owner/client assertion of readiness. Version changes require a separate
        review/authorization, not replacement under this route.
        """
        _role(owner, Role.OWNER)
        _id(meeting_id)
        _id(manifest_id)
        _id(report_id)
        validated = ShareScope(evidence).evidence
        with self._tx():
            route = self._get_route(owner.owner_id, meeting_id)
            if route.manifest_id is not None:
                if (manifest_id, report_id, validated) != (route.manifest_id, route.report_id, route.sealed_evidence):
                    raise RoutingError("sealed result immutable")
                return route
            self._conn.execute(
                """UPDATE meetkit_agent_routing_meetings SET manifest_id=?,report_id=?,sealed_evidence=?
                   WHERE owner_id=? AND meeting_id=?""",
                (manifest_id, report_id, _pack_evidence(validated), owner.owner_id, meeting_id),
            )
            # An auto consent referencing absent evidence stays blocked at
            # authorization. Never silently narrow/widen or prevent local result.
            return self._get_route(owner.owner_id, meeting_id)

    def revoke_consent(self, owner: Actor, meeting_id: str) -> None:
        _role(owner, Role.OWNER)
        _id(meeting_id)
        with self._tx():
            route = self._get_route(owner.owner_id, meeting_id)
            if route.consent_id is None:
                raise RoutingError("no transfer consent")
            self._conn.execute(
                "UPDATE meetkit_agent_routing_meetings SET consent_revoked=1 WHERE owner_id=? AND meeting_id=?",
                (owner.owner_id, meeting_id),
            )

    def _authorization(self, actor, meeting_id, consent_id, manifest_id, report_id, scope):
        _id(meeting_id)
        _id(consent_id)
        _id(manifest_id)
        _id(report_id)
        if not isinstance(scope, ShareScope):
            raise RoutingError("explicit evidence scope required")
        route = self._get_route(actor.owner_id, meeting_id)
        if (route.consent_id != consent_id or route.consent_revoked or route.scope is None or
                route.destination_config_id is None or (route.manifest_id, route.report_id) != (manifest_id, report_id)):
            raise RoutingError("no authorization for exact sealed result")
        config = self._active_config(actor.owner_id, route.destination_config_id)
        if actor.role is Role.AGENT and config.principal_id != actor.subject_id:
            raise RoutingError("not authorized")
        if self._connection(actor.owner_id, route, config) is not ConnectionState.AVAILABLE:
            raise RoutingError("frozen agent unavailable")
        # Validate original scope too. An auto selection referencing a missing
        # artifact cannot be turned into a narrower report-only transfer silently.
        self._validate_scope(config, route.scope, route)
        if not set(scope.evidence) <= set(route.scope.evidence):
            raise RoutingError("requested evidence exceeds consent")
        return AuthorizationReceipt(meeting_id, consent_id, config.config_id, config.principal_id,
                                    manifest_id, report_id, scope)

    def owner_handoff_authorization(self, owner: Actor, meeting_id: str, *, consent_id: str,
                                    manifest_id: str, report_id: str, scope: ShareScope) -> AuthorizationReceipt:
        _role(owner, Role.OWNER)
        with self._tx():
            return self._authorization(owner, meeting_id, consent_id, manifest_id, report_id, scope)

    def agent_read_authorization(self, agent: Actor, meeting_id: str, *, consent_id: str,
                                 manifest_id: str, report_id: str, scope: ShareScope) -> AuthorizationReceipt:
        _role(agent, Role.AGENT)
        with self._tx():
            return self._authorization(agent, meeting_id, consent_id, manifest_id, report_id, scope)
