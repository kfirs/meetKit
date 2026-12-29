"""Synthetic owner/agent routing tests; real SQLite memory, no content or provider."""
import sqlite3
import unittest

from backend.control_protocol import Actor, Role
from backend.agent_routing import (
    AgentRoutingStore, ArtifactKind, ConnectionState, ConsentMode, EvidenceRef,
    InitiatingProof, Origin, RoutingError, ShareScope, setup_routing_schema,
)


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.connections = []
        self.tick = 100.0
        self.proofs = {}
        self.pairings = set()
        self.conn = self.connection()
        setup_routing_schema(self.conn)
        self.r = self.open_store(self.conn)
        self.owner = Actor(Role.OWNER, "owner1", "owner1")
        self.other = Actor(Role.OWNER, "owner2", "owner2")
        self.agent_a = Actor(Role.AGENT, "owner1", "agent-a")
        self.agent_b = Actor(Role.AGENT, "owner1", "agent-b")
        self.foreign_agent = Actor(Role.AGENT, "owner2", "agent-a")
        self.photo = EvidenceRef(ArtifactKind.PHOTO, "photo1")
        self.clip = EvidenceRef(ArtifactKind.AUDIO_CLIP, "clip1")
        self.note = EvidenceRef(ArtifactKind.NOTE, "note1")

    def tearDown(self):
        for conn in self.connections:
            conn.close()

    def connection(self):
        conn = sqlite3.connect(":memory:")
        self.connections.append(conn)
        return conn

    def open_store(self, conn):
        return AgentRoutingStore(
            conn, initiation_lookup=lambda owner, device, request: self.proofs.get((owner, device, request)),
            pairing_current=lambda owner, device, principal, grant: (owner, device, principal, grant) in self.pairings,
            clock=lambda: self.tick,
        )

    def config(self, principal="agent-a", label="Agent A", allowed=(), owner=None, available=True):
        owner = owner or self.owner
        config = self.r.configure_agent(owner, principal_id=principal, display_name=label, allowed_artifacts=allowed)
        if available:
            config = self.r.set_availability(owner, config.config_id, available=True)
        return config

    def owner_start(self, meeting="meet1", config=None, owner=None, confirmed=True):
        return self.r.start_owner(owner or self.owner, device_id="phone", meeting_id=meeting,
                                  capture_confirmed=confirmed, selected_config_id=config)

    def make_proof(self, principal="agent-b", request="request1", meeting="meet1", owner=None, pairing="grant1"):
        owner = owner or self.owner
        proof = InitiatingProof(owner.owner_id, "phone", meeting, request, principal, pairing,
                                self.r.verification_epoch, self.tick+120)
        self.proofs[(owner.owner_id, "phone", request)] = proof
        self.pairings.add((owner.owner_id, "phone", principal, pairing))
        return proof

    def agent_start(self, meeting="meet1", request="request1", owner=None, confirmed=True):
        return self.r.start_agent(owner or self.owner, device_id="phone", meeting_id=meeting,
                                  request_id=request, capture_confirmed=confirmed)

    def seal(self, meeting="meet1", evidence=(), manifest="manifest1", report="report1", owner=None):
        return self.r.record_sealed_result(owner or self.owner, meeting, manifest_id=manifest,
                                           report_id=report, evidence=evidence)

    def auto(self, config, scope=None, meeting="meet1", confirmed=True, owner=None):
        return self.r.consent_auto(owner or self.owner, meeting, config_id=config.config_id,
                                   scope=scope or ShareScope(), consent_confirmed=confirmed)

    def manual(self, config, scope=None, meeting="meet1", confirmed=True,
               manifest="manifest1", report="report1", owner=None):
        return self.r.consent_manual(owner or self.owner, meeting, config_id=config.config_id,
                                     manifest_id=manifest, report_id=report,
                                     scope=scope or ShareScope(), consent_confirmed=confirmed)

    def authorize(self, route, agent=None, scope=None, manifest="manifest1", report="report1"):
        args = dict(consent_id=route.consent_id or "none", manifest_id=manifest,
                    report_id=report, scope=scope or ShareScope())
        if agent is None:
            return self.r.owner_handoff_authorization(self.owner, route.meeting_id, **args)
        return self.r.agent_read_authorization(agent, route.meeting_id, **args)

    def test_explicit_setup_and_local_only_unconfigured(self):
        blank = self.connection()
        with self.assertRaises(RoutingError):
            self.open_store(blank)
        self.assertEqual(blank.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [])
        with self.assertRaises(RoutingError):
            setup_routing_schema(self.conn)
        route = self.owner_start()
        view = self.r.view(self.owner, route.meeting_id)
        self.assertEqual(view.action_label, "Send to agent")
        self.assertEqual(view.connection, ConnectionState.SETUP_REQUIRED)
        self.assertIsNone(route.consent_id)
        self.seal()
        with self.assertRaises(RoutingError):
            self.authorize(route)
        config = self.config()
        # Configuration later does not silently choose a recipient or consent.
        self.r.set_default(self.owner, config.config_id)
        self.assertIsNone(self.r.view(self.owner, "meet1").route.selected_config_id)
        route = self.manual(config)
        self.assertEqual(route.consent_mode, ConsentMode.MANUAL)
        self.assertEqual(self.authorize(route).destination_principal_id, "agent-a")

    def test_default_changed_does_not_retarget_existing_selection_or_consent(self):
        a = self.config()
        b = self.config("agent-b", "Agent B")
        self.r.set_default(self.owner, a.config_id)
        meeting = self.owner_start()
        self.assertEqual(meeting.selected_config_id, a.config_id)
        self.assertIsNone(meeting.consent_id)
        self.r.set_default(self.owner, b.config_id)
        self.assertEqual(self.r.view(self.owner, "meet1").selected_agent.config_id, a.config_id)
        route = self.auto(a)
        self.r.set_default(self.owner, None)
        self.seal()
        self.assertEqual(self.authorize(route).destination_config_id, a.config_id)
        self.assertEqual(self.r.view(self.owner, "meet1").selected_agent.display_name, "Agent A")
        self.assertIsNone(self.owner_start("meet2").selected_config_id)
        self.r.set_default(self.owner, b.config_id)
        self.assertEqual(self.owner_start("meet3").selected_config_id, b.config_id)

    def test_owner_can_explicitly_choose_another_config_before_consent(self):
        a = self.config()
        b = self.config("agent-b", "Agent B")
        self.r.set_default(self.owner, a.config_id)
        self.owner_start()
        selected = self.r.select_agent(self.owner, "meet1", b.config_id)
        self.assertEqual(selected.selected_config_id, b.config_id)
        self.assertIsNone(selected.consent_id)
        route = self.auto(b)
        with self.assertRaises(RoutingError):
            self.r.select_agent(self.owner, "meet1", a.config_id)
        with self.assertRaises(RoutingError):
            self.auto(a)
        self.seal()
        self.assertEqual(self.authorize(route).destination_principal_id, "agent-b")

    def test_agent_origin_return_uses_verified_initiator_not_default_or_display(self):
        a = self.config(label="Same label")
        b = self.config("agent-b", "Same label")
        self.r.set_default(self.owner, a.config_id)
        self.make_proof()
        route = self.agent_start()
        self.assertEqual(route.origin, Origin.AGENT)
        self.assertEqual(route.selected_config_id, b.config_id)
        self.assertEqual(route.initiating_principal_id, "agent-b")
        self.assertIsNone(route.consent_id)
        self.assertEqual(self.r.view(self.owner, "meet1").action_label, "Send back to agent")
        with self.assertRaises(RoutingError):
            self.r.select_agent(self.owner, "meet1", a.config_id)
        with self.assertRaises(RoutingError):
            self.auto(a)
        selected = self.auto(b)
        self.seal()
        self.assertEqual(self.authorize(selected, self.agent_b).destination_principal_id, "agent-b")
        with self.assertRaises(RoutingError):
            self.authorize(selected, self.agent_a)

    def test_agent_origin_manual_return_after_seal(self):
        a = self.config()
        b = self.config("agent-b", "Agent B", (ArtifactKind.PHOTO,))
        self.r.set_default(self.owner, a.config_id)
        self.make_proof()
        initial = self.agent_start()
        self.assertIsNone(initial.consent_id)
        self.seal(evidence=(self.photo,))
        with self.assertRaises(RoutingError):
            self.manual(a)
        route = self.manual(b, ShareScope((self.photo,)))
        self.assertEqual(route.consent_mode, ConsentMode.MANUAL)
        self.assertEqual(self.authorize(route, self.agent_b, ShareScope((self.photo,))).scope.evidence, (self.photo,))

    def test_unverified_expired_wrong_owner_or_unconfigured_initiation_denied(self):
        a = self.config()
        self.r.set_default(self.owner, a.config_id)
        with self.assertRaises(RoutingError):
            self.agent_start()
        self.make_proof()  # verified agent-b, but not yet configured
        with self.assertRaises(RoutingError):
            self.agent_start()
        self.config("agent-b", "Agent B")
        with self.assertRaises(RoutingError):
            self.agent_start(confirmed=False)
        with self.assertRaises(RoutingError):
            self.agent_start(owner=self.other)
        with self.assertRaises(RoutingError):
            self.agent_start(meeting="other-meeting")
        self.tick += 120
        with self.assertRaises(RoutingError):
            self.agent_start()
        # No fallback meeting route created despite configured default.
        with self.assertRaises(RoutingError):
            self.r.view(self.owner, "meet1")

    def test_same_initiation_replay_cannot_retarget_another_meeting(self):
        b = self.config("agent-b", "Agent B")
        self.make_proof()
        first = self.agent_start()
        self.assertEqual(first, self.agent_start())
        self.make_proof(meeting="meet2")  # even a conflicting trusted lookup must fail
        with self.assertRaises(RoutingError):
            self.agent_start(meeting="meet2")
        self.assertEqual(self.r.view(self.owner, "meet1").selected_agent.config_id, b.config_id)
        with self.assertRaises(RoutingError):
            self.owner_start("meet1")

    def test_pairing_loss_blocks_auto_and_manual_without_default_fallback(self):
        a = self.config()
        b = self.config("agent-b", "Agent B")
        self.r.set_default(self.owner, a.config_id)
        proof = self.make_proof()
        self.agent_start()
        auto = self.auto(b)
        self.pairings.remove((proof.owner_id, proof.device_id, proof.principal_id, proof.pairing_id))
        self.seal()
        self.assertEqual(self.r.view(self.owner, "meet1").connection, ConnectionState.PAIRING_UNAVAILABLE)
        with self.assertRaises(RoutingError):
            self.authorize(auto)
        with self.assertRaises(RoutingError):
            self.authorize(auto, self.agent_b)
        with self.assertRaises(RoutingError):
            self.manual(a)

    def test_unconsumed_old_runtime_proof_cannot_start_after_restart(self):
        self.config("agent-b", "Agent B")
        self.make_proof()
        restored = self.connection()
        self.conn.backup(restored)
        self.r = self.open_store(restored)
        # Even when elapsed values appear valid, an old-runtime proof is not.
        with self.assertRaises(RoutingError):
            self.agent_start()
        self.make_proof()
        self.assertEqual(self.agent_start().initiating_principal_id, "agent-b")

    def test_manual_return_after_pairing_loss_is_blocked(self):
        a = self.config()
        b = self.config("agent-b", "Agent B")
        self.r.set_default(self.owner, a.config_id)
        self.make_proof()
        self.agent_start()
        self.pairings.clear()
        self.seal()
        with self.assertRaises(RoutingError):
            self.manual(b)
        with self.assertRaises(RoutingError):
            self.manual(a)
        self.assertEqual(self.r.view(self.owner, "meet1").selected_agent.config_id, b.config_id)
        self.assertIsNone(self.r.view(self.owner, "meet1").route.consent_id)

    def test_start_request_ttl_not_same_as_current_pairing(self):
        b = self.config("agent-b", "Agent B")
        self.make_proof()
        self.agent_start()
        auto = self.auto(b)
        self.tick += 3600  # start request expired, existing pairing remains valid
        self.seal()
        self.assertEqual(self.authorize(auto).destination_config_id, b.config_id)

    def test_revocation_prevents_automatic_delivery_and_reconfiguration_does_not_revive(self):
        a = self.config()
        b = self.config("agent-b", "Agent B")
        self.r.set_default(self.owner, a.config_id)
        self.owner_start()
        route = self.auto(a)
        self.seal()
        self.r.revoke_agent(self.owner, a.config_id)
        self.assertIsNone(self.r.default_config(self.owner))
        self.assertEqual(self.r.view(self.owner, "meet1").connection, ConnectionState.REVOKED)
        with self.assertRaises(RoutingError):
            self.authorize(route)
        new_a = self.config("agent-a", "Agent A")
        self.assertNotEqual(a.config_id, new_a.config_id)
        self.r.set_default(self.owner, b.config_id)
        with self.assertRaises(RoutingError):
            self.authorize(route)
        with self.assertRaises(RoutingError):
            self.manual(new_a)
        self.assertEqual(self.owner_start("new").selected_config_id, b.config_id)

    def test_manual_requires_exact_sealed_report_and_explicit_consent(self):
        a = self.config(allowed=(ArtifactKind.PHOTO,))
        self.owner_start()
        with self.assertRaises(RoutingError):
            self.manual(a)
        self.seal(evidence=(self.photo,))
        with self.assertRaises(RoutingError):
            self.manual(a, manifest="wrong")
        with self.assertRaises(RoutingError):
            self.manual(a, report="wrong")
        with self.assertRaises(RoutingError):
            self.manual(a, confirmed=False)
        route = self.manual(a, ShareScope((self.photo,)))
        duplicate = self.manual(a, ShareScope((self.photo,)))
        self.assertEqual(duplicate.consent_id, route.consent_id)
        with self.assertRaises(RoutingError):
            self.manual(a, ShareScope())
        with self.assertRaises(RoutingError):
            self.authorize(route, manifest="other")
        with self.assertRaises(RoutingError):
            self.authorize(route, report="other")
        with self.assertRaises(RoutingError):
            self.seal(evidence=(self.photo,), report="other")
        self.assertEqual(self.authorize(route, self.agent_a, ShareScope((self.photo,))).manifest_id, "manifest1")

    def test_scope_allows_report_only_or_selected_evidence_never_blanket(self):
        a = self.config(allowed=(ArtifactKind.PHOTO, ArtifactKind.AUDIO_CLIP))
        self.owner_start()
        with self.assertRaises(RoutingError):
            self.auto(a, ShareScope((self.note,)))
        route = self.auto(a, ShareScope((self.photo,)))
        self.seal(evidence=(self.photo, self.clip))
        self.assertEqual(self.authorize(route, self.agent_a).scope, ShareScope())
        self.assertEqual(self.authorize(route, self.agent_a, ShareScope((self.photo,))).scope.evidence, (self.photo,))
        with self.assertRaises(RoutingError):
            self.authorize(route, self.agent_a, ShareScope((self.clip,)))
        with self.assertRaises(RoutingError):
            self.authorize(route, self.agent_a, ShareScope((EvidenceRef(ArtifactKind.PHOTO, "other"),)))

    def test_auto_missing_artifact_stays_blocked_and_no_transfer_before_ready(self):
        a = self.config(allowed=(ArtifactKind.PHOTO,))
        self.owner_start()
        route = self.auto(a, ShareScope((self.photo,)))
        with self.assertRaises(RoutingError):
            self.authorize(route, self.agent_a)
        self.seal()  # fixture did not include selected photo; local report remains possible.
        with self.assertRaises(RoutingError):
            self.authorize(route, self.agent_a)
        with self.assertRaises(RoutingError):
            self.authorize(route, scope=ShareScope((self.photo,)))

    def test_auto_after_sealed_denied_and_revoke_consent_no_retarget(self):
        a = self.config()
        b = self.config("agent-b", "Agent B")
        self.owner_start()
        self.seal()
        with self.assertRaises(RoutingError):
            self.auto(a)
        route = self.manual(a)
        self.r.revoke_consent(self.owner, "meet1")
        self.r.revoke_consent(self.owner, "meet1")
        with self.assertRaises(RoutingError):
            self.authorize(route, self.agent_a)
        with self.assertRaises(RoutingError):
            self.manual(a)
        with self.assertRaises(RoutingError):
            self.manual(b)

    def test_unavailable_agent_local_capture_and_explicit_alternate(self):
        a = self.config(available=False)
        b = self.config("agent-b", "Agent B")
        self.r.set_default(self.owner, a.config_id)
        route = self.owner_start()
        self.assertEqual(self.r.view(self.owner, "meet1").connection, ConnectionState.UNAVAILABLE)
        with self.assertRaises(RoutingError):
            self.auto(a)
        self.seal()
        route = self.manual(b)
        self.assertEqual(self.authorize(route).destination_config_id, b.config_id)
        self.r.set_availability(self.owner, b.config_id, available=False)
        with self.assertRaises(RoutingError):
            self.authorize(route)
        self.r.set_availability(self.owner, b.config_id, available=True)
        self.assertEqual(self.authorize(route).destination_config_id, b.config_id)

    def test_cross_owner_config_default_meeting_grant_isolation(self):
        a = self.config()
        other_a = self.config(owner=self.other)
        with self.assertRaises(RoutingError):
            self.r.set_default(self.other, a.config_id)
        self.r.set_default(self.owner, a.config_id)
        self.r.set_default(self.other, other_a.config_id)
        self.owner_start()
        route = self.auto(a)
        self.seal()
        with self.assertRaises(RoutingError):
            self.authorize(route, self.foreign_agent)
        with self.assertRaises(RoutingError):
            self.manual(a, owner=self.other)
        other_route = self.owner_start(owner=self.other)
        self.assertEqual(other_route.selected_config_id, other_a.config_id)
        self.seal(owner=self.other)
        other_route = self.manual(other_a, owner=self.other)
        with self.assertRaises(RoutingError):
            self.r.agent_read_authorization(self.agent_a, "meet1", consent_id=other_route.consent_id,
                                            manifest_id="manifest1", report_id="report1", scope=ShareScope())
        self.assertEqual(len(self.r.list_agents(self.other)), 1)
        self.assertEqual(self.authorize(route, self.agent_a).destination_config_id, a.config_id)

    def test_settings_and_consent_are_owner_only(self):
        a = self.config()
        for action in (
            lambda: self.r.configure_agent(self.agent_a, principal_id="fake", display_name="Fake"),
            lambda: self.r.set_default(self.agent_a, a.config_id),
            lambda: self.r.set_availability(self.agent_a, a.config_id, available=True),
            lambda: self.r.list_agents(self.agent_a),
            lambda: self.r.revoke_agent(self.agent_a, a.config_id),
            lambda: self.owner_start(owner=self.agent_a),
        ):
            with self.assertRaises(RoutingError):
                action()
        with self.assertRaises(RoutingError):
            self.owner_start(confirmed=False)
        self.owner_start()
        with self.assertRaises(RoutingError):
            self.auto(a, confirmed=False)
        with self.assertRaises(RoutingError):
            self.auto(a, owner=self.agent_a)

    def test_metadata_persisted_without_ticks_or_credentials_and_reopen(self):
        a = self.config()
        b = self.config("agent-b", "Agent B")
        self.r.set_default(self.owner, a.config_id)
        self.make_proof()
        self.agent_start()
        route = self.auto(b)
        self.seal()
        snapshot = "\n".join(self.conn.iterdump())
        self.assertNotIn("request_deadline", snapshot)
        self.assertNotIn("token", snapshot)
        # Restart through an actual SQLite backup to a new in-memory database.
        restored = self.connection()
        self.conn.backup(restored)
        self.r = self.open_store(restored)
        self.tick = 1.0
        self.assertEqual(self.r.default_config(self.owner).config_id, a.config_id)
        self.assertEqual(self.r.view(self.owner, "meet1").route.consent_id, route.consent_id)
        self.assertEqual(self.authorize(route, self.agent_b).destination_config_id, b.config_id)
        self.pairings.clear()
        with self.assertRaises(RoutingError):
            self.authorize(route, self.agent_b)


if __name__ == "__main__":
    unittest.main(verbosity=2)
