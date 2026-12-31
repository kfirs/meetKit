"""Actual SDK+ASGI+SQLite synthetic consented selected transcript tests."""
import asyncio,json,sqlite3,tempfile,unittest,concurrent.futures,threading
from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient
from mcp.shared.memory import create_connected_server_and_client_session
from backend.selected_transcript_transport import (LocalBinding,LocalSelectedTranscriptStore,create_local_selected_transcript_app,canonical,digest,PREFIX,IDENT,token_hash,Denied)
from backend.selected_transcript_mcp import create_local_selected_transcript_mcp
class Journey(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.path=Path(t.name)/'private.db';self.now=1000
        self.owner,self.config,self.other=[str(uuid4()) for _ in range(3)]
        self.ot,self.at,self.bt=['O'*48,'A'*48,'B'*48]
        self.store=LocalSelectedTranscriptStore.initialize(self.path,(
            LocalBinding(self.owner,self.config,'test-agent',self.ot,self.at,4000),
            LocalBinding(self.owner,self.other,'other-agent',self.ot,self.bt,4000)),clock=lambda:self.now)
        self.app=self.client();self.e={'owner_id':self.owner,'agent_config_id':self.config,'agent_principal':'test-agent',
            'meeting_id':str(uuid4()),'seal_digest':'a'*64,'transcript_version_digest':'b'*64,'language':'he','transcript':'דנה ביקשה לבדוק את הגיבוי.',
            'schema':'meetmekit.selected-transcript-handoff.v1','scope':'transcript_only','review_required':True}
    def client(self,enabled=True,peer='127.0.0.1',host='localhost'):
        c=TestClient(create_local_selected_transcript_app(self.store,enabled=enabled),base_url='http://'+host,client=(peer,50000));self.addCleanup(c.close);return c
    def req(self,op,body,token=None,status=200,client=None,raw=None,headers=None):
        h={'content-type':'application/json','idempotency-key':digest(body)}
        if token:h['authorization']='Bearer '+token
        h.update(headers or {})
        r=(client or self.app).post(PREFIX+'/'+op,content=canonical(body) if raw is None else raw,headers=h)
        self.assertEqual(r.status_code,status);self.assertEqual(r.headers['cache-control'],'no-store')
        if status==200:self.assertEqual(r.content,canonical(r.json()))
        else:
            self.assertNotIn('דנה',r.text)
            for t in (self.ot,self.at,self.bt):self.assertNotIn(t,r.text)
        return r.json()
    def prepare(self):return self.req('prepare',self.e,self.ot)
    def result(self,r):
        d={**{k:r[k] for k in IDENT},'request_id':r['request_id'],'result_id':str(uuid4()),'result_revision':1,
           'summary':'Check backup.','entries':[{'kind':'observation','text':'Review backup request.','transcript_version_digest':r['transcript_version_digest']}],
           'review_required':True}
        return {**d,'result_digest':digest(d)}
    def resolve(self,r,token=None,status=200):return self.req('resolve',{'request_id':r['request_id']},token or self.at,status)
    def test_full_cold(self):
        r=self.prepare();self.assertEqual(r['envelope_digest'],digest(self.e));self.assertEqual(self.prepare(),r)
        self.assertEqual(self.req('result',r,self.ot),{'pending':True});self.assertEqual(self.resolve(r),self.e)
        d=self.result(r);ack=self.req('return',d,self.at);self.assertEqual(ack['result_digest'],d['result_digest'])
        self.assertEqual(self.req('return',d,self.at),ack)
        self.store=LocalSelectedTranscriptStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.assertEqual(self.req('result',r,self.ot),d);self.assertEqual(self.resolve(r),self.e)
    def test_role_identity_and_bound_receipt(self):
        self.req('prepare',self.e,self.at,403);self.req('prepare',self.e,None,401)
        r=self.prepare()
        for t in (self.ot,self.bt,'X'*48):self.resolve(r,t,403)
        self.req('result',r,self.at,403);self.req('revoke',r,self.at,403)
        self.req('return',self.result(r),self.at,403);self.resolve(r)
        self.req('result',{**r,'envelope_digest':'0'*64},self.ot,403)
        self.resolve({'request_id':str(uuid4())},status=403)
        self.req('result',{**r,'request_id':str(uuid4())},self.ot,403)
        self.req('return',{**self.result(r),'summary':'unbound'},self.at,403)
        self.req('return',self.result(r),self.bt,403)
    def test_revoke(self):
        r=self.prepare();self.resolve(r);d=self.result(r);self.req('return',d,self.at);self.req('revoke',r,self.ot)
        self.resolve(r,status=403);self.req('return',d,self.at,403);self.req('result',r,self.ot,403);self.req('prepare',self.e,self.ot,403)
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT envelope,result,revoked FROM requests').fetchone(),(None,None,1))
    def test_expiry_and_tombstone(self):
        r=self.prepare();self.now=4000;self.resolve(r,status=403);self.req('result',r,self.ot,403)
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT envelope,result,revoked FROM requests').fetchone(),(None,None,1))
        self.now=1001;self.req('prepare',self.e,self.ot,403)
    def test_config_revoke(self):
        r=self.prepare();self.store.revoke_config(self.config);self.resolve(r,status=403);self.req('prepare',self.e,self.ot,403)
        e={**self.e,'agent_config_id':self.other,'agent_principal':'other-agent'}
        r2=self.req('prepare',e,self.ot);self.resolve(r2,self.bt)
    def test_schema_conflict(self):
        for p in ({'scope':'all'},{'audio':'raw'},{'review_required':1},{'transcript':32},{'transcript':' '},
                  {'agent_principal':'other-agent'},{'owner_id':str(uuid4())},{'meeting_id':'00000000-0000-0000-0000-000000000000'}):
            self.req('prepare',{**self.e,**p},self.ot,403)
        self.req('prepare',self.e,self.ot,403,raw=json.dumps(self.e).encode())
        self.req('prepare',self.e,self.ot,422,raw=b'{"x":1,"x":2}')
        self.req('prepare',self.e,self.ot,422,raw=b'{"x":"\xff"}')
        r=self.prepare();self.req('prepare',{**self.e,'transcript':'changed'},self.ot,403);self.resolve(r);d=self.result(r)
        for p in ({'result_revision':True},{'summary':12},{'entries':[{'kind':'observation','text':'other','transcript_version_digest':'c'*64}]},
                  {'entries':[{'kind':'external_action','text':'do not execute','transcript_version_digest':'b'*64}]},{'review_required':False}):
            changed={**d,**p};changed['result_digest']=digest({k:v for k,v in changed.items() if k!='result_digest'})
            self.req('return',changed,self.at,403)
        self.req('return',d,self.at);self.req('return',self.result(r),self.at,403)
    def test_local_only_and_disabled(self):
        self.req('prepare',self.e,self.ot,404,client=self.client(False))
        self.req('prepare',self.e,self.ot,403,client=self.client(peer='192.0.2.1'))
        self.req('prepare',self.e,self.ot,403,client=self.client(host='example.invalid'))
        self.req('prepare',self.e,self.ot,403,headers={'x-forwarded-for':'127.0.0.1'})
        self.req('list',{},self.at,403);self.req('prepare',self.e,self.ot,413,raw=b'x'*131073)
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        with self.assertRaises(FileExistsError):LocalSelectedTranscriptStore.initialize(self.path,(
            LocalBinding(self.owner,self.config,'test-agent',self.ot,self.at,4000),),clock=lambda:1000)
    def metadata(self):
        return {**{k:self.e[k] for k in IDENT},'envelope_digest':digest(self.e)}
    def test_pairing_status_exact_owner_and_header(self):
        pair={k:self.e[k] for k in ('owner_id','agent_config_id','agent_principal')}
        self.assertEqual(self.req('pairing',pair,self.ot),{**pair,'state':'active','expires_at':4000})
        self.req('pairing',pair,self.at,403)
        self.req('pairing',{**pair,'agent_principal':'wrong'},self.ot,403)
        self.req('pairing',{**pair,'owner_id':str(uuid4())},self.ot,403)
        self.req('prepare',self.e,self.ot,403,headers={'idempotency-key':'0'*64})
        self.req('prepare',self.e,self.ot,403,headers={'idempotency-key':'not-a-digest'})
        raw=canonical(self.e);r=self.app.post(PREFIX+'/prepare',content=raw,headers={'authorization':'Bearer '+self.ot,'content-type':'application/json'})
        self.assertEqual(r.status_code,403)
        h=[('authorization','Bearer '+self.ot),('content-type','application/json'),('idempotency-key',digest(self.e)),('idempotency-key',digest(self.e))]
        self.assertEqual(self.app.post(PREFIX+'/prepare',content=raw,headers=h).status_code,403)
    def test_reconcile_uncertain_metadata_only_cold(self):
        m=self.metadata();self.assertEqual(self.req('reconcile',m,self.ot),{'state':'unknown'})
        self.req('reconcile',m,self.at,403)
        r=self.prepare() # simulate accepted prepare whose response was lost
        self.store=LocalSelectedTranscriptStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.assertEqual(self.req('reconcile',m,self.ot),{'state':'accepted','receipt':r})
        self.req('reconcile',{**m,'envelope_digest':'c'*64},self.ot,403)
        self.req('reconcile',{**m,'transcript':self.e['transcript']},self.ot,403)
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM requests').fetchone()[0],1)
    def test_cancel_unknown_prevents_late_prepare_cold(self):
        m=self.metadata();self.req('cancel',m,self.at,403)
        self.assertEqual(self.req('cancel',m,self.ot),{'state':'canceled'})
        self.assertEqual(self.req('cancel',m,self.ot),{'state':'canceled'})
        self.store=LocalSelectedTranscriptStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.assertEqual(self.req('reconcile',m,self.ot),{'state':'canceled'})
        self.req('prepare',self.e,self.ot,403)
        self.req('cancel',{**m,'envelope_digest':'c'*64},self.ot,403)
        self.req('prepare',{**self.e,'transcript':'changed'},self.ot,403)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM requests').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM cancellations').fetchone()[0],1)
    def test_cancel_after_accept_removes_result(self):
        r=self.prepare();self.resolve(r);d=self.result(r);self.req('return',d,self.at)
        m=self.metadata();self.assertEqual(self.req('cancel',m,self.ot),{'state':'canceled'})
        self.assertEqual(self.req('reconcile',m,self.ot),{'state':'canceled'})
        self.resolve(r,status=403);self.req('return',d,self.at,403);self.req('result',r,self.ot,403)
        self.req('prepare',self.e,self.ot,403)
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT envelope,result,revoked FROM requests').fetchone(),(None,None,1))
    def test_backward_clock_and_schema_restart_hold(self):
        r=self.prepare();self.now=1100;self.req('result',r,self.ot)
        self.store=LocalSelectedTranscriptStore(self.path,clock=lambda:self.now);self.app=self.client()
        self.now=1099;self.req('result',r,self.ot,403);self.resolve(r,status=403)
        self.now=1100;self.req('result',r,self.ot)
        with sqlite3.connect(self.path) as db:db.execute('PRAGMA user_version=1')
        with self.assertRaises(ValueError):LocalSelectedTranscriptStore(self.path,clock=lambda:self.now)
    def test_reconcile_and_cancel_cannot_cross_config(self):
        r=self.prepare();m=self.metadata()
        self.req('reconcile',m,self.bt,403);self.req('cancel',m,self.bt,403)
        wrong={**m,'agent_config_id':self.other,'agent_principal':'test-agent'}
        self.req('cancel',wrong,self.ot,403);self.req('result',r,self.ot)
    def test_concurrent_prepare_exactly_one_canonical_receipt(self):
        owner=token_hash(self.ot);barrier=threading.Barrier(8)
        def prepare(_):
            barrier.wait(timeout=5);return self.store.action('prepare',owner,self.e)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            receipts=list(pool.map(prepare,range(8)))
        self.assertTrue(all(r==receipts[0] for r in receipts))
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM requests').fetchone()[0],1)
    def test_concurrent_cancel_linearizes_late_prepare(self):
        owner=token_hash(self.ot);barrier=threading.Barrier(2)
        def prepare():
            barrier.wait(timeout=5)
            try:return self.store.action('prepare',owner,self.e)
            except Denied:return None
        def cancel():
            barrier.wait(timeout=5);return self.store.action('cancel',owner,self.metadata())
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a,b=pool.submit(prepare),pool.submit(cancel);accepted=a.result(timeout=10);self.assertEqual(b.result(timeout=10),{'state':'canceled'})
        self.req('prepare',self.e,self.ot,403)
        if accepted is not None:self.resolve(accepted,status=403)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM requests WHERE envelope IS NOT NULL OR result IS NOT NULL').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM cancellations').fetchone()[0],1)
    def test_sdk_bound_agent_roundtrip(self):
        r=self.prepare();d=self.result(r);args={k:d[k] for k in ('result_id','summary','entries')}
        app=create_local_selected_transcript_app(self.store,enabled=True)
        server=create_local_selected_transcript_mcp(app,r,self.at,enabled=True)
        async def run():
            async with create_connected_server_and_client_session(server) as c:
                self.assertEqual({x.name for x in (await c.list_tools()).tools},{'read_selected_transcript','return_selected_insights'})
                self.assertTrue((await c.call_tool('return_selected_insights',args)).isError)
                self.assertTrue((await c.call_tool('read_selected_transcript',{'request_id':str(uuid4())})).isError)
                out=await c.call_tool('read_selected_transcript',{});self.assertFalse(out.isError);self.assertEqual(out.structuredContent,{'receipt':r,'selected':self.e})
                self.assertNotIn(self.at,out.model_dump_json())
                out=await c.call_tool('return_selected_insights',args);self.assertFalse(out.isError);self.assertEqual(out.structuredContent['result_digest'],d['result_digest'])
            async with create_connected_server_and_client_session(server) as c:
                self.assertTrue((await c.call_tool('return_selected_insights',args)).isError)
        asyncio.run(run());self.assertEqual(self.req('result',r,self.ot),d)
    def test_sdk_wrong_recipient_and_disabled(self):
        r=self.prepare();app=create_local_selected_transcript_app(self.store,enabled=True)
        async def run():
            async with create_connected_server_and_client_session(create_local_selected_transcript_mcp(app,r,self.bt,enabled=True)) as c:
                self.assertTrue((await c.call_tool('read_selected_transcript',{})).isError)
            async with create_connected_server_and_client_session(create_local_selected_transcript_mcp(app,r,self.at)) as c:
                self.assertEqual((await c.list_tools()).tools,[])
        asyncio.run(run())
if __name__=='__main__':unittest.main()
