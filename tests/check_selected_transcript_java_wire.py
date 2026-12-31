"""Explicit synthetic Java -> Python ASGI -> Java exact wire integration.

No network socket, device, provider or credentials outside ephemeral test.
Run only with classpath containing compiled exact mobile R2 and WireHarness.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
from uuid import UUID
from fastapi.testclient import TestClient
from backend.selected_transcript_transport import (
    LocalBinding,LocalSelectedTranscriptStore,create_local_selected_transcript_app,
    canonical,parse,digest,IDENT,PREFIX
)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--java-classpath',required=True)
    args=parser.parse_args()
    java=['java','-cp',args.java_classpath,'com.inpersonmeetkit.app.SelectedTranscriptWireHarness']
    raw=subprocess.run(java+['emit'],capture_output=True,timeout=10,check=True).stdout.rstrip(b'\n')
    envelope=parse(raw)
    assert raw==canonical(envelope) and '🎯' in envelope['transcript'] and '\n' in envelope['transcript']
    with tempfile.TemporaryDirectory() as root:
        store=LocalSelectedTranscriptStore.initialize(Path(root)/'private.db',(
            LocalBinding(envelope['owner_id'],envelope['agent_config_id'],envelope['agent_principal'],'O'*48,'A'*48,2000),
        ),clock=lambda:1000)
        with TestClient(create_local_selected_transcript_app(store,enabled=True),base_url='http://localhost',client=('127.0.0.1',50000)) as client:
            def call(operation,body,token):
                response=client.post(PREFIX+'/'+operation,content=canonical(body),headers={
                    'authorization':'Bearer '+token,'content-type':'application/json','idempotency-key':digest(body)})
                assert response.status_code==200 and response.headers['cache-control']=='no-store'
                value=parse(response.content);assert canonical(value)==response.content
                return value,response.content
            pair,pair_raw=call('pairing',{k:envelope[k] for k in ('owner_id','agent_config_id','agent_principal')},'O'*48)
            assert pair['state']=='active' and pair['expires_at']==2000
            receipt,receipt_raw=call('prepare',envelope,'O'*48)
            assert receipt['envelope_digest']==digest(envelope)
            assert call('result',receipt,'O'*48)[0]=={'pending':True}
            selected,_=call('resolve',{'request_id':receipt['request_id']},'A'*48)
            assert selected==envelope
            result={**{k:receipt[k] for k in IDENT+('request_id',)},
                    'result_id':str(UUID('44444444-4444-4444-8444-444444444444')),
                    'result_revision':1,'summary':'תוצאה סינתטית 🎯\nQuote: "כן" \\ folder',
                    'entries':[{'kind':'observation','text':'בדיקה בלבד','transcript_version_digest':receipt['transcript_version_digest']}],
                    'review_required':True}
            result['result_digest']=digest(result)
            assert call('return',result,'A'*48)[0]['result_digest']==result['result_digest']
            returned,result_raw=call('result',receipt,'O'*48);assert returned==result
        cold=LocalSelectedTranscriptStore(Path(root)/'private.db',clock=lambda:1001)
        with TestClient(create_local_selected_transcript_app(cold,enabled=True),base_url='http://localhost',client=('127.0.0.1',50000)) as c:
            r=c.post(PREFIX+'/result',content=receipt_raw,headers={'authorization':'Bearer '+'O'*48,'content-type':'application/json','idempotency-key':digest(receipt)})
            assert r.status_code==200 and r.content==result_raw
        verified=subprocess.run(java+['verify'],input=pair_raw+b'\n'+receipt_raw+b'\n'+result_raw+b'\n',capture_output=True,timeout=10,check=True)
        assert verified.stdout==b'SELECTED_TRANSCRIPT_MOBILE_WIRE:PASS\n'
    print('SELECTED_TRANSCRIPT_JAVA_ASGI_COLD_WIRE:PASS')
if __name__=='__main__':main()
