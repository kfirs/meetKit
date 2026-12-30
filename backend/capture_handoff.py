"""Capture-only local handoff coordinator: synthetic fixture, not an agent endpoint.

No transcription, model, actual upload, networking, notification, microphone or
external actions. Control/routing/journal/backend-ready transactions are
independent. All Actor/owner consent/capability/return facts come from trusted
test boundaries; this local contract is not production authentication.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from hashlib import sha256
from enum import Enum
import re
from threading import RLock
from time import monotonic
from typing import Callable
from uuid import uuid4

from .agent_routing import AgentRoutingStore, ConnectionState, InitiatingProof, Origin
from .control_protocol import Action, Actor, CaptureState, Status, Role
from .control_store import DurableControlStore
from . import event_journal as journal
from .capture_ready import CAPTURE_SCOPES, MAX_ITEMS, CaptureGrant, CaptureReadyReceipt, CaptureReadyStore
from .capture_returns import CaptureReturnStore, InsightsPayload
from .capture_transcript import TranscriptRef, read_selected_transcript


class CaptureHandoffRejected(ValueError):
    """Redacted synthetic gate rejection."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def reject(code):
    raise CaptureHandoffRejected(code)


@dataclass(frozen=True)
class _StartBinding:
    owner: Actor
    device: Actor
    agent: Actor
    command_id: str
    grant_id: str
    meeting_id: str
    start_revision: int
    request_deadline: float  # process-local only



class Phase(str, Enum):
    READY = "ready_local_disabled"
    ACKNOWLEDGED = "acknowledged"
    CLAIMED = "claimed"
    PARTIAL = "partial"
    COMPLETE = "complete"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    BLOCKED = "blocked"


class ReturnKind(str, Enum):
    PARTIAL = "partial"
    COMPLETE = "complete"
    FAILED = "failed"


class FailureCode(str, Enum):
    UNSUPPORTED = "unsupported"
    UNAVAILABLE = "unavailable"
    ANALYSIS_FAILED = "analysis_failed"
    CANCELED = "canceled"


_TERMINAL = frozenset({Phase.COMPLETE, Phase.FAILED, Phase.TIMED_OUT, Phase.BLOCKED})
_MAX_UPDATES = 128
_TIMEOUT = 900


@dataclass(frozen=True)
class CaptureCapability:
    config_id: str
    scopes: tuple[str, ...]


@dataclass(frozen=True)
class CaptureConsent:
    owner_id: str
    meeting_id: str
    device_id: str
    config_id: str
    principal_id: str
    scopes: tuple[str, ...]
    mode: str
    event_id: str
    event_digest: str
    revision: int
    idempotency_key: str | None


@dataclass(frozen=True)
class Doorbell:
    event: str
    correlation_id: str
    meeting_id: str
    sealed_revision: int


@dataclass(frozen=True)
class CaptureHandshake:
    doorbell: Doorbell
    sealed_digest: str
    scopes: tuple[str, ...]
    selection_digest: str


def capture_selection_digest(doorbell: Doorbell, sealed_digest: str, scopes: tuple[str, ...],
                             item_ids: tuple[str, ...], transcript: TranscriptRef | None = None) -> str:
    """Versioned ID-only commitment to the exact immutable approved selection.

    Correlation is already bound to the full canonical CaptureGrant job key.
    This additional digest lets a client with an independently selected
    UUID allowlist verify it before acknowledgment or any content response.
    No title, text, artifact IDs, URLs or media bytes appear in the handshake.
    """
    value={"contract":"capture-selection-v1",
                           "event":doorbell.event,"correlation_id":doorbell.correlation_id,
                           "meeting_id":doorbell.meeting_id,"sealed_revision":doorbell.sealed_revision,
                           "sealed_digest":sealed_digest,"scopes":scopes,"item_ids":item_ids}
    if transcript is not None:value["transcript"]=asdict(transcript)
    return journal.digest(value)


@dataclass(frozen=True)
class ReturnUpdate:
    sequence: int
    kind: ReturnKind
    processed_item_ids: tuple[str, ...]
    result_id: str | None = None
    result_digest: str | None = None
    failure_code: FailureCode | None = None
    payload: InsightsPayload | None = None


@dataclass(frozen=True)
class FollowUpBinding:
    meeting_id: str
    correlation_id: str
    sealed_revision: int
    result_revision: int
    result_id: str
    result_digest: str
    agent_principal: str


@dataclass(frozen=True)
class HandoffState:
    doorbell: Doorbell
    phase: Phase
    acknowledged: bool
    claimed: bool
    latest_return: ReturnUpdate | None
    owner_reviewed: bool
    delivery: str = "disabled"


@dataclass
class _Session:
    consent: CaptureConsent
    grant: CaptureGrant
    ready: CaptureReadyReceipt
    doorbell: Doorbell
    deadline: float
    finish_command_id: str | None
    phase: Phase = Phase.READY
    acknowledged: bool = False
    claimed: bool = False
    updates: tuple[ReturnUpdate, ...] = ()
    owner_reviewed: bool = False


def _capture_scopes(scopes) -> tuple[str, ...]:
    if (type(scopes) is not tuple or not scopes or any(type(x) is not str for x in scopes) or
            scopes != tuple(sorted(set(scopes))) or "capture_manifest" not in scopes or
            not set(scopes) <= CAPTURE_SCOPES):
        reject("explicit_capture_scopes_required")
    return scopes


