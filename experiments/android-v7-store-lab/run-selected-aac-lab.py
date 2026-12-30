"""Actual native x86 Hebrew file-backed synthetic probe.
Only inside exact reviewed fresh hosted emulator namespace; no runner startup.
No physical mic, camera, live data, deployment or agent. No raw logs or media.
"""
import argparse,hashlib,json,os,pathlib,re,subprocess,sys,time,unicodedata,xml.etree.ElementTree as ET
PKG="com.inpersonmeetkit.transcriptstorelab"
SERIAL="emulator-5554"
REFERENCE="דנה תבדוק את המסמך ביום שישי. לא לפרסם את השירות לפני יום שלישי. התקציב הוא ארבעים ושניים שקלים. מאיה תבדוק את הגיבוי ואת מסד הנתונים."
CRITICAL=("דנה","ביום שישי","לא לפרסם","יום שלישי","42 שקלים","מאיה","הגיבוי","מסד הנתונים")
STATUS_DESC="Selected synthetic AAC lab status"
HOLD_CODES=frozenset("AAC_FRAME_TOLERANCE APK_HASH APK_PERMISSIONS APK_SIZE CLEANUP_PACKAGE_SCOPE COLD_REOPEN_MISMATCH COMMAND_RECEIPT FIXTURE_MANIFEST FOREIGN_OVERLAY FRESH_PACKAGE INSTALL INSTALLED_HASH INSTALLED_PATH LAB_UI LAB_WINDOW MALFORMED_RESULT MALFORMED_TIMEOUT RESULT_BOUND RESULT_COUNTS RESULT_MODE RESULT_SCHEMA RESULT_TIMEOUT RESULT_VERSION SELECTION_READBACK SILENCE_TEXT_UNEXPECTED STATUS_SCOPE TARGET_GEOMETRY TARGET_IDENTITY TARGET_MISSING TARGET_NOT_READY TARGET_STALE TEXT_BOUND TEXT_EMPTY UNEXPECTED_TERMINAL UNINSTALL UNINSTALL_PROOF VOICED_SEGMENT_EMPTY COMMAND_OR_CONTRACT".split())
RESULT_HEADERS=frozenset({"LAB_SELECTED_RESULT","LAB_SELECTED_REOPEN"})
def exact_status(value,expected):
 return value.startswith(expected+"\n") if expected in RESULT_HEADERS else value==expected
class Hold(RuntimeError):pass
def need(ok,code):
 if not ok:raise Hold(code)
def normalize(text):
 text=unicodedata.normalize("NFC",text).replace("ארבעים ושניים","42").replace("ארבעים ושתיים","42").replace("ארבעים ושנים","42")
 return " ".join("".join(ch if ch.isalnum() else " " for ch in text).split())
def distance(a,b):
 row=list(range(len(b)+1))
 for x in a:
  nextrow=[row[0]+1]
  for j,y in enumerate(b,1):nextrow.append(min(nextrow[-1]+1,row[j]+1,row[j-1]+(x!=y)))
  row=nextrow
 return row[-1]
def metrics(transcript):
 need(type(transcript) is str and 0<len(transcript)<=4096,"TEXT_BOUND")
 a,b=normalize(REFERENCE),normalize(transcript);need(bool(b),"TEXT_EMPTY")
 return {"reference_words":len(a.split()),"word_edits":distance(a.split(),b.split()),"reference_chars":len(a.replace(" ","")),"char_edits":distance(a.replace(" ",""),b.replace(" ","")),"critical_literal_matches":sum((" "+normalize(k)+" ") in (" "+b+" ") for k in CRITICAL),"critical_terms":len(CRITICAL)}
