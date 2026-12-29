"""Narrow synthetic Wave-4 coordinator: paired start -> frozen AUTO route -> seal.

No HTTP registration, hardware, upload, notification, agent read, or publication.
The three stores are independent transactions. This adapter never claims that a
successful journal transfer event atomically authorizes a separate route store.
Only a currently rechecked, private, report-only candidate can be returned to
a trusted local worker. Manual returns, raw evidence delivery and actual
publication are deliberately outside this coordinator.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from threading import RLock
from time import monotonic
from typing import Callable
from uuid import uuid4

from .agent_routing import (
    AgentRoutingStore, ConnectionState, ConsentMode, InitiatingProof, Origin, ShareScope,
)
from .control_protocol import Action, Actor, CaptureState, Status, Role
from .control_store import DurableControlStore
from . import event_journal as journal
from .sealed_processing import (
    ProcessingBoundary, ProcessingGrant, PreparedReport, prepare_report, recheck_candidate,
)


class HandoffRejected(ValueError):
    """Redacted synthetic gate rejection."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def reject(code):
    raise HandoffRejected(code)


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


@dataclass(frozen=True)
class AutoSelectionReceipt:
    consent_id: str
    event_id: str
    event_digest: str
    revision: int
    idempotency_key: str


@dataclass(frozen=True)
class HandoffPlan:
    """Exact admitted in-memory plan; not a credential or publication receipt."""
    plan_id: str
    owner_id: str
    device_id: str
    agent_principal_id: str
    start_command_id: str
    finish_command_id: str
    consent_id: str
    grant: ProcessingGrant


@dataclass(frozen=True)
class PrivateCandidate:
    """Private validated bytes, never a ready-report/notification receipt."""
    plan: HandoffPlan
    prepared: PreparedReport
    candidate_sha256: str

    @property
    def publication_ready(self) -> bool:
        return False


