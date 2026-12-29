"""Real SQLite in-memory transactions / backup-restore, synthetic actors only."""
import concurrent.futures
import json
from hashlib import sha256
import sqlite3
import unittest
from uuid import uuid4

from backend.control_protocol import (
    Action, Actor, CaptureState, ProtocolError, Receipt, Role, Status,
)
from backend.control_store import DurableControlStore, StoreError, setup_schema


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tick = 100.0
        self.wall = 1000.0
        self.connections = []
        # Distinct connections to shared in-memory database exercise SQLite
        # fencing; backup to another database exercises restore without disk.
        self.location = "file:meetkit-" + str(uuid4()) + "?mode=memory&cache=shared"
        self.conn = self.connection(self.location)
        setup_schema(self.conn)
        self.s = self.open(self.conn)
        self.owner = Actor(Role.OWNER, "owner1", "owner1")
        self.phone = Actor(Role.DEVICE, "owner1", "phone")
        self.agent = Actor(Role.AGENT, "owner1", "agent")
        self.s.register_device(self.phone)
        offer = self.s.offer_pairing(self.owner, "phone", "agent")
        self.grant = self.s.accept_pairing(self.phone, offer.offer_id, confirmed_agent_id="agent",
                                           visible_owner_confirmation=True).grant_id

    def tearDown(self):
        for conn in self.connections:
            conn.close()

    def connection(self, location=":memory:"):
        c = sqlite3.connect(location, uri=True, check_same_thread=False)
        self.connections.append(c)
        return c

    def open(self, c, recover=False):
        return DurableControlStore(c, recover_existing=recover,
                                   clock=lambda: self.tick, wall_clock=lambda: self.wall)

    def restart(self, *, backup=False):
        if backup:
            conn = self.connection()
            self.conn.backup(conn)
        else:
            conn = self.connection(self.location)
        self.conn = conn
        self.s = self.open(conn, recover=True)
        return self.s

    def intent(self, action=Action.START, meeting=None, rev=0, request="request1"):
        return self.s.confirm_owner_intent(self.owner, self.grant, request_id=request,
                                           action=action, meeting_id=meeting, expected_revision=rev)

    def issue(self, action=Action.START, meeting=None, rev=0, request="request1"):
        return self.s.issue(self.agent, self.intent(action, meeting, rev, request).intent_id)

    def authorize(self, command, visible=True):
        self.s.deliver(self.phone, command.command_id)
        return self.s.authorize_execution(self.phone, command.command_id,
                                         visible_owner_confirmation=visible, consent_confirmed=visible)

    def start(self):
        c = self.issue()
        self.authorize(c)
        receipt = Receipt(CaptureState.RECORDING, "meeting1", 1, True, True)
        self.s.acknowledge(self.phone, c.command_id, receipt)
        return c, receipt

    def test_setup_is_explicit_and_recovery_is_explicit(self):
        blank = self.connection()
        with self.assertRaises(StoreError):
            self.open(blank)
        self.assertEqual(blank.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [])
        with self.assertRaises(StoreError):
            self.open(self.connection(self.location))
        # Explicit repeat setup must never silently replace existing state.
        with self.assertRaises(StoreError):
            setup_schema(self.connection(self.location))
        self.assertEqual(self.s.capture_status(self.agent, self.grant)[0].state, CaptureState.IDLE)

    def test_complete_lifecycle_and_persisted_no_ticks_or_actor_credentials(self):
        self.start()
        for action, state, rev in (
            (Action.PAUSE, CaptureState.PAUSED, 2),
            (Action.RESUME, CaptureState.RECORDING, 3),
            (Action.FINISH, CaptureState.SEALED, 4),
        ):
            c = self.issue(action, "meeting1", rev-1, str(rev))
            visible = action is Action.RESUME
            self.authorize(c, visible)
            self.s.acknowledge(self.phone, c.command_id, Receipt(state, "meeting1", rev, visible, visible))
        payload = self.conn.execute("SELECT payload FROM meetkit_control_snapshot").fetchone()[0]
        self.assertNotIn("_expires_tick", payload)
        self.assertNotIn("_observed_tick", payload)
        self.assertNotIn("credential", payload)
        self.assertEqual(json.loads(payload)["observations"][0][1]["state"], "SEALED")

    def test_restart_fences_old_writer_and_cancels_authorized_unacked(self):
        c = self.issue()
        self.authorize(c)
        old = self.s
        self.tick = 0.0  # new monotonic epoch
        self.wall -= 500.0
        self.restart()
        self.assertEqual(self.s.get_command(self.agent, c.command_id).status, Status.EXPIRED)
        with self.assertRaises(ProtocolError):
            self.s.acknowledge(self.phone, c.command_id, Receipt(CaptureState.RECORDING, "meeting1", 1, True, True))
        for op in (
            lambda: old.capture_status(self.agent, self.grant),
            lambda: old.acknowledge(self.phone, c.command_id, Receipt(CaptureState.RECORDING, "meeting1", 1, True, True)),
        ):
            with self.assertRaises(StoreError):
                op()
        obs, stale = self.s.capture_status(self.agent, self.grant)
        self.assertTrue(stale)
        self.assertEqual(obs.state, CaptureState.IDLE)
        with self.assertRaises(ProtocolError):
            self.intent(request="new")
        # Actual authenticated local state may be reconciled; expired command
        # remains expired and cannot retroactively claim success.
        self.s.observe_local(self.phone, state=CaptureState.RECORDING, meeting_id="meeting1", revision=1,
                             visible_owner_confirmation=True, consent_confirmed=True)
        self.assertFalse(self.s.capture_status(self.agent, self.grant)[1])
        self.assertEqual(self.s.get_command(self.agent, c.command_id).status, Status.EXPIRED)
        fresh = self.issue(Action.FINISH, "meeting1", 1, "fresh")
        self.assertEqual(fresh.status, Status.REQUESTED)

    def test_restart_preserves_exact_ack_duplicate_and_rejects_conflict(self):
        c, receipt = self.start()
        self.restart(backup=True)
        result = self.s.acknowledge(self.phone, c.command_id, receipt)
        self.assertEqual(result.status, Status.ACKNOWLEDGED)
        self.assertEqual(result.receipt, receipt)
        self.assertTrue(self.s.capture_status(self.agent, self.grant)[1])
        with self.assertRaises(ProtocolError):
            self.s.acknowledge(self.phone, c.command_id, Receipt(CaptureState.RECORDING, "wrong", 1, True, True))
        # A terminal receipt replay does not refresh device status.
        self.assertTrue(self.s.capture_status(self.agent, self.grant)[1])

    def test_restart_expire_unissued_intents_pair_offers_and_preserve_request_ids(self):
        other = Actor(Role.DEVICE, "owner1", "tablet")
        self.s.register_device(other)
        offer = self.s.offer_pairing(self.owner, "tablet", "agent")
        i = self.intent(request="one")
        self.restart()
        with self.assertRaises(ProtocolError):
            self.s.accept_pairing(other, offer.offer_id, confirmed_agent_id="agent",
                                  visible_owner_confirmation=True)
        with self.assertRaises(ProtocolError):
            self.s.issue(self.agent, i.intent_id)
        self.s.observe_local(self.phone, state=CaptureState.IDLE, meeting_id=None, revision=0)
        reused = self.intent(request="one")
        self.assertEqual(reused.intent_id, i.intent_id)
        with self.assertRaises(ProtocolError):
            self.s.issue(self.agent, reused.intent_id)
        fresh = self.issue(request="two")
        self.assertEqual(fresh.status, Status.REQUESTED)

    def test_restart_revocation_and_local_capture(self):
        self.start()
        self.s.revoke(self.owner, self.grant)
        self.restart()
        with self.assertRaises(ProtocolError):
            self.s.capture_status(self.agent, self.grant)
        result = self.s.observe_local(self.phone, state=CaptureState.SEALED, meeting_id="meeting1", revision=2)
        self.assertEqual(result.state, CaptureState.SEALED)
        offer = self.s.offer_pairing(self.owner, "phone", "agent")
        grant = self.s.accept_pairing(self.phone, offer.offer_id, confirmed_agent_id="agent",
                                     visible_owner_confirmation=True).grant_id
        self.assertNotEqual(grant, self.grant)
        self.assertEqual(self.s.capture_status(self.agent, grant)[0].state, CaptureState.SEALED)

    def test_tenant_isolation_collision_and_restart(self):
        self.start()
        owner2 = Actor(Role.OWNER, "owner2", "owner2")
        phone2 = Actor(Role.DEVICE, "owner2", "phone")
        agent2 = Actor(Role.AGENT, "owner2", "agent")
        self.s.register_device(phone2)
        offer = self.s.offer_pairing(owner2, "phone", "agent")
        grant2 = self.s.accept_pairing(phone2, offer.offer_id, confirmed_agent_id="agent",
                                       visible_owner_confirmation=True).grant_id
        self.restart()
        self.assertEqual(self.s.capture_status(self.agent, self.grant)[0].meeting_id, "meeting1")
        self.assertEqual(self.s.capture_status(agent2, grant2)[0].state, CaptureState.IDLE)
        with self.assertRaises(ProtocolError):
            self.s.capture_status(agent2, self.grant)
        with self.assertRaises(ProtocolError):
            self.s.capture_status(self.agent, grant2)
        with self.assertRaises(ProtocolError):
            self.s.revoke(owner2, self.grant)

    def test_concurrent_duplicate_issue_and_ack_with_single_runtime(self):
        intent = self.intent()
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            commands = list(pool.map(lambda _: self.s.issue(self.agent, intent.intent_id), range(24)))
        self.assertEqual(len({c.command_id for c in commands}), 1)
        c = commands[0]
        self.authorize(c)
        receipt = Receipt(CaptureState.RECORDING, "meeting1", 1, True, True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            acks = list(pool.map(lambda _: self.s.acknowledge(self.phone, c.command_id, receipt), range(24)))
        self.assertTrue(all(a == acks[0] for a in acks))
        self.assertEqual(self.s.capture_status(self.agent, self.grant)[0].revision, 1)
        self.restart()
        self.assertEqual(self.s.get_command(self.agent, c.command_id).receipt, receipt)

    def test_failed_transaction_does_not_publish_and_requires_recovery(self):
        c = self.issue()
        self.authorize(c)
        administrative = self.connection(self.location)
        administrative.execute("""
            CREATE TRIGGER test_abort_write BEFORE UPDATE ON meetkit_control_snapshot
            BEGIN SELECT RAISE(ABORT, 'synthetic write failure'); END
        """)
        administrative.commit()
        receipt = Receipt(CaptureState.RECORDING, "meeting1", 1, True, True)
        with self.assertRaises(StoreError):
            self.s.acknowledge(self.phone, c.command_id, receipt)
        with self.assertRaises(StoreError):
            self.s.capture_status(self.agent, self.grant)
        administrative.execute("DROP TRIGGER test_abort_write")
        administrative.commit()
        self.restart()
        self.assertEqual(self.s.capture_status(self.agent, self.grant)[0].state, CaptureState.IDLE)
        self.assertEqual(self.s.get_command(self.agent, c.command_id).status, Status.EXPIRED)

    def test_corrupted_payload_denied_on_recovery(self):
        administrative = self.connection(self.location)
        administrative.execute("UPDATE meetkit_control_snapshot SET payload='{}'")
        administrative.commit()
        with self.assertRaises(StoreError):
            self.open(self.connection(self.location), recover=True)
        with self.assertRaises(StoreError):
            self.s.capture_status(self.agent, self.grant)

    def test_illegal_in_place_rewrite_even_with_fresh_checksum_fences_writer(self):
        administrative = self.connection(self.location)
        payload = administrative.execute("SELECT payload FROM meetkit_control_snapshot").fetchone()[0]
        modified = payload + " "
        administrative.execute("UPDATE meetkit_control_snapshot SET payload=?, digest=?",
                               (modified, sha256(modified.encode()).hexdigest()))
        administrative.commit()
        with self.assertRaises(StoreError):
            self.s.capture_status(self.agent, self.grant)

    def test_local_observation_persists_across_backup_restore(self):
        self.s.observe_local(self.phone, state=CaptureState.RECORDING, meeting_id="local-1", revision=1,
                             visible_owner_confirmation=True, consent_confirmed=True)
        self.s.observe_local(self.phone, state=CaptureState.PAUSED, meeting_id="local-1", revision=2)
        self.restart(backup=True)
        obs, stale = self.s.capture_status(self.agent, self.grant)
        self.assertTrue(stale)
        self.assertEqual((obs.state, obs.revision), (CaptureState.PAUSED, 2))
        with self.assertRaises(ProtocolError):
            self.intent(Action.RESUME, "local-1", 2, "resume")
        self.s.observe_local(self.phone, state=CaptureState.PAUSED, meeting_id="local-1", revision=2)
        c = self.issue(Action.RESUME, "local-1", 2, "resume")
        self.authorize(c)
        self.s.acknowledge(self.phone, c.command_id, Receipt(CaptureState.RECORDING, "local-1", 3, True, True))
        self.assertEqual(self.s.capture_status(self.agent, self.grant)[0].revision, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
