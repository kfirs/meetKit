"""TestClient control + real SQLite journal/routing + note-only local report fixture.

Journal uses its exact DDL/append/project with shared-memory SQLite for this
synthetic test. No TCP listener, actual recording, wake or external transport.
"""
import secrets
import sqlite3
import unittest
from hashlib import sha256
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.agent_routing import ArtifactKind, EvidenceRef, ShareScope, setup_routing_schema
from backend.control_protocol import Actor, Role
from backend.control_store import DurableControlStore, setup_schema
from backend.control_transport import TestCredential as Credential, create_local_test_app
from backend.event_journal import CaptureContext, DDL, Journal, _Connection
from backend.handoff_coordinator import HandoffRejected, LocalHandoffCoordinator


PREFIX = "/local-test/control"


def u():
    return str(uuid4())


class SyntheticJournal(Journal):
    """Actual journal algorithms and schema, no disk dependency in fixture."""
    def __init__(self):
        self.location = "file:handoff-journal-" + u() + "?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.location, uri=True)
        self.anchor.executescript(DDL)

    def connect(self):
        c = sqlite3.connect(self.location, uri=True, isolation_level=None, timeout=5)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return _Connection(c)

    def close(self):
        self.anchor.close()


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tick = 100.0
        self.wall = 1000.0
        tenant = u()
        self.owner = Actor(Role.OWNER, tenant, tenant)
        self.agent = Actor(Role.AGENT, tenant, "initiating-agent")
        self.default = Actor(Role.AGENT, tenant, "default-agent")
        self.device = Actor(Role.DEVICE, tenant, u())
        self.wrong_device = Actor(Role.DEVICE, tenant, u())
        foreign = u()
        self.foreign_owner = Actor(Role.OWNER, foreign, foreign)
        self.foreign_agent = Actor(Role.AGENT, foreign, "initiating-agent")
        self.actors = {role: getattr(self, role) for role in
                       ("owner", "agent", "default", "device", "wrong_device", "foreign_owner", "foreign_agent")}
        self.tokens = {name: secrets.token_urlsafe(32) for name in self.actors}
        self.control_conn = sqlite3.connect(":memory:", check_same_thread=False)
        setup_schema(self.control_conn)
        self.control = DurableControlStore(self.control_conn, clock=lambda: self.tick, wall_clock=lambda: self.wall)
        app = create_local_test_app(self.control, tuple(Credential(actor, self.tokens[name])
                                                        for name, actor in self.actors.items()))
        self.client = TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000))
        self.routing_conn = sqlite3.connect(":memory:")
        setup_routing_schema(self.routing_conn)
        self.journal = SyntheticJournal()
        self.coord = LocalHandoffCoordinator(self.control, self.routing_conn, self.journal, clock=lambda: self.tick)
        self.r = self.coord.routing
        self.agent_config = self.r.configure_agent(self.owner, principal_id=self.agent.subject_id, display_name="Actual Agent",
                                                         allowed_artifacts=(ArtifactKind.PHOTO,))
        self.r.set_availability(self.owner, self.agent_config.config_id, available=True)
        self.default_config = self.r.configure_agent(self.owner, principal_id=self.default.subject_id, display_name="Default")
        self.r.set_availability(self.owner, self.default_config.config_id, available=True)
        self.r.set_default(self.owner, self.default_config.config_id)
        self.mid = u()
        self.ctx = CaptureContext(tenant, self.device.subject_id)
        self.epoch, self.consent = u(), u()
        self.rev = 0
        self.note, self.excluded = u(), u()
        self.calls = []
        self.ok("POST", "/devices/register", "device")
        offer = self.ok("POST", "/pairings/offer", "owner", {
            "device_id": self.device.subject_id, "agent_id": self.agent.subject_id,
        })["offer"]
        self.grant = self.ok("POST", "/pairings/" + offer["offer_id"] + "/accept", "device", {
            "confirmed_agent_id": self.agent.subject_id, "visible_owner_confirmation": True,
        })["grant"]["grant_id"]

    def tearDown(self):
        self.client.close()
        self.control_conn.close()
        self.routing_conn.close()
        self.journal.close()

    def ok(self, method, path, actor, body=None):
        kw = {} if body is None else {"json": body}
        response = self.client.request(method, PREFIX + path,
                                       headers={"Authorization": "Bearer " + self.tokens[actor]}, **kw)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def control_command(self, action, meeting, rev, state, resulting_revision, *, visible):
        i = self.ok("POST", "/grants/" + self.grant + "/intents", "owner", {
            "action": action, "meeting_id": meeting, "expected_revision": rev, "request_id": u(),
        })["intent"]
        c = self.ok("POST", "/intents/" + i["intent_id"] + "/issue", "agent")["command"]
        path = "/commands/" + c["command_id"]
        self.ok("POST", path + "/deliver", "device")
        self.ok("POST", path + "/authorize", "device", {
            "visible_owner_confirmation": visible, "consent_confirmed": visible,
        })
        self.ok("POST", path + "/ack", "device", {
            "state": state, "meeting_id": self.mid, "revision": resulting_revision,
            "visible_owner_confirmation": visible, "consent_confirmed": visible,
        })
        return c["command_id"]

    def acknowledge_start(self):
        self.start_id = self.control_command("START_REQUEST", None, 0, "RECORDING", 1, visible=True)
        return self.start_id

    def start_route(self):
        self.acknowledge_start()
        return self.coord.start_agent_route(self.owner, self.device, self.agent,
                                            start_command_id=self.start_id, capture_confirmed=True)

    def event(self, typ, payload, t, *, consent="current"):
        return {
            "schema_version": 1, "tenant_id": self.ctx.tenant_id, "meeting_id": self.mid,
            "event_id": u(), "sequence": self.rev+1, "expected_revision": self.rev,
            "type": typ, "capture_source_id": self.ctx.capture_source_id, "clock_epoch": self.epoch,
            "monotonic_start_ms": t, "monotonic_end_ms": t,
            "display_utc": "2026-01-01T12:00:00+00:00",
            "consent_ref": self.consent if consent == "current" else consent, "payload": payload,
        }

    def push(self, typ, payload, t, *, consent="current"):
        result = self.journal.append(self.ctx, self.event(typ, payload, t, consent=consent), self.rev, u())
        self.rev += 1
        return result

    def capture(self):
        self.push("meeting_created", {"title": "Fictional planning"}, 0, consent=None)
        self.push("consent_confirmed", {"consent_id": self.consent, "participant_consent_confirmed": True}, 1)

    def sharing_event(self, destination=None):
        return self.event("sharing_selected", {
            "mode": "selected_agent", "destination_id": destination or self.agent_config.config_id,
            "scopes": ["report"],
        }, 2)

    def consent_report(self):
        self.sharing = self.sharing_event()
        self.sharing_key = u()
        receipt = self.coord.confirm_auto_report(self.owner, self.mid, sharing_event=self.sharing,
                                                  idempotency_key=self.sharing_key, consent_confirmed=True)
        self.rev += 1
        return receipt

    def finish(self, *, control_finish=True, recovered=False):
        self.push("note_added", {"item_id": self.note, "text": "Review checklist."}, 3)
        self.push("note_added", {"item_id": self.excluded, "text": "EXCLUDED_PRIVATE_FIXTURE"}, 4)
        if recovered:
            self.push("interrupted", {"reason": "process_restart"}, 5)
            self.push("recovery_accepted", {"discarded_media_ids": [], "acknowledge_incomplete": True}, 6)
        if control_finish:
            self.finish_id = self.control_command("FINISH_REQUEST", self.mid, 1, "SEALED", 2, visible=False)
        else:
            self.finish_id = self.start_id
        self.push("capture_sealed", {"capture_stopped": True}, 10)

    def full_capture(self):
        route = self.start_route()
        self.capture()
        consent = self.consent_report()
        self.finish()
        return route, consent

    def plan(self, items=None, confirmed=True):
        plan = self.coord.authorize_auto_seal(self.owner, self.mid, finish_command_id=self.finish_id,
                                                processing_item_ids=items or (self.note,),
                                                processing_selection_confirmed=confirmed)
        self.rev = self.journal.project(self.ctx, self.mid)["revision"]
        return plan

    def report(self, payload):
        self.calls.append("summarize")
        self.assertEqual([x["id"] for x in payload["timeline"]], [self.note])
        self.assertNotIn("EXCLUDED_PRIVATE_FIXTURE", str(payload))
        return {
            "overview": "Synthetic note fixture",
            "decisions": [{"decision": "Review checklist", "evidence": [
                {"item_id": self.note, "source": "note", "quote": "Review checklist."}]}],
            "actions": [], "open_questions": [], "uncertainty": [],
        }

    def forbidden_provider(self, *_):
        self.calls.append("unexpected")
        self.fail("note-only fixture must not request actual media or providers")

    def candidate(self, plan, summarize=None):
        return self.coord.prepare_private_candidate(plan, media_path=self.forbidden_provider,
                                                     speech=self.forbidden_provider, ocr=self.forbidden_provider,
                                                     summarize=summarize or self.report)

    def denied(self, code, fn):
        with self.assertRaises(HandoffRejected) as err:
            fn()
        self.assertEqual(err.exception.code, code)

    def test_http_control_to_actual_journal_to_note_candidate(self):
        route, consent = self.full_capture()
        self.assertEqual(route.initiating_principal_id, self.agent.subject_id)
        self.assertEqual(route.selected_config_id, self.agent_config.config_id)
        self.assertIsNone(route.consent_id)
        plan = self.plan()
        grant = plan.grant
        view = self.journal.project(self.ctx, self.mid)
        self.assertEqual(grant.destination_id, self.agent_config.config_id)
        self.assertEqual(grant.sealed_digest, view["sealed_digest"])
        self.assertEqual(grant.sealed_revision, view["sealed_manifest"]["sealed_revision"])
        self.assertEqual(grant.transfer_generation, view["transfer_generation"])
        self.assertEqual(grant.item_ids, (self.note,))
        self.assertEqual(grant.scopes, ("report",))
        self.assertEqual(plan.consent_id, consent.consent_id)
        candidate = self.candidate(plan)
        self.assertFalse(candidate.publication_ready)
        self.assertEqual(sha256(candidate.prepared.serialized).hexdigest(), candidate.candidate_sha256)
        result = candidate.prepared.read_private()
        self.assertEqual(result["sealed_digest"], grant.sealed_digest)
        self.assertEqual(result["job_key"], grant.job_key)
        self.assertEqual(result["validation_scope"], "structural_only")
        self.assertNotIn("EXCLUDED_PRIVATE_FIXTURE", str(result))
        self.assertIsNone(self.r.view(self.owner, self.mid).route.report_id)
        self.assertEqual(self.calls, ["summarize"])

    def test_duplicate_consent_plan_and_candidate_exact_retry(self):
        self.start_route(); self.capture()
        first = self.consent_report()
        duplicate = self.coord.confirm_auto_report(self.owner, self.mid, sharing_event=self.sharing,
                                                    idempotency_key=self.sharing_key, consent_confirmed=True)
        self.assertEqual(first, duplicate)
        self.assertEqual(self.journal.project(self.ctx, self.mid)["revision"], self.rev)
        self.finish()
        plan = self.plan()
        revision = self.rev
        self.assertEqual(plan, self.plan())
        self.assertEqual(self.journal.project(self.ctx, self.mid)["revision"], revision)
        self.denied("processing_plan_frozen", lambda: self.plan(tuple(sorted((self.note, self.excluded)))))
        result = self.candidate(plan)
        self.assertIs(result, self.candidate(plan))
        self.assertEqual(self.calls, ["summarize"])

    def test_unverified_wrong_agent_device_owner_and_expired_start_denied(self):
        command = self.acknowledge_start()
        for owner, device, agent in (
            (self.owner, self.device, self.default),
            (self.owner, self.wrong_device, self.agent),
            (self.foreign_owner, self.device, self.foreign_agent),
        ):
            with self.assertRaises(HandoffRejected):
                self.coord.start_agent_route(owner, device, agent, start_command_id=command, capture_confirmed=True)
        self.denied("visible_owner_confirmation_required", lambda:
                    self.coord.start_agent_route(self.owner, self.device, self.agent,
                                                 start_command_id=command, capture_confirmed=False))
        self.tick += 120
        self.denied("verified_start_required", lambda:
                    self.coord.start_agent_route(self.owner, self.device, self.agent,
                                                 start_command_id=command, capture_confirmed=True))

    def test_wrong_journal_selection_cannot_target_default(self):
        self.start_route(); self.capture()
        bad = self.sharing_event(self.default_config.config_id)
        self.denied("preseal_selection_mismatch", lambda:
                    self.coord.confirm_auto_report(self.owner, self.mid, sharing_event=bad,
                                                   idempotency_key=u(), consent_confirmed=True))
        self.assertIsNone(self.r.view(self.owner, self.mid).route.consent_id)

    def test_direct_route_consent_without_preseal_receipt_is_not_authority(self):
        self.start_route(); self.capture()
        self.journal.append(self.ctx, self.sharing_event(), self.rev, u()); self.rev += 1
        self.finish()
        # Isolated routing module cannot see journal seal; this direct consent
        # is intentionally not accepted by the coordinator.
        self.r.consent_auto(self.owner, self.mid, config_id=self.agent_config.config_id,
                            scope=ShareScope(), consent_confirmed=True)
        self.denied("preseal_consent_receipt_required", self.plan)
        self.assertEqual(self.journal.project(self.ctx, self.mid)["transfer_state"], "local_only")
        self.denied("current_capture_required_for_auto", lambda:
                    self.coord.confirm_auto_report(self.owner, self.mid, sharing_event=self.sharing_event(),
                                                   idempotency_key=u(), consent_confirmed=True))

    def test_partial_route_consent_commit_is_not_a_plan(self):
        self.start_route(); self.capture()
        event, key = self.sharing_event(), u()
        with patch.object(self.journal, "append", side_effect=RuntimeError("fixture commit failure")):
            self.denied("preseal_consent_commit_failed", lambda:
                        self.coord.confirm_auto_report(self.owner, self.mid, sharing_event=event,
                                                       idempotency_key=key, consent_confirmed=True))
        self.assertIsNotNone(self.r.view(self.owner, self.mid).route.consent_id)
        self.journal.append(self.ctx, event, self.rev, key); self.rev += 1
        self.finish()
        self.denied("preseal_consent_receipt_required", self.plan)

    def test_control_stop_before_journal_seal_blocks_new_auto_consent(self):
        self.start_route(); self.capture()
        self.finish_id = self.control_command("FINISH_REQUEST", self.mid, 1, "SEALED", 2, visible=False)
        self.denied("current_capture_required_for_auto", lambda:
                    self.coord.confirm_auto_report(self.owner, self.mid, sharing_event=self.sharing_event(),
                                                   idempotency_key=u(), consent_confirmed=True))
        self.assertIsNone(self.r.view(self.owner, self.mid).route.consent_id)

    def test_non_report_only_route_cannot_widen_journal_scope(self):
        self.start_route(); self.capture()
        self.r.consent_auto(self.owner, self.mid, config_id=self.agent_config.config_id,
                            scope=ShareScope((EvidenceRef(ArtifactKind.PHOTO, u()),)), consent_confirmed=True)
        self.journal.append(self.ctx, self.sharing_event(), self.rev, u()); self.rev += 1
        self.finish()
        self.denied("report_only_integration", self.plan)
        self.assertEqual(self.journal.project(self.ctx, self.mid)["transfer_state"], "local_only")

    def test_unapproved_selection_and_foreign_item_deny_before_transfer(self):
        self.full_capture()
        self.denied("explicit_processing_selection_required", lambda: self.plan(confirmed=False))
        self.denied("processing_items_outside_seal", lambda: self.plan((u(),)))
        self.assertEqual(self.journal.project(self.ctx, self.mid)["transfer_state"], "local_only")
        self.assertEqual(self.calls, [])

    def test_exact_finish_ack_required(self):
        self.start_route(); self.capture(); self.consent_report(); self.finish(control_finish=False)
        self.denied("exact_finish_ack_required", self.plan)
        self.assertEqual(self.journal.project(self.ctx, self.mid)["transfer_state"], "local_only")

    def test_recovered_seal_never_automatically_transfers(self):
        self.start_route(); self.capture(); self.consent_report(); self.finish(recovered=True)
        self.denied("canonical_seal_or_selection_mismatch", self.plan)
        self.assertEqual(self.journal.project(self.ctx, self.mid)["transfer_state"], "local_only")

    def test_revocation_or_unavailability_before_prepare_never_calls_provider(self):
        self.full_capture()
        plan = self.plan()
        self.r.set_availability(self.owner, self.agent_config.config_id, available=False)
        self.denied("frozen_initiator_unavailable", lambda: self.candidate(plan))
        self.r.set_availability(self.owner, self.agent_config.config_id, available=True)
        self.r.revoke_consent(self.owner, self.mid)
        self.denied("explicit_auto_consent_required", lambda: self.candidate(plan))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.journal.project(self.ctx, self.mid)["transfer_state"], "authorized")

    def test_control_pairing_revocation_blocks_candidate(self):
        self.full_capture()
        plan = self.plan()
        self.ok("POST", "/grants/" + self.grant + "/revoke", "owner")
        self.denied("frozen_initiator_unavailable", lambda: self.candidate(plan))
        self.assertEqual(self.calls, [])

    def test_route_revoked_during_summary_drops_candidate(self):
        self.full_capture()
        plan = self.plan()
        def revoke(payload):
            answer = self.report(payload)
            self.r.revoke_consent(self.owner, self.mid)
            return answer
        self.denied("private_candidate_rejected", lambda: self.candidate(plan, revoke))
        self.denied("explicit_auto_consent_required", lambda: self.candidate(plan))
        self.assertEqual(self.calls, ["summarize"])

    def test_journal_revocation_after_candidate_prevents_cached_return(self):
        self.full_capture()
        plan = self.plan()
        self.candidate(plan)
        self.push("transfer_revoked", {}, 11)
        self.denied("journal_grant_changed", lambda: self.candidate(plan))
        self.assertEqual(self.calls, ["summarize"])

    def test_default_change_never_retargets(self):
        self.full_capture()
        self.r.set_default(self.owner, None)
        self.r.set_default(self.owner, self.default_config.config_id)
        plan = self.plan()
        self.assertEqual(plan.grant.destination_id, self.agent_config.config_id)

    def test_restarted_coordinator_cannot_replay_or_publish_existing_plan(self):
        self.full_capture()
        plan = self.plan()
        restored = sqlite3.connect(":memory:")
        try:
            self.routing_conn.backup(restored)
            new = LocalHandoffCoordinator(self.control, restored, self.journal, clock=lambda: self.tick)
            self.denied("unknown_or_replaced_plan", lambda: new.prepare_private_candidate(
                plan, media_path=self.forbidden_provider, speech=self.forbidden_provider,
                ocr=self.forbidden_provider, summarize=self.report))
            self.denied("frozen_initiator_unavailable", lambda: new.authorize_auto_seal(
                self.owner, self.mid, finish_command_id=self.finish_id, processing_item_ids=(self.note,),
                processing_selection_confirmed=True))
            self.assertEqual(self.calls, [])
        finally:
            restored.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
