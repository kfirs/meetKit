"""Actual native x86 Hebrew file-backed synthetic probe.
Only inside exact reviewed fresh hosted emulator namespace; no runner startup.
No physical mic, camera, live data, deployment or agent. No raw logs or media.
"""
import argparse,hashlib,json,os,pathlib,re,subprocess,sys,time,unicodedata,xml.etree.ElementTree as ET
PKG="com.inpersonmeetkit.asrfiletest"
SERIAL="emulator-5554"
REFERENCE="דנה תבדוק את המסמך ביום שישי. לא לפרסם את השירות לפני יום שלישי. התקציב הוא ארבעים ושניים שקלים. מאיה תבדוק את הגיבוי ואת מסד הנתונים."
CRITICAL=("דנה","ביום שישי","לא לפרסם","יום שלישי","42 שקלים","מאיה","הגיבוי","מסד הנתונים")
START="Stage pack and run synthetic Hebrew probe"
START_DESC="Start synthetic Hebrew file probe"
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
def result_text(text):
 m=re.fullmatch(r"LAB_SYNTHETIC_FILE_RESULT\nFrames: ([0-9]+)\nPackMs: ([0-9]+)\nNativeMs: ([0-9]+)\n(.{1,4096})",text,re.S)
 need(m is not None,"RESULT_SCHEMA")
 frames,pack,native=map(int,m.groups()[:3]);need(frames==254790 and 0<=pack<=180000 and 0<native<=180000,"RESULT_SCOPE")
 return {"frames":frames,"pack_ms":pack,"native_ms":native,"rtf_native":native/1000/(frames/16000),**metrics(m[4])}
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
 print("HE_FILE_LAB_CLEANUP:PASS",flush=True)
def start_target(t,box):
 nodes=[n for n in t.iter("node") if n.get("package")==PKG and n.get("content-desc")==START_DESC]
 need(len(nodes)<=1,"LAB_START_AMBIGUOUS")
 need(len(nodes)==1,"LAB_START_MISSING")
 n=nodes[0]
 need(n.get("class")=="android.widget.Button" and n.get("text")==START,"LAB_START_LABEL")
 need(n.get("clickable")=="true","LAB_START_NOT_ACTION")
 need(n.get("enabled")=="true" and n.get("visible-to-user")!="false","LAB_START_NOT_READY")
 return box(n.get("bounds",""))
def wait_start(read_tree,box,clock=time.monotonic,sleep=time.sleep):
 deadline=clock()+15;reason="LAB_START_MISSING"
 for attempt in range(4):
  if clock()>=deadline:break
  try:return start_target(read_tree(),box)
  except Hold as e:
   if str(e) not in ("LAB_START_MISSING","LAB_START_NOT_READY"):raise
   reason=str(e)
  if attempt<3:sleep(.35)
 raise Hold(reason)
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
  return focus_package(raw)==PKG and len(f)==1 and f[0] in (PKG+"/com.inpersonmeetkit.app.FileHebrewLabActivity",PKG+"/.FileHebrewLabActivity")
 def tree():
  need(own(),"LAB_WINDOW")
  path="/data/local/tmp/meetkit-hebrew-file-lab.xml"
  sh("rm","-f",path);sh("uiautomator","dump",path,timeout=8)
  text=sh("cat",path);need(0<len(text)<=1024*1024 and own(),"LAB_UI")
  return ET.fromstring(text)
 def touch_start():
  boundary();w,h,dpi,_=viewport(sh("wm","size"),sh("wm","density"),sh("settings","get","system","font_scale"))
  first=wait_start(tree,box);safe=source_safe(sh("dumpsys","window","displays"),w,h)
  need(inside(first,safe) and (first[2]-first[0])*160>=48*dpi and (first[3]-first[1])*160>=48*dpi,"LAB_TOUCH")
  need(start_target(tree(),box)==first and source_safe(sh("dumpsys","window","displays"),w,h)==safe and own(),"LAB_STALE")
  sh("input","tap",str((first[0]+first[2])//2),str((first[1]+first[3])//2))
 def wait_result():
  end=time.monotonic()+180
  while time.monotonic()<end:
   t=tree()
   values=[n.get("text","") for n in t.iter("node") if n.get("package")==PKG and n.get("content-desc")=="Synthetic Hebrew lab status"]
   need(len(values)==1,"LAB_STATUS")
   value=values[0]
   if value.startswith("LAB_SYNTHETIC_FILE_RESULT"):return result_text(value)
   if "no result claimed" in value or "restart required" in value:raise Hold("LAB_NATIVE_HELD")
   time.sleep(.5)
  raise Hold("LAB_TIMEOUT")
 install_attempted=False
 try:
  boundary()
  need(a.apk.is_file() and not a.apk.is_symlink() and a.apk.stat().st_size<=150*1024*1024,"APK_SIZE")
  need(hashlib.sha256(a.apk.read_bytes()).hexdigest()==a.apk_sha256,"APK_HASH")
  need(run_cmd([a.aapt,"dump","permissions",str(a.apk)])=="package: "+PKG,"APK_PERMISSIONS")
  run_cmd([a.apksigner,"verify",str(a.apk)],timeout=20)
  need(sh("pm","list","packages",PKG)=="","FRESH_PACKAGE")
  install_attempted=True
  receipt=adb("install","--streaming","--no-incremental",str(a.apk),timeout=120)
  need(receipt in ("Success","Performing Streamed Install\nSuccess"),"INSTALL")
  paths=sh("pm","path",PKG).splitlines();need(len(paths)==1 and re.fullmatch(r"package:/data/app/[A-Za-z0-9_./=~-]+/base\.apk",paths[0]),"INSTALLED_PATH")
  need(sh("sha256sum",paths[0][8:]).split()[0]==a.apk_sha256,"INSTALLED_HASH")
  boundary()
  for repeat in (1,2):
   sh("am","start","-W","-n",PKG+"/com.inpersonmeetkit.app.FileHebrewLabActivity",timeout=20)
   until=time.monotonic()+15
   while time.monotonic()<until and not own():time.sleep(.25)
   touch_start()
   result=wait_result();boundary()
   print("HE_FILE_LAB_RESULT:"+json.dumps({"repeat":repeat,**result},separators=(",",":")),flush=True)
   sh("am","force-stop",PKG);boundary()
 finally:
  if install_attempted:cleanup_install_attempt(boundary,sh,adb)
 print("HE_FILE_LAB_SCOPE:ACTUAL_X86_SYNTHETIC_RUNTIME_ONLY",flush=True)
if __name__=="__main__":
 try:main()
 except Exception as e:
  print("HE_FILE_LAB:HOLD:"+str(e) if isinstance(e,Hold) else "HE_FILE_LAB:HOLD:COMMAND_OR_CONTRACT",flush=True);raise SystemExit(1)
