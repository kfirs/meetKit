"""Opt-in SQLite snapshot adapter for the *synthetic* control protocol.

No network, hardware, credentials or authentication implementation. Only trusted
application Actor objects and authenticated device attestations may enter this
reference; never construct an Actor from an unverified request. No new routes.
Setup is an explicit operation, and recovery is a deliberate fenced takeover.
The reviewed protocol internals are coupled to snapshot version 1; do not
silently evolve them without a reviewed schema/serialization migration.
"""
from __future__ import annotations

from dataclasses import asdict, replace
from hashlib import sha256
from hmac import compare_digest
import json
import sqlite3
from threading import RLock
from time import monotonic, time
from typing import Callable
from uuid import uuid4

from .control_protocol import (
    Action, Actor, CaptureState, Command, ControlProtocol, Grant, Observation,
    OwnerIntent, ProtocolError, Receipt, Status, TERMINAL,
)


class StoreError(RuntimeError):
    """Local store is invalid, fenced, unavailable or requires explicit recovery."""


_SCHEMA_VERSION = 1
_MAX_SNAPSHOT = 8 * 1024 * 1024
_STATE_FIELDS = (
    "_observed", "_seen_meetings", "_offers", "_grants", "_intents",
    "_owner_requests", "_commands", "_issued",
)
_OPERATIONS = frozenset({
    "register_device", "offer_pairing", "accept_pairing", "revoke",
    "capture_status", "confirm_owner_intent", "issue", "get_command",
    "deliver", "authorize_execution", "acknowledge", "reject", "cancel",
    "observe_local",
})


