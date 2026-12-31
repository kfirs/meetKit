#!/usr/bin/env python3
"""Only disposable permissionless fixed-fixture package; no capture/gRPC."""
import argparse,hashlib,importlib.util,json,os,pathlib,re,subprocess,sys,time,xml.etree.ElementTree as ET
P='com.inpersonmeetkit.fixtureproductjourneylab';ACT='com.inpersonmeetkit.app.SyntheticJourneyActivity';SER='emulator-5554'
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from fixture_product_journal_oracle import journal,uid,sha
def mod(name,file):
 spec=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
ui=mod('ui',ROOT/'verify-fixture-journey-ui.py')
manual=mod('manual',ROOT/'author-manual-fixture-return.py')
class GateHold(RuntimeError):
 def __init__(self,code):self.code=code;super().__init__('fixture_gate')
CODES={'GATE','COMMAND','DEVICE_INVENTORY','DEVICE_IDENTITY','PERMISSION','HOST_BOUNDARY','GRPC_ARGV','GRPC_LISTENER','WINDOW_READ','WINDOW_MISSING','WINDOW_DUPLICATE','WINDOW_NONE','WINDOW_FOREIGN','WINDOW_MALFORMED','APP_MISSING','APP_DUPLICATE','APP_NONE','APP_FOREIGN','APP_MALFORMED','UI_DUMP','UI_TREE','UI_STATUS','LAUNCH_COMMAND','LAUNCH_READY_TIMEOUT','STATUS_TIMEOUT','APP_HELD','APP_RESTART_REQUIRED','APP_CANCELED','APP_NO_SPEECH','TARGET','TARGET_AMBIGUOUS','MODAL_PREVIEW','TARGET_BOUNDS','TARGET_CLIPPED','TARGET_UNDERSIZED','TARGET_CHANGED','SCROLL_REGION','INSETS','RECEIPT_ORACLE','JOURNAL_ORACLE','RESULT_VIEW','JOURNAL_CHANGED','MODAL_TARGET'}
def need(v,code='GATE'):
 if not v:raise GateHold(code if code in CODES else 'GATE')
def run(args,seconds=12,data=None,maxbytes=1048576,code='COMMAND'):
 try:r=subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=seconds)
 except (OSError,subprocess.SubprocessError):raise GateHold(code) from None
 need(r.returncode==0 and len(r.stdout)<=maxbytes and len(r.stderr)<=65536,code)
 return r.stdout
def adb(*args,seconds=12,data=None,maxbytes=1048576,code='COMMAND'):return run(['adb','-s',SER,*args],seconds,data,maxbytes,code)
def sh(*args,code='COMMAND'):
 try:return adb('shell',*args,code=code).decode('utf8','strict').strip()
 except UnicodeError:raise GateHold(code) from None
def own():
 need(run(['adb','devices'],code='DEVICE_INVENTORY').decode().split()==['List','of','devices','attached',SER,'device'],'DEVICE_INVENTORY')
 need(sh('getprop','ro.kernel.qemu',code='DEVICE_IDENTITY')=='1' and sh('getprop','ro.build.version.sdk',code='DEVICE_IDENTITY')=='35' and sh('id','-u',code='DEVICE_IDENTITY')=='2000','DEVICE_IDENTITY')
 for perm in ('RECORD_AUDIO','CAMERA','INTERNET'):
  need(sh('dumpsys','package','check-permission','android.permission.'+perm,P,'0',code='PERMISSION')=='-1','PERMISSION')
def boundary(args):
 # Same earlier actual verified no-media guard, with explicit port and no gRPC requirement.
 from product_settings_smoke import verify_ui_host_boundary,HostBoundaryHold
 try:need(verify_ui_host_boundary(args.pid,args.netns,'MeetMeKitUI',SER,pathlib.Path(os.environ['ANDROID_HOME'])),'HOST_BOUNDARY')
 except HostBoundaryHold:raise GateHold('HOST_BOUNDARY') from None
 try:argv=(pathlib.Path('/proc')/str(args.pid)/'cmdline').read_bytes().split(b'\0')
 except OSError:raise GateHold('GRPC_ARGV') from None
 need(not any(x.startswith((b'-grpc',b'-gnss-grpc')) for x in argv),'GRPC_ARGV')
 need(not run(['ss','-H','-ltnp','sport = :8554'],code='GRPC_LISTENER').strip(),'GRPC_LISTENER')
 own()
