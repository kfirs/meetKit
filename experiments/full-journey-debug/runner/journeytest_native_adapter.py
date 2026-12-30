"""Concrete callback adapter for reviewed fresh disposable .journeytest runner.
No external network, actual user data, phone, app install, or launch by module.
Outer runner provides exact APK admission, capture proof and bounded adb wrapper.
"""
import json, os, pathlib, re, stat, subprocess, sys, tempfile, time, uuid, hashlib
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
from journeytest_after_capture import *

# Fixed exact owned labels from combined reviewed source; no arbitrary input.
BUTTONS=frozenset(('Settings','Capture','Meetings','Install Hebrew offline model (72.3 MB)','Install','Transcribe saved audio (Hebrew)','Transcribe','Choose transcript segments for test agent','Prepare selected text','Open synthetic agent pairing','Send transcript to agent','Cancel','Share transcript','Check agent insights','Close test agent session','Reopen verified Hebrew transcript'))
DIALOGS={'Install Hebrew offline model?':{'Install'},'Transcribe saved audio locally in Hebrew?':{'Transcribe'},'Share this transcript only':{'Cancel','Share transcript'},'Choose transcript segments (synthetic test only)':{'Prepare selected text'}}
class AndroidUi:
    def __init__(self,*,boundary,adb,sh,dump,focus,scroll,cold_reopen,original_audio,meeting_title):
        self._boundary=boundary;self.adb=adb;self.sh=sh;self.dump=dump;self.focus=focus;self.scroll=scroll;self._cold=cold_reopen;self._original=original_audio;self.meeting_title=meeting_title
    def boundary(self):self._boundary();need(self.focus()==PACKAGE,'UI_OWNER')
    @staticmethod
    def bounds(node):
        m=re.fullmatch(r'\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]',node.get('bounds',''))
        if not m:return None
        b=tuple(map(int,m.groups()));return b if 0<=b[0]<b[2]<=720 and 0<=b[1]<b[3]<=1280 else None
    @classmethod
    def own_nodes(cls,tree,label,first=False):
        return [n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('visible-to-user')!='false' and cls.bounds(n) and (n.get('text','').split('\n',1)[0]==label if first else label in (n.get('text',''),n.get('content-desc','')))]
    @classmethod
    def candidate(cls,tree,label,row=False):
        matches=cls.own_nodes(tree,label);need(len(matches)<=1,'UI_AMBIGUOUS')
        if not matches:return None
        n=matches[0];allowed={'android.widget.Button','android.widget.TextView'} if not row else {'android.widget.CheckedTextView'}
        if n.get('class') not in allowed or n.get('enabled')!='true':return None
        # Native AlertDialog choice may delegate click to its exact row parent.
        target=n
        if row and n.get('clickable')!='true':
            parent=next((p for p in tree.iter('node') if n in list(p)),None)
            if parent is None or parent.get('package')!=PACKAGE or parent.get('enabled')!='true' or parent.get('clickable')!='true':return None
            target=parent
        if target.get('clickable')!='true':return None
        b=cls.bounds(target);need(b and b[2]-b[0]>=96 and b[3]-b[1]>=96,'UI_TARGET_48DP')
        return b,n.get('checked','')
    def wait(self,label,first_line=False,enabled=None,timeout=120):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            for top in (True,False):
                for _ in range(5):
                    self.boundary();tree=self.dump();nodes=self.own_nodes(tree,label,first_line);need(len(nodes)<=1,'UI_AMBIGUOUS')
                    if len(nodes)==1 and (enabled is None or nodes[0].get('enabled')==enabled):return nodes[0]
                    if not self.scroll(tree,top):break
            time.sleep(.3)
        raise Hold('UI_WAIT_HOLD')
    def _tap(self,label,row=False,modal=None):
        need(label in BUTTONS or (row and re.fullmatch(r'Saved audio segment [1-9][0-9]? · [0-9]{1,4} seconds',label)),'UI_ACTION_SCOPE')
        for top in (True,False):
            for _ in range(6):
                self.boundary();tree=self.dump()
                if modal:need(len(self.own_nodes(tree,modal))==1,'UI_MODAL_SCOPE')
                found=self.candidate(tree,label,row)
                if found:
                    fresh=self.dump();self.boundary();need(not modal or len(self.own_nodes(fresh,modal))==1,'UI_MODAL_SCOPE')
                    if self.candidate(fresh,label,row)!=found:continue
                    b,checked=found
                    if row:need(checked=='false','UI_ROW_NOT_UNCHECKED')
                    self.sh('input','tap',str((b[0]+b[2])//2),str((b[1]+b[3])//2),timeout=5);self.boundary();return
                if modal or not self.scroll(tree,top):break
        raise Hold('UI_ACTION_HOLD')
    def tap(self,label):return self._tap(label)
    def dialog(self,title,button):need(button in DIALOGS.get(title,set()),'UI_MODAL_SCOPE');self.wait(title);return self._tap(button,modal=title)
    def choose_rows(self,title,labels,button):
        need(button=='Prepare selected text' and len(labels)==1,'UI_CHOICE_SCOPE');self.wait(title)
        tree=self.dump();rows=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.CheckedTextView' and n.get('visible-to-user')!='false'];need(rows and all(n.get('checked')=='false' for n in rows),'UI_ROWS_NOT_UNCHECKED')
        self._tap(labels[0],row=True,modal=title);tree=self.dump();nodes=self.own_nodes(tree,labels[0]);need(len(nodes)==1 and nodes[0].get('checked')=='true','UI_ROW_NOT_SELECTED');self._tap(button,modal=title)
    def private_read(self,path,maxlen):
        # All paths are relative to the exact disposable package, with fixed
        # namespaces + validated UUID/digest leaf names. Never accept arbitrary path.
        need(type(path) is str and len(path)<=300 and all(re.fullmatch(r'[a-z0-9_.-]+',x) and x not in ('.','..') for x in path.split('/')) and (path.startswith('no_backup/') or path.startswith('files/meetings/')),'PRIVATE_PATH')
        self.boundary();size=self.sh('run-as',PACKAGE,'stat','-c','%s',path,timeout=5).strip();need(re.fullmatch('[0-9]+',size) and 0<int(size)<=maxlen,'PRIVATE_SIZE')
        # Exact file full read; run-as package root, no path substitution.
        data=self.adb('exec-out','run-as',PACKAGE,'head','-c',str(maxlen+1),path,timeout=15);need(len(data)==int(size),'PRIVATE_READ_LENGTH')
        digest=self.sh('run-as',PACKAGE,'sha256sum',path,timeout=5).strip().split();need(len(digest)==2 and digest[0]==sha(data) and digest[1]==path,'PRIVATE_READ_DIGEST');self.boundary();return data
    def private_names(self,path):
        need(path=='no_backup/selected-agent-insights-v1','PRIVATE_LIST_SCOPE');self.boundary();raw=self.sh('run-as',PACKAGE,'ls','-1',path,timeout=5);names=raw.splitlines();need(len(names)<=8 and all(re.fullmatch('[0-9a-f]{64}\\.(?:json|receipt\\.json|receipt\\.json\\.intent)',x) for x in names),'PRIVATE_RESULT_INVENTORY');return names
    def verify_rendered_and_persisted_result(self,receipt):
        names=[x for x in self.private_names('no_backup/selected-agent-insights-v1') if re.fullmatch('[0-9a-f]{64}\\.json',x)];need(len(names)==1,'RESULT_COUNT')
        raw=self.private_read('no_backup/selected-agent-insights-v1/'+names[0],65536);result=strict_json(raw,65536);need(raw==canonical(result),'RESULT_CANONICAL');digest=result.pop('result_digest',None);need(digest==receipt['result_digest'] and digest==sha(canonical(result)) and result.get('request_id')==receipt['request_id'] and result.get('meeting_id')==receipt['meeting_id'] and result.get('seal_digest')==receipt['seal_digest'] and result.get('transcript_version_digest')==receipt['transcript_version_digest'] and result.get('review_required') is True and result.get('result_revision')==1,'RESULT_BINDING')
        self.wait(result['summary'],first_line=True)
    def cold_reopen(self,meeting):self._cold(meeting);self.boundary()
    def verify_original_audio_bytes(self):self._original()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*_a,**_k):raise Hold('FIXTURE_REDIRECT')
class Pairer:
    """Deterministic F2 responder only. Uses exact existing loopback fixture,
    distinct role tokens held in private directory, fixed reverse tunnel and
    owner-only app pairing. Never call an external agent or model.
    """
    FIXTURE_SHA='9c6d048ec9e3c6f849b2cd325d96faaef59b45e988083be2b401d447e13b62e5'
    def __init__(self,root,fixture,ui,write_pair,reverse,remove_reverse,network_boundary):
        self.root=pathlib.Path(root);self.fixture=pathlib.Path(fixture);self.ui=ui;self.write_pair=write_pair;self.reverse=reverse;self.remove_reverse=remove_reverse;self.boundary=network_boundary;self.proc=None;self.port=None;self.request=None;self.result=None
    def _write(self,name,data):
        p=self.root/name;need(p.parent==self.root,'FIXTURE_PATH');fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    def _read_role(self,role):
        p=self.root/(role+'.json');need(p.is_file() and not p.is_symlink() and p.stat().st_mode&0o077==0 and p.stat().st_size<=4096,'FIXTURE_ROLE_SCOPE');v=strict_json(p.read_bytes(),4096);need(set(v)=={'port','token'} and type(v['port']) is int and 1024<=v['port']<=65535 and re.fullmatch('[A-Za-z0-9_-]{43,128}',v['token']),'FIXTURE_ROLE');return v
    def provision(self,meta):
        self.boundary();need(self.proc is None and self.root.is_dir() and self.root.stat().st_mode&0o077==0 and not any(self.root.iterdir()),'FIXTURE_FRESH')
        source=self.fixture.read_bytes();need(sha(source)==self.FIXTURE_SHA,'FIXTURE_SOURCE_HASH')
        # Instrument only the exact known synthetic prepare acceptance line,
        # writing a count-only marker; never output transcript or role token.
        old=b"state.update(envelope=q,receipt=r,claimed=False);self.reply(200,r)";new=b"state.update(envelope=q,receipt=r,claimed=False);write_new(root/'prepared-count.json',{'accepted':1});self.reply(200,r)";need(source.count(old)==1,'FIXTURE_INSTRUMENTATION');self._write('fixture.py',source.replace(old,new))
        expected={k:meta[k] for k in ('meeting_id','seal_digest','transcript_version_digest','synthetic_text_sha256')};expected.update(owner_id=str(uuid.uuid4()),agent_config_id=str(uuid.uuid4()),agent_principal='isolated-active-qa-agent');self.expected=expected;self._write('expected.json',canonical(expected))
        self.proc=subprocess.Popen([sys.executable,'-B',str(self.root/'fixture.py'),'serve',str(self.root),str(self.root/'expected.json')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=False)
        deadline=time.monotonic()+8
        while time.monotonic()<deadline and not ((self.root/'owner.json').is_file() and (self.root/'agent.json').is_file()):need(self.proc.poll() is None,'FIXTURE_BOOT');time.sleep(.1)
        owner=self._read_role('owner');agent=self._read_role('agent');need(owner['port']==agent['port'] and owner['token']!=agent['token'],'FIXTURE_ROLES');self.port=owner['port'];self.agent=agent
        pair=dict(expected,schema='meetmekit.synthetic-journey-pairing.v1',language='he',port=self.port,owner_token=owner['token']);need(len(pair)==11,'PAIR_SCHEMA')
        self.reverse(self.port);self.write_pair(canonical(pair));self.boundary()
    def assert_no_request(self):
        self.boundary();need(not (self.root/'prepared-count.json').exists(),'CANCEL_PREPARED');need(not self.ui.private_names('no_backup/selected-agent-insights-v1'),'CANCEL_LOCAL_INTENT');self.boundary()
    def _agent_post(self,path,payload):
        need(path in ('/resolve','/return') and self.agent['port']==self.port,'FIXTURE_ENDPOINT');self.boundary();req=Request(f'http://127.0.0.1:{self.port}{path}',data=canonical(payload),headers={'Authorization':'Bearer '+self.agent['token'],'Content-Type':'application/json'},method='POST')
        opener=build_opener(ProxyHandler({}),NoRedirect());
        try:
            with opener.open(req,timeout=5) as response:
                need(response.status==200,'FIXTURE_HTTP');raw=response.read(131073)
        except (OSError,ValueError):raise Hold('FIXTURE_HTTP') from None
        self.boundary();return strict_json(raw,131072)
    def resolve_and_return(self,meta):
        count=strict_json((self.root/'prepared-count.json').read_bytes(),64);need(count=={'accepted':1},'PREPARE_COUNT');names=[x for x in self.ui.private_names('no_backup/selected-agent-insights-v1') if x.endswith('.receipt.json')];need(len(names)==1,'REQUEST_COUNT');r=strict_json(self.ui.private_read('no_backup/selected-agent-insights-v1/'+names[0],4096),4096);need(uid(r.get('request_id')),'REQUEST_ID')
        identities=('owner_id','agent_config_id','agent_principal','meeting_id','seal_digest','transcript_version_digest');need(all(r.get(k)==self.expected[k] for k in identities),'REQUEST_BINDING');e=self._agent_post('/resolve',{'request_id':r['request_id']});need(all(e.get(k)==self.expected[k] for k in identities) and e.get('scope')=='transcript_only' and e.get('review_required') is True and set(e)==set(identities)|{'schema','scope','language','transcript','review_required'},'AGENT_SCOPE');need(sha(e['transcript'].encode('utf-8'))==meta['synthetic_text_sha256'] and sha(canonical(e))==r.get('envelope_digest'),'AGENT_TEXT_BINDING')
        answer={k:r[k] for k in identities};answer.update(request_id=r['request_id'],result_id=str(uuid.uuid4()),result_revision=1,summary='Synthetic fixture response; no model analysis.',entries=[{'kind':'observation','text':'Exact selected synthetic transcript received.','transcript_version_digest':r['transcript_version_digest']}],review_required=True);answer['result_digest']=sha(canonical(answer));ack=self._agent_post('/return',answer);need(ack=={'accepted':True,'request_id':answer['request_id'],'result_digest':answer['result_digest']},'RETURN_ACK');self.request=r;self.result=answer;return {**{k:answer[k] for k in ('meeting_id','seal_digest','transcript_version_digest','request_id','result_digest')},'scope':'transcript_only'}
    def assert_same_request_and_result(self,receipt):
        names=[x for x in self.ui.private_names('no_backup/selected-agent-insights-v1') if x.endswith('.receipt.json')];need(len(names)==1,'REQUEST_COUNT');r=strict_json(self.ui.private_read('no_backup/selected-agent-insights-v1/'+names[0],4096),4096);need(r==self.request and receipt['result_digest']==self.result['result_digest'],'COLD_BINDING')
    def close(self):
        if self.port is not None:self.remove_reverse(self.port)
        if self.proc is not None:
            self._write('stop',b'');self.proc.wait(timeout=8);need(self.proc.returncode==0,'FIXTURE_CLEANUP');self.boundary()
            # Caller owns dedicated workspace teardown after all receipts.