class LocalHandoffCoordinator:
    """Trusted synthetic application boundary; not a production identity layer.

    The caller explicitly initializes both control and routing SQLite schemas
    and the canonical event Journal. This coordinator alone owns its routing
    connection and in-memory bindings/plans. It is intentionally conservative:
    after restart, an already-authorized journal with no known plan requires
    reconciliation, not a new silently widened processing selection.
    """

    def __init__(self, control: DurableControlStore, routing_connection, journal_store: journal.Journal,
                 *, clock: Callable[[], float] = monotonic):
        if not isinstance(control, DurableControlStore) or not isinstance(journal_store, journal.Journal):
            reject("trusted_local_stores_required")
        self._control = control
        self._journal = journal_store
        self._clock = clock
        self._lock = RLock()
        self._binding_lock = RLock()
        self._bindings: dict[tuple[str, str, str], _StartBinding] = {}
        self._auto_selections: dict[tuple[str, str], AutoSelectionReceipt] = {}
        self._plans: dict[tuple[str, str], HandoffPlan] = {}
        self._candidates: dict[str, PrivateCandidate] = {}
        self._running: set[str] = set()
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
        except HandoffRejected:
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
        except HandoffRejected:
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
        except HandoffRejected:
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
        except HandoffRejected:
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

    def _base_route(self, owner, meeting_id):
        try:
            view = self.routing.view(owner, meeting_id)
            route, config = view.route, view.selected_agent
            with self._binding_lock:
                b = self._bindings.get((owner.owner_id, route.device_id, route.initiating_request_id))
            if (route.origin is not Origin.AGENT or b is None or b.meeting_id != meeting_id or
                    b.owner != owner or config is None or config.principal_id != b.agent.subject_id or
                    route.initiating_principal_id != b.agent.subject_id or route.initiating_pairing_id != b.grant_id or
                    view.connection is not ConnectionState.AVAILABLE):
                reject("frozen_initiator_unavailable")
            return route, b, config
        except HandoffRejected:
            raise
        except Exception:
            reject("route_authorization_unavailable")

    def _checked_route(self, owner, meeting_id):
        route, b, config = self._base_route(owner, meeting_id)
        if (route.consent_id is None or route.consent_mode is not ConsentMode.AUTO or route.consent_revoked or
                route.destination_config_id != config.config_id or route.selected_config_id != config.config_id):
            reject("explicit_auto_consent_required")
        # This lane deliberately does not translate optional selections into
        # broader journal scopes (e.g. selected excerpt -> all transcript).
        if route.scope != ShareScope():
            reject("report_only_integration")
        return route, b

    def confirm_auto_report(self, owner: Actor, meeting_id: str, *, sharing_event: dict,
                            idempotency_key: str, consent_confirmed: bool) -> AutoSelectionReceipt:
        """Commit route consent and the trusted device's preseal journal event.

        The event's clock and revision come from the canonical device journal;
        the coordinator does not invent capture time. A later seal must contain
        this exact receipt. Failure between transactions may leave one store
        advanced, but can never release a plan; reconciliation is required.
        """
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER or consent_confirmed is not True:
            reject("explicit_auto_consent_required")
        with self._lock:
            route, b, config = self._base_route(owner, meeting_id)
            try:
                journal.uid(idempotency_key)
                event = journal.parse_event(sharing_event, sharing_event["expected_revision"])
                event_hash = journal.digest(event)
                expected_selection = {"mode": "selected_agent", "destination_id": config.config_id, "scopes": ["report"]}
                if (event["tenant_id"], event["capture_source_id"], event["meeting_id"], event["type"],
                        event["payload"]) != (owner.owner_id, b.device.subject_id, meeting_id,
                                              "sharing_selected", expected_selection):
                    reject("preseal_selection_mismatch")
                key = (owner.owner_id, meeting_id)
                prior = self._auto_selections.get(key)
                if prior is not None:
                    if (prior.event_id, prior.event_digest, prior.idempotency_key) != (
                            event["event_id"], event_hash, idempotency_key):
                        reject("preseal_selection_frozen")
                    current, _ = self._checked_route(owner, meeting_id)
                    if current.consent_id != prior.consent_id:
                        reject("route_changed")
                    current_view = self._journal.project(journal.CaptureContext(owner.owner_id, b.device.subject_id), meeting_id)
                    if current_view["transfer_state"] == "revoked":
                        reject("canonical_transfer_revoked")
                    return prior
                observation, stale = self._observation(b)
                if stale or observation.meeting_id != meeting_id or observation.state not in {
                        CaptureState.RECORDING, CaptureState.PAUSED}:
                    reject("current_capture_required_for_auto")
                context = journal.CaptureContext(owner.owner_id, b.device.subject_id)
                before = self._journal.project(context, meeting_id)
                if (before["status"] not in {"CAPTURE_READY", "OPEN_MEDIA", "PAUSED"} or
                        before["sealed_manifest"] is not None or before["transfer_state"] != "local_only" or
                        before["consent_ref"] != event["consent_ref"] or
                        before["revision"] != event["expected_revision"]):
                    reject("canonical_preseal_consent_required")
                consented = self.routing.consent_auto(owner, meeting_id, config_id=config.config_id,
                                                       scope=ShareScope(), consent_confirmed=True)
                receipt = self._journal.append(context, event, event["expected_revision"], idempotency_key)
                if (receipt["event_id"], receipt["event_digest"], receipt["revision"]) != (
                        event["event_id"], event_hash, event["sequence"]):
                    reject("preseal_receipt_mismatch")
                current, _ = self._checked_route(owner, meeting_id)
                if current.consent_id != consented.consent_id:
                    reject("route_changed")
                result = AutoSelectionReceipt(consented.consent_id, receipt["event_id"],
                                              receipt["event_digest"], receipt["revision"], idempotency_key)
                self._auto_selections[key] = result
                return result
            except HandoffRejected:
                raise
            except Exception:
                reject("preseal_consent_commit_failed")

    def _check_finish(self, b, command_id, *, require_fresh):
        command = self._command_for_all(b.owner, b.device, b.agent, command_id)
        receipt = command.receipt
        if (command.action is not Action.FINISH or command.grant_id != b.grant_id or
                command.meeting_id != b.meeting_id or receipt.meeting_id != b.meeting_id or
                receipt.state is not CaptureState.SEALED or receipt.revision <= b.start_revision):
            reject("exact_finish_ack_required")
        if require_fresh:
            obs, stale = self._observation(b)
            if stale or (obs.meeting_id, obs.revision, obs.state) != (
                    b.meeting_id, receipt.revision, CaptureState.SEALED):
                reject("current_sealed_observation_required")

    def _checked_seal(self, b, route):
        try:
            context = journal.CaptureContext(b.owner.owner_id, b.device.subject_id)
            view = self._journal.project(context, b.meeting_id)
            manifest = view["sealed_manifest"]
            selection = {"mode": "selected_agent", "destination_id": route.destination_config_id,
                         "scopes": ["report"]}
            if (view["status"] != "SEALED" or not manifest or
                    manifest["capture_status"] != "SEALED_LOCAL" or manifest["recovered"] or
                    manifest["discarded_media_ids"] or not manifest["break_duration_complete"] or
                    manifest["sharing"] != selection or manifest["consent_ref"] != view["consent_ref"] or
                    (manifest["tenant_id"], manifest["meeting_id"], manifest["capture_source_id"]) !=
                    (context.tenant_id, b.meeting_id, context.capture_source_id) or
                    journal.digest(manifest) != view["sealed_digest"]):
                reject("canonical_seal_or_selection_mismatch")
            selection_receipt = self._auto_selections.get((b.owner.owner_id, b.meeting_id))
            if selection_receipt is None or selection_receipt.consent_id != route.consent_id:
                reject("preseal_consent_receipt_required")
            selected_events = [event for event in manifest["events"] if event["event_id"] == selection_receipt.event_id]
            if (len(selected_events) != 1 or selected_events[0]["sequence"] != selection_receipt.revision or
                    selected_events[0]["type"] != "sharing_selected" or
                    selected_events[0]["payload"] != selection or
                    journal.digest(selected_events[0]) != selection_receipt.event_digest or
                    selection_receipt.revision >= manifest["sealed_revision"]):
                reject("preseal_receipt_not_in_seal")
            return context, view, manifest
        except HandoffRejected:
            raise
        except Exception:
            reject("canonical_seal_unavailable")

    @staticmethod
    def _verify_item_ids(manifest, item_ids):
        if type(item_ids) is not tuple or not item_ids:
            reject("explicit_processing_items_required")
        try:
            for item in item_ids:
                journal.uid(item)
            if tuple(sorted(set(item_ids))) != item_ids:
                reject("invalid_processing_items")
            all_ids = [row[key] for collection, key in (("segments", "media_id"),
                       ("photos", "media_id"), ("notes", "item_id")) for row in manifest[collection]]
            if len(set(all_ids)) != len(all_ids) or not set(item_ids) <= set(all_ids):
                reject("processing_items_outside_seal")
        except HandoffRejected:
            raise
        except Exception:
            reject("invalid_processing_items")

    def authorize_auto_seal(self, owner: Actor, meeting_id: str, *, finish_command_id: str,
                            processing_item_ids: tuple[str, ...], processing_selection_confirmed: bool):
        """Append one exact journal transfer event after current route/finish gates.

        Processing-item IDs are explicit owner-approved inputs independent of
        the report-only recipient scope. A transfer event alone is not authority.
        No new journal event if an exact in-memory plan already exists.
        """
        if not isinstance(owner, Actor) or owner.role is not Role.OWNER:
            reject("owner_required")
        if processing_selection_confirmed is not True:
            reject("explicit_processing_selection_required")
        try:
            journal.uid(meeting_id)
        except journal.JournalError:
            reject("canonical_identity_required")
        with self._lock:
            route, b = self._checked_route(owner, meeting_id)
            key = (owner.owner_id, meeting_id)
            existing = self._plans.get(key)
            if existing is not None:
                if (existing.finish_command_id, existing.grant.item_ids) != (finish_command_id, processing_item_ids):
                    reject("processing_plan_frozen")
                self._verify_live_plan(existing)
                return existing
            self._check_finish(b, finish_command_id, require_fresh=True)
            context, view, manifest = self._checked_seal(b, route)
            if view["transfer_state"] != "local_only" or view["delivery_selection"] is not None:
                # A previous transfer might have committed before an uncertain
                # cross-store failure. Do not reconstruct a new plan silently.
                reject("journal_transfer_requires_reconciliation")
            self._verify_item_ids(manifest, processing_item_ids)
            try:
                grant = ProcessingGrant(context.tenant_id, meeting_id, context.capture_source_id,
                                        manifest["sealed_revision"], view["sealed_digest"],
                                        view["transfer_generation"] + 1, route.destination_config_id,
                                        ("report",), processing_item_ids)
            except Exception:
                reject("invalid_processing_grant")
            # Explicit route consent predates seal (enforced by routing store);
            # canonical capture journal independently fixed matching selection
            # before seal. Recheck route immediately before append.
            again, _ = self._checked_route(owner, meeting_id)
            if again != route:
                reject("route_changed")
            event = {
                "schema_version": 1, "tenant_id": context.tenant_id, "meeting_id": meeting_id,
                "event_id": str(uuid4()), "sequence": view["revision"] + 1,
                "expected_revision": view["revision"], "type": "transfer_authorized",
                "capture_source_id": context.capture_source_id, "clock_epoch": view["clock_epoch"],
                "monotonic_start_ms": 0, "monotonic_end_ms": 0,
                "display_utc": datetime.now(timezone.utc).isoformat(),
                "consent_ref": view["consent_ref"], "payload": {
                    "sealed_revision": grant.sealed_revision, "manifest_digest": grant.sealed_digest,
                    "destination_id": grant.destination_id, "scopes": list(grant.scopes), "approved": True,
                },
            }
            try:
                self._journal.append(context, event, view["revision"], str(uuid4()))
            except Exception:
                reject("journal_transfer_commit_failed")
            plan = HandoffPlan(str(uuid4()), owner.owner_id, b.device.subject_id, b.agent.subject_id,
                               b.command_id, finish_command_id, route.consent_id, grant)
            self._plans[key] = plan
            try:
                self._verify_live_plan(plan)
            except HandoffRejected:
                # Journal may already hold authorization, but never release a
                # plan/candidate on mismatched current route/authority.
                self._plans.pop(key, None)
                raise
            return plan

    def _verify_live_plan(self, plan):
        with self._lock:
            key = (plan.owner_id, plan.grant.meeting_id)
            if self._plans.get(key) != plan:
                reject("unknown_or_replaced_plan")
            owner = Actor(Role.OWNER, plan.owner_id, plan.owner_id)
            route, b = self._checked_route(owner, plan.grant.meeting_id)
            if ((b.device.subject_id, b.agent.subject_id, b.command_id, route.consent_id,
                 route.destination_config_id) != (plan.device_id, plan.agent_principal_id, plan.start_command_id,
                                                 plan.consent_id, plan.grant.destination_id)):
                reject("frozen_route_changed")
            self._check_finish(b, plan.finish_command_id, require_fresh=False)
            _, view, manifest = self._checked_seal(b, route)
            delivery = view["delivery_selection"]
            if (view["transfer_state"] != "authorized" or view["transfer_generation"] != plan.grant.transfer_generation or
                    view["sealed_digest"] != plan.grant.sealed_digest or
                    manifest["sealed_revision"] != plan.grant.sealed_revision or not delivery or
                    delivery["selection"] != "preseal" or delivery["sealed_revision"] != plan.grant.sealed_revision or
                    delivery["manifest_digest"] != plan.grant.sealed_digest or
                    delivery["destination_id"] != plan.grant.destination_id or tuple(delivery["scopes"]) != plan.grant.scopes):
                reject("journal_grant_changed")
            self._verify_item_ids(manifest, plan.grant.item_ids)

    def _current_grant(self, plan):
        try:
            self._verify_live_plan(plan)
            return plan.grant
        except HandoffRejected:
            return None

    def prepare_private_candidate(self, plan: HandoffPlan, *, media_path, speech, ocr, summarize):
        """Run the existing sealed worker using live cross-store rechecks.

        No candidate becomes a report-ready record. The worker may already
        have computed an admitted stage when a later revocation occurs; checks
        prevent further stages/return but cannot recall completed computation.
        Cached candidate bytes remain private to this coordinator and are only
        returned after a new live recheck. Publication and agent egress require
        a separate atomic authority transaction and are not wired here.
        """
        if not isinstance(plan, HandoffPlan) or not isinstance(plan.grant, ProcessingGrant):
            reject("unknown_or_replaced_plan")
        with self._lock:
            try:
                self._verify_live_plan(plan)
            except HandoffRejected:
                self._candidates.pop(plan.plan_id, None)
                raise
            if plan.plan_id in self._candidates:
                return self._candidates[plan.plan_id]
            if plan.plan_id in self._running:
                reject("candidate_preparation_in_progress")
            self._running.add(plan.plan_id)
        try:
            context = journal.CaptureContext(plan.owner_id, plan.device_id)
            boundary = ProcessingBoundary(self._journal, context, lambda: self._current_grant(plan), media_path)
            candidate = prepare_report(boundary, plan.grant, speech=speech, ocr=ocr, summarize=summarize)
            if not isinstance(candidate, PreparedReport) or candidate.grant != plan.grant:
                reject("candidate_identity_mismatch")
            recheck_candidate(boundary, candidate)
            receipt = PrivateCandidate(plan, candidate, sha256(candidate.serialized).hexdigest())
            with self._lock:
                self._verify_live_plan(plan)
                self._candidates[plan.plan_id] = receipt
                return receipt
        except HandoffRejected:
            raise
        except Exception:
            reject("private_candidate_rejected")
        finally:
            with self._lock:
                self._running.discard(plan.plan_id)
