"""Synthetic actual Java Settings unknown-state controller/codec -> private ASGI and host cold read.
Not Android runtime, TLS, real login, actual agent reasoning or automatic wake.
Only finite completion marker is printed; tokens never cross subprocess wire.
"""
import argparse,select,subprocess,tempfile,time
from pathlib import Path
from uuid import UUID
from fastapi.testclient import TestClient
from backend.local_selected_transcript_enrollment import LocalEnrollmentStore,VerifiedAgent,create_local_enrollment_app,PREFIX
from backend.selected_transcript_transport import PREFIX as TRANSPORT,canonical,parse,digest,IDENT

def main():
    p=argparse.ArgumentParser();p.add_argument('--java-classpath',required=True);args=p.parse_args()
    owner='11111111-1111-4111-8111-111111111111';cfg='22222222-2222-4222-8222-222222222222';agent='fixture-agent'
    pair={'owner_id':owner,'agent_config_id':cfg,'agent_principal':agent}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);appdir=root/'app';appdir.mkdir(mode=0o700)
        store=LocalEnrollmentStore.initialize_unpaired(root/'private.sqlite',owner,'O'*48,(VerifiedAgent(agent,'A'*48),),clock=lambda:1000)
        def client(st):return TestClient(create_local_enrollment_app(st,enabled=True),base_url='http://localhost',client=('127.0.0.1',50000))
        c=client(store)
        def call(path,body,token):
            r=c.post(path,content=canonical(body),headers={'authorization':'Bearer '+token,'content-type':'application/json','idempotency-key':digest(body)})
            assert r.status_code==200 and r.headers['cache-control']=='no-store'
            return parse(r.content),r.content
        proc=subprocess.Popen(['java','-cp',args.java_classpath,'com.inpersonmeetkit.app.SettingsPairingRoundTripHarness',str(appdir)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        deadline=time.monotonic()+45;seen=[];receipt=None;returned=None
        try:
            while True:
                assert select.select([proc.stdout],[],[],max(0,deadline-time.monotonic()))[0],'wire timeout'
                line=proc.stdout.readline(256*1024)
                assert line and line.endswith(b'\n')
                if line==b'SETTINGS_ENROLLMENT_UNKNOWN_COLD_REVOKE:PASS\n':break
                req=parse(line[:-1],256*1024);assert set(req)=={'path','body','idempotency_key'}
                path,body=req['path'],req['body'];assert req['idempotency_key']==digest(body)
                assert path in (PREFIX+'/begin',PREFIX+'/lookup',PREFIX+'/status',PREFIX+'/confirm',PREFIX+'/cancel',TRANSPORT+'/pairing',TRANSPORT+'/prepare',TRANSPORT+'/result')
                value,raw=call(path,body,'O'*48);seen.append(path)
                if path==PREFIX+'/begin':
                    # Server accepted begin; caller loses response.
                    assert value['state']=='pending_agent';raw=b'LOST'
                if path==PREFIX+'/lookup':
                    slot=value['slot'];assert value['state']=='found' and slot['state']=='pending_agent'
                    invitations=call(PREFIX+'/invitations',{'agent_principal':agent},'A'*48)[0]
                    assert invitations=={'invitations':[slot],'more':False}
                    call(PREFIX+'/accept',{**pair,'enrollment_id':slot['enrollment_id']},'A'*48)
                if path==PREFIX+'/confirm':
                    assert value['state']=='active';raw=b'LOST'
                if path==PREFIX+'/cancel':
                    assert value['state']=='canceled';raw=b'LOST'
                if path==TRANSPORT+'/prepare':
                    assert receipt is None;receipt=value
                    assert call(PREFIX+'/agent-available',pair,'A'*48)[0]=={'requests':[receipt],'more':False}
                    selected=call(TRANSPORT+'/resolve',{'request_id':receipt['request_id']},'A'*48)[0]
                    assert selected==body and '🎯' in selected['transcript'] and '\n' in selected['transcript']
                    assert call(PREFIX+'/owner-result-available',receipt,'O'*48)[0]['state']=='pending'
                    returned={**{k:receipt[k] for k in IDENT+('request_id',)},
                       'result_id':str(UUID('44444444-4444-4444-8444-444444444444')),'result_revision':1,
                       'summary':'תוצאה סינתטית 🎯','entries':[{'kind':'observation','text':'בדיקה בלבד','transcript_version_digest':receipt['transcript_version_digest']}],'review_required':True}
                    returned['result_digest']=digest(returned)
                    call(TRANSPORT+'/return',returned,'A'*48)
                    c.close();store=LocalEnrollmentStore(root/'private.sqlite',clock=lambda:1000);c=client(store)
                    assert call(PREFIX+'/owner-result-available',receipt,'O'*48)[0]=={'request_id':receipt['request_id'],'state':'ready','result_digest':returned['result_digest']}
                if path==TRANSPORT+'/result':assert value==returned
                proc.stdin.write(raw+b'\n');proc.stdin.flush()
            assert proc.wait(timeout=5)==0
            assert seen[:5]==[PREFIX+'/begin',PREFIX+'/lookup',PREFIX+'/status',PREFIX+'/confirm',PREFIX+'/status']
            assert seen[-2:]==[PREFIX+'/cancel',PREFIX+'/status'] and seen.count(PREFIX+'/begin')==seen.count(PREFIX+'/confirm')==seen.count(PREFIX+'/cancel')==1
            assert seen.count(TRANSPORT+'/prepare')==seen.count(TRANSPORT+'/result')==1 and seen.count(TRANSPORT+'/pairing')>=2
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=5)
            c.close()
    print('JAVA_SETTINGS_UNKNOWN_ENROLLMENT_COLD_RESULT_REVOKE:PASS')

if __name__=='__main__':main()