def window_evidence(raw):
 """Parse exact own focused window AND focused activity from full display dump.
 Android 15 DisplayContent.dump emits each field; windows-only does not.
 Derived from previously qualified product note_window_evidence grammar.
 """
 if type(raw) is not str or len(raw)>1048576:return 'WINDOW_READ'
 current=re.findall(r'(?m)^[ \t]*mCurrentFocus=([^\r\n]*)$',raw)
 app=re.findall(r'(?m)^[ \t]*mFocusedApp=([^\r\n]*)$',raw)
 if not current:return 'WINDOW_MISSING'
 if len(current)!=1:return 'WINDOW_DUPLICATE'
 if current[0].strip()=='null':return 'WINDOW_NONE'
 w=re.fullmatch(r'Window\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+)\}',current[0].strip())
 if w is None:return 'WINDOW_MALFORMED'
 if w[1]!=P+'/'+ACT:return 'WINDOW_FOREIGN'
 if not app:return 'APP_MISSING'
 if len(app)!=1:return 'APP_DUPLICATE'
 if app[0].strip()=='null':return 'APP_NONE'
 a=re.fullmatch(r'ActivityRecord\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+) t[0-9]+\}',app[0].strip())
 if a is None:return 'APP_MALFORMED'
 return 'OWN' if a[1]==P+'/'+ACT else 'APP_FOREIGN'
def foreground():
 own();e=window_evidence(sh('dumpsys','window',code='WINDOW_READ'))
 need(e=='OWN',e)
def xml():
 foreground()
 # Fresh exact fixture-dump path. No stale XML reuse.
 sh('rm','-f','/data/local/tmp/meetmekit-fixture-ui.xml',code='UI_DUMP')
 sh('uiautomator','dump','/data/local/tmp/meetmekit-fixture-ui.xml',code='UI_DUMP')
 b=adb('exec-out','cat','/data/local/tmp/meetmekit-fixture-ui.xml',code='UI_TREE')
 foreground()
 try:return ET.fromstring(b)
 except ET.ParseError:raise GateHold('UI_TREE') from None
def status(root):
 nodes=[n.get('text','') for n in root.iter('node') if n.get('package')==P and n.get('content-desc')=='Synthetic journey status' and n.get('visible-to-user')!='false']
 if len(nodes)>1:raise GateHold('UI_STATUS')
 return nodes[0] if nodes else None
def box(raw):
 m=re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]',raw or '')
 if m is None:raise GateHold('TARGET_BOUNDS')
 x,y,X,Y=map(int,m.groups());need(0<=x<X<=720 and 0<=y<Y<=1280,'TARGET_BOUNDS')
 return x,y,X,Y
def safe_bounds():
 from product_usability_observer import source_safe,Hold
 try:return source_safe(sh('dumpsys','window','displays',code='INSETS'),720,1280)
 except Hold:raise GateHold('INSETS') from None
def scroll_box(root,safe):
 nodes=[n for n in root.iter('node') if n.get('package')==P and n.get('class')=='android.widget.ScrollView' and n.get('scrollable')=='true' and n.get('visible-to-user')!='false']
 need(len(nodes)==1,'SCROLL_REGION')
 x,y,X,Y=box(nodes[0].get('bounds'));a,b,A,B=safe
 rect=(max(x,a),max(y,b),min(X,A),min(Y,B))
 need(rect[2]-rect[0]>=192 and rect[3]-rect[1]>=384,'SCROLL_REGION')
 return rect