def setup_schema(connection: sqlite3.Connection) -> None:
    """Explicit v1 migration for a new isolated store. Never run on open."""
    if connection.in_transaction:
        raise StoreError("connection has an active transaction")
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE meetkit_control_snapshot (
                singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                version INTEGER NOT NULL CHECK(version = 1),
                generation INTEGER NOT NULL CHECK(generation >= 0),
                fence TEXT,
                payload TEXT,
                digest TEXT,
                CHECK((payload IS NULL AND digest IS NULL) OR
                      (payload IS NOT NULL AND digest IS NOT NULL))
            )
        """)
        connection.execute(
            "INSERT INTO meetkit_control_snapshot VALUES (1, ?, 0, NULL, NULL, NULL)",
            (_SCHEMA_VERSION,),
        )
        connection.commit()
    except sqlite3.Error:
        connection.rollback()
        raise StoreError("explicit control schema setup failed") from None


def _record(obj):
    """Serialize only public dataclass fields; elapsed ticks are never persisted."""
    return {k: v for k, v in asdict(obj).items() if not k.startswith("_")}


def _encode(protocol: ControlProtocol) -> str:
    # Offers are intentionally not persisted: every new runtime requires a new
    # pairing offer. Active grant and intent/command identities remain durable.
    doc = {
        "version": _SCHEMA_VERSION,
        "observations": [
            [list(key), _record(obs)] for key, obs in sorted(protocol._observed.items())
        ],
        "seen_meetings": [
            [list(key), sorted(values)] for key, values in sorted(protocol._seen_meetings.items())
        ],
        "grants": [_record(g) for _, g in sorted(protocol._grants.items())],
        "intents": [_record(i) for _, i in sorted(protocol._intents.items())],
        "owner_requests": [[list(k), v] for k, v in sorted(protocol._owner_requests.items())],
        "commands": [_record(c) for _, c in sorted(protocol._commands.items())],
        "issued": [[k, v] for k, v in sorted(protocol._issued.items())],
    }
    raw = json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if len(raw.encode("utf-8")) > _MAX_SNAPSHOT:
        raise StoreError("control snapshot capacity exceeded")
    return raw


def _digest(payload: str) -> str:
    return sha256(payload.encode("utf-8")).hexdigest()


def _unique(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise StoreError("duplicate snapshot identity")
        result[key] = value
    return result


def _key(raw):
    if not isinstance(raw, list) or len(raw) != 2 or not all(isinstance(x, str) for x in raw):
        raise StoreError("invalid snapshot key")
    return tuple(raw)


def _decode(payload: str, *, clock, wall_clock) -> ControlProtocol:
    """Recover safely, treating prior process monotonic times as unknowable."""
    if not isinstance(payload, str) or len(payload.encode("utf-8")) > _MAX_SNAPSHOT:
        raise StoreError("invalid snapshot size")
    try:
        doc = json.loads(payload)
        if set(doc) != {
            "version", "observations", "seen_meetings", "grants", "intents",
            "owner_requests", "commands", "issued",
        } or doc["version"] != _SCHEMA_VERSION:
            raise StoreError("unsupported snapshot version")
        tick = clock()
        protocol = ControlProtocol(clock=clock, wall_clock=wall_clock)
        protocol._observed = _unique(
            (_key(k), Observation(**{**value, "state": CaptureState(value["state"])},
                                 _observed_tick=tick - 60))
            for k, value in doc["observations"]
        )
        protocol._seen_meetings = _unique(
            (_key(k), set(value)) for k, value in doc["seen_meetings"]
        )
        protocol._grants = _unique((g["grant_id"], Grant(**g)) for g in doc["grants"])
        protocol._intents = _unique(
            (i["intent_id"], OwnerIntent(**{**i, "action": Action(i["action"])},
                                         _expires_tick=tick))
            for i in doc["intents"]
        )
        protocol._owner_requests = _unique(
            (_key(k), v) for k, v in doc["owner_requests"]
        )
        commands = []
        for raw in doc["commands"]:
            status = Status(raw["status"])
            # Do not replay even a previously authorized, unacknowledged command.
            if status not in TERMINAL:
                status = Status.EXPIRED
            rr = raw["receipt"]
            receipt = None if rr is None else Receipt(**{**rr, "state": CaptureState(rr["state"])})
            command = Command(**{**raw, "action": Action(raw["action"]), "status": status,
                                 "receipt": receipt}, _expires_tick=tick)
            commands.append((command.command_id, command))
        protocol._commands = _unique(commands)
        protocol._issued = _unique(tuple(item) for item in doc["issued"])
        _check_links(protocol)
        return protocol
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        raise StoreError("invalid control snapshot") from None


def _check_links(p: ControlProtocol) -> None:
    # A checksum is corruption detection, not authenticity: private DB storage
    # and trusted writer identity remain mandatory.
    if set(p._observed) != set(p._seen_meetings):
        raise StoreError("snapshot device mismatch")
    for key, obs in p._observed.items():
        if (obs.meeting_id is not None and obs.meeting_id not in p._seen_meetings[key]) or (
                type(obs.revision) is not int or obs.revision < 0):
            raise StoreError("invalid snapshot observation")
    active_keys = set()
    for g in p._grants.values():
        key = (g.owner_id, g.device_id)
        if key not in p._observed or type(g.revoked) is not bool:
            raise StoreError("invalid snapshot grant")
        if not g.revoked:
            if key in active_keys:
                raise StoreError("duplicate active pairing")
            active_keys.add(key)
    for key, intent_id in p._owner_requests.items():
        intent = p._intents.get(intent_id)
        if intent is None or intent.grant_id not in p._grants:
            raise StoreError("invalid snapshot intent link")
        if key != (p._grants[intent.grant_id].owner_id, intent.request_id):
            raise StoreError("invalid owner request link")
    if len(p._owner_requests) != len(p._intents) or set(p._owner_requests.values()) != set(p._intents):
        raise StoreError("missing snapshot intent link")
    for intent_id, command_id in p._issued.items():
        intent, command = p._intents.get(intent_id), p._commands.get(command_id)
        if intent is None or command is None or (
                command.intent_id, command.grant_id, command.action, command.meeting_id,
                command.expected_revision) != (intent_id, intent.grant_id, intent.action,
                                               intent.meeting_id, intent.expected_revision):
            raise StoreError("invalid snapshot command link")
        if (command.status is Status.ACKNOWLEDGED) != (command.receipt is not None):
            raise StoreError("invalid snapshot receipt")
        if (command.status is Status.ACKNOWLEDGED) != (command.acknowledged_at is not None):
            raise StoreError("invalid snapshot acknowledgement")
    if len(p._issued) != len(p._commands) or set(p._issued.values()) != set(p._commands):
        raise StoreError("missing snapshot command link")


def _clone(p: ControlProtocol) -> ControlProtocol:
    """Copy only the reviewed v1 protocol state, keeping ticks in memory."""
    candidate = ControlProtocol(clock=p._clock, wall_clock=p._wall_clock)
    for name in _STATE_FIELDS:
        value = getattr(p, name)
        setattr(candidate, name, {k: set(v) for k, v in value.items()} if name == "_seen_meetings"
                else dict(value))
    return candidate


class DurableControlStore:
    """Local SQLite reference; one bounded snapshot per transaction.

    A caller supplies a private SQLite connection without active transactions.
    The adapter exclusively owns that connection until discarded. For tests a
    shared-thread-safe connection can be supplied (check_same_thread=False).
    On any uncertain storage error, permanently fence the in-memory instance;
    recovery must explicitly open a new one. No SQLite writes happen at import.
    """

    def __init__(self, connection: sqlite3.Connection, *,
                 recover_existing: bool = False, clock: Callable[[], float] = monotonic,
                 wall_clock: Callable[[], float] = time):
        if type(recover_existing) is not bool:
            raise StoreError("invalid recovery option")
        self._conn = connection
        self._lock = RLock()
        self._poisoned = False
        self._fence = str(uuid4())
        self._generation = 0
        if connection.in_transaction:
            raise StoreError("connection has an active transaction")
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = self._read()
            version, generation, existing, payload, digest = row
            if version != _SCHEMA_VERSION:
                raise StoreError("unsupported schema version")
            if (existing is None) != (payload is None) or (existing is not None and not isinstance(existing, str)):
                raise StoreError("incomplete snapshot metadata")
            if existing is not None and not recover_existing:
                raise StoreError("explicit recovery required")
            if payload is not None:
                if not isinstance(payload, str) or not isinstance(digest, str) or not compare_digest(digest, _digest(payload)):
                    raise StoreError("control snapshot checksum mismatch")
                candidate = _decode(payload, clock=clock, wall_clock=wall_clock)
                # Authenticated current device evidence is required before any
                # fresh owner intent following process restart.
                needs_observation = set(candidate._observed)
            else:
                if existing is not None or generation != 0 or digest is not None:
                    raise StoreError("incomplete snapshot metadata")
                candidate = ControlProtocol(clock=clock, wall_clock=wall_clock)
                needs_observation = set()
            new_payload = _encode(candidate)
            count = connection.execute("""
                UPDATE meetkit_control_snapshot
                SET generation = ?, fence = ?, payload = ?, digest = ?
                WHERE singleton = 1 AND generation = ?
            """, (generation + 1, self._fence, new_payload, _digest(new_payload), generation)).rowcount
            if count != 1:
                raise StoreError("control store fence conflict")
            connection.commit()
        except Exception:
            connection.rollback()
            raise StoreError("control store open failed; schema, integrity or recovery required") from None
        self._protocol = candidate
        self._needs_observation = needs_observation
        self._generation = generation + 1
        self._payload_digest = _digest(new_payload)

    def _read(self):
        result = self._conn.execute("""
            SELECT version, generation, fence, payload, digest
            FROM meetkit_control_snapshot WHERE singleton = 1
        """).fetchone()
        if result is None:
            raise StoreError("explicit schema setup required")
        return result

    def _operation(self, name, *args, **kwargs):
        if name not in _OPERATIONS:
            raise StoreError("unsupported control operation")
        with self._lock:
            if self._poisoned:
                raise StoreError("control store requires recovery")
            if self._conn.in_transaction:
                self._poisoned = True
                raise StoreError("connection has an unexpected transaction")
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                version, generation, fence, payload, digest = self._read()
                if (version, generation, fence) != (_SCHEMA_VERSION, self._generation, self._fence):
                    raise StoreError("control store is fenced")
                if (not isinstance(payload, str) or not isinstance(digest, str) or
                        not compare_digest(digest, _digest(payload)) or
                        not compare_digest(digest, self._payload_digest)):
                    raise StoreError("control snapshot checksum or writer mismatch")
                candidate = _clone(self._protocol)
                waiting = set(self._needs_observation)
                # Validate each call through the reviewed protocol; no alternate
                # credential parsing or direct state assertion by a remote agent.
                if name == "confirm_owner_intent":
                    owner, grant_id = args
                    grant = candidate._grant(owner, grant_id)
                    if owner.role.value == "owner" and candidate._grant_key(grant) in waiting:
                        raise ProtocolError("current device observation required after recovery")
                result = getattr(candidate, name)(*args, **kwargs)
                if name == "observe_local":
                    actor = args[0]
                    waiting.discard((actor.owner_id, actor.subject_id))
                next_payload = _encode(candidate)
                next_generation = generation
                if next_payload != payload:
                    next_generation += 1
                    count = self._conn.execute("""
                        UPDATE meetkit_control_snapshot
                        SET generation = ?, payload = ?, digest = ?
                        WHERE singleton = 1 AND generation = ? AND fence = ?
                    """, (next_generation, next_payload, _digest(next_payload), generation, fence)).rowcount
                    if count != 1:
                        raise StoreError("control store fence conflict")
                self._conn.commit()
            except ProtocolError:
                try:
                    self._conn.rollback()
                except sqlite3.Error:
                    self._poisoned = True
                    raise StoreError("control store requires recovery") from None
                raise
            except Exception:
                self._poisoned = True
                try:
                    self._conn.rollback()
                except sqlite3.Error:
                    pass
                raise StoreError("control store operation failed; explicit recovery required") from None
            # Publish candidate only after successful commit (even if the only
            # change was an in-memory pairing offer or an elapsed heartbeat).
            self._protocol = candidate
            self._needs_observation = waiting
            self._generation = next_generation
            self._payload_digest = _digest(next_payload)
            return result

    def register_device(self, device: Actor):
        return self._operation("register_device", device)

    def offer_pairing(self, owner: Actor, device_id: str, agent_id: str):
        return self._operation("offer_pairing", owner, device_id, agent_id)

    def accept_pairing(self, device: Actor, offer_id: str, *, confirmed_agent_id: str,
                       visible_owner_confirmation: bool):
        return self._operation("accept_pairing", device, offer_id, confirmed_agent_id=confirmed_agent_id,
                               visible_owner_confirmation=visible_owner_confirmation)

    def revoke(self, owner: Actor, grant_id: str):
        return self._operation("revoke", owner, grant_id)

    def capture_status(self, actor: Actor, grant_id: str):
        return self._operation("capture_status", actor, grant_id)

    def confirm_owner_intent(self, owner: Actor, grant_id: str, *, request_id: str,
                             action: Action, meeting_id: str | None, expected_revision: int):
        return self._operation("confirm_owner_intent", owner, grant_id, request_id=request_id,
                               action=action, meeting_id=meeting_id, expected_revision=expected_revision)

    def issue(self, agent: Actor, intent_id: str):
        return self._operation("issue", agent, intent_id)

    def get_command(self, actor: Actor, command_id: str):
        return self._operation("get_command", actor, command_id)

    def deliver(self, device: Actor, command_id: str):
        return self._operation("deliver", device, command_id)

    def authorize_execution(self, device: Actor, command_id: str, *,
                            visible_owner_confirmation: bool = False, consent_confirmed: bool = False):
        return self._operation("authorize_execution", device, command_id,
                               visible_owner_confirmation=visible_owner_confirmation,
                               consent_confirmed=consent_confirmed)

    def acknowledge(self, device: Actor, command_id: str, receipt: Receipt):
        return self._operation("acknowledge", device, command_id, receipt)

    def reject(self, device: Actor, command_id: str):
        return self._operation("reject", device, command_id)

    def cancel(self, actor: Actor, command_id: str):
        return self._operation("cancel", actor, command_id)

    def observe_local(self, device: Actor, *, state: CaptureState, meeting_id: str | None,
                      revision: int, visible_owner_confirmation: bool = False,
                      consent_confirmed: bool = False):
        return self._operation("observe_local", device, state=state, meeting_id=meeting_id, revision=revision,
                               visible_owner_confirmation=visible_owner_confirmation,
                               consent_confirmed=consent_confirmed)