OWNER="f1800000-0000-4000-8000-000000000001"
MANIFEST_SHA="59dd6c1d36ce02ec14824d075ed9d1de2a738c66d4047af1da77f806f1805a50"
# Independent collector binds expected IDs/order to the pinned fixture manifest.
SCENARIO_IDS={"short":("f1800000-0000-4000-8000-000000000010",(("short.m4a","f1800000-0000-4000-8000-000000000011"),)),"long":("f1800000-0000-4000-8000-000000000020",(("long-a.m4a","f1800000-0000-4000-8000-000000000021"),("long-b.m4a","f1800000-0000-4000-8000-000000000022"))),"silence":("f1800000-0000-4000-8000-000000000030",(("silence.m4a","f1800000-0000-4000-8000-000000000031"),))}
EXPECTED_FRAMES={"short":[254976],"long":[1019904,1026048],"silence":[80896]}
def expected_version(mode):
 need(mode in SCENARIO_IDS,"RESULT_MODE")
 p=pathlib.Path(__file__).resolve().parent/"fixtures/generated/manifest.json"
 need(p.is_file() and not p.is_symlink() and p.stat().st_size<=32768,"FIXTURE_MANIFEST")
 raw=p.read_bytes()
 need(hashlib.sha256(raw).hexdigest()==MANIFEST_SHA,"FIXTURE_MANIFEST")
 fixtures=json.loads(raw)["fixtures"];meeting,items=SCENARIO_IDS[mode];frames=EXPECTED_FRAMES[mode]
 domain="meetmekit.legacy.verified-audio-completion.v1";seal=[domain,OWNER,meeting];rows=[];media=[];version=[]
 now="2026-01-01T00:00:00Z"
 for (filename,id),n in zip(items,frames):
  v=fixtures[filename];need(type(v["bytes"]) is int and v["bytes"]>0 and re.fullmatch(r"[0-9a-f]{64}",v["sha256"]),"FIXTURE_MANIFEST")
  common=dict(id=id,filename=id+".m4a",sha256=v["sha256"],size_bytes=v["bytes"])
  rows.append(dict(common,decoded_frames=n,sample_rate=16000,channels=1))
  media.append(dict(common,kind="audio",captured_at=now,mime="audio/mp4"))
  seal.extend((id,id+".m4a",v["sha256"],str(v["bytes"]),str(n),"16000","1"))
  version.extend((id,v["sha256"],str(v["bytes"])))
 digest=hashlib.sha256(("\n".join(seal)+"\n").encode()).hexdigest()
 doc=dict(meeting_id=meeting,title="Synthetic fixed fixture",state="finished",started_at=now,ended_at=now,consent=True,automatic_upload=False,delivery="local",endpoint="",token_key="",items=media,audio_completion_v1=dict(schema_version=1,domain=domain,installation_id=OWNER,meeting_id=meeting,ordered_audio=rows,audio_seal_sha256=digest))
 source=hashlib.sha256(json.dumps(doc,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()
 key=["meetmekit.legacy.local-transcript.v2",OWNER,meeting,source,digest,"he","zipformer2-66m-streaming-he@6c07526ebfdfc71d12ed4ce6aaebe32774a2613a","sherpa-2.0.4","android-aac-normalized-pts-v2","16000",*version]
 return hashlib.sha256(("\n".join(key)+"\n").encode()).hexdigest()
def parse_selected(text,mode):
 need(type(text) is str and 0<len(text)<=60000,"RESULT_BOUND")
 lines=text.split("\n");need(len(lines)>=6 and lines[0] in ("LAB_SELECTED_RESULT","LAB_SELECTED_REOPEN"),"RESULT_SCHEMA")
 m=re.fullmatch(r"Frames: ([0-9]+)",lines[1]);n=re.fullmatch(r"Segments: ([0-9]+)",lines[2]);k=re.fullmatch(r"Version: ([0-9a-f]{64})",lines[3]);need(m and n and k,"RESULT_SCHEMA")
 need(k[1]==expected_version(mode),"RESULT_VERSION")
 expected={"short":[254976],"long":[1019904,1026048],"silence":[80896]}[mode];counts=[];texts=[]
 for line in lines[4:]:
  frame=re.fullmatch(r"Segment frames: ([0-9]+)",line)
  if frame:counts.append(int(frame[1]));texts.append("")
  else:need(bool(texts),"RESULT_SCHEMA");texts[-1]+=("\n" if texts[-1] else "")+line
 need(int(n[1])==len(expected)==len(counts)==len(texts) and int(m[1])==sum(counts),"RESULT_COUNTS")
 need(counts==expected,"AAC_FRAME_TOLERANCE")
 speech=" ".join(texts);stats={"frames":sum(counts),"segment_frames":counts,"version":k[1],"speech_chars":len(speech.strip())}
 if mode=="silence":need(texts==[""],"SILENCE_TEXT_UNEXPECTED")
 else:
  need(all(bool(normalize(t)) for t in texts),"VOICED_SEGMENT_EMPTY")
  refs=[REFERENCE] if mode=="short" else [" ".join([REFERENCE]*4)]*2
  r=normalize(" ".join(refs));t=normalize(speech);stats.update(reference_words=len(r.split()),word_edits=distance(r.split(),t.split()),reference_chars=len(r.replace(" ","")),char_edits=distance(r.replace(" ",""),t.replace(" ","")),critical_literal_matches=sum((" "+normalize(term)+" ") in (" "+normalize(v)+" ") for v in texts for term in CRITICAL),critical_terms=len(texts)*len(CRITICAL))
 return stats,tuple(texts) # raw synthetic text only in private memory; publisher takes stats only.
def run_cmd(cmd,timeout=15):
 r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=True)
 need(not r.stderr and len(r.stdout)<=2*1024*1024,"COMMAND_RECEIPT")
 return r.stdout.decode("utf8","strict").strip()
def cleanup_install_attempt(boundary,sh,adb):
 boundary()
 present=sh("pm","list","packages",PKG)
 need(present in ("","package:"+PKG),"CLEANUP_PACKAGE_SCOPE")
 if present:
  try:sh("am","force-stop",PKG)
  finally:
   need(adb("uninstall",PKG,timeout=30)=="Success","UNINSTALL")
   need(sh("pm","list","packages",PKG)=="","UNINSTALL_PROOF")
 boundary()
 need(sh("pm","list","packages",PKG)=="","UNINSTALL_PROOF")
 print("SELECTED_AAC_LAB_CLEANUP:PASS",flush=True)
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--repo",type=pathlib.Path,required=True)
 p.add_argument("--apk",type=pathlib.Path,required=True)
 p.add_argument("--apk-sha256",required=True)
 p.add_argument("--aapt",required=True)
 p.add_argument("--apksigner",required=True)
 p.add_argument("--emulator-pid",type=int,required=True)
 p.add_argument("--netns",required=True)
 p.add_argument("--fresh-disposable-emulator",action="store_true",required=True)
 a=p.parse_args();sys.path.insert(0,str(a.repo/"android/tests"))
 from product_settings_smoke import verify_ui_host_boundary,verify_ui_external_boundary,focus_package,viewport
 from product_usability_observer import source_safe,box,inside
 def adb(*args,timeout=10):return run_cmd(["adb","-s",SERIAL,*args],timeout)
 def sh(*args,timeout=10):return adb("shell",*args,timeout=timeout)
 def boundary():
  verify_ui_external_boundary(lambda:verify_ui_host_boundary(a.emulator_pid,a.netns,"MeetMeKitUI",SERIAL,pathlib.Path(os.environ["ANDROID_HOME"])),lambda:run_cmd(["adb","devices"]),sh,lambda *cmd:sh(*cmd,timeout=4))
 def own():
  raw=sh("dumpsys","window",timeout=4)
  f=re.findall(r"(?m)^\s*mFocusedApp=ActivityRecord\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+) t[0-9]+\}\s*$",raw)
  return focus_package(raw)==PKG and len(f)==1 and f[0] in (PKG+"/com.inpersonmeetkit.app.SyntheticV7StoreActivity",PKG+"/.SyntheticV7StoreActivity")
 def tree():
  need(own(),"LAB_WINDOW")
  path="/data/local/tmp/meetkit-selected-aac-lab.xml"
  sh("rm","-f",path);sh("uiautomator","dump",path,timeout=8)
  text=sh("cat",path);need(0<len(text)<=1024*1024 and own(),"LAB_UI")
  return ET.fromstring(text)

 def status():
  t=tree();v=[n.get("text","") for n in t.iter("node") if n.get("package")==PKG and n.get("content-desc")==STATUS_DESC]
  need(len(v)==1 and len(v[0])<=60000,"STATUS_SCOPE");return v[0]
 def target(t,label,safe,dpi):
  for n in t.iter("node"):
   if n.get("package")==PKG or n.get("visible-to-user")=="false":continue
   b=box(n.get("bounds",""));need(b is not None and b[0]<=b[2] and b[1]<=b[3],"FOREIGN_OVERLAY")
   need(not(max(b[0],safe[0])<min(b[2],safe[2]) and max(b[1],safe[1])<min(b[3],safe[3])),"FOREIGN_OVERLAY")
  nodes=[n for n in t.iter("node") if n.get("package")==PKG and n.get("content-desc")==label and n.get("text")==label and n.get("class")=="android.widget.Button"]
  need(len(nodes)>0,"TARGET_MISSING");need(len(nodes)==1,"TARGET_IDENTITY");n=nodes[0];need(n.get("enabled")=="true" and n.get("clickable")=="true" and n.get("visible-to-user")!="false","TARGET_NOT_READY")
  b=box(n.get("bounds",""));need(inside(b,safe) and (b[2]-b[0])*160>=48*dpi and (b[3]-b[1])*160>=48*dpi,"TARGET_GEOMETRY");return b
 def tap(label):
  boundary();w,h,dpi,_=viewport(sh("wm","size"),sh("wm","density"),sh("settings","get","system","font_scale"));deadline=time.monotonic()+12;first=None
  for _ in range(4):
   if time.monotonic()>=deadline:break
   safe=source_safe(sh("dumpsys","window","displays"),w,h)
   try:first=target(tree(),label,safe,dpi)
   except Hold as e:
    if str(e) not in ("TARGET_MISSING","TARGET_NOT_READY"):raise
    time.sleep(.3);continue
   break
  need(first is not None,"TARGET_NOT_READY")
  safe2=source_safe(sh("dumpsys","window","displays"),w,h);need(safe==safe2 and target(tree(),label,safe2,dpi)==first and own(),"TARGET_STALE")
  sh("input","tap",str((first[0]+first[2])//2),str((first[1]+first[3])//2))
 def wait(prefix,limit):
  until=time.monotonic()+limit
  while time.monotonic()<until:
   v=status()
   if exact_status(v,prefix):return v
   if v.startswith(("LAB_SELECTED_HELD","LAB_SELECTED_RESTART_REQUIRED","LAB_SELECTED_REOPEN_HELD","LAB_SELECTED_COMMITTED_BEFORE_CANCEL","LAB_SELECTED_CANCEL_UNVERIFIED")):raise Hold("UNEXPECTED_TERMINAL")
   time.sleep(.4)
  raise Hold("RESULT_TIMEOUT")
 def open_activity():
  sh("am","start","-W","-n",PKG+"/com.inpersonmeetkit.app.SyntheticV7StoreActivity",timeout=20)
  until=time.monotonic()+15
  while time.monotonic()<until and not own():time.sleep(.25)
  need(own(),"LAB_WINDOW")
 def choose(label):
  tap(label);t=tree();value=[n.get("text") for n in t.iter("node") if n.get("package")==PKG and n.get("content-desc")=="Selected synthetic meeting"]
  need(value==[label],"SELECTION_READBACK")
 def install_pack():tap("Install verified synthetic model pack");wait("LAB_SELECTED_PACK_VERIFIED",120)
 def publish(mode,record,started):
  # End-to-end observed UI interval includes tap/read/poll overhead, not a
  # measured isolated native runtime or real-device benchmark.
  elapsed_ms=max(1,round((time.monotonic()-started)*1000))
  need(elapsed_ms<=360000,"RESULT_TIMEOUT")
  print("SELECTED_AAC_LAB_RESULT:"+json.dumps({"mode":mode,**record,"observed_ms":elapsed_ms},separators=(",",":")),flush=True)
 install_attempted=False
 try:
  boundary()
  need(a.apk.is_file() and not a.apk.is_symlink() and a.apk.stat().st_size<=160*1024*1024,"APK_SIZE")
  need(hashlib.sha256(a.apk.read_bytes()).hexdigest()==a.apk_sha256,"APK_HASH")
  need(run_cmd([a.aapt,"dump","permissions",str(a.apk)])=="package: "+PKG,"APK_PERMISSIONS")
  run_cmd([a.apksigner,"verify",str(a.apk)],timeout=20);need(sh("pm","list","packages",PKG)=="","FRESH_PACKAGE")
  install_attempted=True;receipt=adb("install","--streaming","--no-incremental",str(a.apk),timeout=120);need(receipt in ("Success","Performing Streamed Install\nSuccess"),"INSTALL")
  paths=sh("pm","path",PKG).splitlines();need(len(paths)==1 and re.fullmatch(r"package:/data/app/[A-Za-z0-9_./=~-]+/base\.apk",paths[0]),"INSTALLED_PATH")
  need(sh("sha256sum",paths[0][8:]).split()[0]==a.apk_sha256,"INSTALLED_HASH");boundary();open_activity();install_pack()
  choose("Short synthetic meeting");started=time.monotonic();tap("Transcribe selected synthetic meeting");short=parse_selected(wait("LAB_SELECTED_RESULT",180),"short");publish("short",short[0],started);boundary()
  sh("am","force-stop",PKG);boundary();open_activity();choose("Short synthetic meeting");tap("Reopen selected synthetic transcript");reopened=parse_selected(wait("LAB_SELECTED_REOPEN",30),"short");need(short==reopened,"COLD_REOPEN_MISMATCH");print("SELECTED_AAC_LAB_CHECK:COLD_REOPEN_PASS",flush=True)
  install_pack();choose("Long synthetic meeting");tap("Transcribe selected synthetic meeting");wait("LAB_SELECTED_NATIVE_CANCEL_READY",90);tap("Cancel synthetic transcription");wait("LAB_SELECTED_CANCELED_VERIFIED",60);tap("Reopen selected synthetic transcript");wait("LAB_SELECTED_NO_READY_VERSION",30);print("SELECTED_AAC_LAB_CHECK:CANCEL_NO_READY_PASS",flush=True)
  started=time.monotonic();tap("Transcribe selected synthetic meeting");long=parse_selected(wait("LAB_SELECTED_RESULT",300),"long");publish("long",long[0],started);boundary()
  choose("Silence synthetic meeting");started=time.monotonic();tap("Transcribe selected synthetic meeting");silence=parse_selected(wait("LAB_SELECTED_RESULT",120),"silence");need(silence[0]["speech_chars"]==0,"SILENCE_TEXT_UNEXPECTED");publish("silence",silence[0],started);boundary()
  choose("Malformed synthetic meeting");tap("Transcribe selected synthetic meeting");wait("LAB_SELECTED_MALFORMED_NO_CLOSED_PROOF",60)
  tap("Reopen selected synthetic transcript");wait("LAB_SELECTED_NO_READY_VERSION",30);print("SELECTED_AAC_LAB_CHECK:MALFORMED_NO_READY_PASS",flush=True);boundary()
  choose("Changed synthetic source");tap("Transcribe selected synthetic meeting");wait("LAB_SELECTED_MUTATION_NO_READY",120);print("SELECTED_AAC_LAB_CHECK:MUTATION_NO_READY_PASS",flush=True);boundary()
  choose("Unverified cleanup fixture");tap("Transcribe selected synthetic meeting");wait("LAB_SELECTED_UNVERIFIED_CLEANUP_NO_READY",120);print("SELECTED_AAC_LAB_CHECK:SIMULATED_UNKNOWN_CLEANUP_NO_READY_PASS",flush=True);boundary()

 finally:
  if install_attempted:cleanup_install_attempt(boundary,sh,adb)
 print("SELECTED_AAC_LAB_SCOPE:ACTUAL_SYNTHETIC_V7_STORE_ONLY",flush=True)
if __name__=="__main__":
 try:main()
 except Exception as exc:
  # No raw UI text, native exception, credential or unrestricted logs.
  code=str(exc) if isinstance(exc,Hold) and str(exc) in HOLD_CODES else "COMMAND_OR_CONTRACT"
  print("SELECTED_AAC_LAB:HOLD:"+code,flush=True);raise SystemExit(1)
