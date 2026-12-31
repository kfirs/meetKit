#!/usr/bin/env python3
"""Host-only test helper. A human/agent authors the insight text separately.
Uses only explicit fixed synthetic request/receipt/key files and a reviewed
result JSON. No network, no user files, no real account. Never prints key/text.
"""
import argparse,hashlib,hmac,json,pathlib,re,uuid
OWNER='f1800000-0000-4000-8000-000000000001'
CONFIG='f1800000-0000-4000-8000-000000000102'
from fixture_product_journal_oracle import journal
import importlib.util
_spec=importlib.util.spec_from_file_location('fixture_ui',pathlib.Path(__file__).with_name('verify-fixture-journey-ui.py'));_ui=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_ui)
SCHEMA='meetmekit.synthetic-manual-return.v1'
IDENT=('owner_id','agent_config_id','agent_principal','meeting_id','seal_digest','transcript_version_digest')
def require(ok):
    if not ok:raise ValueError('fixture scope invalid')
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf8','strict')
def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
def read(p,cap):
    require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=cap)
    with p.open('rb') as f: b=f.read(cap+1)
    require(0<len(b)<=cap);return b
def read_json(p,cap,strict=True):
    b=read(p,cap);v=json.loads(b);require(type(v) is dict and (not strict or canonical(v)==b));return v
def valid_text(v,n):return type(v) is str and bool(v.strip()) and len(v.encode('utf8','strict'))<=n
def body(exchange,authored,verified_journal):
    e=read_json(exchange/'request.json',131072);r=read_json(exchange/'receipt.json',4096)
    require(set(e)==set(IDENT)|{'schema','scope','language','transcript','review_required'} and e['owner_id']==OWNER and e['agent_config_id']==CONFIG and e['agent_principal']=='synthetic-manual-reviewer' and e['meeting_id']==verified_journal['meeting_id'] and e['schema']=='meetmekit.selected-transcript-handoff.v1' and e['scope']=='transcript_only' and e['language']=='he' and e['review_required'] is True and valid_text(e['transcript'],65536))
    _,seal,version=_ui.expected(e['transcript'],verified_journal)
    require(e['seal_digest']==seal and e['transcript_version_digest']==version)
    require(set(r)==set(IDENT)|{'request_id','envelope_digest'} and all(r[k]==e[k] for k in IDENT) and r['envelope_digest']==digest(e) and str(uuid.UUID(r['request_id']))==r['request_id'])
    expected_id=str(uuid.UUID(bytes=hashlib.md5(('meetmekit.synthetic-fixture-request.v1\nMANUAL\n'+version).encode('utf8')).digest(),version=3))
    require(r['request_id']==expected_id)
    key=read(exchange/'review-test-key.bin',32);require(len(key)==32)
    staged=read_json(exchange/'ready.json',4096);require(staged=={'schema':'meetmekit.synthetic-manual-staged.v1','request_digest':digest(e),'receipt_digest':digest(r),'key_digest':hashlib.sha256(key).hexdigest()})
    a=read_json(authored,65536,False);require(set(a)=={'summary','entries'} and valid_text(a['summary'],4000) and type(a['entries']) is list and len(a['entries'])<=32)
    rows=[]
    for item in a['entries']:
        require(type(item) is dict and set(item)=={'kind','text'} and item['kind'] in ('decision','observation','question','action_draft') and valid_text(item['text'],2000));rows.append({**item,'transcript_version_digest':e['transcript_version_digest']})
    result={**{k:r[k] for k in IDENT},'request_id':r['request_id'],'result_id':str(uuid.uuid4()),'result_revision':1,'summary':a['summary'],'entries':rows,'review_required':True};result['result_digest']=digest(result);require(len(canonical(result))<=65536)
    return {'schema':SCHEMA,'result':result,'hmac_sha256':hmac.new(key,(SCHEMA+'\n').encode()+canonical(result),hashlib.sha256).hexdigest()}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--exact-journal-dir',type=pathlib.Path,required=True);a.add_argument('--exact-synthetic-exchange',type=pathlib.Path,required=True);a.add_argument('--independently-authored-insights',type=pathlib.Path,required=True);a.add_argument('--fresh-response',type=pathlib.Path,required=True);o=a.parse_args()
    require(o.exact_synthetic_exchange.name=='manual-fixture-exchange-v1' and o.exact_synthetic_exchange.is_dir() and not o.exact_synthetic_exchange.is_symlink());require(not o.fresh_response.exists() and o.fresh_response.name=='response.json')
    data=body(o.exact_synthetic_exchange,o.independently_authored_insights,journal(o.exact_journal_dir))
    with o.fresh_response.open('xb') as f:f.write(canonical(data))
    print('MANUAL_SYNTHETIC_RETURN_AUTHORED_AND_TAGGED')
