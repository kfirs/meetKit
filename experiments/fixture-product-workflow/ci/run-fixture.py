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
def need(v):
 if not v:raise RuntimeError('fixture_gate')
def run(args,seconds=12,data=None,maxbytes=1048576):
 r=subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=seconds)
 need(r.returncode==0 and len(r.stdout)<=maxbytes and len(r.stderr)<=65536)
 return r.stdout
def adb(*args,seconds=12,data=None,maxbytes=1048576):return run(['adb','-s',SER,*args],seconds,data,maxbytes)
def sh(*args):return adb('shell',*args).decode('utf8','strict').strip()
def own():
 need(run(['adb','devices']).decode().split()==['List','of','devices','attached',SER,'device'])
 need(sh('getprop','ro.kernel.qemu')=='1' and sh('getprop','ro.build.version.sdk')=='35' and sh('id','-u')=='2000')
 for perm in ('RECORD_AUDIO','CAMERA','INTERNET'):
  need(sh('dumpsys','package','check-permission','android.permission.'+perm,P,'0')=='-1')
def boundary(args):
 # Same earlier actual verified no-media guard, with explicit port and no gRPC requirement.
 from product_settings_smoke import verify_ui_host_boundary
 need(verify_ui_host_boundary(args.pid,args.netns,'MeetMeKitUI',SER,pathlib.Path(os.environ['ANDROID_HOME'])))
 # No gRPC launch options or listener in this fixture-only route.
 argv=(pathlib.Path('/proc')/str(args.pid)/'cmdline').read_bytes().split(b'\0')
 need(not any(x.startswith((b'-grpc',b'-gnss-grpc')) for x in argv))
 need(not run(['ss','-H','-ltnp','sport = :8554']).strip())
 own()
def foreground():
 own();w=sh('dumpsys','window','windows')
 line=[x for x in w.splitlines() if 'mCurrentFocus=' in x]
 need(len(line)==1 and P+'/' in line[0] and ACT in line[0])
def xml():
 foreground()
 # Only fixed test path and own foreground. No screenshot or raw transcript log.
 sh('uiautomator','dump','/data/local/tmp/meetmekit-fixture-ui.xml')
 b=adb('exec-out','cat','/data/local/tmp/meetmekit-fixture-ui.xml')
 return ET.fromstring(b)