class CaptureHandoffCoordinator:
    """Opt-in local reference using an existing explicitly migrated journal.

    Capture capability configuration, grant/consent bindings and return phase
    are process-local metadata here. The backend can atomically commit disabled
    capture.ready in the journal, but separate route/control authority is not
    part of its transaction. Restart loses coordinator authority; no replay of
    an old disabled event or silent reconstruction of a new allowlist.
    """

    def __init__(self, control: DurableControlStore, routing_connection, journal_store: journal.Journal,
                 *, media_path, clock: Callable[[], float] = monotonic):
        if not isinstance(control, DurableControlStore) or not isinstance(journal_store, journal.Journal):
            reject("trusted_local_stores_required")
        if not callable(media_path):
            reject("trusted_local_media_resolver_required")
        self._control = control
        self._journal = journal_store
        self._media_path = media_path
        self._clock = clock
        self._lock = RLock()
        self._binding_lock = RLock()
        self._bindings: dict[tuple[str, str, str], _StartBinding] = {}
        self._capabilities: dict[tuple[str, str], CaptureCapability] = {}
        self._consents: dict[tuple[str, str], CaptureConsent] = {}
        self._by_meeting: dict[tuple[str, str], _Session] = {}
        self._by_event: dict[tuple[str, str], _Session] = {}
        self._revoked: set[tuple[str, str]] = set()
        self._returns = CaptureReturnStore(journal_store)
        self.routing = AgentRoutingStore(routing_connection, initiation_lookup=self._lookup,
                                         pairing_current=self._pairing_current, clock=clock)

    @staticmethod
    def _validate_actors(owner, device, agent):
        if (not all(isinstance(x, Actor) for x in (owner, device, agent)) or
                (owner.role, device.role, agent.role) != (Role.OWNER, Role.DEVICE, Role.AGENT) or
                owner.owner_id != device.owner_id or owner.owner_id != agent.owner_id):
            reject("control_identity_denied")
        try:
            journal.uid(owner.owner_id)
            journal.uid(device.subject_id)
        except journal.JournalError:
            reject("canonical_identity_required")

    def _command_for_all(self, owner, device, agent, command_id):
        # All three actors must resolve the same immutable command using store
        # grant checks. Display names, owner defaults and request text are not
        # an identity source. An Actor must already be authenticated upstream.
        self._validate_actors(owner, device, agent)
        try:
            journal.uid(command_id)
            commands = [self._control.get_command(a, command_id) for a in (owner, device, agent)]
            command = commands[0]
            if not all(c == command for c in commands) or command.status is not Status.ACKNOWLEDGED:
                reject("control_ack_required")
            if command.receipt is None or command.acknowledged_at is None:
                reject("control_ack_required")
            return command
        except CaptureHandoffRejected:
            raise
        except Exception:
            reject("control_provenance_denied")

    def _observation(self, binding_or_actors, grant_id=None):
        if isinstance(binding_or_actors, _StartBinding):
            b = binding_or_actors
            actors = (b.owner, b.device, b.agent)
            grant_id = b.grant_id
        else:
            actors = binding_or_actors
        try:
            statuses = [self._control.capture_status(a, grant_id) for a in actors]
            if not all(s == statuses[0] for s in statuses):
                reject("control_observation_changed")
            return statuses[0]
        except CaptureHandoffRejected:
            raise
        except Exception:
            reject("control_pairing_unavailable")

    def _lookup(self, owner_id, device_id, request_id):
        """Trusted synthetic routing callback, never accepting caller agent IDs."""
        with self._binding_lock:
            b = self._bindings.get((owner_id, device_id, request_id))
        if b is None:
            return None
        try:
            command = self._command_for_all(b.owner, b.device, b.agent, b.command_id)
            obs, stale = self._observation(b)
            if (command.action is not Action.START or command.grant_id != b.grant_id or
                    command.receipt.meeting_id != b.meeting_id or command.receipt.revision != b.start_revision or
                    command.receipt.state is not CaptureState.RECORDING or
                    not command.receipt.visible_owner_confirmation or not command.receipt.consent_confirmed or
                    command._expires_tick != b.request_deadline or self._clock() >= b.request_deadline or
                    stale or (obs.meeting_id, obs.revision, obs.state) !=
                    (b.meeting_id, b.start_revision, CaptureState.RECORDING)):
                return None
            return InitiatingProof(b.owner.owner_id, b.device.subject_id, b.meeting_id, b.command_id,
                                   b.agent.subject_id, b.grant_id, self.routing.verification_epoch,
                                   b.request_deadline)
        except CaptureHandoffRejected:
            return None

    def _pairing_current(self, owner_id, device_id, principal_id, pairing_id):
        with self._binding_lock:
            b = next((x for x in self._bindings.values() if
                      (x.owner.owner_id, x.device.subject_id, x.agent.subject_id, x.grant_id) ==
                      (owner_id, device_id, principal_id, pairing_id)), None)
        if b is None:
            return False
        try:
            # No dependency on START request TTL or currently active capture:
            # the completed meeting may be processed after another session.
            self._observation(b)
            return True
        except CaptureHandoffRejected:
            return False

    def start_agent_route(self, owner: Actor, device: Actor, agent: Actor, *,
                          start_command_id: str, capture_confirmed: bool):
        """Bind only an actual, current synthetic START receipt to routing origin."""
        if capture_confirmed is not True:
            reject("visible_owner_confirmation_required")
        self._validate_actors(owner, device, agent)
        with self._lock:
            command = self._command_for_all(owner, device, agent, start_command_id)
            receipt = command.receipt
            if (command.action is not Action.START or receipt.state is not CaptureState.RECORDING or
                    not receipt.visible_owner_confirmation or not receipt.consent_confirmed or
                    self._clock() >= command._expires_tick):
                reject("verified_start_required")
            try:
                journal.uid(receipt.meeting_id)
            except journal.JournalError:
                reject("canonical_identity_required")
            obs, stale = self._observation((owner, device, agent), command.grant_id)
            if stale or (obs.meeting_id, obs.revision, obs.state) != (
                    receipt.meeting_id, receipt.revision, CaptureState.RECORDING):
                reject("current_recording_observation_required")
            key = (owner.owner_id, device.subject_id, start_command_id)
            binding = _StartBinding(owner, device, agent, start_command_id, command.grant_id,
                                    receipt.meeting_id, receipt.revision, command._expires_tick)
            with self._binding_lock:
                prior = self._bindings.get(key)
                if prior is not None and prior != binding:
                    reject("initiating_provenance_conflict")
                self._bindings[key] = binding
            try:
                return self.routing.start_agent(owner, device_id=device.subject_id, meeting_id=receipt.meeting_id,
                                                request_id=start_command_id, capture_confirmed=True)
            except Exception:
                if prior is None:
                    with self._binding_lock:
                        self._bindings.pop(key, None)
                reject("configured_initiator_unavailable")


    def start_owner_route(self, owner: Actor, device: Actor, *, meeting_id: str,
                          capture_confirmed: bool, selected_config_id: str | None = None):
        if (not isinstance(owner, Actor) or owner.role is not Role.OWNER or
                not isinstance(device, Actor) or device.role is not Role.DEVICE or
                owner.owner_id != device.owner_id):
            reject("owner_device_identity_required")
        try:
            journal.uid(owner.owner_id); journal.uid(device.subject_id); journal.uid(meeting_id)
            return self.routing.start_owner(owner, device_id=device.subject_id, meeting_id=meeting_id,
                                            capture_confirmed=capture_confirmed,
                                            selected_config_id=selected_config_id)
        except Exception:
            reject("owner_capture_route_rejected")

    def configure_capture_capability(self, owner: Actor, config_id: str, *, scopes: tuple[str, ...],
                                     capability_confirmed: bool) -> CaptureCapability:
        """Explicit synthetic capability approval, never derived from report permission."""
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER or capability_confirmed is not True:
            reject("explicit_capture_capability_required")
        scopes = _capture_scopes(scopes)
        with self._lock:
            matches = [a for a in self.routing.list_agents(owner) if a.config_id == config_id and not a.revoked]
            if len(matches) != 1:
                reject("agent_not_configured")
            key = (owner.owner_id, config_id)
            fixed = CaptureCapability(config_id, scopes)
            if key in self._capabilities and self._capabilities[key] != fixed:
                reject("capability_frozen")
            self._capabilities[key] = fixed
            return fixed

    def owner_settings(self, owner: Actor):
        """Advisory synthetic UI snapshot, not real connection or permission."""
        if not isinstance(owner,Actor) or owner.role is not Role.OWNER:reject("owner_required")
        with self._lock:
            active,default=self.routing.owner_configuration_snapshot(owner)
            return {"default_config_id":default,
                    "agents":[{"config_id":a.config_id,"display_name":a.display_name,
                               "connection":"available" if a.available else "unavailable",
                               "capture_scopes":list(cap.scopes) if (cap:=self._capabilities.get((owner.owner_id,a.config_id))) else []}
                              for a in active]}

    def owner_set_default(self, owner: Actor, *, config_id, expected_config_id, confirmed):
        """Set only an existing configured choice, not grant/enrol/health."""
        if not isinstance(owner,Actor) or owner.role is not Role.OWNER or confirmed is not True:reject("explicit_owner_selection_required")
        with self._lock:
            try:
                self.routing.set_default(owner,config_id,expected_config_id=expected_config_id)
            except Exception:reject("owner_default_invalid_or_changed")
            return self.owner_settings(owner)

    def owner_route_status(self, owner: Actor, meeting_id: str):
        """Only canonical nondeleted owner meeting; advisory, not consent."""
        if not isinstance(owner,Actor) or owner.role is not Role.OWNER:reject("owner_required")
        with self._lock:
            try:
                v=self.routing.view(owner,meeting_id)
                _, view=self._journal_view(owner,v.route)
                key=(owner.owner_id,meeting_id)
                frozen=(v.route.origin is Origin.AGENT or v.route.consent_id is not None or
                        key in self._consents or key in self._by_meeting or
                        key in self._revoked or view["transfer_state"]!="local_only")
                cap=self._capture_capability_for_route(owner,meeting_id,v.route.selected_config_id)
                return {"meeting_id":meeting_id,"journal_revision":view["revision"],
                        "origin":v.route.origin.value,"action_label":v.action_label,
                        "selected_config_id":v.route.selected_config_id,
                        "selected_display_name":v.selected_agent.display_name if v.selected_agent else None,
                        "connection":v.connection.value,"capture_scopes":list(cap.scopes) if cap else [],
                        "selection_frozen":frozen,"transfer_state":view["transfer_state"]}
            except Exception:reject("owner_route_unavailable")

    def _capture_capability_for_route(self, owner, meeting_id, config_id):
        """Ordinary per-configuration capability ceiling (unchanged)."""
        return self._capabilities.get((owner.owner_id, config_id))

    def _route(self, owner, meeting_id, config_id, scopes, *, allow_select=False, defer_select=False):
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER:
            reject("owner_required")
        scopes = _capture_scopes(scopes)
        try:
            v = self.routing.view(owner, meeting_id)
            if v.route.consent_id is not None:
                reject("report_consent_not_capture_authority")
            if v.route.origin is Origin.AGENT and v.route.selected_config_id != config_id:
                reject("initiating_destination_frozen")
            cap = self._capture_capability_for_route(owner, meeting_id, config_id)
            if cap is None or not set(scopes) <= set(cap.scopes):
                reject("capture_capability_or_route_unavailable")
            if v.route.selected_config_id != config_id and allow_select:
                if (owner.owner_id, meeting_id) in self._consents:
                    reject("capture_destination_frozen")
                candidate = next((a for a in self.routing.list_agents(owner) if a.config_id == config_id), None)
                if candidate is None or candidate.revoked or not candidate.available:
                    reject("capture_capability_or_route_unavailable")
                if defer_select:
                    # Prospective ordinary-owner route: validate current candidate
                    # without persisting it until canonical journal CAS succeeds.
                    return v.route,candidate,None
                self.routing.select_agent(owner, meeting_id, config_id)
                v = self.routing.view(owner, meeting_id)
            config = v.selected_agent
            if (config is None or config.config_id != config_id or v.connection is not ConnectionState.AVAILABLE or
                    cap is None or not set(scopes) <= set(cap.scopes)):
                reject("capture_capability_or_route_unavailable")
            binding = None
            if v.route.origin is Origin.AGENT:
                with self._binding_lock:
                    binding = self._bindings.get((owner.owner_id, v.route.device_id, v.route.initiating_request_id))
                if (binding is None or binding.meeting_id != meeting_id or binding.agent.subject_id != config.principal_id or
                        binding.grant_id != v.route.initiating_pairing_id):
                    reject("verified_initiator_required")
            return v.route, config, binding
        except CaptureHandoffRejected:
            raise
        except Exception:
            reject("capture_route_unavailable")

    def _journal_view(self, owner, route):
        try:
            context = journal.CaptureContext(owner.owner_id, route.device_id)
            return context, self._journal.project(context, route.meeting_id)
        except Exception:
            reject("canonical_capture_unavailable")

    def confirm_auto_capture(self, owner: Actor, meeting_id: str, *, config_id: str,
                             scopes: tuple[str, ...], sharing_event: dict, idempotency_key: str,
                             consent_confirmed: bool) -> CaptureConsent:
        """Preseal owner opt-in to explicit capture kinds, separate from report sharing."""
        if consent_confirmed is not True:
            reject("explicit_capture_consent_required")
        with self._lock:
            route, config, b = self._route(owner, meeting_id, config_id, scopes, allow_select=True)
            key = (owner.owner_id, meeting_id)
            if key in self._revoked:
                reject("capture_consent_revoked")
            try:
                journal.uid(idempotency_key)
                event = journal.parse_event(sharing_event, sharing_event["expected_revision"])
                selection = {"mode": "selected_agent", "destination_id": config_id, "scopes": list(scopes)}
                if (event["tenant_id"], event["meeting_id"], event["capture_source_id"], event["type"], event["payload"]) != (
                        owner.owner_id, meeting_id, route.device_id, "sharing_selected", selection):
                    reject("capture_selection_mismatch")
                event_hash = journal.digest(event)
                prior = self._consents.get(key)
                if prior is not None:
                    if (prior.config_id, prior.scopes, prior.mode, prior.event_digest, prior.idempotency_key) != (
                            config_id, scopes, "auto", event_hash, idempotency_key):
                        reject("capture_consent_frozen")
                    return prior
                if b is not None:
                    obs, stale = self._observation(b)
                    if stale or obs.meeting_id != meeting_id or obs.state not in {CaptureState.RECORDING, CaptureState.PAUSED}:
                        reject("current_capture_required")
                context, before = self._journal_view(owner, route)
                if (before["status"] not in {"CAPTURE_READY", "OPEN_MEDIA", "PAUSED"} or
                        before["sealed_manifest"] is not None or before["transfer_state"] != "local_only" or
                        before["consent_ref"] != event["consent_ref"] or before["revision"] != event["expected_revision"]):
                    reject("preseal_capture_consent_required")
                receipt = self._journal.append(context, event, before["revision"], idempotency_key)
                if (receipt["event_id"], receipt["event_digest"], receipt["revision"]) != (
                        event["event_id"], event_hash, event["sequence"]):
                    reject("capture_consent_receipt_mismatch")
                self._route(owner, meeting_id, config_id, scopes)
                consent = CaptureConsent(owner.owner_id, meeting_id, route.device_id, config_id, config.principal_id,
                                         scopes, "auto", receipt["event_id"], receipt["event_digest"],
                                         receipt["revision"], idempotency_key)
                self._consents[key] = consent
                return consent
            except CaptureHandoffRejected:
                raise
            except Exception:
                reject("capture_consent_commit_failed")

    def _finish(self, binding, finish_command_id, *, fresh):
        if binding is None:
            if finish_command_id is not None:
                reject("unexpected_control_finish")
            return
        command = self._command_for_all(binding.owner, binding.device, binding.agent, finish_command_id)
        receipt = command.receipt
        if (command.action is not Action.FINISH or command.grant_id != binding.grant_id or
                command.meeting_id != binding.meeting_id or receipt.meeting_id != binding.meeting_id or
                receipt.state is not CaptureState.SEALED or receipt.revision <= binding.start_revision):
            reject("exact_finish_ack_required")
        if fresh:
            obs, stale = self._observation(binding)
            if stale or (obs.meeting_id, obs.revision, obs.state) != (
                    binding.meeting_id, receipt.revision, CaptureState.SEALED):
                reject("current_sealed_observation_required")

    def _seal(self, owner, route, consent: CaptureConsent | None, mode):
        context, view = self._journal_view(owner, route)
        try:
            manifest = view["sealed_manifest"]
            if (view["status"] != "SEALED" or manifest is None or manifest["capture_status"] != "SEALED_LOCAL" or
                    not manifest["consent_ref"] or manifest["consent_ref"] != view["consent_ref"] or
                    (manifest["tenant_id"], manifest["capture_source_id"], manifest["meeting_id"]) !=
                    (context.tenant_id, context.capture_source_id, route.meeting_id) or
                    journal.digest(manifest) != view["sealed_digest"]):
                reject("exact_capture_seal_required")
            if mode == "auto":
                if manifest["recovered"] or manifest["discarded_media_ids"] or not manifest["break_duration_complete"]:
                    reject("recovered_capture_requires_manual_review")
                expected = {"mode": "selected_agent", "destination_id": consent.config_id, "scopes": list(consent.scopes)}
                events = [e for e in manifest["events"] if e["event_id"] == consent.event_id]
                if (manifest["sharing"] != expected or len(events) != 1 or events[0]["type"] != "sharing_selected" or
                        events[0]["payload"] != expected or events[0]["sequence"] != consent.revision or
                        journal.digest(events[0]) != consent.event_digest or consent.revision >= manifest["sealed_revision"]):
                    reject("preseal_capture_consent_missing")
            elif manifest["sharing"] != {"mode": "local_only"}:
                reject("manual_requires_local_only_capture")
            return context, view, manifest
        except CaptureHandoffRejected:
            raise
        except Exception:
            reject("capture_seal_invalid")

    def _verify_items(self, manifest, scopes, item_ids, transcript=None):
        if type(item_ids) is not tuple or not item_ids:
            reject("explicit_capture_artifacts_required")
        try:
            for iid in item_ids:
                journal.uid(iid)
            known = {}
            for collection, key, scope in (("segments", "media_id", "capture_audio"),
                                          ("photos", "media_id", "capture_photo"),
                                          ("notes", "item_id", "capture_note")):
                for row in manifest[collection]:
                    if row[key] in known:
                        reject("duplicate_capture_artifact")
                    known[row[key]] = scope
            if transcript is not None:
                if transcript.version_id in known:reject("duplicate_capture_artifact")
                known[transcript.version_id]="capture_transcript"
                ctx=journal.CaptureContext(manifest["tenant_id"],manifest["capture_source_id"])
                with self._journal.connect() as c:read_selected_transcript(c,ctx,manifest["meeting_id"],manifest,transcript)
            if (item_ids != tuple(sorted(set(item_ids))) or
                    any(iid not in known or known[iid] not in scopes for iid in item_ids)):
                reject("capture_artifact_scope_denied")
        except CaptureHandoffRejected:
            raise
        except Exception:
            reject("invalid_capture_artifacts")

    def _ready_store(self, grant):
        return CaptureReadyStore(self._journal, journal.CaptureContext(grant.tenant_id, grant.capture_source_id),
                                 self._media_path)

    def prepare_auto_capture(self, owner: Actor, meeting_id: str, *, item_ids: tuple[str, ...],
                             owner_approved: bool, finish_command_id: str | None = None) -> Doorbell:
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER:
            reject("owner_required")
        with self._lock:
            consent = self._consents.get((owner.owner_id, meeting_id))
            if consent is None or consent.mode != "auto":
                reject("explicit_preseal_capture_consent_required")
            return self._prepare(owner, meeting_id, consent.config_id, consent.scopes, item_ids,
                                 owner_approved, finish_command_id, mode="auto")

    def prepare_manual_capture(self, owner: Actor, meeting_id: str, *, config_id: str, scopes: tuple[str, ...],
                               item_ids: tuple[str, ...], owner_approved: bool,
                               finish_command_id: str | None = None, transcript: TranscriptRef | None = None) -> Doorbell:
        """Separate explicit first postseal transfer, not automatic fallback."""
        return self._prepare(owner, meeting_id, config_id, scopes, item_ids, owner_approved,
                             finish_command_id, mode="manual",transcript=transcript)

    def owner_prepare_transcript(self, owner: Actor, meeting_id: str, *, config_id: str,
                                 expected_revision: int, transcript: TranscriptRef,
                                 photo_ids: tuple[str,...], note_ids: tuple[str,...],
                                 confirmed: bool, finish_command_id: str | None=None):
        """Exact explicit synthetic owner SEND, not proof of real device consent.

        Only transcript plus explicitly chosen photo/note IDs; this surface
        cannot authorize original audio or implicit configured-agent fallback.
        """
        if (not isinstance(owner,Actor) or owner.role is not Role.OWNER or confirmed is not True or
            not isinstance(transcript,TranscriptRef) or type(expected_revision) is not int):reject("explicit_transcript_selection_required")
        with self._lock:
            try:
                route=self.routing.view(owner,meeting_id).route
                if route.origin is Origin.OWNER and finish_command_id is not None:reject("unexpected_control_finish")
                _,view,manifest=self._seal(owner,route,None,"manual")
                if (manifest["sealed_revision"],view["sealed_digest"])!=(transcript.sealed_revision,transcript.sealed_digest):
                    reject("capture_seal_changed")
                photo_set={x["media_id"] for x in manifest["photos"]}
                note_set={x["item_id"] for x in manifest["notes"]}
                for values,known in ((photo_ids,photo_set),(note_ids,note_set)):
                    if type(values) is not tuple or tuple(sorted(set(values)))!=values or not set(values)<=known:
                        reject("capture_artifact_scope_denied")
                scopes=tuple(sorted({"capture_manifest","capture_transcript"}|
                    ({"capture_photo"} if photo_ids else set())|({"capture_note"} if note_ids else set())))
                ids=tuple(sorted((transcript.version_id,*photo_ids,*note_ids)))
                if len(ids)>MAX_ITEMS or len(set(ids))!=len(ids):reject("capture_artifact_scope_denied")
                prior=self._by_meeting.get((owner.owner_id,meeting_id))
                if prior is None:
                    if view["revision"]!=expected_revision or view["transfer_state"]!="local_only":reject("capture_revision_changed")
                elif prior.consent.revision!=expected_revision+1:
                    reject("capture_revision_changed")
                # Check immutable artifact before any route selection could mutate.
                self._verify_items(manifest,scopes,ids,transcript)
                d=self._prepare(owner,meeting_id,config_id,scopes,ids,True,finish_command_id,
                                mode="manual",transcript=transcript,expected_revision=expected_revision)
                return d,scopes,ids
            except CaptureHandoffRejected:raise
            except Exception:reject("owner_transcript_request_denied")

    def owner_cancel_transcript(self,owner:Actor,correlation_id:str,*,sealed_revision:int,sealed_digest:str,confirmed:bool):
        """Cancel an exact pending synthetic transfer, never undisclose bytes."""
        if not isinstance(owner,Actor) or owner.role is not Role.OWNER or confirmed is not True:
            reject("explicit_owner_cancel_required")
        with self._lock:
            s=self._by_event.get((owner.owner_id,correlation_id))
            if not s or s.grant.transcript is None or (s.grant.sealed_revision,s.grant.sealed_digest)!=(sealed_revision,sealed_digest):
                reject("capture_correlation_denied")
            self._owner_session_not_deleted(owner,s)
            _,view=self._journal_view(owner,self.routing.view(owner,s.grant.meeting_id).route)
            # Exact same-process retry after canonical revoke: no new event.
            if view["transfer_state"]=="revoked":
                s.phase=Phase.BLOCKED
                return self._state(s)
            self._expire(s)
            if s.phase in _TERMINAL:reject("capture_handoff_terminal")
            self.revoke_capture_consent(owner,s.grant.meeting_id)
            return self.status(owner,correlation_id)

    def _prepare(self, owner, meeting_id, config_id, scopes, item_ids, owner_approved, finish_command_id, *, mode, transcript=None, expected_revision=None):
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER or owner_approved is not True:
            reject("explicit_capture_artifact_approval_required")
        scopes = _capture_scopes(scopes)
        if ("capture_transcript" in scopes)!=(transcript is not None) or (transcript is not None and (mode!="manual" or not isinstance(transcript,TranscriptRef))):reject("explicit_transcript_selection_required")
        with self._lock:
            key = (owner.owner_id, meeting_id)
            if key in self._revoked:
                reject("capture_consent_revoked")
            prior = self._by_meeting.get(key)
            if prior is not None:
                if (prior.consent.config_id, prior.consent.scopes, prior.consent.mode, prior.grant.item_ids,
                        prior.finish_command_id,prior.grant.transcript) != (config_id, scopes, mode, item_ids, finish_command_id,transcript):
                    reject("capture_handoff_frozen")
                self._expire(prior)
                if prior.phase in {Phase.FAILED, Phase.TIMED_OUT, Phase.BLOCKED}:
                    reject("capture_handoff_terminal")
                self._live(prior)
                return prior.doorbell
            consent = self._consents.get(key)
            if mode == "manual" and consent is not None:
                reject("manual_cannot_retarget_auto")
            deferred=expected_revision is not None and mode=="manual"
            route, config, binding = self._route(owner, meeting_id, config_id, scopes,
                allow_select=mode=="manual",defer_select=deferred)
            self._finish(binding, finish_command_id, fresh=True)
            context, view, manifest = self._seal(owner, route, consent, mode)
            if view["transfer_state"] != "local_only" or view["delivery_selection"] is not None:
                reject("capture_transfer_requires_reconciliation")
            if expected_revision is not None and view["revision"]!=expected_revision:reject("capture_revision_changed")
            self._verify_items(manifest, scopes, item_ids,transcript)
            try:
                grant = CaptureGrant(context.tenant_id, meeting_id, context.capture_source_id,
                                     manifest["sealed_revision"], view["sealed_digest"], view["transfer_generation"]+1,
                                     config_id, scopes, item_ids,transcript)
                if deferred:
                    checked, candidate, _ = self._route(owner,meeting_id,config_id,scopes,allow_select=True,defer_select=True)
                    if checked.selected_config_id!=route.selected_config_id or candidate.principal_id!=config.principal_id:
                        reject("capture_destination_changed")
                else:
                    self._route(owner, meeting_id, config_id, scopes)
                event = {"schema_version":1, "tenant_id": context.tenant_id, "meeting_id": meeting_id,
                         "event_id": str(uuid4()), "sequence": view["revision"]+1,
                         "expected_revision": view["revision"],
                         "type": "transfer_authorized" if mode == "auto" else "postseal_transfer_authorized",
                         "capture_source_id": context.capture_source_id, "clock_epoch": view["clock_epoch"],
                         "monotonic_start_ms":0, "monotonic_end_ms":0,
                         "display_utc":datetime.now(timezone.utc).isoformat(), "consent_ref":view["consent_ref"],
                         "payload":{"sealed_revision":grant.sealed_revision,"manifest_digest":grant.sealed_digest,
                                    "destination_id":grant.destination_id,"scopes":list(grant.scopes),"approved":True}}
                receipt = self._journal.append(context, event, view["revision"], str(uuid4()))
                if deferred and route.selected_config_id!=config_id:
                    # Journal CAS won. Routing store remains separate; never
                    # overwrite concurrent selection or emit an outbox on conflict.
                    self.routing.select_agent(owner,meeting_id,config_id,expected_config_id=route.selected_config_id)
                if mode == "manual":
                    consent = CaptureConsent(owner.owner_id, meeting_id, route.device_id, config_id,
                                             config.principal_id, scopes, mode, receipt["event_id"],
                                             receipt["event_digest"], receipt["revision"], None)
                    self._consents[key] = consent
                self._route(owner, meeting_id, config_id, scopes)
                ready = self._ready_store(grant).prepare_ready(grant, owner_approved=True)
                if (not isinstance(ready, CaptureReadyReceipt) or ready.meeting_id != meeting_id or
                        ready.state != "capture_ready" or ready.delivery != "disabled"):
                    reject("capture_ready_receipt_invalid")
                doorbell = Doorbell("capture.ready", ready.event_id, meeting_id, grant.sealed_revision)
                session = _Session(consent, grant, ready, doorbell, self._clock()+_TIMEOUT, finish_command_id)
                self._live(session)
                self._by_meeting[key] = session
                self._by_event[(owner.owner_id, ready.event_id)] = session
                return doorbell
            except CaptureHandoffRejected:
                raise
            except Exception:
                # Canonical transfer/disabled outbox may already be committed.
                # No doorbell or agent session released on any partial failure.
                reject("capture_ready_failed_reconcile")

    def _current_route_authority(self, session):
        """Control/routing check only; safe within the separate journal transaction."""
        c = session.consent
        if (c.owner_id, c.meeting_id) in self._revoked:
            reject("capture_consent_revoked")
        owner = Actor(Role.OWNER, c.owner_id, c.owner_id)
        route, config, binding = self._route(owner, c.meeting_id, c.config_id, c.scopes)
        if (route.device_id, config.principal_id) != (c.device_id, c.principal_id):
            reject("capture_route_changed")
        self._finish(binding, session.finish_command_id, fresh=False)
        return owner, route

    def _live(self, session):
        c, g = session.consent, session.grant
        owner, route = self._current_route_authority(session)
        _, view, manifest = self._seal(owner, route, c, c.mode)
        delivery = view["delivery_selection"]
        expected_selection = "preseal" if c.mode == "auto" else "postseal"
        if (view["transfer_state"] != "authorized" or view["transfer_generation"] != g.transfer_generation or
                view["sealed_digest"] != g.sealed_digest or manifest["sealed_revision"] != g.sealed_revision or
                not delivery or delivery["selection"] != expected_selection or delivery["destination_id"] != g.destination_id or
                tuple(delivery["scopes"]) != g.scopes or delivery["manifest_digest"] != g.sealed_digest):
            reject("capture_grant_changed")
        self._verify_items(manifest, g.scopes, g.item_ids,g.transcript)
        try:
            raw = self._ready_store(g).read_manifest(g)
            if sha256(raw).hexdigest() != session.ready.manifest_digest:
                reject("capture_manifest_receipt_changed")
            return raw
        except CaptureHandoffRejected:
            raise
        except Exception:
            reject("capture_artifact_access_unavailable")

    def revoke_capture_consent(self, owner: Actor, meeting_id: str):
        """Fence this coordinator immediately, then append canonical revocation."""
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER:
            reject("owner_required")
        with self._lock:
            route = self.routing.view(owner, meeting_id).route
            key = (owner.owner_id, meeting_id)
            self._revoked.add(key)
            session = self._by_meeting.get(key)
            if session is not None:
                session.phase = Phase.BLOCKED
            try:
                context, view = self._journal_view(owner, route)
                if view["transfer_state"] == "revoked":
                    return
                event = {"schema_version":1, "tenant_id":context.tenant_id, "meeting_id":meeting_id,
                         "event_id":str(uuid4()),"sequence":view["revision"]+1,"expected_revision":view["revision"],
                         "type":"transfer_revoked","capture_source_id":context.capture_source_id,
                         "clock_epoch":view["clock_epoch"],"monotonic_start_ms":0,"monotonic_end_ms":0,
                         "display_utc":datetime.now(timezone.utc).isoformat(),"consent_ref":view["consent_ref"],"payload":{}}
                self._journal.append(context,event,view["revision"],str(uuid4()))
            except Exception:
                reject("capture_revocation_requires_reconciliation")

    def _expire(self, session):
        if session.phase not in _TERMINAL and self._clock() >= session.deadline:
            session.phase = Phase.TIMED_OUT

    @staticmethod
    def _state(session):
        return HandoffState(session.doorbell, session.phase, session.acknowledged, session.claimed,
                            session.updates[-1] if session.updates else None, session.owner_reviewed)

    def _owner_session_not_deleted(self, owner, s):
        """A terminal journal tombstone is stronger than any retained session state."""
        g = s.grant
        try:
            self._journal.project(journal.CaptureContext(owner.owner_id, g.capture_source_id), g.meeting_id)
        except Exception:
            # Fail closed even if the canonical journal is unavailable. A
            # process-local session is never authority to disclose insights.
            s.updates = ()
            s.owner_reviewed = False
            s.phase = Phase.BLOCKED
            self._by_event.pop((owner.owner_id, s.doorbell.correlation_id), None)
            self._by_meeting.pop((owner.owner_id, g.meeting_id), None)
            self._consents.pop((owner.owner_id, g.meeting_id), None)
            self._revoked.add((owner.owner_id, g.meeting_id))
            with self._binding_lock:
                keys = [key for key, binding in self._bindings.items()
                        if key[0] == owner.owner_id and binding.meeting_id == g.meeting_id]
                for key in keys:
                    self._bindings.pop(key, None)
            reject("canonical_capture_unavailable")

    def status(self, owner: Actor, correlation_id: str) -> HandoffState:
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER:
            reject("owner_required")
        with self._lock:
            s = self._by_event.get((owner.owner_id, correlation_id))
            if s is None:
                reject("capture_handoff_not_found")
            self._owner_session_not_deleted(owner, s)
            self._expire(s)
            if s.phase not in {Phase.FAILED, Phase.TIMED_OUT, Phase.BLOCKED}:
                try:
                    self._live(s)
                except CaptureHandoffRejected:
                    s.phase = Phase.BLOCKED
            # Recheck after authority evaluation: a tombstone can be committed
            # while a separate route or control store is being read.
            self._owner_session_not_deleted(owner, s)
            return self._state(s)

    def _agent_session(self, agent, correlation_id, sealed_revision, sealed_digest):
        if not isinstance(agent, Actor) or agent.role is not Role.AGENT:
            reject("agent_required")
        s = self._by_event.get((agent.owner_id, correlation_id))
        if (s is None or s.consent.principal_id != agent.subject_id or
                type(sealed_revision) is not int or sealed_revision != s.grant.sealed_revision or
                sealed_digest != s.grant.sealed_digest):
            reject("capture_correlation_denied")
        self._expire(s)
        if s.phase in {Phase.FAILED, Phase.TIMED_OUT, Phase.BLOCKED}:
            reject("capture_handoff_terminal")
        try:
            self._live(s)
        except CaptureHandoffRejected:
            s.phase = Phase.BLOCKED
            raise
        return s

    def resolve_doorbell(self, agent: Actor, correlation_id: str, *, sealed_revision: int) -> CaptureHandshake:
        """Authorized ID-only resolution; no manifest/content until CLAIMED."""
        with self._lock:
            if not isinstance(agent, Actor) or agent.role is not Role.AGENT:
                reject("agent_required")
            s = self._by_event.get((agent.owner_id,correlation_id))
            if (s is None or s.consent.principal_id != agent.subject_id or
                    type(sealed_revision) is not int or sealed_revision != s.grant.sealed_revision):
                reject("capture_correlation_denied")
            self._agent_session(agent,correlation_id,sealed_revision,s.grant.sealed_digest)
            return CaptureHandshake(s.doorbell,s.grant.sealed_digest,s.grant.scopes,
                                    capture_selection_digest(s.doorbell,s.grant.sealed_digest,s.grant.scopes,s.grant.item_ids,s.grant.transcript))

    def acknowledge(self, agent: Actor, correlation_id: str, *, sealed_revision: int, sealed_digest: str):
        with self._lock:
            s = self._agent_session(agent, correlation_id, sealed_revision, sealed_digest)
            if not s.acknowledged:
                if s.phase is not Phase.READY:
                    reject("capture_ack_invalid_state")
                s.acknowledged = True; s.phase = Phase.ACKNOWLEDGED
            return self._state(s)

    def claim(self, agent: Actor, correlation_id: str, *, sealed_revision: int, sealed_digest: str):
        with self._lock:
            s = self._agent_session(agent, correlation_id, sealed_revision, sealed_digest)
            if not s.claimed:
                if s.phase is not Phase.ACKNOWLEDGED:
                    reject("capture_ack_required")
                s.claimed = True; s.phase = Phase.CLAIMED
            return self._state(s)

    def read_manifest(self, agent: Actor, correlation_id: str, *, sealed_revision: int, sealed_digest: str):
        with self._lock:
            s = self._agent_session(agent, correlation_id, sealed_revision, sealed_digest)
            if s.phase not in {Phase.CLAIMED, Phase.PARTIAL}:
                reject("capture_claim_required")
            return self._live(s)

    def read_media(self, agent: Actor, correlation_id: str, *, sealed_revision: int, sealed_digest: str,
                   item_id: str, offset: int = 0, limit: int = 1024**2):
        with self._lock:
            s = self._agent_session(agent, correlation_id, sealed_revision, sealed_digest)
            if s.phase not in {Phase.CLAIMED, Phase.PARTIAL}:
                reject("capture_claim_required")
            if item_id not in s.grant.item_ids:
                reject("capture_artifact_scope_denied")
            try:
                data = self._ready_store(s.grant).read_media(s.grant, item_id, offset, limit)
                self._live(s)
                return data
            except CaptureHandoffRejected:
                raise
            except Exception:
                reject("capture_artifact_access_unavailable")

    @staticmethod
    def _validate_update(s, update):
        if (not isinstance(update, ReturnUpdate) or not isinstance(update.kind, ReturnKind) or
                type(update.sequence) is not int or not 1 <= update.sequence <= _MAX_UPDATES or
                type(update.processed_item_ids) is not tuple or any(not isinstance(i,str) for i in update.processed_item_ids) or
                update.processed_item_ids != tuple(sorted(set(update.processed_item_ids))) or
                not set(update.processed_item_ids) <= set(s.grant.item_ids)):
            reject("capture_return_invalid")
        has_result = update.result_id is not None
        if has_result != (update.result_digest is not None) or has_result != (update.payload is not None):
            reject("capture_return_invalid")
        if has_result:
            try:
                journal.uid(update.result_id)
            except Exception:
                reject("capture_return_invalid")
            if (not isinstance(update.result_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", update.result_digest) or
                    not isinstance(update.payload, InsightsPayload) or update.payload.digest != update.result_digest or
                    any(not set(e.evidence_ids) <= set(update.processed_item_ids) for e in update.payload.entries)):
                reject("capture_return_scope_or_digest_mismatch")
        if update.kind is ReturnKind.COMPLETE:
            if update.processed_item_ids != s.grant.item_ids or not has_result or update.failure_code is not None:
                reject("capture_complete_requires_exact_artifacts_and_result")
        elif update.kind is ReturnKind.FAILED:
            if not isinstance(update.failure_code, FailureCode) or has_result:
                reject("capture_failure_requires_safe_code")
        elif update.failure_code is not None:
            reject("capture_return_invalid")

    def return_update(self, agent: Actor, correlation_id: str, *, sealed_revision: int, sealed_digest: str,
                      update: ReturnUpdate):
        with self._lock:
            # Exact terminal failure retries can be acknowledged without
            # reopening reads or analysis; all identity/authority checks remain.
            s = self._by_event.get((agent.owner_id, correlation_id)) if isinstance(agent, Actor) and agent.role is Role.AGENT else None
            if s is None or s.consent.principal_id != agent.subject_id or (
                    type(sealed_revision) is not int or sealed_revision != s.grant.sealed_revision or sealed_digest != s.grant.sealed_digest):
                reject("capture_correlation_denied")
            self._expire(s)
            if s.phase in {Phase.TIMED_OUT, Phase.BLOCKED}:
                reject("capture_handoff_terminal")
            self._live(s)
            self._validate_update(s, update)
            if update.sequence <= len(s.updates):
                if s.updates[update.sequence-1] != update:
                    reject("capture_return_conflict")
                return self._state(s)
            if s.phase not in {Phase.CLAIMED, Phase.PARTIAL} or update.sequence != len(s.updates)+1:
                reject("capture_return_order_invalid")
            if s.updates and not set(s.updates[-1].processed_item_ids) <= set(update.processed_item_ids):
                reject("capture_progress_regression")
            if update.payload is not None:
                # Commit actual bounded insight bytes before reporting a
                # result. Separate same-journal confirmation follows a fresh
                # coordinator authority check; uncertain rows stay hidden.
                try:
                    ready = self._ready_store(s.grant)
                    stored = self._returns.persist(ready, s.grant, agent, correlation_id=correlation_id,
                                                   result_revision=update.sequence, kind=update.kind.value,
                                                   result_id=update.result_id, result_digest=update.result_digest,
                                                   payload=update.payload, processed_item_ids=update.processed_item_ids)
                    self._live(s)
                    self._expire(s)
                    if s.phase is Phase.TIMED_OUT:
                        reject("capture_handoff_terminal")
                    # The final local authorization check runs inside the
                    # journal transaction immediately before confirmation.
                    # Authority loss after this point does not retroactively
                    # reject an accepted result; later access is rechecked.
                    denied_at_confirmation = []
                    def authorize_confirmation():
                        try:
                            self._current_route_authority(s)
                            self._expire(s)
                            if s.phase is Phase.TIMED_OUT:
                                reject("capture_handoff_terminal")
                        except CaptureHandoffRejected as exc:
                            denied_at_confirmation.append(exc)
                            raise
                    try:
                        verified = self._returns.confirm(ready, s.grant, stored, authorize=authorize_confirmation)
                    except Exception:
                        if denied_at_confirmation:
                            raise denied_at_confirmation[0]
                        raise
                    if not verified.confirmed:
                        reject("returned_result_not_confirmed")
                except CaptureHandoffRejected:
                    if s.phase is not Phase.TIMED_OUT:
                        s.phase = Phase.BLOCKED
                    raise
                except Exception:
                    reject("returned_result_persistence_failed")
            s.updates += (update,)
            s.phase = {ReturnKind.PARTIAL: Phase.PARTIAL, ReturnKind.COMPLETE: Phase.COMPLETE,
                       ReturnKind.FAILED: Phase.FAILED}[update.kind]
            return self._state(s)

    def review_complete(self, owner: Actor, correlation_id: str, *, sealed_revision: int, result_revision: int,
                        result_id: str, result_digest: str, review_confirmed: bool):
        """Records explicit review of exact returned result metadata; no action execution."""
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER or review_confirmed is not True:
            reject("explicit_owner_review_required")
        with self._lock:
            s = self._by_event.get((owner.owner_id, correlation_id))
            if (s is None or s.phase is not Phase.COMPLETE or type(sealed_revision) is not int or
                    sealed_revision != s.grant.sealed_revision or not s.updates or
                    type(result_revision) is not int or s.updates[-1].sequence != result_revision or
                    (s.updates[-1].result_id, s.updates[-1].result_digest) != (result_id, result_digest)):
                reject("complete_result_identity_required")
            self._live(s)
            try:
                stored = self._returns.review(owner,s.grant.meeting_id,revision=result_revision,
                                              result_id=result_id,result_digest=result_digest)
                if not stored.reviewed:
                    reject("owner_review_not_persisted")
            except CaptureHandoffRejected:
                raise
            except Exception:
                reject("owner_review_persistence_failed")
            s.owner_reviewed = True
            return self._state(s)

    def history(self,owner:Actor,*,limit=50):
        """Owner-local history of canonical meetings and confirmed result revision."""
        return self._returns.history(owner,limit=limit)

    def owner_results(self,owner:Actor,meeting_id:str):
        """Owner-local immutable confirmed returned result bytes; not agent read."""
        return self._returns.owner_results(owner,meeting_id)

    def followup_binding(self,owner:Actor,correlation_id:str,*,sealed_revision:int,result_revision:int,
                         result_id:str,result_digest:str,followup_confirmed:bool)->FollowUpBinding:
        """Exact reviewed result/recipient identity for future explicit follow-up, no send."""
        if not isinstance(owner,Actor) or owner.role is not Role.OWNER or followup_confirmed is not True:
            reject("explicit_followup_confirmation_required")
        with self._lock:
            s=self._by_event.get((owner.owner_id,correlation_id))
            if (s is None or s.phase is not Phase.COMPLETE or not s.owner_reviewed or
                    type(sealed_revision) is not int or sealed_revision!=s.grant.sealed_revision or
                    type(result_revision) is not int):
                reject("exact_reviewed_result_required")
            self._live(s)
            records=self._returns.owner_results(owner,s.grant.meeting_id)
            selected=next((x for x in records if x.result_revision==result_revision and
                           (x.correlation_id,x.result_id,x.result_digest,x.agent_principal)==
                           (correlation_id,result_id,result_digest,s.consent.principal_id) and
                           x.kind=="complete" and x.reviewed),None)
            if selected is None:
                reject("exact_reviewed_result_required")
            return FollowUpBinding(s.grant.meeting_id,correlation_id,sealed_revision,result_revision,
                                   result_id,result_digest,s.consent.principal_id)
