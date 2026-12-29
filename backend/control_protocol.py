"""Isolated, in-memory MeetKit control protocol reference (no microphone or transport).

All Actor instances and owner/consent attestations MUST come from trusted,
authenticated application boundaries, never JSON supplied by a remote agent.
This module does not authenticate users, register push, read media or start
capture. A production adapter must transactionally persist the same invariants,
enforce scope before every delivery/execution, and serialize local device actions.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from threading import RLock
from time import monotonic, time
from typing import Callable
from uuid import uuid4


class ProtocolError(ValueError):
    """A deliberately small, content-free protocol rejection."""


class Role(str, Enum):
    OWNER = "owner"
    AGENT = "agent"
    DEVICE = "device"


class Action(str, Enum):
    START = "START_REQUEST"
    PAUSE = "PAUSE_REQUEST"
    RESUME = "RESUME_REQUEST"
    FINISH = "FINISH_REQUEST"


class CaptureState(str, Enum):
    IDLE = "IDLE"
    RECORDING = "RECORDING"
    PAUSED = "PAUSED"
    SEALED = "SEALED"
    INTERRUPTED = "INTERRUPTED"


class Status(str, Enum):
    REQUESTED = "REQUESTED"
    DELIVERED = "DELIVERED"
    AWAITING_LOCAL_CONSENT = "AWAITING_LOCAL_CONSENT"
    AUTHORIZED = "AUTHORIZED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELED = "CANCELED"


TERMINAL = frozenset({Status.ACKNOWLEDGED, Status.REJECTED, Status.EXPIRED, Status.CANCELED})
VISIBLE_ACTIONS = frozenset({Action.START, Action.RESUME})
INACTIVE = frozenset({CaptureState.IDLE, CaptureState.SEALED})


def _id(value: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 128 or value.strip() != value:
        raise ProtocolError("invalid identifier")
    if any(ord(c) < 33 or ord(c) > 126 for c in value):
        raise ProtocolError("invalid identifier")
    return value


@dataclass(frozen=True)
class Actor:
    """Verified transport identity; instantiation itself does not authenticate."""
    role: Role
    owner_id: str
    subject_id: str

    def __post_init__(self):
        if not isinstance(self.role, Role):
            raise ProtocolError("invalid actor")
        _id(self.owner_id)
        _id(self.subject_id)
        if self.role is Role.OWNER and self.subject_id != self.owner_id:
            raise ProtocolError("invalid owner")


@dataclass(frozen=True)
class PairOffer:
    offer_id: str
    owner_id: str
    device_id: str
    agent_id: str
    expires_at: float
    _expires_tick: float = field(repr=False)


@dataclass(frozen=True)
class Grant:
    grant_id: str
    owner_id: str
    device_id: str
    agent_id: str
    revoked: bool = False


@dataclass(frozen=True)
class Observation:
    state: CaptureState
    meeting_id: str | None
    revision: int
    observed_at: float
    _observed_tick: float = field(repr=False)


@dataclass(frozen=True)
class OwnerIntent:
    intent_id: str
    request_id: str
    grant_id: str
    action: Action
    meeting_id: str | None
    expected_revision: int
    expires_at: float
    _expires_tick: float = field(repr=False)


@dataclass(frozen=True)
class Receipt:
    state: CaptureState
    meeting_id: str
    revision: int
    visible_owner_confirmation: bool
    consent_confirmed: bool


@dataclass(frozen=True)
class Command:
    command_id: str
    intent_id: str
    grant_id: str
    action: Action
    meeting_id: str | None
    expected_revision: int
    created_at: float
    expires_at: float
    _expires_tick: float = field(repr=False)
    status: Status = Status.REQUESTED
    receipt: Receipt | None = None
    acknowledged_at: float | None = None


class ControlProtocol:
    """Thread-serialized synthetic contract; state is NOT durable across restart.

    The clock is a monotonic elapsed-time source. Wall-clock values are audit/UI
    metadata only and can jump forward or backward. Private tick fields are
    process-local state: never serialize them as external wall timestamps or
    persist across restart. Durable adapters need an explicit restart policy and
    must fail closed on clock uncertainty rather than revive old commands.
    """

    def __init__(self, *, clock: Callable[[], float] = monotonic,
                 wall_clock: Callable[[], float] = time):
        self._clock = clock
        self._wall_clock = wall_clock
        self._lock = RLock()
        self._observed: dict[tuple[str, str], Observation] = {}
        self._seen_meetings: dict[tuple[str, str], set[str]] = {}
        self._offers: dict[str, PairOffer] = {}
        self._grants: dict[str, Grant] = {}
        self._intents: dict[str, OwnerIntent] = {}
        self._owner_requests: dict[tuple[str, str], str] = {}
        self._commands: dict[str, Command] = {}
        self._issued: dict[str, str] = {}

    def _elapsed_now(self) -> float:
        return self._clock()

    def _wall_now(self) -> float:
        return self._wall_clock()

    @staticmethod
    def _role(actor: Actor, role: Role) -> None:
        if not isinstance(actor, Actor) or actor.role is not role:
            raise ProtocolError("not authorized")

    @staticmethod
    def _key(owner_id: str, device_id: str) -> tuple[str, str]:
        return (_id(owner_id), _id(device_id))

    @staticmethod
    def _grant_key(grant: Grant) -> tuple[str, str]:
        return (grant.owner_id, grant.device_id)

    def _grant(self, actor: Actor, grant_id: str) -> Grant:
        grant = self._grants.get(grant_id)
        if not grant or grant.revoked or actor.owner_id != grant.owner_id:
            raise ProtocolError("not authorized")
        permitted = (
            actor.role is Role.OWNER or
            actor.role is Role.AGENT and actor.subject_id == grant.agent_id or
            actor.role is Role.DEVICE and actor.subject_id == grant.device_id
        )
        if not permitted:
            raise ProtocolError("not authorized")
        return grant

    def register_device(self, device: Actor) -> Observation:
        self._role(device, Role.DEVICE)
        with self._lock:
            key = self._key(device.owner_id, device.subject_id)
            if key not in self._observed:
                self._observed[key] = Observation(CaptureState.IDLE, None, 0, self._wall_now(), self._elapsed_now())
                self._seen_meetings[key] = set()
            return self._observed[key]

    def offer_pairing(self, owner: Actor, device_id: str, agent_id: str) -> PairOffer:
        self._role(owner, Role.OWNER)
        with self._lock:
            key = self._key(owner.owner_id, device_id)
            _id(agent_id)
            if key not in self._observed:
                raise ProtocolError("not authorized")
            if any(self._grant_key(g) == key and not g.revoked for g in self._grants.values()):
                raise ProtocolError("revoke previous pairing first")
            # Only the most recent owner pairing offer for a device is valid.
            for offer_id, offer in list(self._offers.items()):
                if (offer.owner_id, offer.device_id) == key:
                    del self._offers[offer_id]
            offer = PairOffer(str(uuid4()), owner.owner_id, device_id, agent_id,
                              self._wall_now() + 120, self._elapsed_now() + 120)
            self._offers[offer.offer_id] = offer
            return offer

    def accept_pairing(self, device: Actor, offer_id: str, *, confirmed_agent_id: str,
                       visible_owner_confirmation: bool) -> Grant:
        self._role(device, Role.DEVICE)
        with self._lock:
            offer = self._offers.get(offer_id)
            key = self._key(device.owner_id, device.subject_id)
            if not offer or (offer.owner_id, offer.device_id) != key:
                raise ProtocolError("not authorized")
            if self._elapsed_now() >= offer._expires_tick:
                del self._offers[offer_id]
                raise ProtocolError("pairing expired")
            if visible_owner_confirmation is not True or confirmed_agent_id != offer.agent_id:
                raise ProtocolError("owner confirmation required")
            if any(self._grant_key(g) == key and not g.revoked for g in self._grants.values()):
                raise ProtocolError("revoke previous pairing first")
            grant = Grant(str(uuid4()), offer.owner_id, offer.device_id, offer.agent_id)
            self._grants[grant.grant_id] = grant
            del self._offers[offer_id]
            return grant

    def revoke(self, owner: Actor, grant_id: str) -> None:
        self._role(owner, Role.OWNER)
        with self._lock:
            grant = self._grant(owner, grant_id)
            self._grants[grant_id] = replace(grant, revoked=True)
            for c in list(self._commands.values()):
                if c.grant_id == grant_id and c.status not in TERMINAL:
                    self._commands[c.command_id] = replace(c, status=Status.CANCELED)

    def capture_status(self, actor: Actor, grant_id: str) -> tuple[Observation, bool]:
        with self._lock:
            grant = self._grant(actor, grant_id)
            obs = self._observed[self._grant_key(grant)]
            # Timestamp denotes last actual device observation, not remote command.
            return obs, self._elapsed_now() - obs._observed_tick >= 60

    @staticmethod
    def _check_precondition(action: Action, meeting_id: str | None, obs: Observation) -> None:
        if not isinstance(action, Action):
            raise ProtocolError("invalid action")
        if action is Action.START:
            if meeting_id is not None or obs.state not in INACTIVE:
                raise ProtocolError("start unavailable")
            return
        if meeting_id is None or meeting_id != obs.meeting_id:
            raise ProtocolError("meeting mismatch")
        if action is Action.PAUSE and obs.state is CaptureState.RECORDING:
            return
        if action is Action.RESUME and obs.state is CaptureState.PAUSED:
            return
        if action is Action.FINISH and obs.state in {CaptureState.RECORDING, CaptureState.PAUSED}:
            return
        raise ProtocolError("action unavailable")

    def confirm_owner_intent(self, owner: Actor, grant_id: str, *, request_id: str,
                             action: Action, meeting_id: str | None,
                             expected_revision: int) -> OwnerIntent:
        """Trusted owner request provenance, not an agent assertion or meeting text."""
        self._role(owner, Role.OWNER)
        _id(request_id)
        if meeting_id is not None:
            _id(meeting_id)
        if type(expected_revision) is not int or expected_revision < 0:
            raise ProtocolError("invalid revision")
        with self._lock:
            grant = self._grant(owner, grant_id)
            request_key = (grant.owner_id, request_id)
            previous_id = self._owner_requests.get(request_key)
            if previous_id:
                previous = self._intents[previous_id]
                if (previous.grant_id, previous.action, previous.meeting_id, previous.expected_revision) != (
                        grant_id, action, meeting_id, expected_revision):
                    raise ProtocolError("request id conflict")
                return previous
            obs = self._observed[self._grant_key(grant)]
            if expected_revision != obs.revision:
                raise ProtocolError("revision mismatch")
            self._check_precondition(action, meeting_id, obs)
            ttl = 60 if action in {Action.PAUSE, Action.FINISH} else 120
            intent = OwnerIntent(str(uuid4()), request_id, grant_id, action, meeting_id,
                                 expected_revision, self._wall_now() + ttl, self._elapsed_now() + ttl)
            self._intents[intent.intent_id] = intent
            self._owner_requests[request_key] = intent.intent_id
            return intent

    def _expire(self, command: Command) -> Command:
        if command.status not in TERMINAL and self._elapsed_now() >= command._expires_tick:
            command = replace(command, status=Status.EXPIRED)
            self._commands[command.command_id] = command
        return command

    def issue(self, agent: Actor, intent_id: str) -> Command:
        self._role(agent, Role.AGENT)
        with self._lock:
            intent = self._intents.get(intent_id)
            if not intent:
                raise ProtocolError("not authorized")
            grant = self._grant(agent, intent.grant_id)
            previous_id = self._issued.get(intent_id)
            if previous_id:
                return self._expire(self._commands[previous_id])
            if self._elapsed_now() >= intent._expires_tick:
                raise ProtocolError("intent expired")
            obs = self._observed[self._grant_key(grant)]
            if obs.revision != intent.expected_revision:
                raise ProtocolError("revision mismatch")
            self._check_precondition(intent.action, intent.meeting_id, obs)
            for existing in list(self._commands.values()):
                if existing.grant_id == grant.grant_id and self._expire(existing).status not in TERMINAL:
                    raise ProtocolError("another command pending")
            command = Command(str(uuid4()), intent_id, grant.grant_id, intent.action, intent.meeting_id,
                              intent.expected_revision, self._wall_now(), intent.expires_at, intent._expires_tick)
            self._commands[command.command_id] = command
            self._issued[intent_id] = command.command_id
            return command

    def _command(self, actor: Actor, command_id: str) -> tuple[Command, Grant]:
        command = self._commands.get(command_id)
        if not command:
            raise ProtocolError("not authorized")
        grant = self._grant(actor, command.grant_id)
        return self._expire(command), grant

    def get_command(self, actor: Actor, command_id: str) -> Command:
        with self._lock:
            return self._command(actor, command_id)[0]

    def _save_status(self, command: Command, status: Status) -> Command:
        command = replace(command, status=status)
        self._commands[command.command_id] = command
        return command

    def _recheck(self, command: Command, grant: Grant) -> Observation:
        obs = self._observed[self._grant_key(grant)]
        if command.status in TERMINAL:
            raise ProtocolError("command not active")
        if obs.revision != command.expected_revision:
            raise ProtocolError("revision mismatch")
        self._check_precondition(command.action, command.meeting_id, obs)
        return obs

    def deliver(self, device: Actor, command_id: str) -> Command:
        """Device fetched command; push receipt alone is never an acknowledgement."""
        self._role(device, Role.DEVICE)
        with self._lock:
            command, grant = self._command(device, command_id)
            self._recheck(command, grant)
            if command.status is Status.REQUESTED:
                command = self._save_status(command, Status.DELIVERED)
            if command.status is Status.DELIVERED and command.action in VISIBLE_ACTIONS:
                command = self._save_status(command, Status.AWAITING_LOCAL_CONSENT)
            return command

    def authorize_execution(self, device: Actor, command_id: str, *,
                            visible_owner_confirmation: bool = False,
                            consent_confirmed: bool = False) -> Command:
        """Synthetic pre-execution check; never starts hardware.

        Caller must serialize this check and local device handling. Do not fetch
        once and cache authority. Start/resume require both affirmative local facts.
        """
        self._role(device, Role.DEVICE)
        with self._lock:
            command, grant = self._command(device, command_id)
            self._recheck(command, grant)
            expected = (Status.AWAITING_LOCAL_CONSENT if command.action in VISIBLE_ACTIONS
                        else Status.DELIVERED)
            if command.status is Status.AUTHORIZED:
                raise ProtocolError("execution already authorized; reconcile local state")
            if command.status is not expected:
                raise ProtocolError("command not delivered")
            if command.action in VISIBLE_ACTIONS and (
                    visible_owner_confirmation is not True or consent_confirmed is not True):
                raise ProtocolError("visible start and consent required")
            return self._save_status(command, Status.AUTHORIZED)

    def _validate_receipt(self, command: Command, grant: Grant, receipt: Receipt) -> None:
        if not isinstance(receipt, Receipt) or type(receipt.revision) is not int:
            raise ProtocolError("invalid receipt")
        _id(receipt.meeting_id)
        if type(receipt.visible_owner_confirmation) is not bool or type(receipt.consent_confirmed) is not bool:
            raise ProtocolError("invalid receipt")
        if receipt.revision != command.expected_revision + 1:
            raise ProtocolError("receipt revision mismatch")
        expected = {Action.START: CaptureState.RECORDING, Action.PAUSE: CaptureState.PAUSED,
                    Action.RESUME: CaptureState.RECORDING, Action.FINISH: CaptureState.SEALED}[command.action]
        if receipt.state is not expected:
            raise ProtocolError("invalid actual state")
        if command.action is Action.START:
            if receipt.meeting_id in self._seen_meetings[self._grant_key(grant)]:
                raise ProtocolError("meeting already used")
        elif receipt.meeting_id != command.meeting_id:
            raise ProtocolError("meeting mismatch")
        if command.action in VISIBLE_ACTIONS and (
                not receipt.visible_owner_confirmation or not receipt.consent_confirmed):
            raise ProtocolError("visible start and consent required")

    def acknowledge(self, device: Actor, command_id: str, receipt: Receipt) -> Command:
        self._role(device, Role.DEVICE)
        with self._lock:
            command, grant = self._command(device, command_id)
            if command.status is Status.ACKNOWLEDGED:
                if (isinstance(receipt, Receipt) and type(receipt.revision) is int and
                        type(receipt.visible_owner_confirmation) is bool and
                        type(receipt.consent_confirmed) is bool and
                        receipt.state is command.receipt.state and command.receipt == receipt):
                    return command
                raise ProtocolError("conflicting receipt")
            self._recheck(command, grant)
            if command.status is not Status.AUTHORIZED:
                raise ProtocolError("execution not authorized")
            self._validate_receipt(command, grant, receipt)
            key = self._grant_key(grant)
            now = self._wall_now()
            self._observed[key] = Observation(receipt.state, receipt.meeting_id, receipt.revision,
                                              now, self._elapsed_now())
            self._seen_meetings[key].add(receipt.meeting_id)
            command = replace(command, status=Status.ACKNOWLEDGED, receipt=receipt, acknowledged_at=now)
            self._commands[command.command_id] = command
            return command

    def reject(self, device: Actor, command_id: str) -> Command:
        self._role(device, Role.DEVICE)
        with self._lock:
            command, _ = self._command(device, command_id)
            if command.status is Status.REJECTED:
                return command
            if command.status in TERMINAL:
                raise ProtocolError("command not active")
            return self._save_status(command, Status.REJECTED)

    def cancel(self, actor: Actor, command_id: str) -> Command:
        if actor.role not in {Role.OWNER, Role.AGENT}:
            raise ProtocolError("not authorized")
        with self._lock:
            command, _ = self._command(actor, command_id)
            if command.status is Status.CANCELED:
                return command
            if command.status in TERMINAL:
                raise ProtocolError("command not active")
            return self._save_status(command, Status.CANCELED)

    def observe_local(self, device: Actor, *, state: CaptureState, meeting_id: str | None,
                      revision: int, visible_owner_confirmation: bool = False,
                      consent_confirmed: bool = False) -> Observation:
        """Local capture is independent of cloud pairing, including after revocation.

        A heartbeat may repeat the exact state/revision. A real local transition
        requires the next revision and cancels pending commands for that device.
        An adapter whose device acted after expiry reports local observation here,
        NOT a falsely successful command acknowledgement.
        """
        self._role(device, Role.DEVICE)
        if meeting_id is not None:
            _id(meeting_id)
        if not isinstance(state, CaptureState) or type(revision) is not int:
            raise ProtocolError("invalid observation")
        with self._lock:
            key = self._key(device.owner_id, device.subject_id)
            obs = self._observed.get(key)
            if not obs:
                raise ProtocolError("not authorized")
            if revision == obs.revision and (state, meeting_id) == (obs.state, obs.meeting_id):
                updated = replace(obs, observed_at=self._wall_now(), _observed_tick=self._elapsed_now())
                self._observed[key] = updated
                return updated
            if revision != obs.revision + 1 or meeting_id is None:
                raise ProtocolError("revision mismatch or missing meeting")
            if obs.state in INACTIVE and state is CaptureState.RECORDING:
                if meeting_id in self._seen_meetings[key]:
                    raise ProtocolError("meeting already used")
                action = Action.START
            else:
                if meeting_id != obs.meeting_id:
                    raise ProtocolError("meeting mismatch")
                transitions = {
                    (CaptureState.RECORDING, CaptureState.PAUSED): Action.PAUSE,
                    (CaptureState.PAUSED, CaptureState.RECORDING): Action.RESUME,
                    (CaptureState.RECORDING, CaptureState.SEALED): Action.FINISH,
                    (CaptureState.PAUSED, CaptureState.SEALED): Action.FINISH,
                    (CaptureState.RECORDING, CaptureState.INTERRUPTED): None,
                    (CaptureState.PAUSED, CaptureState.INTERRUPTED): None,
                    (CaptureState.INTERRUPTED, CaptureState.SEALED): None,
                }
                transition = (obs.state, state)
                if transition not in transitions:
                    raise ProtocolError("invalid local state")
                action = transitions[transition]
            if action in VISIBLE_ACTIONS and (
                    visible_owner_confirmation is not True or consent_confirmed is not True):
                raise ProtocolError("visible start and consent required")
            updated = Observation(state, meeting_id, revision, self._wall_now(), self._elapsed_now())
            self._observed[key] = updated
            self._seen_meetings[key].add(meeting_id)
            for c in list(self._commands.values()):
                g = self._grants[c.grant_id]
                if self._grant_key(g) == key and self._expire(c).status not in TERMINAL:
                    self._save_status(c, Status.CANCELED)
            return updated