def status(root):return ui.nodes(root,'Synthetic journey status')
def find(root,label):
 labels={label} if label!='Share synthetic text' else {label,'SHARE SYNTHETIC TEXT'}
 nodes=[n for n in root.iter('node') if n.get('package')==P and labels.intersection({n.get('content-desc'),n.get('text')}) and n.get('enabled')=='true' and n.get('clickable')=='true']
 if len(nodes)>1:raise RuntimeError('ambiguous')
 if not nodes:return None
 m=re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]',nodes[0].get('bounds',''));need(m)
 x,y,X,Y=map(int,m.groups());need(0<=x<X<=720 and 0<=y<Y<=1280 and X-x>=96 and Y-y>=96)
 return (str((x+X)//2),str((y+Y)//2))
def tap(args,label,modal_check=None):
 for i in range(5):
  r=xml();
  if modal_check is not None:modal_check(r)
  xy=find(r,label)
  if xy is not None:
   boundary(args);recheck=xml();
   if modal_check is not None:modal_check(recheck)
   need(find(recheck,label)==xy);sh('input','tap',*xy);return
  # Only own scroll view, bounded exact swipe for this 720x1280 disposable configuration.
  if i==4:break
  boundary(args);foreground();sh('input','swipe','360','1050','360','350','400')
 raise RuntimeError('target')
def recognized(root):
 raw=ui.nodes(root,'Actual synthetic model transcript')
 prefix='ACTUAL MODEL TEXT · synthetic only · review required\n'
 tail='\nSynthetic source frames: 254976\nSynthetic fixture provenance: '
 need(raw.startswith(prefix));text,sep,_=raw[len(prefix):].rpartition(tail)
 need(bool(sep) and 0<len(text)<=4096);return text
def modal_oracle(root,recipient,text):
 expected=recipient+'\n\nOnly this recognized fixed synthetic AAC text, no audio/photos/notes: \n'+text
 owned=[n.get('text','') for n in root.iter('node') if n.get('package')==P]
 need(owned.count('Share synthetic transcript only?')==1 and owned.count(expected)==1)
def share(args,label,recipient,text):
 tap(args,label);tap(args,'Share synthetic text',lambda r:modal_oracle(r,recipient,text))
def wait_status(expected,seconds=120):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  r=xml();s=status(r)
  if s in expected:return r
  if s.startswith(('HELD','RESTART_REQUIRED','Canceled','ACTUAL MODEL RETURNED NO SPEECH')):raise RuntimeError('app_hold')
  time.sleep(1)
 raise RuntimeError('status_timeout')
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
 j,_=export_journal(args,tag);need(j==binding);return j
def launch(args):
 boundary(args);sh('am','start','-W','-n',P+'/'+ACT)
 wait_status({'No operation. Explicit install or reopen required.'},30)
def mark(name):print('FIXTURE_JOURNEY:'+name+':PASS',flush=True)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--pid',type=int,required=True);ap.add_argument('--netns',required=True);ap.add_argument('--base',type=pathlib.Path,required=True);args=ap.parse_args()
 stage='ADMISSION'
 try:
  launch(args);mark('LAUNCH')
  stage='JOURNAL';tap(args,'Create and finish synthetic meeting journal')
  wait_status({'SYNTHETIC_JOURNAL_FINISHED_NO_PRODUCT_WITNESS'})
  j,d=export_journal(args,'journal-first');mark('JOURNAL_FINISHED')
  stage='MODEL';tap(args,'Install verified offline fixture model');wait_status({'MODEL_PACK_VERIFIED'},180);mark('MODEL_VERIFIED')
  stage='ASR';tap(args,'Transcribe fixed synthetic AAC');r=wait_status({'SYNTHETIC_TRANSCRIPT_READY'},180);m=ui.verify(r,'ready',exact_journal(args,j,'journal-asr'))
  need(m['word_edits']==0 and m['critical_matches']==8 and m['reference_words']==24 and m['frames']==254976);text=recognized(r);mark('ASR_24_WORDS_8_TERMS')
  stage='SCRIPTED';share(args,'Share with scripted test fixture','Scripted local fixture (not an AI or connected agent)',text);r=wait_status({'SCRIPTED_FIXTURE_REQUEST_ACCEPTED — no AI'})
  ui.verify(r,'scripted-receipt',exact_journal(args,j,'journal-scripted'));tap(args,'Check scripted fixture result');r=wait_status({'FIXTURE_RESULT_STORED_VERIFIED'})
  stored=ui.verify(r,'stored',exact_journal(args,j,'journal-stored'));need(stored['result_kind']=='scripted');mark('SCRIPTED_RESULT_STORED')
  stage='COLD';boundary(args);sh('am','force-stop',P);launch(args);tap(args,'Reopen exact synthetic transcript');r=wait_status({'SYNTHETIC_TRANSCRIPT_REOPENED'})
  cold=ui.verify(r,'reopen',exact_journal(args,j,'journal-reopen'));need(cold['synthetic_version']==m['synthetic_version'])
  tap(args,'Check scripted fixture result');r=wait_status({'FIXTURE_RESULT_COLD_READ_VERIFIED'})
  cold_result=ui.verify(r,'cold',exact_journal(args,j,'journal-cold'))
  need(cold_result['displayed_result_sha256']==stored['displayed_result_sha256']);mark('SCRIPTED_RESULT_COLD')
  stage='MANUAL';share(args,'Stage synthetic text for manual reviewer','Manual synthetic reviewer (authenticated test-file return only; not a connected agent)',text);r=wait_status({'MANUAL_SYNTHETIC_REQUEST_STAGED — no external delivery'})
  ui.verify(r,'manual-receipt',exact_journal(args,j,'journal-manual'))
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
  tap(args,'Check authenticated manual test return');r=wait_status({'FIXTURE_RESULT_STORED_VERIFIED'})
  ret=ui.verify(r,'stored',exact_journal(args,j,'journal-manual-stored'),response);need(ret['result_kind']=='manual_authenticated_test_file');mark('SIGNED_RESULT_STORED')
  boundary(args);sh('am','force-stop',P);launch(args);tap(args,'Reopen exact synthetic transcript');r=wait_status({'SYNTHETIC_TRANSCRIPT_REOPENED'})
  ui.verify(r,'reopen',exact_journal(args,j,'journal-manual-reopen'))
  tap(args,'Check authenticated manual test return');r=wait_status({'FIXTURE_RESULT_COLD_READ_VERIFIED'})
  returned=ui.verify(r,'cold',exact_journal(args,j,'journal-manual-cold'),response)
  need(returned['displayed_result_sha256']==ret['displayed_result_sha256']);mark('SIGNED_RESULT_COLD')
  stage='FINAL';boundary(args);sh('am','force-stop',P);mark('FINAL_STOP')
 except Exception:
  print('FIXTURE_JOURNEY:HOLD_'+stage,flush=True);return 1
 return 0
if __name__=='__main__':raise SystemExit(main())
