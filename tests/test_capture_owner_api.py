"""Versioned owner UI synthetic contract over the existing ASGI app."""
import test_capture_transport as fixture
from backend.capture_transport import OWNER_PREFIX, PREFIX

class OwnerApiTests(fixture.TransportTests):
    test_full_wire_journey_exact_chunks_and_return=None
    test_partial_then_complete_and_conflicting_retries=None
    test_pending_recovery_not_attested_over_wire=None
    test_recipient_roles_range_and_oversize_denied=None
    test_revoke_and_expiry_fence_every_wire_operation=None

    def owner_req(self,method,path,who="owner",body=None,expected=200,client=None):
        r=self.req(method,OWNER_PREFIX.removeprefix(PREFIX)+path,who,body,expected,client=client)
        if expected==200:
            d=r.json();self.assertEqual(d["contract"],"meetkit-owner-v1")
            self.assertTrue(d["synthetic_only"]);self.assertFalse(d["hosted_identity_verified"])
            self.assertEqual(d["external_delivery"],"disabled")
            for token in self.tokens.values():self.assertNotIn(token,r.text)
            return d

    def test_owner_settings_explicit_configured_default_no_identity_enrolment(self):
        s=self.owner_req("GET","/settings")
        self.assertEqual(s["default_config_id"],self.other_config.config_id)
        self.assertEqual({a["config_id"] for a in s["agents"]},{self.agent_config.config_id,self.other_config.config_id})
        self.assertTrue(all("principal_id" not in a and "capture_manifest" in a["capture_scopes"] for a in s["agents"]))
        p={"config_id":self.agent_config.config_id,"expected_config_id":self.other_config.config_id,"confirmed":True}
        self.owner_req("POST","/settings/default","agent",p,403)
        self.owner_req("POST","/settings/default","foreign_owner",p,403)
        self.owner_req("POST","/settings/default","owner",{**p,"confirmed":False},403)
        self.owner_req("POST","/settings/default","owner",{**p,"principal_id":"new-provider"},422)
        self.assertEqual(self.owner_req("POST","/settings/default",body=p)["default_config_id"],self.agent_config.config_id)
        self.owner_req("POST","/settings/default",body=p,expected=403)
        self.coord.routing.revoke_agent(self.owner,self.agent_config.config_id)
        self.assertIsNone(self.owner_req("GET","/settings")["default_config_id"])

    def test_initiating_route_frozen_distinct_from_default_and_history(self):
        d=self.ready()
        path="/meetings/"+self.mid+"/route"
        route=self.owner_req("GET",path)
        self.assertEqual(route["origin"],"agent")
        self.assertEqual(route["action_label"],"Send back to agent")
        self.assertEqual(route["selected_config_id"],self.agent_config.config_id)
        self.assertTrue(route["selection_frozen"])
        self.owner_req("GET",path,"other",expected=403)
        self.owner_req("GET",path,"foreign_owner",expected=403)
        self.owner_req("POST","/settings/default",body={"config_id":None,
            "expected_config_id":self.other_config.config_id,"confirmed":True})
        self.assertEqual(self.owner_req("GET",path)["selected_config_id"],self.agent_config.config_id)
        p,b=self.claimed(d);body=self.result_body(b)
        self.req("POST",p+"/returns","agent",body)
        hist=self.owner_req("GET","/history")
        self.assertEqual(hist["meetings"][0]["latest_result_revision"],1)
        result_path="/meetings/"+self.mid+"/results/1"
        r=self.owner_req("GET",result_path)["result"]
        self.assertEqual(r["result_id"],body["result_id"])
        self.assertTrue(r["payload"]["review_required"])
        self.owner_req("GET",result_path,"foreign_owner",expected=403)
        self.owner_req("GET",result_path,"agent",expected=403)
        fresh=self.new_coordinator()
        with self.http(fresh) as client:
            self.assertEqual(self.owner_req("GET",result_path,client=client)["result"],r)
        self.push("meeting_deleted",{},80020)
        self.owner_req("GET",path,expected=403)
        self.owner_req("GET",result_path,expected=403)
        self.assertEqual(self.owner_req("GET","/history")["meetings"],[])

    def test_owner_route_suggests_default_without_grant(self):
        self.assemble(agent_origin=False)
        route=self.owner_req("GET","/meetings/"+self.mid+"/route")
        self.assertEqual(route["origin"],"owner")
        self.assertEqual(route["selected_config_id"],self.other_config.config_id)
        self.assertFalse(route["selection_frozen"])
        self.assertEqual(route["transfer_state"],"local_only")
        with self.journal.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM capture_ready_outbox").fetchone()[0],0)
        # Availability is a trusted test observation; owner wire cannot assert it.
        self.routes.set_availability(self.owner,self.other_config.config_id,available=False)
        self.assertEqual(self.owner_req("GET","/meetings/"+self.mid+"/route")["connection"],"unavailable")
