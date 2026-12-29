"""Real FastAPI ASGI TestClient + local SQLite; synthetic identities only."""
import concurrent.futures
import json
import secrets
import sqlite3
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.control_protocol import Actor, Role
from backend.control_store import DurableControlStore, setup_schema
from backend.control_transport import TestCredential as Credential, create_local_test_app


PREFIX = "/local-test/control"


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.tick = 100.0
        self.wall = 1000.0
        self.location = "file:control-http-" + str(uuid4()) + "?mode=memory&cache=shared"
        self.connections = []
        self.conn = self.connection()
        setup_schema(self.conn)
        self.store = self.open_store(self.conn)
        actors = {
            "owner": Actor(Role.OWNER, "owner1", "owner1"),
            "phone": Actor(Role.DEVICE, "owner1", "phone"),
            "agent": Actor(Role.AGENT, "owner1", "agent"),
            "tablet": Actor(Role.DEVICE, "owner1", "tablet"),
            "agent2": Actor(Role.AGENT, "owner1", "agent2"),
            "foreign_owner": Actor(Role.OWNER, "owner2", "owner2"),
            "foreign_phone": Actor(Role.DEVICE, "owner2", "phone"),
            "foreign_agent": Actor(Role.AGENT, "owner2", "agent"),
        }
        self.tokens = {name: secrets.token_urlsafe(32) for name in actors}
        self.credentials = tuple(Credential(actor, self.tokens[key]) for key, actor in actors.items())
        self.app = create_local_test_app(self.store, self.credentials)
        self.client = self._client()
        self.grant = self.pair("owner", "phone", "agent")

    def tearDown(self):
        self.client.close()
        for conn in self.connections:
            conn.close()

    def connection(self):
        conn = sqlite3.connect(self.location, uri=True, check_same_thread=False)
        self.connections.append(conn)
        return conn

    def open_store(self, connection, recover=False):
        return DurableControlStore(connection, recover_existing=recover,
                                   clock=lambda: self.tick, wall_clock=lambda: self.wall)

    def _client(self, app=None, peer="127.0.0.1", base="http://localhost"):
        return TestClient(app or self.app, base_url=base, client=(peer, 50000))

    def request(self, method, path, actor=None, body=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if actor is not None:
            headers = {"Authorization": "Bearer " + self.tokens[actor], **headers}
        data = {} if body is None else {"json": body}
        return self.client.request(method, PREFIX + path, headers=headers, **data, **kwargs)

    def ok(self, method, path, actor, body=None):
        response = self.request(method, path, actor, body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["synthetic_only"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response.json()

    def pair(self, owner, device, agent):
        self.ok("POST", "/devices/register", device)
        actor = {key: cred.actor for key, cred in zip(self.tokens, self.credentials)}
        offer = self.ok("POST", "/pairings/offer", owner, {
            "device_id": actor[device].subject_id, "agent_id": actor[agent].subject_id,
        })["offer"]
        grant = self.ok("POST", "/pairings/" + offer["offer_id"] + "/accept", device, {
            "confirmed_agent_id": actor[agent].subject_id, "visible_owner_confirmation": True,
        })["grant"]
        return grant["grant_id"]

    def intent(self, action="START_REQUEST", meeting=None, rev=0, request_id="request1"):
        return self.ok("POST", "/grants/" + self.grant + "/intents", "owner", {
            "request_id": request_id, "action": action, "meeting_id": meeting, "expected_revision": rev
        })["intent"]

    def issue(self, action="START_REQUEST", meeting=None, rev=0, request_id="request1"):
        i = self.intent(action, meeting, rev, request_id)
        return self.ok("POST", "/intents/" + i["intent_id"] + "/issue", "agent")["command"]

    def status(self, actor="agent"):
        return self.ok("GET", "/grants/" + self.grant + "/capture-status", actor)

    def authorize(self, command, visible=True):
        path = "/commands/" + command["command_id"]
        self.ok("POST", path + "/deliver", "phone")
        return self.ok("POST", path + "/authorize", "phone", {
            "visible_owner_confirmation": visible, "consent_confirmed": visible,
        })["command"]

    def receipt(self, state="RECORDING", meeting="meeting1", rev=1, visible=True):
        return {
            "state": state, "meeting_id": meeting, "revision": rev,
            "visible_owner_confirmation": visible, "consent_confirmed": visible,
        }

    def start(self):
        c = self.issue()
        self.authorize(c)
        receipt = self.receipt()
        ack = self.ok("POST", "/commands/" + c["command_id"] + "/ack", "phone", receipt)["command"]
        return c, receipt, ack

    def restart(self):
        new = self.connection()
        self.store = self.open_store(new, recover=True)
        self.app = create_local_test_app(self.store, self.credentials)
        old_client = self.client
        self.client = self._client()
        return old_client

    def test_full_http_lifecycle_and_actual_state_distinct(self):
        c = self.issue()
        path = "/commands/" + c["command_id"]
        self.assertEqual(c["status"], "REQUESTED")
        self.assertEqual(self.status()["observation"]["state"], "IDLE")
        d = self.ok("POST", path + "/deliver", "phone")["command"]
        self.assertEqual(d["status"], "AWAITING_LOCAL_CONSENT")
        self.assertEqual(self.status()["observation"]["state"], "IDLE")
        p = self.ok("POST", path + "/authorize", "phone", {
            "visible_owner_confirmation": True, "consent_confirmed": True,
        })["command"]
        self.assertEqual(p["status"], "AUTHORIZED")
        self.assertEqual(self.status()["observation"]["state"], "IDLE")
        self.ok("POST", path + "/ack", "phone", self.receipt())
        self.assertEqual(self.status()["observation"]["state"], "RECORDING")
        for action, state, rev in (
            ("PAUSE_REQUEST", "PAUSED", 2), ("RESUME_REQUEST", "RECORDING", 3),
            ("FINISH_REQUEST", "SEALED", 4),
        ):
            c = self.issue(action, "meeting1", rev-1, str(rev))
            visible = action == "RESUME_REQUEST"
            self.authorize(c, visible)
            ack = self.ok("POST", "/commands/" + c["command_id"] + "/ack", "phone",
                          self.receipt(state, "meeting1", rev, visible))["command"]
            self.assertEqual(ack["status"], "ACKNOWLEDGED")
            self.assertEqual(self.status()["observation"]["state"], state)
            self.assertEqual(self.status()["observation"]["revision"], rev)

    def test_auth_tokens_roles_and_body_identity_not_authority(self):
        grant_path = "/grants/" + self.grant + "/capture-status"
        for headers in ({}, {"Authorization": "Basic bad"}, {"Authorization": "Bearer " + secrets.token_urlsafe(32)}):
            response = self.request("GET", grant_path, headers=headers)
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.headers["www-authenticate"], "Bearer")
        duplicate = self.client.get(PREFIX + grant_path, headers=[
            ("Authorization", "Bearer " + self.tokens["agent"]),
            ("Authorization", "Bearer " + self.tokens["foreign_agent"]),
        ])
        self.assertEqual(duplicate.status_code, 401)
        intent_path = "/grants/" + self.grant + "/intents"
        valid = {"request_id": "x", "action": "START_REQUEST", "meeting_id": None, "expected_revision": 0}
        self.assertEqual(self.request("POST", intent_path, "agent", valid).status_code, 403)
        self.assertEqual(self.request("POST", intent_path, "phone", valid).status_code, 403)
        spoof = self.request("POST", intent_path, "owner", {**valid, "owner_id": "owner2"})
        self.assertEqual(spoof.status_code, 422)
        self.assertNotIn("owner2", spoof.text)
        self.assertEqual(self.request("POST", "/devices/register", "owner").status_code, 403)

    def test_pairing_cross_tenant_and_visible_confirmation(self):
        self.ok("POST", "/devices/register", "tablet")
        offer = self.ok("POST", "/pairings/offer", "owner", {
            "device_id": "tablet", "agent_id": "agent2",
        })["offer"]
        path = "/pairings/" + offer["offer_id"] + "/accept"
        self.assertEqual(self.request("POST", path, "foreign_phone", {
            "confirmed_agent_id": "agent2", "visible_owner_confirmation": True
        }).status_code, 409)
        self.assertEqual(self.request("POST", path, "tablet", {
            "confirmed_agent_id": "agent", "visible_owner_confirmation": True
        }).status_code, 409)
        self.assertEqual(self.request("POST", path, "tablet", {
            "confirmed_agent_id": "agent2", "visible_owner_confirmation": False
        }).status_code, 409)
        self.ok("POST", path, "tablet", {"confirmed_agent_id": "agent2", "visible_owner_confirmation": True})
        self.assertEqual(self.request("POST", path, "tablet", {
            "confirmed_agent_id": "agent2", "visible_owner_confirmation": True
        }).status_code, 409)
        self.assertEqual(self.request("POST", "/pairings/offer", "owner", {
            "device_id": "phone", "agent_id": "unknown"
        }).status_code, 409)

    def test_scoped_reads_and_cross_account_same_ids(self):
        foreign_grant = self.pair("foreign_owner", "foreign_phone", "foreign_agent")
        c = self.issue()
        path = "/commands/" + c["command_id"]
        fake_path = "/commands/" + str(uuid4())
        for actor in ("foreign_owner", "foreign_phone", "foreign_agent", "tablet", "agent2"):
            denied = self.request("GET", path, actor)
            nonexistent = self.request("GET", fake_path, actor)
            self.assertEqual((denied.status_code, denied.json()), (nonexistent.status_code, nonexistent.json()))
            self.assertEqual(denied.status_code, 409)
        self.assertEqual(self.request("GET", "/grants/" + foreign_grant + "/capture-status", "agent").status_code, 409)
        for actor in ("foreign_phone", "tablet"):
            self.assertEqual(self.request("POST", path + "/deliver", actor).status_code, 409)
        self.assertEqual(self.request("POST", path + "/deliver", "agent").status_code, 403)

    def test_visible_and_consent_required_strict_and_only_device_ack(self):
        c = self.issue()
        path = "/commands/" + c["command_id"]
        self.ok("POST", path + "/deliver", "phone")
        self.assertEqual(self.request("POST", path + "/authorize", "phone", {"visible_owner_confirmation": 1, "consent_confirmed": True}).status_code, 422)
        for flags in ((False, True), (True, False), (False, False)):
            self.assertEqual(self.request("POST", path + "/authorize", "phone", {
                "visible_owner_confirmation": flags[0], "consent_confirmed": flags[1],
            }).status_code, 409)
        self.assertEqual(self.request("POST", path + "/ack", "phone", self.receipt()).status_code, 409)
        self.ok("POST", path + "/authorize", "phone", {"visible_owner_confirmation": True, "consent_confirmed": True})
        self.assertEqual(self.request("POST", path + "/authorize", "phone", {
            "visible_owner_confirmation": True, "consent_confirmed": True,
        }).status_code, 409)
        for actor in ("owner", "agent"):
            self.assertEqual(self.request("POST", path + "/ack", actor, self.receipt()).status_code, 403)
        bad_ack = self.request("POST", path + "/ack", "phone", self.receipt(visible=False))
        self.assertEqual(bad_ack.status_code, 409)
        self.assertEqual(self.status()["observation"]["state"], "IDLE")
        self.ok("POST", path + "/ack", "phone", self.receipt())

    def test_duplicate_http_issue_and_ack_and_conflicting_receipt(self):
        i = self.intent()
        route = "/intents/" + i["intent_id"] + "/issue"
        first = self.ok("POST", route, "agent")["command"]
        second = self.ok("POST", route, "agent")["command"]
        self.assertEqual(first, second)
        self.authorize(first)
        path = "/commands/" + first["command_id"] + "/ack"
        expected = self.ok("POST", path, "phone", self.receipt())["command"]
        duplicate = self.ok("POST", path, "phone", self.receipt())["command"]
        self.assertEqual(expected, duplicate)
        self.assertEqual(self.request("POST", path, "phone", self.receipt(meeting="other")).status_code, 409)

    def test_http_expiry_uses_monotonic_and_denial_or_cancel_is_terminal(self):
        c = self.issue()
        path = "/commands/" + c["command_id"]
        self.tick += 120
        self.wall -= 1000
        self.assertEqual(self.ok("GET", path, "agent")["command"]["status"], "EXPIRED")
        self.assertEqual(self.request("POST", path + "/deliver", "phone").status_code, 409)
        self.assertEqual(self.status()["observation"]["state"], "IDLE")
        second = self.issue(request_id="denied")
        second_path = "/commands/" + second["command_id"]
        self.ok("POST", second_path + "/deliver", "phone")
        self.assertEqual(self.ok("POST", second_path + "/reject", "phone")["command"]["status"], "REJECTED")
        self.assertEqual(self.request("POST", second_path + "/authorize", "phone", {
            "visible_owner_confirmation": True, "consent_confirmed": True
        }).status_code, 409)
        third = self.issue(request_id="canceled")
        third_path = "/commands/" + third["command_id"]
        self.assertEqual(self.ok("POST", third_path + "/cancel", "owner")["command"]["status"], "CANCELED")
        self.assertEqual(self.status()["observation"]["state"], "IDLE")

    def test_restart_fences_existing_app_and_expires_pending_before_new_intent(self):
        c = self.issue()
        self.authorize(c)
        path = "/commands/" + c["command_id"]
        self.tick = 1.0
        self.wall -= 200
        old = self.restart()
        try:
            self.assertEqual(old.get(PREFIX + path, headers={"Authorization": "Bearer " + self.tokens["agent"]}).status_code, 503)
            command = self.ok("GET", path, "agent")["command"]
            self.assertEqual(command["status"], "EXPIRED")
            self.assertTrue(self.status()["stale"])
            self.assertEqual(self.request("POST", path + "/ack", "phone", self.receipt()).status_code, 409)
            body = {"request_id": "new", "action": "START_REQUEST", "meeting_id": None, "expected_revision": 0}
            self.assertEqual(self.request("POST", "/grants/" + self.grant + "/intents", "owner", body).status_code, 409)
            self.ok("POST", "/devices/observe", "phone", {"state": "IDLE", "meeting_id": None, "revision": 0})
            self.assertFalse(self.status()["stale"])
            self.issue(request_id="new")
        finally:
            old.close()

    def test_restart_preserves_terminal_exact_ack_not_freshness(self):
        c, receipt, original = self.start()
        old = self.restart()
        try:
            result = self.ok("POST", "/commands/" + c["command_id"] + "/ack", "phone", receipt)["command"]
            self.assertEqual(result, original)
            self.assertTrue(self.status()["stale"])
        finally:
            old.close()

    def test_revocation_does_not_block_local_observed_finish(self):
        self.start()
        c = self.issue("FINISH_REQUEST", "meeting1", 1, "finish")
        self.authorize(c, False)
        self.ok("POST", "/grants/" + self.grant + "/revoke", "owner")
        path = "/commands/" + c["command_id"] + "/ack"
        self.assertEqual(self.request("POST", path, "phone", self.receipt("SEALED", "meeting1", 2, False)).status_code, 409)
        self.assertEqual(self.request("GET", "/grants/" + self.grant + "/capture-status", "agent").status_code, 409)
        obs = self.ok("POST", "/devices/observe", "phone", self.receipt("SEALED", "meeting1", 2, False))["observation"]
        self.assertEqual(obs["state"], "SEALED")

    def test_local_peer_host_proxy_and_browser_origin_guard(self):
        path = PREFIX + "/grants/" + self.grant + "/capture-status"
        auth = {"Authorization": "Bearer " + self.tokens["agent"]}
        for peer, base in (("192.0.2.12", "http://localhost"), ("127.0.0.1", "http://example.test")):
            with self._client(peer=peer, base=base) as rejected:
                self.assertEqual(rejected.get(path, headers=auth).status_code, 403)
        for header in ("Origin", "Forwarded", "X-Forwarded-For", "X-Real-IP"):
            self.assertEqual(self.client.get(path, headers={**auth, header: "127.0.0.1"}).status_code, 403)
        with self._client(peer="::1") as allowed:
            self.assertEqual(allowed.get(path, headers={**auth, "Host": "[::1]"}).status_code, 200)
        self.assertEqual(self.client.get(path + "?token=ignored", headers=auth).status_code, 400)
        self.assertEqual(self.client.get("/openapi.json", headers=auth).status_code, 404)

    def test_bounded_body_content_type_and_error_redaction(self):
        auth = {"Authorization": "Bearer " + self.tokens["owner"]}
        p = PREFIX + "/grants/" + self.grant + "/intents"
        overlarge = self.client.post(p, headers={**auth, "Content-Type": "application/json"}, content=b"x"*4097)
        self.assertEqual(overlarge.status_code, 413)
        # No trusted Content-Length: response still limited by actual stream.
        overstream = self.client.post(p, headers={**auth, "Content-Type": "application/json"},
                                      content=iter([b"x"*2048, b"x"*2049]))
        self.assertEqual(overstream.status_code, 413)
        self.assertEqual(self.client.post(p, headers={**auth, "Content-Type": "text/plain"}, content="x").status_code, 415)
        invalid = self.client.post(p, headers={**auth, "Content-Type": "application/json"}, content=b'{"secret-looking":"not-valid"')
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn("secret-looking", invalid.text)
        self.assertNotIn(self.tokens["owner"], invalid.text)
        duplicate = self.client.post(p, headers={**auth, "Content-Type": "application/json"},
                                     content=b'{"request_id":"x","request_id":"y","action":"START_REQUEST","meeting_id":null,"expected_revision":0}')
        self.assertEqual(duplicate.status_code, 422)
        unexpected = self.request("POST", "/devices/register", "phone", {"owner_id": "owner2"})
        self.assertEqual(unexpected.status_code, 400)

    def test_only_public_wire_fields_and_test_tokens_not_persisted(self):
        c, _, ack = self.start()
        self.assertNotIn("_expires_tick", json.dumps(c))
        self.assertNotIn("_observed_tick", json.dumps(self.status()))
        self.assertNotIn("_expires_tick", json.dumps(ack))
        payload = self.conn.execute("SELECT payload FROM meetkit_control_snapshot").fetchone()[0]
        for token in self.tokens.values():
            self.assertNotIn(token, payload)

    def test_admin_configuration_bound_without_schema_changes(self):
        schema_before = self.conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'").fetchall()
        create_local_test_app(self.store, self.credentials)
        self.assertEqual(schema_before, self.conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'").fetchall())
        with self.assertRaises(ValueError):
            create_local_test_app(self.store, ())
        with self.assertRaises(ValueError):
            create_local_test_app(self.store, (Credential(self.credentials[0].actor, "weak"),))
        with self.assertRaises(ValueError):
            create_local_test_app(self.store, (self.credentials[2],))
        with self.assertRaises(ValueError):
            create_local_test_app(self.store, (self.credentials[0], self.credentials[0]))

    def test_http_concurrent_duplicate_ack(self):
        c = self.issue()
        self.authorize(c)
        route = "/commands/" + c["command_id"] + "/ack"
        def ack(_):
            with self._client() as client:
                response = client.post(PREFIX + route, headers={"Authorization": "Bearer " + self.tokens["phone"]},
                                       json=self.receipt())
                return response.status_code, response.json()
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(ack, range(15)))
        self.assertTrue(all(x == results[0] for x in results))
        self.assertEqual(results[0][0], 200)
        self.assertEqual(self.status()["observation"]["revision"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
