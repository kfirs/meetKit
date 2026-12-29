"""Synthetic in-memory protocol tests: no network, hardware or external data."""
import concurrent.futures
import unittest

from backend.control_protocol import (
    Action, Actor, CaptureState, ControlProtocol, ProtocolError, Receipt, Role, Status,
)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.wall = 100.0
        self.p = ControlProtocol(clock=lambda: self.now, wall_clock=lambda: self.wall)
        self.owner = Actor(Role.OWNER, "owner1", "owner1")
        self.device = Actor(Role.DEVICE, "owner1", "phone")
        self.agent = Actor(Role.AGENT, "owner1", "agent")
        self.wrong_agent = Actor(Role.AGENT, "owner1", "intruder")
        self.wrong_device = Actor(Role.DEVICE, "owner1", "phone2")
        self.foreign = Actor(Role.DEVICE, "owner2", "phone")
        self.p.register_device(self.device)
        offer = self.p.offer_pairing(self.owner, "phone", "agent")
        self.grant = self.p.accept_pairing(
            self.device, offer.offer_id, confirmed_agent_id="agent", visible_owner_confirmation=True
        ).grant_id

    def intent(self, action=Action.START, meeting=None, rev=0, request="request1"):
        return self.p.confirm_owner_intent(
            self.owner, self.grant, request_id=request,
            action=action, meeting_id=meeting, expected_revision=rev,
        )

    def issue(self, action=Action.START, meeting=None, rev=0, request="request1"):
        return self.p.issue(self.agent, self.intent(action, meeting, rev, request).intent_id)

    def execute(self, command, state, meeting, rev, visible=False):
        self.p.deliver(self.device, command.command_id)
        self.p.authorize_execution(
            self.device, command.command_id,
            visible_owner_confirmation=visible, consent_confirmed=visible,
        )
        receipt = Receipt(state, meeting, rev, visible, visible)
        return self.p.acknowledge(self.device, command.command_id, receipt)

    def start(self):
        command = self.issue()
        return self.execute(command, CaptureState.RECORDING, "meeting1", 1, True)

    def test_complete_start_pause_resume_finish(self):
        start = self.issue()
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, CaptureState.IDLE)
        delivered = self.p.deliver(self.device, start.command_id)
        self.assertEqual(delivered.status, Status.AWAITING_LOCAL_CONSENT)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, CaptureState.IDLE)
        self.p.authorize_execution(self.device, start.command_id,
                                   visible_owner_confirmation=True, consent_confirmed=True)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, CaptureState.IDLE)
        self.p.acknowledge(self.device, start.command_id, Receipt(CaptureState.RECORDING, "meeting1", 1, True, True))
        for action, state, rev in (
            (Action.PAUSE, CaptureState.PAUSED, 2),
            (Action.RESUME, CaptureState.RECORDING, 3),
            (Action.FINISH, CaptureState.SEALED, 4),
        ):
            command = self.issue(action, "meeting1", rev-1, "request"+str(rev))
            before = self.p.capture_status(self.agent, self.grant)[0]
            self.assertEqual(before.revision, rev-1)
            result = self.execute(command, state, "meeting1", rev, action is Action.RESUME)
            self.assertEqual(result.status, Status.ACKNOWLEDGED)
            self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, state)
            self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].revision, rev)

    def test_cross_owner_agent_device_denial(self):
        intent = self.intent()
        with self.assertRaises(ProtocolError):
            self.p.issue(self.wrong_agent, intent.intent_id)
        c = self.p.issue(self.agent, intent.intent_id)
        for actor in (self.wrong_device, self.foreign):
            with self.assertRaises(ProtocolError):
                self.p.deliver(actor, c.command_id)
        with self.assertRaises(ProtocolError):
            self.p.get_command(self.wrong_agent, c.command_id)
        with self.assertRaises(ProtocolError):
            self.p.capture_status(self.foreign, self.grant)

    def test_agent_cannot_create_owner_intent(self):
        with self.assertRaises(ProtocolError):
            self.p.confirm_owner_intent(self.agent, self.grant, request_id="invented",
                                        action=Action.START, meeting_id=None, expected_revision=0)
        with self.assertRaises(ProtocolError):
            self.p.issue(self.agent, "unverified")

    def test_pairing_requires_visible_confirmation_single_use_and_expiry(self):
        self.p.register_device(self.wrong_device)
        offer = self.p.offer_pairing(self.owner, "phone2", "agent")
        with self.assertRaises(ProtocolError):
            self.p.accept_pairing(self.device, offer.offer_id, confirmed_agent_id="agent", visible_owner_confirmation=True)
        with self.assertRaises(ProtocolError):
            self.p.accept_pairing(self.wrong_device, offer.offer_id, confirmed_agent_id="another", visible_owner_confirmation=True)
        with self.assertRaises(ProtocolError):
            self.p.accept_pairing(self.wrong_device, offer.offer_id, confirmed_agent_id="agent", visible_owner_confirmation=False)
        self.p.accept_pairing(self.wrong_device, offer.offer_id, confirmed_agent_id="agent", visible_owner_confirmation=True)
        with self.assertRaises(ProtocolError):
            self.p.accept_pairing(self.wrong_device, offer.offer_id, confirmed_agent_id="agent", visible_owner_confirmation=True)
        self.p.register_device(Actor(Role.DEVICE, "owner1", "tablet"))
        offer2 = self.p.offer_pairing(self.owner, "tablet", "agent")
        self.now = offer2.expires_at
        with self.assertRaises(ProtocolError):
            self.p.accept_pairing(Actor(Role.DEVICE, "owner1", "tablet"), offer2.offer_id,
                                  confirmed_agent_id="agent", visible_owner_confirmation=True)

    def test_request_and_ack_idempotence_including_conflicting_payload(self):
        i = self.intent()
        self.assertEqual(i, self.intent())
        c = self.p.issue(self.agent, i.intent_id)
        self.assertEqual(c, self.p.issue(self.agent, i.intent_id))
        ack = self.execute(c, CaptureState.RECORDING, "meeting1", 1, True)
        self.assertEqual(ack, self.p.acknowledge(self.device, c.command_id, ack.receipt))
        self.assertEqual(ack, self.p.issue(self.agent, i.intent_id))
        with self.assertRaises(ProtocolError):
            self.p.acknowledge(self.device, c.command_id, Receipt(CaptureState.RECORDING, "meeting2", 1, True, True))
        with self.assertRaises(ProtocolError):
            self.intent(Action.PAUSE, "meeting1", 1)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].meeting_id, "meeting1")

    def test_visible_confirmation_and_consent_required(self):
        c = self.issue()
        self.p.deliver(self.device, c.command_id)
        for visible, consent in ((False, False), (True, False), (False, True)):
            with self.assertRaises(ProtocolError):
                self.p.authorize_execution(self.device, c.command_id,
                                           visible_owner_confirmation=visible, consent_confirmed=consent)
        with self.assertRaises(ProtocolError):
            self.p.acknowledge(self.device, c.command_id, Receipt(CaptureState.RECORDING, "meeting1", 1, True, True))
        self.p.authorize_execution(self.device, c.command_id, visible_owner_confirmation=True, consent_confirmed=True)
        for visible, consent in ((False, True), (True, False)):
            with self.assertRaises(ProtocolError):
                self.p.acknowledge(self.device, c.command_id, Receipt(CaptureState.RECORDING, "meeting1", 1, visible, consent))
        self.p.acknowledge(self.device, c.command_id, Receipt(CaptureState.RECORDING, "meeting1", 1, True, True))
        pause = self.issue(Action.PAUSE, "meeting1", 1, "pause")
        self.execute(pause, CaptureState.PAUSED, "meeting1", 2)
        resume = self.issue(Action.RESUME, "meeting1", 2, "resume")
        self.p.deliver(self.device, resume.command_id)
        with self.assertRaises(ProtocolError):
            self.p.authorize_execution(self.device, resume.command_id)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, CaptureState.PAUSED)

    def test_ttl_expiration_and_unissued_intent(self):
        i = self.intent(request="unissued")
        self.now = i.expires_at
        with self.assertRaises(ProtocolError):
            self.p.issue(self.agent, i.intent_id)
        c = self.issue(request="new")
        self.p.deliver(self.device, c.command_id)
        self.p.authorize_execution(self.device, c.command_id, visible_owner_confirmation=True, consent_confirmed=True)
        self.now += 120
        self.assertEqual(self.p.get_command(self.agent, c.command_id).status, Status.EXPIRED)
        with self.assertRaises(ProtocolError):
            self.p.acknowledge(self.device, c.command_id, Receipt(CaptureState.RECORDING, "meeting1", 1, True, True))
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, CaptureState.IDLE)
        # If a local transition actually happened after transport expiry, report it independently.
        self.p.observe_local(self.device, state=CaptureState.RECORDING, meeting_id="meeting1",
                             revision=1, visible_owner_confirmation=True, consent_confirmed=True)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, CaptureState.RECORDING)
        self.assertEqual(self.p.get_command(self.agent, c.command_id).status, Status.EXPIRED)

    def test_stop_request_has_short_ttl_and_no_false_stop(self):
        self.start()
        c = self.issue(Action.FINISH, "meeting1", 1, "stop")
        self.assertEqual(c.expires_at-c.created_at, 60)
        self.now = c.expires_at
        self.assertEqual(self.p.get_command(self.agent, c.command_id).status, Status.EXPIRED)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, CaptureState.RECORDING)

    def test_exact_state_meeting_and_revision_required(self):
        self.start()
        for action, meeting, rev in (
            (Action.START, None, 1),
            (Action.FINISH, "another", 1),
            (Action.FINISH, "meeting1", 0),
            (Action.RESUME, "meeting1", 1),
        ):
            with self.assertRaises(ProtocolError):
                self.intent(action, meeting, rev, "bad"+action.value+str(rev))
        c = self.issue(Action.PAUSE, "meeting1", 1, "pause")
        self.p.deliver(self.device, c.command_id)
        self.p.authorize_execution(self.device, c.command_id)
        for receipt in (
            Receipt(CaptureState.SEALED, "meeting1", 2, False, False),
            Receipt(CaptureState.PAUSED, "another", 2, False, False),
            Receipt(CaptureState.PAUSED, "meeting1", 3, False, False),
        ):
            with self.assertRaises(ProtocolError):
                self.p.acknowledge(self.device, c.command_id, receipt)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].revision, 1)

    def test_local_change_cancels_pending_and_stale_intent(self):
        c = self.issue()
        other = self.intent(request="other")
        self.p.observe_local(self.device, state=CaptureState.RECORDING, meeting_id="meeting1",
                             revision=1, visible_owner_confirmation=True, consent_confirmed=True)
        self.assertEqual(self.p.get_command(self.agent, c.command_id).status, Status.CANCELED)
        with self.assertRaises(ProtocolError):
            self.p.deliver(self.device, c.command_id)
        with self.assertRaises(ProtocolError):
            self.p.issue(self.agent, other.intent_id)
        stop = self.issue(Action.FINISH, "meeting1", 1, "stop")
        self.p.observe_local(self.device, state=CaptureState.SEALED, meeting_id="meeting1", revision=2)
        self.assertEqual(self.p.get_command(self.agent, stop.command_id).status, Status.CANCELED)
        self.p.observe_local(self.device, state=CaptureState.RECORDING, meeting_id="meeting2",
                             revision=3, visible_owner_confirmation=True, consent_confirmed=True)
        with self.assertRaises(ProtocolError):
            self.p.deliver(self.device, stop.command_id)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].meeting_id, "meeting2")

    def test_revoke_invalidates_control_not_local_capture(self):
        self.start()
        c = self.issue(Action.FINISH, "meeting1", 1, "stop")
        self.p.deliver(self.device, c.command_id)
        self.p.authorize_execution(self.device, c.command_id)
        self.p.revoke(self.owner, self.grant)
        with self.assertRaises(ProtocolError):
            self.p.acknowledge(self.device, c.command_id, Receipt(CaptureState.SEALED, "meeting1", 2, False, False))
        with self.assertRaises(ProtocolError):
            self.p.capture_status(self.agent, self.grant)
        obs = self.p.observe_local(self.device, state=CaptureState.SEALED, meeting_id="meeting1", revision=2)
        self.assertEqual(obs.state, CaptureState.SEALED)
        offer = self.p.offer_pairing(self.owner, "phone", "agent")
        new = self.p.accept_pairing(self.device, offer.offer_id, confirmed_agent_id="agent", visible_owner_confirmation=True)
        self.assertNotEqual(new.grant_id, self.grant)
        with self.assertRaises(ProtocolError):
            self.p.get_command(self.agent, c.command_id)

    def test_stale_status_not_requested_state_and_heartbeat(self):
        self.start()
        self.now += 61
        obs, stale = self.p.capture_status(self.agent, self.grant)
        self.assertTrue(stale)
        self.assertEqual(obs.state, CaptureState.RECORDING)
        self.p.observe_local(self.device, state=CaptureState.RECORDING, meeting_id="meeting1", revision=1)
        self.assertFalse(self.p.capture_status(self.agent, self.grant)[1])

    def test_denial_and_cancellation_are_terminal_no_capture(self):
        c = self.issue()
        self.p.deliver(self.device, c.command_id)
        self.assertEqual(self.p.reject(self.device, c.command_id).status, Status.REJECTED)
        self.assertEqual(self.p.reject(self.device, c.command_id).status, Status.REJECTED)
        with self.assertRaises(ProtocolError):
            self.p.authorize_execution(self.device, c.command_id, visible_owner_confirmation=True, consent_confirmed=True)
        c2 = self.issue(request="second")
        self.assertEqual(self.p.cancel(self.owner, c2.command_id).status, Status.CANCELED)
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].state, CaptureState.IDLE)

    def test_no_reuse_of_meeting_or_interrupted_auto_restart(self):
        self.start()
        self.p.observe_local(self.device, state=CaptureState.INTERRUPTED, meeting_id="meeting1", revision=2)
        with self.assertRaises(ProtocolError):
            self.intent(Action.START, None, 2, "start2")
        self.p.observe_local(self.device, state=CaptureState.SEALED, meeting_id="meeting1", revision=3)
        c = self.issue(Action.START, None, 3, "start3")
        self.p.deliver(self.device, c.command_id)
        self.p.authorize_execution(self.device, c.command_id, visible_owner_confirmation=True, consent_confirmed=True)
        with self.assertRaises(ProtocolError):
            self.p.acknowledge(self.device, c.command_id, Receipt(CaptureState.RECORDING, "meeting1", 4, True, True))

    def test_concurrent_duplicate_issue_and_ack(self):
        i = self.intent()
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            commands = list(pool.map(lambda _: self.p.issue(self.agent, i.intent_id), range(32)))
        self.assertEqual(len({c.command_id for c in commands}), 1)
        c = commands[0]
        self.p.deliver(self.device, c.command_id)
        self.p.authorize_execution(self.device, c.command_id, visible_owner_confirmation=True, consent_confirmed=True)
        receipt = Receipt(CaptureState.RECORDING, "meeting1", 1, True, True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.p.acknowledge(self.device, c.command_id, receipt), range(32)))
        self.assertTrue(all(r == results[0] for r in results))
        self.assertEqual(self.p.capture_status(self.agent, self.grant)[0].revision, 1)

    def test_only_one_pending_command_per_device(self):
        self.issue(request="one")
        i2 = self.intent(request="two")
        with self.assertRaises(ProtocolError):
            self.p.issue(self.agent, i2.intent_id)

    def test_idle_heartbeat_and_execution_permit_not_reissued(self):
        self.now += 61
        self.assertTrue(self.p.capture_status(self.agent, self.grant)[1])
        self.p.observe_local(self.device, state=CaptureState.IDLE, meeting_id=None, revision=0)
        self.assertFalse(self.p.capture_status(self.agent, self.grant)[1])
        c = self.issue()
        self.p.deliver(self.device, c.command_id)
        self.p.authorize_execution(self.device, c.command_id, visible_owner_confirmation=True, consent_confirmed=True)
        with self.assertRaises(ProtocolError):
            self.p.authorize_execution(self.device, c.command_id, visible_owner_confirmation=True, consent_confirmed=True)

    def test_wall_rollback_cannot_extend_pairing_or_unissued_intent(self):
        self.p.register_device(self.wrong_device)
        offer = self.p.offer_pairing(self.owner, "phone2", "agent")
        intent = self.intent(request="not-issued")
        self.assertEqual(offer.expires_at, 220.0)
        self.assertEqual(intent.expires_at, 220.0)
        self.wall -= 1000
        self.now += 120
        with self.assertRaises(ProtocolError):
            self.p.accept_pairing(self.wrong_device, offer.offer_id,
                                  confirmed_agent_id="agent", visible_owner_confirmation=True)
        with self.assertRaises(ProtocolError):
            self.p.issue(self.agent, intent.intent_id)

    def test_wall_discontinuities_do_not_change_command_ttl(self):
        c = self.issue()
        self.assertEqual(c.created_at, 100.0)
        self.assertEqual(c.expires_at, 220.0)
        self.wall += 1000
        self.now += 119
        self.assertEqual(self.p.get_command(self.agent, c.command_id).status, Status.REQUESTED)
        self.p.deliver(self.device, c.command_id)
        self.wall -= 2000
        self.now += 1
        self.assertEqual(self.p.get_command(self.agent, c.command_id).status, Status.EXPIRED)
        with self.assertRaises(ProtocolError):
            self.p.authorize_execution(self.device, c.command_id,
                                       visible_owner_confirmation=True, consent_confirmed=True)

    def test_wall_discontinuities_do_not_change_freshness(self):
        self.start()
        obs, stale = self.p.capture_status(self.agent, self.grant)
        self.assertEqual(obs.observed_at, 100.0)
        self.assertFalse(stale)
        self.wall += 1000
        self.now += 59
        self.assertFalse(self.p.capture_status(self.agent, self.grant)[1])
        self.wall -= 2000
        self.now += 1
        self.assertTrue(self.p.capture_status(self.agent, self.grant)[1])
        updated = self.p.observe_local(self.device, state=CaptureState.RECORDING, meeting_id="meeting1", revision=1)
        self.assertEqual(updated.observed_at, -900.0)
        self.assertFalse(self.p.capture_status(self.agent, self.grant)[1])

    def test_local_no_remote_control_needed(self):
        self.p.revoke(self.owner, self.grant)
        for state, rev, visible in (
            (CaptureState.RECORDING, 1, True),
            (CaptureState.PAUSED, 2, False),
            (CaptureState.RECORDING, 3, True),
            (CaptureState.SEALED, 4, False),
        ):
            self.p.observe_local(self.device, state=state, meeting_id="local-only",
                                 revision=rev, visible_owner_confirmation=visible, consent_confirmed=visible)
        self.assertEqual(self.p.register_device(self.device).state, CaptureState.SEALED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
