"""Disposable loopback-only synthetic transcript handoff, active human/agent fixture.
Never bind externally, mount in product, or use actual meeting content.
"""
import argparse, hashlib, json, os, pathlib, re, secrets, uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, urlopen

def canonical(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
def digest(x): return hashlib.sha256(canonical(x)).hexdigest()
def write_new(path, value):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f: f.write(canonical(value));f.flush();os.fsync(f.fileno())
def uid(s): return isinstance(s,str) and str(uuid.UUID(s))==s
def sha(s): return isinstance(s,str) and re.fullmatch('[0-9a-f]{64}',s) is not None
IDENT=['owner_id','agent_config_id','agent_principal','meeting_id','seal_digest','transcript_version_digest']
def valid_envelope(e,expected):
    return set(e)==set(IDENT+['schema','scope','language','transcript','review_required']) and all(e[k]==expected[k] for k in IDENT) and e['schema']=='meetmekit.selected-transcript-handoff.v1' and e['scope']=='transcript_only' and e['review_required'] is True and e['language'] in ('he','en') and isinstance(e['transcript'],str) and e['transcript'].strip() and len(e['transcript'].encode())<=65536 and hashlib.sha256(e['transcript'].encode()).hexdigest()==expected['synthetic_text_sha256']

def serve(root, expected):
    owner,agent=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
    state={}; expiry=__import__('time').monotonic()+3600
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def reply(self,status,obj):
            b=canonical(obj);self.send_response(status); self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
        def do_POST(self):
            try:
                if __import__('time').monotonic()>=expiry or (root/'revoked').exists() or self.client_address[0]!='127.0.0.1' or self.headers.get('Host')!=f'127.0.0.1:{server.server_port}' or self.headers.get('Transfer-Encoding') or self.headers.get('Origin') or self.headers.get('Forwarded') or self.headers.get('X-Forwarded-For'): raise ValueError()
                n=int(self.headers.get('Content-Length','-1')); auth=self.headers.get('Authorization','');is_owner=secrets.compare_digest(auth,'Bearer '+owner);is_agent=secrets.compare_digest(auth,'Bearer '+agent)
                if not 1<=n<=131072 or not(is_owner or is_agent): raise ValueError()
                q=json.loads(self.rfile.read(n)); assert isinstance(q,dict)
                if self.path=='/prepare' and is_owner and not state and valid_envelope(q,expected):
                    r={k:q[k] for k in IDENT};r.update(request_id=str(uuid.uuid4()),envelope_digest=digest(q));state.update(envelope=q,receipt=r,claimed=False);self.reply(200,r)
                elif self.path=='/resolve' and is_agent and set(q)=={'request_id'} and q['request_id']==state['receipt']['request_id']:
                    # Repeated exact read is harmless; explicit request id only, no discovery/list.
                    state['claimed']=True;self.reply(200,state['envelope'])
                elif self.path=='/return' and is_agent and state['claimed']:
                    receipt=state['receipt'];keys=IDENT+['request_id'];rest=['result_id','result_revision','result_digest','summary','entries','review_required'];assert set(q)==set(keys+rest) and all(q[k]==receipt[k] for k in keys)
                    assert uid(q['result_id']) and type(q['result_revision']) is int and q['result_revision']==1 and q['review_required'] is True
                    assert isinstance(q['summary'],str) and 1<=len(q['summary'].encode())<=4000 and isinstance(q['entries'],list) and len(q['entries'])<=32
                    for item in q['entries']:
                        assert set(item)=={'kind','text','transcript_version_digest'} and item['kind'] in ('decision','observation','question','action_draft') and item['transcript_version_digest']==receipt['transcript_version_digest'] and isinstance(item['text'],str) and 1<=len(item['text'].encode())<=2000
                    assert len(canonical(q))<=65536 and digest({k:v for k,v in q.items() if k!='result_digest'})==q['result_digest']
                    if 'result' in state and state['result']!=q: raise ValueError()
                    state['result']=q;self.reply(200,{'accepted':True,'request_id':receipt['request_id'],'result_digest':q['result_digest']})
                elif self.path=='/result' and is_owner and q==state['receipt']:self.reply(200,state.get('result',{'pending':True}))
                else:raise ValueError()
            except (ValueError,KeyError,AssertionError,TypeError,UnicodeError):self.reply(403,{})
    server=HTTPServer(('127.0.0.1',0),Handler)
    server.timeout=1
    for role,token in [('owner',owner),('agent',agent)]:write_new(root/(role+'.json'),{'port':server.server_port,'token':token})
    try:
        while __import__('time').monotonic()<expiry and not (root/'stop').exists():server.handle_request()
    finally:server.server_close()

def call(root,role,path,payload):
    cred=json.loads((root/(role+'.json')).read_text());port=cred['port'];req=Request(f'http://127.0.0.1:{port}{path}',data=canonical(payload),headers={'Authorization':'Bearer '+cred['token'],'Content-Type':'application/json'},method='POST')
    with urlopen(req,timeout=5) as resp:return json.loads(resp.read(131073))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['serve','agent-read','agent-return']);p.add_argument('root',type=pathlib.Path);p.add_argument('arg',nargs='?');args=p.parse_args();root=args.root.resolve()
    if args.action=='serve':
        if not root.is_dir() or root.stat().st_mode&0o077:raise SystemExit('private fixture directory required')
        expected=json.loads(pathlib.Path(args.arg).read_text());assert set(expected)==set(IDENT+['synthetic_text_sha256']);assert all(uid(expected[k]) for k in ('owner_id','agent_config_id','meeting_id')) and all(sha(expected[k]) for k in ('seal_digest','transcript_version_digest','synthetic_text_sha256'));serve(root,expected)
    elif args.action=='agent-read':print(json.dumps(call(root,'agent','/resolve',{'request_id':args.arg}),ensure_ascii=False))
    else:print(json.dumps(call(root,'agent','/return',json.loads(pathlib.Path(args.arg).read_text())),ensure_ascii=False))
if __name__=='__main__':main()