def search_target(root,label,safe,modal=False):
 labels={label} if label!='Share synthetic text' else {label,'SHARE SYNTHETIC TEXT'}
 nodes=[n for n in root.iter('node') if n.get('package')==P and labels.intersection({n.get('content-desc'),n.get('text')}) and n.get('enabled')=='true' and n.get('clickable')=='true']
 if len(nodes)>1:raise GateHold('TARGET_AMBIGUOUS')
 if not nodes:return None,None
 if nodes[0].get('visible-to-user')=='false':return None,None
 x,y,X,Y=box(nodes[0].get('bounds'));a,b,A,B=safe
 if not modal:
  scrolls=[n for n in root.iter('node') if n.get('package')==P and n.get('class')=='android.widget.ScrollView' and n.get('visible-to-user')!='false']
  need(len(scrolls)<=1,'SCROLL_REGION')
  if scrolls:
   sx,sy,sX,sY=box(scrolls[0].get('bounds'));a,b,A,B=max(a,sx),max(b,sy),min(A,sX),min(B,sY)
   need(a<A and b<B,'SCROLL_REGION')
 # Clipped visible bounds are not a safe touch. Distinguish exact top/bottom
 # clipping (bounded scroll only) from genuinely undersized interior control.
 if not (a<=x<X<=A and b<=y<Y<=B):return None,('up' if y<b else 'down' if Y>B else 'blocked')
 if X-x<96 or Y-y<96:
  if not modal and Y-y<96 and y<=b:return None,'up'
  if not modal and Y-y<96 and Y>=B:return None,'down'
  raise GateHold('TARGET_UNDERSIZED')
 return (str((x+X)//2),str((y+Y)//2)),None
def scroll(args,direction):
 need(direction in ('up','down'),'SCROLL_REGION')
 boundary(args);r=xml();rect=scroll_box(r,safe_bounds());x,y,X,Y=rect
 cx=str((x+X)//2);top=str(y+(Y-y)//4);bottom=str(Y-(Y-y)//4)
 foreground();sh('input','swipe',cx,bottom if direction=='down' else top,cx,top if direction=='down' else bottom,'400',code='SCROLL_REGION')
def tap(args,label,modal_check=None):
 for i in range(7):
  r=xml()
  if modal_check is not None:modal_check(r)
  xy,direction=search_target(r,label,safe_bounds(),modal_check is not None)
  if xy is not None:
   boundary(args);recheck=xml()
   if modal_check is not None:modal_check(recheck)
   need(search_target(recheck,label,safe_bounds(),modal_check is not None)==(xy,None),'TARGET_CHANGED')
   foreground();sh('input','tap',*xy);return
  # Never scroll a modal or foreign/ambiguous/blocked target.
  if modal_check is not None:raise GateHold('MODAL_TARGET')
  if direction=='blocked':raise GateHold('TARGET_CLIPPED')
  if i==6:break
  scroll(args,direction or ('down' if i<3 else 'up'))
 raise GateHold('TARGET')
def recognized(root):
 raw=ui.nodes(root,'Actual synthetic model transcript')
 prefix='ACTUAL MODEL TEXT · synthetic only · review required\n'
 tail='\nSynthetic source frames: 254976\nSynthetic fixture provenance: '
 need(raw.startswith(prefix));text,sep,_=raw[len(prefix):].rpartition(tail)
 need(bool(sep) and 0<len(text)<=4096);return text
def modal_oracle(root,recipient,text):
 expected=recipient+'\n\nOnly this recognized fixed synthetic AAC text, no audio/photos/notes: \n'+text
 owned=[n.get('text','') for n in root.iter('node') if n.get('package')==P and n.get('visible-to-user')!='false']
 need(owned.count('Share synthetic transcript only?')==1 and owned.count(expected)==1,'MODAL_PREVIEW')
def detail(code):print('FIXTURE_DETAIL:'+code+':PASS',flush=True)
def share(args,label,recipient,text,prefix):
 tap(args,label);detail(prefix+'_TARGET')
 r=xml();modal_oracle(r,recipient,text);detail(prefix+'_PREVIEW')
 tap(args,'Share synthetic text',lambda r:modal_oracle(r,recipient,text));detail(prefix+'_CONSENT')

def wait_status(args,expected,seconds=120):
 end=time.monotonic()+seconds;scrolls=0
 while time.monotonic()<end:
  r=xml();s=status(r)
  if s is None:
   need(scrolls<7,'UI_STATUS');scroll(args,'up');scrolls+=1;continue
  if s in expected:return r
  for prefix,code in [('HELD','APP_HELD'),('RESTART_REQUIRED','APP_RESTART_REQUIRED'),('Canceled','APP_CANCELED'),('ACTUAL MODEL RETURNED NO SPEECH','APP_NO_SPEECH')]:
   if s.startswith(prefix):raise GateHold(code)
  time.sleep(1)
 raise GateHold('STATUS_TIMEOUT')
def verify_ui(root,phase,j,manual_response=None,result_root=None):
 try:return ui.verify(root,phase,j,manual_response,result_root)
 except (ValueError,KeyError,TypeError):raise GateHold('RECEIPT_ORACLE') from None
def result_view(args,root):
 for i in range(7):
  nodes=[n for n in root.iter('node') if n.get('package')==P and n.get('content-desc')=='Synthetic returned result' and n.get('visible-to-user')!='false' and n.get('text','')]
  if len(nodes)>1:raise GateHold('RESULT_VIEW')
  if len(nodes)==1:return root
  if i==6:break
  scroll(args,'down');root=xml()
 raise GateHold('RESULT_VIEW')
def verify_result(args,root,phase,binding,tag,manual_response=None):
 # Two independently observed UI trees, not a fabricated merged tree.
 # Exact journal/selected version is reverified before and after read-only scroll.
 j=exact_journal(args,binding,tag+'-before')
 result=result_view(args,root)
 final=wait_status(args,{'FIXTURE_RESULT_STORED_VERIFIED' if phase=='stored' else 'FIXTURE_RESULT_COLD_READ_VERIFIED'})
 stable=exact_journal(args,binding,tag+'-after')
 first=verify_ui(root,phase,j,manual_response,result)
 second=verify_ui(final,phase,stable,manual_response,result)
 need(first==second,'RECEIPT_ORACLE');return second
def export_journal(args,tag):
 boundary(args)
 need(sh('run-as',P,'test','!','-e','no_backup/legacy-audio-proof-v1')=='')
 owner=json.loads(adb('exec-out','run-as',P,'cat','files/capture-owner-v1.json'))
 need(owner=={'schema_version':1,'mode':'NONE','meeting':'','abandoned':[]})
 mids=sh('run-as',P,'ls','-1','files/meetings').splitlines();need(len(mids)==1 and uid(mids[0]))
 mid=mids[0];d=args.base/tag/mid;d.mkdir(parents=True)
 raw=adb('exec-out','run-as',P,'cat',f'files/meetings/{mid}/meeting.json')
 doc=json.loads(raw);seg=doc['items'][0]['id'];need(uid(seg))
 names=sh('run-as',P,'ls','-1',f'files/meetings/{mid}').splitlines();need(set(names)=={'meeting.json',seg+'.m4a'})
 (d/'meeting.json').write_bytes(raw);(d/(seg+'.m4a')).write_bytes(adb('exec-out','run-as',P,'cat',f'files/meetings/{mid}/{seg}.m4a',maxbytes=105413))
 return journal(d),d
def exact_journal(args,binding,tag):
 try:j,_=export_journal(args,tag)
 except GateHold:raise
 except (ValueError,KeyError,TypeError,OSError):raise GateHold('JOURNAL_ORACLE') from None
 need(j==binding,'JOURNAL_CHANGED');return j
def launch(args):
 boundary(args);print('FIXTURE_ADMISSION:BOUNDARY:PASS',flush=True)
 sh('am','start','-W','-n',P+'/'+ACT,code='LAUNCH_COMMAND');print('FIXTURE_ADMISSION:START_COMMAND:PASS',flush=True)
 # Read-only bounded polling for transient startup focus; no touch or retry launch.
 deadline=time.monotonic()+15
 while True:
  try:foreground();break
  except GateHold as e:
   if e.code not in {'WINDOW_NONE','APP_NONE','WINDOW_FOREIGN','APP_FOREIGN'}:raise
   if time.monotonic()>=deadline:raise GateHold('LAUNCH_READY_TIMEOUT')
   time.sleep(.5)
 print('FIXTURE_ADMISSION:OWN_WINDOW:PASS',flush=True)
 wait_status(args,{'No operation. Explicit install or reopen required.'},30)
 print('FIXTURE_ADMISSION:READY_UI:PASS',flush=True)
def mark(name):print('FIXTURE_JOURNEY:'+name+':PASS',flush=True)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--pid',type=int,required=True);ap.add_argument('--netns',required=True);ap.add_argument('--base',type=pathlib.Path,required=True);args=ap.parse_args()
 stage='ADMISSION'
 try:
  launch(args);mark('LAUNCH')
  stage='JOURNAL';tap(args,'Create and finish synthetic meeting journal')
  wait_status(args,{'SYNTHETIC_JOURNAL_FINISHED_NO_PRODUCT_WITNESS'})
  j,d=export_journal(args,'journal-first');mark('JOURNAL_FINISHED')
  stage='MODEL';tap(args,'Install verified offline fixture model');wait_status(args,{'MODEL_PACK_VERIFIED'},180);mark('MODEL_VERIFIED')
  stage='ASR';tap(args,'Transcribe fixed synthetic AAC');r=wait_status(args,{'SYNTHETIC_TRANSCRIPT_READY'},180);m=verify_ui(r,'ready',exact_journal(args,j,'journal-asr'))
  need(m['word_edits']==0 and m['critical_matches']==8 and m['reference_words']==24 and m['frames']==254976);text=recognized(r);mark('ASR_24_WORDS_8_TERMS')
  stage='SCRIPTED';share(args,'Share with scripted test fixture','Scripted local fixture (not an AI or connected agent)',text,'SCRIPTED');r=wait_status(args,{'SCRIPTED_FIXTURE_REQUEST_ACCEPTED — no AI'})
  detail('SCRIPTED_RECEIPT_OBSERVED');verify_ui(r,'scripted-receipt',exact_journal(args,j,'journal-scripted'));detail('SCRIPTED_RECEIPT_VERIFIED');tap(args,'Check scripted fixture result');detail('SCRIPTED_CHECK_SENT');r=wait_status(args,{'FIXTURE_RESULT_STORED_VERIFIED'})
  detail('SCRIPTED_RESULT_OBSERVED');stored=verify_result(args,r,'stored',j,'journal-stored');need(stored['result_kind']=='scripted');mark('SCRIPTED_RESULT_STORED')
  stage='COLD';boundary(args);sh('am','force-stop',P);launch(args);tap(args,'Reopen exact synthetic transcript');r=wait_status(args,{'SYNTHETIC_TRANSCRIPT_REOPENED'})
  cold=verify_ui(r,'reopen',exact_journal(args,j,'journal-reopen'));need(cold['synthetic_version']==m['synthetic_version'])
  tap(args,'Check scripted fixture result');r=wait_status(args,{'FIXTURE_RESULT_COLD_READ_VERIFIED'})
  cold_result=verify_result(args,r,'cold',j,'journal-cold')
  need(cold_result['displayed_result_sha256']==stored['displayed_result_sha256']);mark('SCRIPTED_RESULT_COLD')
  stage='MANUAL';share(args,'Stage synthetic text for manual reviewer','Manual synthetic reviewer (authenticated test-file return only; not a connected agent)',text,'MANUAL');r=wait_status(args,{'MANUAL_SYNTHETIC_REQUEST_STAGED — no external delivery'})
  verify_ui(r,'manual-receipt',exact_journal(args,j,'journal-manual'))
  ex=args.base/'manual-fixture-exchange-v1';ex.mkdir()
  boundary(args)
  for name,cap in [('request.json',131072),('receipt.json',4096),('ready.json',4096),('review-test-key.bin',32)]:
   (ex/name).write_bytes(adb('exec-out','run-as',P,'cat','no_backup/manual-fixture-exchange-v1/'+name,maxbytes=cap))
  authored=args.base/'fixture-authored.json';authored.write_text(json.dumps({'summary':'Deterministic signed test return only. Not AI analysis.','entries':[{'kind':'observation','text':'This verifies the local signed test result path.'}]}))
  response=manual.body(ex,authored,exact_journal(args,j,'journal-manual-before-sign'))
  raw=manual.canonical(response)
  # Explicit single no-clobber fixed leaf, exact package, private stdin only.
  boundary(args)
  need(sh('run-as',P,'test','!','-e','no_backup/manual-fixture-exchange-v1/response.json')=='')
  adb('shell','-T','run-as',P,'sh','-c',"'set -C; umask 077; cat > no_backup/manual-fixture-exchange-v1/response.json'",data=raw)
  need(adb('exec-out','run-as',P,'cat','no_backup/manual-fixture-exchange-v1/response.json',maxbytes=131072)==raw)
  # Host helper key is ephemeral, never published; app-side route verifies HMAC itself.
  (ex/'review-test-key.bin').unlink();mark('SIGNED_FIXTURE_RESPONSE')
  tap(args,'Check authenticated manual test return');r=wait_status(args,{'FIXTURE_RESULT_STORED_VERIFIED'})
  ret=verify_result(args,r,'stored',j,'journal-manual-stored',response);need(ret['result_kind']=='manual_authenticated_test_file');mark('SIGNED_RESULT_STORED')
  boundary(args);sh('am','force-stop',P);launch(args);tap(args,'Reopen exact synthetic transcript');r=wait_status(args,{'SYNTHETIC_TRANSCRIPT_REOPENED'})
  verify_ui(r,'reopen',exact_journal(args,j,'journal-manual-reopen'))
  tap(args,'Check authenticated manual test return');r=wait_status(args,{'FIXTURE_RESULT_COLD_READ_VERIFIED'})
  returned=verify_result(args,r,'cold',j,'journal-manual-cold',response)
  need(returned['displayed_result_sha256']==ret['displayed_result_sha256']);mark('SIGNED_RESULT_COLD')
  stage='FINAL';boundary(args);sh('am','force-stop',P);mark('FINAL_STOP')
 except GateHold as e:
  print('FIXTURE_ADMISSION:HOLD_'+(e.code if e.code in CODES else 'GATE'),flush=True)
  print('FIXTURE_JOURNEY:HOLD_'+stage,flush=True);return 1
 except Exception:
  print('FIXTURE_ADMISSION:HOLD_GATE',flush=True)
  print('FIXTURE_JOURNEY:HOLD_'+stage,flush=True);return 1
 return 0
if __name__=='__main__':raise SystemExit(main())
