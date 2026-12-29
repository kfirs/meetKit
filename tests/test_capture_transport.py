"""Synthetic loopback ASGI protocol qualification; no server, models or real media."""
import json
import sqlite3
from dataclasses import asdict
from fastapi.testclient import TestClient
import test_capture_only_journey as journey
from backend.capture_handoff import Phase, ReturnKind
from backend.capture_recovery import RecoverableCaptureHandoffCoordinator, initialize_capture_recovery
from backend.capture_ready import MAX_CHUNK
from backend.capture_transport import create_local_capture_test_app, PREFIX, MAX_BODY
from backend.control_transport import TestCredential


class TransportTests(journey.CaptureOnlyJourneyTests):
    test_agent_origin_full_artifacts_external_return_followup_and_delete=None
    test_owner_manual_route_and_new_meeting_does_not_replace_prior_result=None
    test_actual_sqlite_return_failure_not_ready_exact_retry=None
    test_missing_verified_original_never_exposes_doorbell=None
    test_revoke_mid_chunk_prevents_resume_and_return=None

    def setUp(self):
        super().setUp()
        initialize_capture_recovery(self.journal)
        self.epoch_clock=journey.uid()
        self.route_db.close()
        self.route_db=sqlite3.connect(self.root/"routing.db",check_same_thread=False)
        self.coord=self.new_coordinator()
        self.routes=self.coord.routing
        for cfg in (self.agent_config,self.other_config):
            self.coord.configure_capture_capability(self.owner,cfg.config_id,scopes=journey.CAPTURE_SCOPES,
                                                     capability_confirmed=True)
        self.credentials=tuple(TestCredential(a,self.tokens[k]) for k,a in self.actors.items() if k!="device")
        self.t=self.http(self.coord)
        self.extra=[]

    def new_coordinator(self):
        return RecoverableCaptureHandoffCoordinator(self.control,self.route_db,self.journal,
             media_path=self.resolve_media,clock=lambda:self.clock,clock_epoch=self.epoch_clock)

    def http(self,coord,enabled=True,peer="127.0.0.1",host="localhost"):
        return TestClient(create_local_capture_test_app(coord,self.credentials,enabled=enabled),
                          base_url="http://"+host,client=(peer,50000))

    def tearDown(self):
        self.t.close()
        for c in self.extra:c.close()
        super().tearDown()

    def req(self,method,path,who="agent",body=None,expected=200,client=None,**kwargs):
        hdr={} if who is None else {"Authorization":"Bearer "+self.tokens[who]}
        hdr.update(kwargs.pop("headers",{}))
        r=(client or self.t).request(method,PREFIX+path,headers=hdr,
              **({} if body is None else {"json":body}),**kwargs)
        self.assertEqual(r.status_code,expected,r.text[:500] if r.status_code!=expected else "")
        self.assertEqual(r.headers["cache-control"],"no-store")
        return r

    def open(self,d,who="agent"):
        p="/events/"+d.correlation_id
        h=self.req("POST",p+"/resolve",who,{"sealed_revision":d.sealed_revision}).json()
        self.assertEqual(h["doorbell"],asdict(d))
        return p,{"sealed_revision":d.sealed_revision,"sealed_digest":h["sealed_digest"]}

    def claimed(self,d,who="agent"):
        p,b=self.open(d,who)
        self.req("POST",p+"/claim",who,b,403)
        self.req("POST",p+"/manifest",who,b,403)
        for _ in range(2):self.req("POST",p+"/ack",who,b)
        for _ in range(2):self.req("POST",p+"/claim",who,b)
        return p,b

    def result_body(self,b,seq=1):
        from backend.capture_returns import InsightsPayload,InsightEntry
        result=InsightsPayload("External synthetic notes",(InsightEntry("observation","Check selected record.",(self.note,)),))
        return {**b,"sequence":seq,"kind":"complete","processed_item_ids":list(self.selected),
                "result_id":journey.uid(),"result_digest":result.digest,"payload":asdict(result)}

    def test_full_wire_journey_exact_chunks_and_return(self):
        d=self.ready()
        p,b=self.claimed(d)
        status=self.req("GET",p,"owner").json()
        self.assertEqual(status["delivery"],"disabled")
        self.assertEqual(status["phase"],Phase.CLAIMED.value)
        self.assertEqual(set(status["doorbell"]),{"event","correlation_id","meeting_id","sealed_revision"})
        m=self.req("POST",p+"/manifest","agent",b)
        self.assertEqual({i["item_id"] for i in m.json()["items"]},set(self.selected))
        self.assertNotIn(b"SYNTHETIC_EXCLUDED_NOTE",m.content)
        raw=b""
        for pos in range(0,len(self.wav),MAX_CHUNK):
            chunk=self.req("POST",p+"/originals/"+self.audio+"/read","agent",{**b,"offset":pos,"limit":MAX_CHUNK})
            self.assertLessEqual(len(chunk.content),MAX_CHUNK)
            raw+=chunk.content
        self.assertEqual(journey.sha(raw),journey.sha(self.wav))
        self.assertEqual(self.req("POST",p+"/originals/"+self.photo+"/read","agent",
            {**b,"offset":0,"limit":MAX_CHUNK}).content,self.png)
        req={**b,"offset":0,"limit":10}
        self.req("POST",p+"/originals/"+self.hidden_photo+"/read","agent",req,403)
        self.req("POST",p+"/originals/"+self.hidden_note+"/read","agent",req,403)
        update=self.result_body(b)
        r=self.req("POST",p+"/returns","agent",update).json()
        self.assertEqual(r["phase"],"complete")
        self.assertNotIn("payload",r["latest_return"])
        self.assertEqual(self.req("POST",p+"/returns","agent",update).json(),r)
        conflict={**update,"result_id":journey.uid()}
        self.req("POST",p+"/returns","agent",conflict,403)
        hist=self.req("GET","/history","owner").json()
        self.assertEqual(hist["meetings"][0]["meeting_id"],self.mid)
        path="/meetings/"+self.mid+"/results/1"
        saved=self.req("GET",path,"owner").json()["result"]
        self.assertEqual(saved["payload"]["summary"],update["payload"]["summary"])
        self.assertTrue(saved["payload"]["review_required"])
        self.assertEqual(saved["payload"]["source"],"external_agent_unverified")
        self.req("GET",path,"agent",expected=403)
        self.req("GET",path,"foreign_owner",expected=403)
        self.req("GET","/history","agent",expected=403)
        self.req("POST",p+"/review","owner",{"sealed_revision":b["sealed_revision"],"result_revision":1,
             "result_id":update["result_id"],"result_digest":update["result_digest"],"review_confirmed":True})
        self.push("meeting_deleted",{},80020)
        self.req("GET",path,"owner",expected=403)
        self.req("GET",p,"owner",expected=403)
        self.assertEqual(self.req("GET","/history","owner").json()["meetings"],[])

    def test_recipient_roles_range_and_oversize_denied(self):
        d=self.ready();p,b=self.open(d)
        for who in ("other","foreign","owner"):
            self.req("POST",p+"/resolve",who,{"sealed_revision":d.sealed_revision},403)
        self.req("POST",p+"/resolve",None,{"sealed_revision":d.sealed_revision},401)
        self.req("POST",p+"/resolve","agent",{"sealed_revision":d.sealed_revision,"agent":"other"},422)
        self.req("POST",p+"/ack","agent",{**b,"sealed_digest":"0"*64},403)
        self.req("POST",p+"/ack","agent",b)
        self.req("POST",p+"/claim","agent",b)
        for bounds in ({"offset":-1,"limit":1},{"offset":0,"limit":MAX_CHUNK+1},{"offset":True,"limit":1}):
            self.req("POST",p+"/originals/"+self.audio+"/read","agent",{**b,**bounds},422)
        foreign=self.result_body(b);foreign["processed_item_ids"]=[self.hidden_note]
        self.req("POST",p+"/returns","other",self.result_body(b),403)
        self.req("POST",p+"/returns","foreign",self.result_body(b),403)
        self.req("POST",p+"/returns","agent",foreign,403)
        self.req("POST",p+"/returns","agent",expected=413,content=b"x"*(MAX_BODY+1),
                 headers={"content-type":"application/json"})
        resp=self.req("POST",p+"/returns","agent",expected=422,content=b'{"payload":"SENSITIVE","payload":"SENSITIVE"}',
                 headers={"content-type":"application/json"})
        self.assertNotIn(b"SENSITIVE",resp.content)
        for peer,host in (("192.0.2.2","localhost"),("127.0.0.1","example.invalid")):
            with self.http(self.coord,peer=peer,host=host) as c:
                self.req("GET",p,"owner",expected=403,client=c)
        self.req("GET",p,"owner",expected=403,headers={"X-Forwarded-For":"127.0.0.1"})
        with self.http(self.coord,enabled=False) as c:
            self.req("GET",p,"owner",expected=404,client=c)

    def test_revoke_and_expiry_fence_every_wire_operation(self):
        d=self.ready();p,b=self.claimed(d)
        self.coord.revoke_capture_consent(self.owner,self.mid)
        for suffix,body in (("/manifest",b),("/originals/"+self.audio+"/read",{**b,"offset":0,"limit":5}),
                            ("/returns",self.result_body(b)),("/claim",b)):
            self.req("POST",p+suffix,"agent",body,403)
        self.new_meeting();d=self.ready(agent_origin=False);p,b=self.open(d,"other")
        self.clock+=901
        self.req("POST",p+"/ack","other",b,403)
        self.assertEqual(self.req("GET",p,"owner").json()["phase"],"timed_out")

    def test_pending_recovery_not_attested_over_wire(self):
        d=self.ready(agent_origin=False);p,b=self.open(d,"other")
        self.req("POST",p+"/ack","other",b)
        # Same journal, fresh coordinator: no route preparation/auth fabricated.
        fresh=self.new_coordinator()
        with self.http(fresh) as c:
            self.req("POST",p+"/claim","other",b,403,client=c)
            self.req("POST",p+"/resolve","other",{"sealed_revision":d.sealed_revision},403,client=c)
            fresh.recover_pending(self.owner,self.device,self.other,d.correlation_id,
                owner_reauthenticated=True,agent_reauthenticated=True,owner_confirmed=True,capability_confirmed=True)
            self.req("POST",p+"/claim","other",b,403,client=c)
            self.req("POST",p+"/ack","other",b,client=c)
            self.req("POST",p+"/claim","other",b,client=c)
            self.req("POST",p+"/manifest","other",b,client=c)
            self.req("POST",p+"/manifest","other",b,403)

    def test_partial_then_complete_and_conflicting_retries(self):
        d=self.ready();p,b=self.claimed(d)
        update=self.result_body(b)
        update["kind"]="partial"
        update["processed_item_ids"]=[self.note]
        ack=self.req("POST",p+"/returns","agent",update).json()
        self.assertEqual(ack["phase"],"partial")
        self.assertEqual(self.req("POST",p+"/returns","agent",update).json(),ack)
        self.req("POST",p+"/returns","agent",self.result_body(b,3),403)
        self.req("POST",p+"/manifest","agent",b)
        done=self.result_body(b,2)
        receipt=self.req("POST",p+"/returns","agent",done).json()
        self.assertEqual(receipt["phase"],"complete")
        self.req("POST",p+"/manifest","agent",b,403)
        for n in (1,2):
            self.req("GET","/meetings/"+self.mid+"/results/"+str(n),"owner")
        self.req("GET","/meetings/"+self.mid+"/results/3","owner",expected=403)
        self.req("POST",p+"/returns","agent",{**done,"payload":{**done["payload"],"summary":"changed content"}},403)
