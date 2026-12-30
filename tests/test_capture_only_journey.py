"""Independent cross-component synthetic qualification; no live media/models."""
import hashlib
import io
import json
import secrets
import sqlite3
import tempfile
import unittest
import wave
from pathlib import Path
from uuid import uuid4

from PIL import Image
from fastapi.testclient import TestClient

from backend.agent_routing import setup_routing_schema
from backend.capture_handoff import CaptureHandoffCoordinator, CaptureHandoffRejected, Phase, ReturnKind, ReturnUpdate
from backend.capture_ready import initialize_capture_ready, MAX_CHUNK
from backend.capture_returns import CaptureReturnStore, InsightEntry, InsightsPayload, ReturnRejected, initialize_capture_returns
from backend.control_protocol import Actor, Role
from backend.control_store import DurableControlStore, setup_schema
from backend.control_transport import TestCredential, create_local_test_app
from backend.event_journal import CaptureContext, Journal, initialize_store
from backend.local_retention import LocalRetention, initialize_retention

PREFIX="/local-test/control"
CAPTURE_SCOPES=("capture_audio","capture_manifest","capture_note","capture_photo")


def uid(): return str(uuid4())
def sha(data): return hashlib.sha256(data).hexdigest()


class CaptureOnlyJourneyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.journal_path=self.root/"journal.db";initialize_store(self.journal_path)
        self.journal=Journal(self.journal_path)
        initialize_capture_ready(self.journal);initialize_capture_returns(self.journal);initialize_retention(self.journal,self.root/"managed")
        self.tenant=uid();self.device_id=uid();foreign=uid()
        self.owner=Actor(Role.OWNER,self.tenant,self.tenant)
        self.device=Actor(Role.DEVICE,self.tenant,self.device_id)
        self.agent=Actor(Role.AGENT,self.tenant,"selected-principal")
        self.other=Actor(Role.AGENT,self.tenant,"other-principal")
        self.foreign=Actor(Role.AGENT,foreign,self.agent.subject_id)
        self.foreign_owner=Actor(Role.OWNER,foreign,foreign)
        self.actors={"owner":self.owner,"device":self.device,"agent":self.agent,"other":self.other,"foreign":self.foreign,"foreign_owner":self.foreign_owner}
        self.tokens={name:secrets.token_urlsafe(32) for name in self.actors}
        self.ctx=CaptureContext(self.tenant,self.device_id);self.retention=LocalRetention(self.journal,self.ctx,self.root/"managed")
        self.clock=100.;self.wall=1000.
        self.control_db=sqlite3.connect(self.root/"control.db",check_same_thread=False);setup_schema(self.control_db)
        self.control=DurableControlStore(self.control_db,clock=lambda:self.clock,wall_clock=lambda:self.wall)
        self.app=create_local_test_app(self.control,tuple(TestCredential(actor,self.tokens[name]) for name,actor in self.actors.items()))
        self.client=TestClient(self.app,base_url="http://localhost",client=("127.0.0.1",50000))
        self.route_db=sqlite3.connect(self.root/"routing.db");setup_routing_schema(self.route_db)
        self.media_resolutions=[]
        self.coord=CaptureHandoffCoordinator(self.control,self.route_db,self.journal,media_path=self.resolve_media,clock=lambda:self.clock)
        self.routes=self.coord.routing
        self.agent_config=self.routes.configure_agent(self.owner,principal_id=self.agent.subject_id,display_name="Selected")
        self.other_config=self.routes.configure_agent(self.owner,principal_id=self.other.subject_id,display_name="Other")
        for cfg in (self.agent_config,self.other_config):
            self.routes.set_availability(self.owner,cfg.config_id,available=True)
            self.coord.configure_capture_capability(self.owner,cfg.config_id,scopes=CAPTURE_SCOPES,capability_confirmed=True)
        self.routes.set_default(self.owner,self.other_config.config_id)
        self.request("POST","/devices/register","device")
        offer=self.request("POST","/pairings/offer","owner",{"device_id":self.device_id,"agent_id":self.agent.subject_id})["offer"]
        self.pair=self.request("POST","/pairings/"+offer["offer_id"]+"/accept","device",{"confirmed_agent_id":self.agent.subject_id,"visible_owner_confirmation":True})["grant"]["grant_id"]
        self.new_meeting()
        # Generated fixture audio (80 s silence, > 1 MiB) + two distinct PNGs.
        buf=io.BytesIO()
        with wave.open(buf,"wb") as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(8000);f.writeframes(b"\0\0"*640000)
        self.wav=buf.getvalue();self.assertGreater(len(self.wav),MAX_CHUNK)
        def png(color):
            img=io.BytesIO();Image.new("RGB",(16,16),color).save(img,format="PNG");return img.getvalue()
        self.png=png("blue");self.hidden_png=png("red")

    def tearDown(self):
        self.client.close();self.control_db.close();self.route_db.close();self.tmp.cleanup()

    def new_meeting(self):
        self.mid=uid();self.rev=0;self.epoch=uid();self.consent=uid();self.audio=uid();self.photo=uid();self.note=uid();self.hidden_photo=uid();self.hidden_note=uid();self.slots=[]
        self.selected=tuple(sorted((self.audio,self.photo,self.note)))

    def resolve_media(self,g,iid):
        self.media_resolutions.append(iid)
        return self.retention.resolve_original(g,iid)

    def request(self,method,path,who,body=None):
        response=self.client.request(method,PREFIX+path,headers={"Authorization":"Bearer "+self.tokens[who]},**({} if body is None else {"json":body}))
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.headers["cache-control"],"no-store")
        return response.json()

    def command(self,action,meeting,rev,state,result_rev,visible):
        intent=self.request("POST","/grants/"+self.pair+"/intents","owner",{"request_id":uid(),"action":action,"meeting_id":meeting,"expected_revision":rev})["intent"]
        cmd=self.request("POST","/intents/"+intent["intent_id"]+"/issue","agent")["command"]
        path="/commands/"+cmd["command_id"]
        self.request("POST",path+"/deliver","device")
        self.request("POST",path+"/authorize","device",{"visible_owner_confirmation":visible,"consent_confirmed":visible})
        ack=self.request("POST",path+"/ack","device",{"state":state,"meeting_id":self.mid,"revision":result_rev,"visible_owner_confirmation":visible,"consent_confirmed":visible})["command"]
        self.assertEqual(ack["status"],"ACKNOWLEDGED")
        return cmd["command_id"]

    def event(self,typ,p,t,ref="consent"):
        return {"schema_version":1,"tenant_id":self.tenant,"meeting_id":self.mid,"event_id":uid(),"sequence":self.rev+1,
                "expected_revision":self.rev,"type":typ,"capture_source_id":self.device_id,"clock_epoch":self.epoch,
                "monotonic_start_ms":t,"monotonic_end_ms":t,"display_utc":"2026-01-01T10:00:00+00:00",
                "consent_ref":self.consent if ref=="consent" else ref,"payload":p}

    def push(self,typ,p,t,ref="consent"):
        result=self.journal.append(self.ctx,self.event(typ,p,t,ref),self.rev,uid());self.rev+=1;return result

    def desc(self,iid,data,mime,duration=None):
        result={"media_id":iid,"mime":mime,"size_bytes":len(data),"sha256":sha(data),"validated":True}
        if duration is not None:result["duration_ms"]=duration
        return result

    def put(self,iid,role,data):
        slot=self.retention.reserve(self.mid,iid,role,expected_bytes=len(data),expected_sha=sha(data))
        self.retention.write_synthetic(self.mid,iid,role,data);self.slots.append(slot)

    def assemble(self,*,agent_origin=True,auto_consent=True):
        if agent_origin:
            command=self.command("START_REQUEST",None,0,"RECORDING",1,True)
            route=self.coord.start_agent_route(self.owner,self.device,self.agent,start_command_id=command,capture_confirmed=True)
            self.assertEqual(route.selected_config_id,self.agent_config.config_id)
        else:self.coord.start_owner_route(self.owner,self.device,meeting_id=self.mid,capture_confirmed=True)
        self.push("meeting_created",{"title":"PRIVATE_SYNTHETIC_TITLE"},0,ref=None)
        self.retention.enroll(self.mid)
        self.push("consent_confirmed",{"consent_id":self.consent,"participant_consent_confirmed":True},1)
        if agent_origin and auto_consent:
            event=self.event("sharing_selected",{"mode":"selected_agent","destination_id":self.agent_config.config_id,"scopes":list(CAPTURE_SCOPES)},2)
            self.coord.confirm_auto_capture(self.owner,self.mid,config_id=self.agent_config.config_id,scopes=CAPTURE_SCOPES,sharing_event=event,idempotency_key=uid(),consent_confirmed=True);self.rev+=1
        seg=uid();self.push("segment_opened",{"segment_id":seg,"media_id":self.audio},3)
        self.put(self.audio,"staging",b"synthetic partial bytes")
        self.push("segment_closed",{"segment_id":seg,"media":self.desc(self.audio,self.wav,"audio/wav",80000)},80003)
        self.put(self.audio,"original",self.wav)
        if agent_origin:self.command("PAUSE_REQUEST",self.mid,1,"PAUSED",2,False)
        self.push("capture_paused",{"microphone_released":True},80004)
        for iid,data,t in ((self.photo,self.png,80005),(self.hidden_photo,self.hidden_png,80007)):
            pid=uid();self.push("photo_requested",{"photo_id":pid,"media_id":iid},t)
            self.push("photo_saved",{"photo_id":pid,"media":self.desc(iid,data,"image/png")},t+1)
            self.put(iid,"original",data)
        self.push("note_added",{"item_id":self.note,"text":"Synthetic selected checklist."},80010)
        self.push("note_added",{"item_id":self.hidden_note,"text":"SYNTHETIC_EXCLUDED_NOTE"},80011)
        if agent_origin:self.command("RESUME_REQUEST",self.mid,2,"RECORDING",3,True)
        self.push("capture_resumed",{"foreground_confirmed":True},80012)
        finish=self.command("FINISH_REQUEST",self.mid,3,"SEALED",4,False) if agent_origin else None
        self.push("capture_sealed",{"capture_stopped":True},80013)
        return finish

    def ready(self,*,agent_origin=True):
        finish=self.assemble(agent_origin=agent_origin)
        if agent_origin:
            d=self.coord.prepare_auto_capture(self.owner,self.mid,item_ids=self.selected,owner_approved=True,finish_command_id=finish)
            self.assertEqual(d,self.coord.prepare_auto_capture(self.owner,self.mid,item_ids=self.selected,owner_approved=True,finish_command_id=finish))
        else:d=self.coord.prepare_manual_capture(self.owner,self.mid,config_id=self.other_config.config_id,scopes=CAPTURE_SCOPES,item_ids=self.selected,owner_approved=True)
        self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        self.assertEqual(set(d.__dict__),{"event","correlation_id","meeting_id","sealed_revision"})
        self.assertEqual(d.event,"capture.ready");self.assertEqual(d.meeting_id,self.mid)
        self.assertEqual(self.coord.status(self.owner,d.correlation_id).delivery,"disabled")
        with self.journal.connect() as c:
            row=c.execute("SELECT event_id,event_type,schema_version,state FROM capture_ready_outbox WHERE meeting_id=?",(self.mid,)).fetchone()
            self.assertEqual(tuple(row),(d.correlation_id,"capture.ready",1,"disabled"))
        return d

    def deny(self,code,call):
        with self.assertRaises(CaptureHandoffRejected) as error:call()
        self.assertEqual(error.exception.code,code)

    def claim(self,d,agent):
        hand=self.coord.resolve_doorbell(agent,d.correlation_id,sealed_revision=d.sealed_revision)
        args={"sealed_revision":d.sealed_revision,"sealed_digest":hand.sealed_digest}
        self.deny("capture_ack_required",lambda:self.coord.claim(agent,d.correlation_id,**args))
        self.deny("capture_claim_required",lambda:self.coord.read_manifest(agent,d.correlation_id,**args))
        ack=self.coord.acknowledge(agent,d.correlation_id,**args)
        self.assertEqual(ack,self.coord.acknowledge(agent,d.correlation_id,**args))
        state=self.coord.claim(agent,d.correlation_id,**args)
        self.assertEqual(state,self.coord.claim(agent,d.correlation_id,**args))
        self.assertEqual(state.phase,Phase.CLAIMED)
        return args

    def download(self,d,agent,args):
        raw=self.coord.read_manifest(agent,d.correlation_id,**args);m=json.loads(raw)
        self.assertEqual([x["item_id"] for x in m["items"]],[self.audio,self.photo,self.note])
        for hidden in (self.hidden_note,self.hidden_photo,"PRIVATE_SYNTHETIC_TITLE","SYNTHETIC_EXCLUDED_NOTE"):
            self.assertNotIn(hidden,raw.decode())
        self.deny("capture_artifact_scope_denied",lambda:self.coord.read_media(agent,d.correlation_id,item_id=self.hidden_photo,**args))
        byid={i["item_id"]:i for i in m["items"]}
        # Read first chunk, retry identical range, resume through end.
        for iid,original in ((self.audio,self.wav),(self.photo,self.png)):
            limit=256*1024
            first=self.coord.read_media(agent,d.correlation_id,item_id=iid,offset=0,limit=limit,**args)
            self.assertEqual(first,self.coord.read_media(agent,d.correlation_id,item_id=iid,offset=0,limit=limit,**args))
            chunks=[first];pos=len(first)
            while pos<byid[iid]["size_bytes"]:
                part=self.coord.read_media(agent,d.correlation_id,item_id=iid,offset=pos,limit=limit,**args)
                self.assertTrue(part);chunks.append(part);pos+=len(part)
            joined=b"".join(chunks)
            self.assertEqual(joined,original);self.assertEqual(sha(joined),byid[iid]["sha256"])
        self.assertNotIn(self.hidden_photo,self.media_resolutions)
        return m

    def result(self,kind,seq,items,text):
        payload=InsightsPayload("Synthetic external agent returned insights",(InsightEntry("observation",text,tuple(sorted(items))),))
        return ReturnUpdate(seq,kind,tuple(sorted(items)),uid(),payload.digest,None,payload)

    def submit(self,d,agent,args,update):
        return self.coord.return_update(agent,d.correlation_id,update=update,**args)

    def test_agent_origin_full_artifacts_external_return_followup_and_delete(self):
        d=self.ready()
        for actor in (self.other,self.foreign):
            self.deny("capture_correlation_denied",lambda:self.coord.resolve_doorbell(actor,d.correlation_id,sealed_revision=d.sealed_revision))
        args=self.claim(d,self.agent);self.download(d,self.agent,args)
        partial=self.result(ReturnKind.PARTIAL,1,(self.audio,),"Synthetic partial review")
        first=self.submit(d,self.agent,args,partial);self.assertEqual(first.phase,Phase.PARTIAL)
        self.assertEqual(first,self.submit(d,self.agent,args,partial))
        forged=self.result(ReturnKind.COMPLETE,2,self.selected+(self.hidden_note,),"Excluded evidence")
        self.deny("capture_return_invalid",lambda:self.submit(d,self.agent,args,forged))
        complete=self.result(ReturnKind.COMPLETE,2,self.selected,"Synthetic final observations")
        self.deny("capture_correlation_denied",lambda:self.submit(d,self.other,args,complete))
        self.deny("capture_correlation_denied",lambda:self.submit(d,self.agent,{**args,"sealed_digest":"a"*64},complete))
        last=self.submit(d,self.agent,args,complete);self.assertEqual(last.phase,Phase.COMPLETE)
        self.assertEqual(last,self.submit(d,self.agent,args,complete))
        self.deny("capture_return_conflict",lambda:self.submit(d,self.agent,args,self.result(ReturnKind.COMPLETE,2,self.selected,"Conflicting result")))
        stored=self.coord.owner_results(self.owner,self.mid)
        self.assertEqual([r.result_revision for r in stored],[1,2]);self.assertEqual(stored[-1].payload,complete.payload)
        self.assertEqual(self.coord.history(self.owner)[0].latest_result_revision,2)
        self.assertEqual(self.coord.history(self.foreign_owner),())
        with self.assertRaises(ReturnRejected):self.coord.owner_results(self.foreign_owner,self.mid)
        review={"sealed_revision":d.sealed_revision,"result_revision":2,"result_id":complete.result_id,"result_digest":complete.result_digest}
        self.deny("exact_reviewed_result_required",lambda:self.coord.followup_binding(self.owner,d.correlation_id,followup_confirmed=True,**review))
        self.coord.review_complete(self.owner,d.correlation_id,review_confirmed=True,**review)
        self.deny("exact_reviewed_result_required",lambda:self.coord.followup_binding(self.owner,d.correlation_id,followup_confirmed=True,**{**review,"result_digest":"a"*64}))
        self.routes.set_default(self.owner,self.other_config.config_id)
        follow=self.coord.followup_binding(self.owner,d.correlation_id,followup_confirmed=True,**review)
        self.assertEqual((follow.meeting_id,follow.agent_principal,follow.result_id),(self.mid,self.agent.subject_id,complete.result_id))
        # Local owner history survives re-opening the durable DB, but a cold
        # coordinator's session authority deliberately does not.
        reopened=CaptureReturnStore(Journal(self.journal_path))
        self.assertTrue(reopened.owner_results(self.owner,self.mid)[-1].reviewed)
        cold=CaptureHandoffCoordinator(self.control,self.route_db,Journal(self.journal_path),media_path=self.resolve_media,clock=lambda:self.clock)
        self.deny("capture_correlation_denied",lambda:cold.resolve_doorbell(self.agent,d.correlation_id,sealed_revision=d.sealed_revision))
        self.coord.revoke_capture_consent(self.owner,self.mid);self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        self.deny("capture_handoff_terminal",lambda:self.submit(d,self.agent,args,complete))
        self.assertTrue(all((self.root/"managed"/s.name).exists() for s in self.slots))
        self.assertEqual(len(self.coord.owner_results(self.owner,self.mid)),2)
        self.push("meeting_deleted",{},80020)
        self.deny("canonical_capture_unavailable",lambda:self.coord.status(self.owner,d.correlation_id))
        self.deny("capture_handoff_not_found",lambda:self.coord.status(self.owner,d.correlation_id))
        self.assertEqual(self.coord.history(self.owner),())
        self.assertEqual(self.retention.status(self.mid)["pending"],len(self.slots))
        restarted=LocalRetention(Journal(self.journal_path),self.ctx,self.root/"managed")
        self.assertEqual(restarted.cleanup(self.mid)["confirmed"],len(self.slots))
        self.assertTrue(all(not (self.root/"managed"/s.name).exists() for s in self.slots))
        with self.journal.connect() as c:
            for table in ("capture_return_results","capture_ready_jobs","capture_ready_outbox","local_retention_objects"):
                self.assertEqual(c.execute("SELECT count(*) FROM "+table).fetchone()[0],0)

    def test_owner_manual_route_and_new_meeting_does_not_replace_prior_result(self):
        first=self.ready(agent_origin=False)
        args=self.claim(first,self.other);self.download(first,self.other,args)
        result=self.result(ReturnKind.COMPLETE,1,self.selected,"First local capture return")
        self.submit(first,self.other,args,result);old=self.mid
        self.new_meeting();second=self.ready(agent_origin=False);second_args=self.claim(second,self.other)
        self.deny("capture_return_invalid",lambda:self.submit(second,self.other,second_args,result))
        second_result=self.result(ReturnKind.COMPLETE,1,self.selected,"Second local capture return")
        self.submit(second,self.other,second_args,second_result)
        self.assertEqual(self.coord.owner_results(self.owner,old)[0].payload,result.payload)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid)[0].payload,second_result.payload)
        self.assertEqual({h.meeting_id for h in self.coord.history(self.owner)},{old,self.mid})

    def test_actual_sqlite_return_failure_not_ready_exact_retry(self):
        d=self.ready(agent_origin=False);args=self.claim(d,self.other)
        result=self.result(ReturnKind.COMPLETE,1,self.selected,"Retry fixture")
        with self.journal.connect() as c:
            c.execute("CREATE TRIGGER qualification_fail_result BEFORE INSERT ON capture_return_results BEGIN SELECT RAISE(ABORT,'synthetic fault'); END")
        self.deny("returned_result_persistence_failed",lambda:self.submit(d,self.other,args,result))
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
        self.assertEqual(self.coord.status(self.owner,d.correlation_id).phase,Phase.CLAIMED)
        with self.journal.connect() as c:c.execute("DROP TRIGGER qualification_fail_result")
        self.assertEqual(self.submit(d,self.other,args,result).phase,Phase.COMPLETE)
        self.assertEqual(self.coord.owner_results(self.owner,self.mid)[0].payload,result.payload)

    def test_missing_verified_original_never_exposes_doorbell(self):
        finish=self.assemble(agent_origin=True)
        # File remains tracked but unavailable. Preparation may durably fix
        # transfer consent, but never creates a capture-ready session/outbox.
        original_slot=next(s for s in self.slots if s.media_id==self.audio and s.role=="original")
        (self.root/"managed"/original_slot.name).unlink()
        prepare=lambda:self.coord.prepare_auto_capture(self.owner,self.mid,item_ids=self.selected,owner_approved=True,finish_command_id=finish)
        self.deny("capture_ready_failed_reconcile",prepare)
        with self.journal.connect() as c:
            for table in ("capture_ready_jobs","capture_ready_outbox","capture_return_results"):
                self.assertEqual(c.execute("SELECT count(*) FROM "+table).fetchone()[0],0)
        # Retry cannot silently invent reconciliation or retarget an already
        # approved transfer. This remains an explicitly documented limitation.
        self.deny("capture_transfer_requires_reconciliation",prepare)

    def test_revoke_mid_chunk_prevents_resume_and_return(self):
        d=self.ready();args=self.claim(d,self.agent)
        first=self.coord.read_media(self.agent,d.correlation_id,item_id=self.audio,offset=0,limit=1024,**args)
        self.assertEqual(first,self.wav[:1024])
        self.coord.revoke_capture_consent(self.owner,self.mid);self.rev=self.journal.project(self.ctx,self.mid)["revision"]
        self.deny("capture_handoff_terminal",lambda:self.coord.read_media(self.agent,d.correlation_id,item_id=self.audio,offset=1024,limit=1024,**args))
        self.deny("capture_handoff_terminal",lambda:self.submit(d,self.agent,args,self.result(ReturnKind.COMPLETE,1,self.selected,"Rejected")))
        self.assertEqual(self.coord.owner_results(self.owner,self.mid),())
        self.assertTrue(all((self.root/"managed"/s.name).exists() for s in self.slots))
        self.push("consent_revoked",{},80020)
        self.assertEqual(self.retention.cleanup(self.mid)["state"],"confirmed")


if __name__=="__main__":unittest.main()
