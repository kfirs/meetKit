"""Actual local ASGI/SQLite handshake + manual agent pull/return, synthetic only."""
import asyncio,concurrent.futures,sqlite3,tempfile,unittest
from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient
from mcp.shared.memory import create_connected_server_and_client_session
from backend.local_enrolled_agent_inbox import LocalEnrolledAgentInbox
from backend.local_selected_transcript_enrollment import (LocalEnrollmentStore,VerifiedAgent,create_local_enrollment_app,PREFIX)
from backend.selected_transcript_transport import (LocalBinding,LocalSelectedTranscriptStore,canonical,digest,PREFIX as TRANSPORT,IDENT)

class Enrollment(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.path=Path(t.name)/'pair.sqlite'
        self.now=1000;self.owner=str(uuid4());self.config=str(uuid4());self.ot='O'*48;self.at='A'*48;self.bt='B'*48
        self.agent='test-provider:one';self.other='test-provider:two'
        self.store=LocalEnrollmentStore.initialize_unpaired(self.path,self.owner,self.ot,
            (VerifiedAgent(self.agent,self.at),VerifiedAgent(self.other,self.bt)),clock=lambda:self.now)
        self.app=self.client()
        self.pair={'owner_id':self.owner,'agent_config_id':self.config,'agent_principal':self.agent}
        self.begin={**self.pair,'duration_seconds':3600}
    def client(self,enabled=True,peer='127.0.0.1'):
        return TestClient(create_local_enrollment_app(self.store,enabled=enabled),base_url='http://localhost',client=(peer,50000))
    def post(self,op,body,token=None,status=200,*,prefix=PREFIX,client=None,headers=None):
        h={'content-type':'application/json','idempotency-key':digest(body)}
        if token is not None:h['authorization']='Bearer '+token
        if headers:h.update(headers)
        r=(client or self.app).post(prefix+'/'+op,content=canonical(body),headers=h)
        self.assertEqual(r.status_code,status)
        self.assertEqual(r.headers.get('cache-control'),'no-store')
        return r.json() if status==200 else None
    def grant(self):
        started=self.post('begin',self.begin,self.ot);return {**self.pair,'enrollment_id':started['enrollment_id']}
    def pair_active(self):
        grant=self.grant();self.post('accept',grant,self.at);return self.post('confirm',grant,self.ot)
    def envelope(self):
        return {**self.pair,'meeting_id':str(uuid4()),'seal_digest':'a'*64,'transcript_version_digest':'b'*64,
                'schema':'meetmekit.selected-transcript-handoff.v1','scope':'transcript_only','language':'he',
                'transcript':'דנה בודקת את הגיבוי.','review_required':True}
    def result(self,receipt):
        d={**{k:receipt[k] for k in IDENT+('request_id',)},'result_id':str(uuid4()),'result_revision':1,
            'summary':'Check the backup.','entries':[{'kind':'action_draft','text':'Review backup status.',
              'transcript_version_digest':receipt['transcript_version_digest']}],'review_required':True}
        return {**d,'result_digest':digest(d)}
    def test_full_explicit_three_step_and_cold_result(self):
        e=self.envelope()
        self.post('prepare',e,self.ot,403,prefix=TRANSPORT)
        started=self.post('begin',self.begin,self.ot);grant={**self.pair,'enrollment_id':started['enrollment_id']}
        self.assertEqual(started['state'],'pending_agent')
        self.assertEqual(self.post('begin',self.begin,self.ot),started)
        self.post('confirm',grant,self.ot,403)
        self.assertEqual(self.post('invitations',{'agent_principal':self.agent},self.at),{'invitations':[started],'more':False})
        self.assertEqual(self.post('invitations',{'agent_principal':self.other},self.bt),{'invitations':[],'more':False})
        accepted=self.post('accept',grant,self.at);self.assertEqual(accepted['state'],'pending_owner')
        self.post('prepare',e,self.ot,403,prefix=TRANSPORT)
        self.store=LocalEnrollmentStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.assertEqual(self.post('status',grant,self.ot),accepted)
        active=self.post('confirm',grant,self.ot);self.assertEqual(active['state'],'active')
        self.assertEqual(self.post('confirm',grant,self.ot),active)
        self.assertEqual(self.post('pairing',self.pair,self.ot,prefix=TRANSPORT),{**self.pair,'state':'active','expires_at':4600})
        self.assertEqual(self.post('agent-available',self.pair,self.at),{'requests':[],'more':False})
        r=self.post('prepare',e,self.ot,prefix=TRANSPORT)
        self.assertEqual(self.post('agent-available',self.pair,self.at),{'requests':[r],'more':False})
        self.assertNotIn('transcript',self.post('agent-available',self.pair,self.at)['requests'][0])
        self.assertEqual(self.post('owner-result-available',r,self.ot),{'request_id':r['request_id'],'state':'pending'})
        self.assertEqual(self.post('resolve',{'request_id':r['request_id']},self.at,prefix=TRANSPORT),e)
        result=self.result(r);self.post('return',result,self.at,prefix=TRANSPORT)
        self.assertEqual(self.post('agent-available',self.pair,self.at),{'requests':[],'more':False})
        self.assertEqual(self.post('owner-result-available',r,self.ot),{'request_id':r['request_id'],'state':'ready','result_digest':result['result_digest']})
        self.store=LocalEnrollmentStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.assertEqual(self.post('result',r,self.ot,prefix=TRANSPORT),result)
        self.assertEqual(self.post('begin',self.begin,self.ot),active)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM bindings').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM requests').fetchone()[0],1)
    def test_selected_result_cancel_lost_response_cold_and_other_recipient_unchanged(self):
        active=self.pair_active()
        e=self.envelope()
        r=self.post('prepare',e,self.ot,prefix=TRANSPORT)
        self.post('resolve',{'request_id':r['request_id']},self.at,prefix=TRANSPORT)
        result=self.result(r);self.post('return',result,self.at,prefix=TRANSPORT)
        other={**self.pair,'agent_config_id':str(uuid4()),'agent_principal':self.other}
        started=self.post('begin',{**other,'duration_seconds':3600},self.ot)
        g={**other,'enrollment_id':started['enrollment_id']}
        self.post('accept',g,self.bt);self.post('confirm',g,self.ot)
        other_e={**e,**other,'meeting_id':str(uuid4())}
        other_r=self.post('prepare',other_e,self.ot,prefix=TRANSPORT)
        self.post('resolve',{'request_id':other_r['request_id']},self.bt,prefix=TRANSPORT)
        other_result=self.result(other_r);self.post('return',other_result,self.bt,prefix=TRANSPORT)
        # Explicit owner metadata cancel, not a new send. Lose the response.
        meta={k:r[k] for k in IDENT+('envelope_digest',)}
        self.post('cancel',meta,self.bt,403,prefix=TRANSPORT)
        self.post('cancel',meta,self.ot,prefix=TRANSPORT)
        self.store=LocalEnrollmentStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.assertEqual(self.post('reconcile',meta,self.ot,prefix=TRANSPORT),{'state':'canceled'})
        self.assertEqual(self.post('cancel',meta,self.ot,prefix=TRANSPORT),{'state':'canceled'})
        self.post('cancel',{**meta,'envelope_digest':'c'*64},self.ot,403,prefix=TRANSPORT)
        self.post('result',r,self.ot,403,prefix=TRANSPORT)
        self.post('return',result,self.at,403,prefix=TRANSPORT)
        self.post('prepare',e,self.ot,403,prefix=TRANSPORT)
        self.post('resolve',{'request_id':r['request_id']},self.at,403,prefix=TRANSPORT)
        self.assertEqual(self.post('result',other_r,self.ot,prefix=TRANSPORT),other_result)
        self.assertEqual(self.post('pairing',self.pair,self.ot,prefix=TRANSPORT)['state'],'active')
        self.assertEqual(self.post('status',{**self.pair,'enrollment_id':active['enrollment_id']},self.ot)['state'],'active')
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT envelope,result,revoked FROM requests WHERE id=?',(r['request_id'],)).fetchone(),(None,None,1))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM requests').fetchone()[0],2)

    def test_role_scope_and_conflict(self):
        for t in (self.at,self.bt,'X'*48):self.post('begin',self.begin,t,403)
        self.post('begin',self.begin,None,401);g=self.grant()
        self.post('begin',{**self.begin,'duration_seconds':3599},self.ot,403)
        self.post('begin',{**self.begin,'agent_principal':self.other},self.ot,403)
        self.post('begin',{**self.begin,'agent_config_id':str(uuid4())},self.ot,403)
        self.post('begin',{**self.begin,'agent_principal':'unverified'},self.ot,403)
        for t in (self.ot,self.bt,'X'*48):self.post('accept',g,t,403)
        for k,v in (('owner_id',str(uuid4())),('agent_config_id',str(uuid4())),('agent_principal',self.other),('enrollment_id',str(uuid4()))):
            self.post('accept',{**g,k:v},self.at,403)
        self.post('invitations',{'agent_principal':self.agent},self.bt,403)
        self.post('status',g,self.at,403);self.post('confirm',g,self.at,403);self.post('cancel',g,self.at,403)
        self.post('accept',g,self.at);self.post('confirm',g,self.ot)
        r=self.post('prepare',self.envelope(),self.ot,prefix=TRANSPORT)
        for t in (self.ot,self.bt):self.post('agent-available',self.pair,t,403)
        self.post('owner-result-available',r,self.at,403)
        self.post('owner-result-available',{**r,'envelope_digest':'c'*64},self.ot,403)
        self.post('agent-available',{**self.pair,'transcript':'secret'},self.at,403)
    def test_expiry_and_cancel_before_confirmation(self):
        g=self.grant();self.now=1600
        self.post('accept',g,self.at,403)
        self.assertEqual(self.post('status',g,self.ot)['state'],'expired')
        self.now=1601;self.config=str(uuid4());self.begin['agent_config_id']=self.config;self.pair['agent_config_id']=self.config
        g=self.grant();self.post('accept',g,self.at)
        self.assertEqual(self.post('cancel',g,self.ot)['state'],'canceled')
        self.post('confirm',g,self.ot,403);self.post('accept',g,self.at,403)
        self.store=LocalEnrollmentStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.assertEqual(self.post('cancel',g,self.ot)['state'],'canceled')
        self.post('prepare',self.envelope(),self.ot,403,prefix=TRANSPORT)
    def test_revoke_active_and_no_reuse(self):
        a=self.pair_active();g={**self.pair,'enrollment_id':a['enrollment_id']}
        e=self.envelope();r=self.post('prepare',e,self.ot,prefix=TRANSPORT)
        self.post('resolve',{'request_id':r['request_id']},self.at,prefix=TRANSPORT)
        d=self.result(r);self.post('return',d,self.at,prefix=TRANSPORT)
        self.assertEqual(self.post('cancel',g,self.ot)['state'],'canceled')
        for op,body,t,p in [('agent-available',self.pair,self.at,PREFIX),('owner-result-available',r,self.ot,PREFIX),('prepare',e,self.ot,TRANSPORT),('resolve',{'request_id':r['request_id']},self.at,TRANSPORT),('result',r,self.ot,TRANSPORT),('pairing',self.pair,self.ot,TRANSPORT)]:self.post(op,body,t,403,prefix=p)
        self.post('confirm',g,self.ot,403)
        self.post('begin',{**self.begin,'agent_config_id':str(uuid4())},self.ot,403)
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT revoked,envelope,result FROM requests').fetchone(),(1,None,None))
    def test_clock_rollback_and_active_expiry(self):
        a=self.pair_active();self.now=4600
        self.post('agent-available',self.pair,self.at,403)
        self.assertEqual(self.post('status',{**self.pair,'enrollment_id':a['enrollment_id']},self.ot)['state'],'expired')
        self.now=4599;self.post('status',{**self.pair,'enrollment_id':a['enrollment_id']},self.ot,403)
    def test_concurrent_confirm_canonical_replay(self):
        g=self.grant();self.post('accept',g,self.at)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as x:
            out=list(x.map(lambda _:self.post('confirm',g,self.ot),range(8)))
        self.assertTrue(all(a==out[0] for a in out))
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM bindings').fetchone()[0],1)
    def test_unknown_begin_lookup_and_tombstone_no_late_create(self):
        self.assertEqual(self.post('lookup',self.begin,self.ot),{'state':'unknown'})
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM enrollment').fetchone()[0],0)
        for t in (self.at,self.bt):self.post('lookup',self.begin,t,403);self.post('cancel-proposal',self.begin,t,403)
        tombstone=self.post('cancel-proposal',self.begin,self.ot)
        self.assertEqual(tombstone['state'],'canceled')
        self.assertEqual(self.post('lookup',self.begin,self.ot),{'state':'found','slot':tombstone})
        self.store=LocalEnrollmentStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.assertEqual(self.post('begin',self.begin,self.ot),tombstone)
        self.assertEqual(self.post('cancel-proposal',self.begin,self.ot),tombstone)
        for op in ('begin','lookup','cancel-proposal'):
            self.post(op,{**self.begin,'duration_seconds':3599},self.ot,403)
            self.post(op,{**self.begin,'agent_principal':self.other},self.ot,403)
        g={**self.pair,'enrollment_id':tombstone['enrollment_id']}
        self.post('accept',g,self.at,403);self.post('confirm',g,self.ot,403)
        self.assertEqual(self.post('invitations',{'agent_principal':self.agent},self.at),{'invitations':[],'more':False})
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM bindings').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM enrollment').fetchone()[0],1)
    def test_metadata_cancel_races_late_begin_and_active_result(self):
        from backend.selected_transcript_transport import token_hash
        candidate=token_hash(self.ot)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            begin=pool.submit(self.store.enrollment_action,'begin',candidate,self.begin)
            cancel=pool.submit(self.store.enrollment_action,'cancel-proposal',candidate,self.begin)
            first,canceled=begin.result(timeout=10),cancel.result(timeout=10)
        self.assertEqual(canceled['state'],'canceled');self.assertEqual(first['enrollment_id'],canceled['enrollment_id'])
        self.assertEqual(self.post('lookup',self.begin,self.ot),{'state':'found','slot':canceled})
        self.config=str(uuid4());self.pair['agent_config_id']=self.config;self.begin['agent_config_id']=self.config
        active=self.pair_active();r=self.post('prepare',self.envelope(),self.ot,prefix=TRANSPORT)
        self.post('resolve',{'request_id':r['request_id']},self.at,prefix=TRANSPORT)
        self.post('return',self.result(r),self.at,prefix=TRANSPORT)
        self.assertEqual(self.post('lookup',self.begin,self.ot),{'state':'found','slot':active})
        self.assertEqual(self.post('cancel-proposal',self.begin,self.ot)['state'],'canceled')
        self.post('result',r,self.ot,403,prefix=TRANSPORT)
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT revoked,envelope,result FROM requests').fetchone(),(1,None,None))
    def test_legacy_v2_prebound_store_cannot_enable_either_enrollment_prefix(self):
        legacy=LocalSelectedTranscriptStore.initialize(self.path.with_name('legacy.sqlite'),
            (LocalBinding(self.owner,self.config,self.agent,self.ot,self.at,4000),),clock=lambda:self.now)
        other=TestClient(create_local_enrollment_app(legacy,enabled=True),base_url='http://localhost',client=('127.0.0.1',50000))
        self.post('begin',self.begin,self.ot,404,client=other)
        self.post('pairing',self.pair,self.ot,404,prefix=TRANSPORT,client=other)
        self.post('prepare',self.envelope(),self.ot,404,prefix=TRANSPORT,client=other)
    def test_nonboolean_enable_cannot_activate(self):
        self.post('begin',self.begin,self.ot,404,client=self.client('true'))
        self.post('prepare',self.envelope(),self.ot,404,prefix=TRANSPORT,client=self.client(1))
    def test_cancel_confirmation_race_final_revoked(self):
        g=self.grant();a=self.post('accept',g,self.at)
        self.assertEqual(self.post('accept',g,self.at),a)
        from backend.selected_transcript_transport import token_hash,Denied
        candidate=token_hash(self.ot)
        def confirm():
            try:return self.store.enrollment_action('confirm',candidate,g)
            except Denied:return None
        def cancel():return self.store.enrollment_action('cancel',candidate,g)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f1,f2=pool.submit(confirm),pool.submit(cancel)
            f1.result(timeout=10);self.assertEqual(f2.result(timeout=10)['state'],'canceled')
        self.assertEqual(self.post('status',g,self.ot)['state'],'canceled')
        self.post('pairing',self.pair,self.ot,403,prefix=TRANSPORT)
        self.post('prepare',self.envelope(),self.ot,403,prefix=TRANSPORT)
    def test_bounded_metadata_inbox_and_drain(self):
        self.pair_active();receipts=[]
        for _ in range(18):receipts.append(self.post('prepare',self.envelope(),self.ot,prefix=TRANSPORT))
        first=self.post('agent-available',self.pair,self.at)
        self.assertEqual(len(first['requests']),16);self.assertTrue(first['more'])
        self.assertTrue(all(set(r)==set(receipts[0]) for r in first['requests']))
        for r in first['requests']:
            self.post('resolve',{'request_id':r['request_id']},self.at,prefix=TRANSPORT)
            self.post('return',self.result(r),self.at,prefix=TRANSPORT)
        last=self.post('agent-available',self.pair,self.at)
        self.assertEqual(len(last['requests']),2);self.assertFalse(last['more'])
        self.assertEqual({r['request_id'] for r in last['requests']},{r['request_id'] for r in receipts}-{r['request_id'] for r in first['requests']})
    def test_disabled_loopback_private_schema(self):
        self.post('begin',self.begin,self.ot,404,client=self.client(False))
        self.post('begin',self.begin,self.ot,403,client=self.client(peer='192.0.2.1'))
        self.post('begin',self.begin,self.ot,403,headers={'idempotency-key':'0'*64})
        self.post('begin',self.begin,self.ot,403,headers={'x-forwarded-for':'127.0.0.1'})
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        with self.assertRaises(ValueError):LocalSelectedTranscriptStore(self.path,clock=lambda:self.now)
        with self.assertRaises(FileExistsError):LocalEnrollmentStore.initialize_unpaired(self.path,self.owner,self.ot,(VerifiedAgent(self.agent,self.at),),clock=lambda:self.now)
        for d in (True,0,604801,'3600'):self.post('begin',{**self.begin,'duration_seconds':d},self.ot,403)
    def test_disallow_orphan_binding_tamper_and_credential_overlap(self):
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT INTO bindings(config,owner,principal,owner_hash,agent_hash,expires) SELECT ?,o.owner,a.principal,o.bearer_hash,a.bearer_hash,? FROM enrollment_owner o,enrollment_agents a WHERE a.principal=?',(self.config,4000,self.agent))
        self.post('pairing',self.pair,self.ot,403,prefix=TRANSPORT)
        self.post('prepare',self.envelope(),self.ot,403,prefix=TRANSPORT)
        with self.assertRaises(ValueError):LocalEnrollmentStore.initialize_unpaired(self.path.with_name('other.sqlite'),self.owner,self.ot,(VerifiedAgent(self.agent,self.ot),),clock=lambda:self.now)
    def test_enrolled_sdk_manual_agent_inbox(self):
        opened=self.post('begin',self.begin,self.ot)
        self.assertEqual(opened['state'],'pending_agent')
        app=create_local_enrollment_app(self.store,enabled=True)
        inbox=LocalEnrolledAgentInbox(app,self.agent,self.at,enabled=True)
        async def accept():
            invitations=await inbox.invitations();self.assertEqual(invitations['invitations'],[opened])
            with self.assertRaises(ValueError):await inbox.accept(opened)
            with self.assertRaises(ValueError):await inbox.accept({**opened,'enrollment_id':str(uuid4())},explicit_agent_approval=True)
            accepted=await inbox.accept(opened,explicit_agent_approval=True)
            self.assertEqual(accepted['state'],'pending_owner')
        asyncio.run(accept())
        self.post('confirm',{**self.pair,'enrollment_id':opened['enrollment_id']},self.ot)
        e=self.envelope();r=self.post('prepare',e,self.ot,prefix=TRANSPORT);d=self.result(r)
        async def manual():
            pending=await inbox.pending(self.pair);self.assertEqual(pending,{'requests':[r],'more':False})
            with self.assertRaises(ValueError):await inbox.bind_manual_run(self.pair,r)
            with self.assertRaises(ValueError):await inbox.bind_manual_run(self.pair,{**r,'envelope_digest':'3'*64},explicit_manual_run=True)
            server=await inbox.bind_manual_run(self.pair,r,explicit_manual_run=True)
            async with create_connected_server_and_client_session(server) as c:
                args={k:d[k] for k in ('result_id','summary','entries')}
                self.assertTrue((await c.call_tool('return_selected_insights',args)).isError)
                self.assertTrue((await c.call_tool('read_selected_transcript',{'request_id':str(uuid4())})).isError)
                out=await c.call_tool('read_selected_transcript',{});self.assertFalse(out.isError)
                self.assertEqual(out.structuredContent,{'receipt':r,'selected':e});self.assertNotIn(self.at,out.model_dump_json())
                out=await c.call_tool('return_selected_insights',args);self.assertFalse(out.isError)
                self.assertEqual(out.structuredContent['result_digest'],d['result_digest'])
            self.assertEqual(await inbox.pending(self.pair),{'requests':[],'more':False})
            disabled=LocalEnrolledAgentInbox(app,self.agent,self.at)
            with self.assertRaises(ValueError):await disabled.invitations()
        asyncio.run(manual())
        self.assertEqual(self.post('result',r,self.ot,prefix=TRANSPORT),d)
    def test_second_agent_separate_and_no_cross_result(self):
        self.pair_active();e=self.envelope();r=self.post('prepare',e,self.ot,prefix=TRANSPORT)
        other={**self.pair,'agent_config_id':str(uuid4()),'agent_principal':self.other}
        start=self.post('begin',{**other,'duration_seconds':600},self.ot)
        g={**other,'enrollment_id':start['enrollment_id']};self.post('accept',g,self.bt);self.post('confirm',g,self.ot)
        self.assertEqual(self.post('agent-available',other,self.bt),{'requests':[],'more':False})
        self.post('resolve',{'request_id':r['request_id']},self.bt,403,prefix=TRANSPORT)
        self.post('return',self.result(r),self.bt,403,prefix=TRANSPORT)

if __name__=='__main__':unittest.main()
