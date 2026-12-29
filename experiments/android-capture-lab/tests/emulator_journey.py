"""Optional manual-lab automation for an official Android emulator only.
Never point at a physical phone. Run only with virtual silence/no host mic.
Exports UI receipts/screenshots from synthetic emulator, not raw audio."""
import argparse
import pathlib
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = "com.inpersonmeetkit.capturetest.recordercheck"
ACTIVITY = PACKAGE + "/com.inpersonmeetkit.app.CaptureLabActivity"
EXPECTED_APK_HASH = "24c52410f13b0a69e487551f83d9a78b020a9ff14f581c5e435c5f5ffd5d1d21"

def exact_status(tree, expected):
    return any(n.attrib.get("package")==PACKAGE and n.attrib.get("class")=="android.widget.TextView" and n.attrib.get("text")==expected for n in tree.iter("node"))

def receipt_facts(text):
    lines=text.splitlines()
    if "Last stopped UI result: SEALED" not in lines or "Observed journal state: SEALED" not in lines:
        return None
    facts={}
    for line in lines:
        match=re.fullmatch(r"(VERIFIED_SEGMENTS|VERIFIED_TOTAL_MS|VERIFIED_TOTAL_BYTES|SEAL_METHOD_RETURNED): ([0-9]+)",line)
        if match:
            if match[1] in facts:return None
            facts[match[1]]=int(match[2])
    if not (facts.get("VERIFIED_SEGMENTS")==2 and facts.get("VERIFIED_TOTAL_MS",0)>0 and facts.get("VERIFIED_TOTAL_BYTES",0)>0 and facts.get("SEAL_METHOD_RETURNED")==1):
        return None
    return facts

def appops_running(raw):
    # Android shell appops reports the live operation as running. Refuse
    # to infer either state from a missing/denied/unrecognized operation.
    lines=[l.strip() for l in raw.decode("utf-8","replace").splitlines() if re.match(r"^\s*RECORD_AUDIO:\s*allow(?:;|$)",l)]
    if len(lines)!=1:return None
    line=lines[0]
    if re.search(r"\brunning(?:=true|(?=\s*[;)]?\s*$))",line,re.I):return True
    if re.search(r"\bduration=[+]?[0-9]",line) and not re.search(r"\brunning",line,re.I):return False
    if re.search(r"\brunning=false\b",line,re.I) and re.search(r"\bduration=[+]?[0-9]",line):return False
    return None

def verify_manifest_permissions(output):
    expected={"android.permission.RECORD_AUDIO","android.permission.FOREGROUND_SERVICE","android.permission.FOREGROUND_SERVICE_MICROPHONE","android.permission.POST_NOTIFICATIONS"}
    if f"package: {PACKAGE}" not in output.splitlines() or set(re.findall(r"uses-permission: name='([^']+)'",output))!=expected:
        raise SystemExit("Fresh APK manifest package/permissions mismatch.")

STAGES=("INSTALL","PERMISSIONS","INITIAL","STORAGE_TAP","STORAGE_PASS","CONSENT_START","START_TAP","RECORDING","APP_OP_ACTIVE","LOCK","WAKE_RECORDING","LOCK_APP_OP_ACTIVE","PAUSE_TAP","PAUSED","PAUSE_APP_OP_INACTIVE","FIRST_SEGMENT","CONSENT_RESUME","RESUME_TAP","RESUMED","RESUME_APP_OP_ACTIVE","FINISH_TAP","SEALED","FINISH_APP_OP_INACTIVE","RECEIPT_TAP","RECEIPT","DURATION_BOUND","COMPLETE")
STATES=("NOT RECORDING","STARTING","RECORDING","STOPPING","FINALIZING","PAUSED","SEALED","INTERRUPTED","REVIEW REQUIRED","RELEASE UNKNOWN","NOT STARTED")
CONTROLS={
    "Run storage self-test":("android.widget.Button","1. Run storage self-test (no microphone)"),
    "I explicitly agree":("android.widget.CheckBox","I explicitly agree to this local synthetic test. Everyone present consents."),
    "Start recording":("android.widget.Button","Start recording"),
    "Pause / release microphone":("android.widget.Button","Pause / release microphone"),
    "Resume with fresh consent":("android.widget.Button","Resume with fresh consent"),
    "Finish / release microphone":("android.widget.Button","Finish / release microphone"),
    "Read last stopped diagnostic":("android.widget.Button","Read last stopped diagnostic"),
}
def exact_control(tree, label):
    cls, text=CONTROLS[label]
    return next((n for n in tree.iter("node") if n.attrib.get("package")==PACKAGE and n.attrib.get("class")==cls and n.attrib.get("text")==text and n.attrib.get("enabled")=="true" and n.attrib.get("clickable")=="true"),None)

def status_visible(tree):
    return any(exact_status(tree,state) for state in STATES)

def scroll_bounds(tree):
    for n in tree.iter("node"):
        if n.attrib.get("package")==PACKAGE and n.attrib.get("class")=="android.widget.ScrollView" and n.attrib.get("scrollable")=="true":
            points=re.findall(r"[0-9]+",n.attrib.get("bounds",""))
            if len(points)==4:
                x1,y1,x2,y2=map(int,points)
                if x2>x1 and y2-y1>=80:return x1,y1,x2,y2
    return None

def safe_progress(lines):
    # Fixed allowlist; never echo subprocess errors, UI text, paths or XML.
    seen=[]
    for line in lines:
        match=re.fullmatch(r"LAB_STAGE:([A-Z_]+):(BEGIN|PASS|TIMEOUT|FAILED)",line.strip())
        if match and match[1] in STAGES and len(seen)<len(STAGES)*2+2:
            seen.append("LAB_STAGE:"+match[1]+":"+match[2])
    return seen

def screen_off(raw):
    text=raw.decode("utf-8","replace")
    # Noninteractive alone is not proof: Android can be noninteractive while dozing.
    # Require an explicit Display Power state and reject contradictory observed states.
    display_states=re.findall(r"(?mi)^\s*Display Power: state=([A-Z_]+)\s*$",text)
    interactive_states=re.findall(r"(?mi)^\s*mInteractive=(true|false)\s*$",text)
    return bool(display_states and all(state.upper()=="OFF" for state in display_states)
                and all(state.lower()=="false" for state in interactive_states))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--serial",required=True)
    p.add_argument("--apk",type=pathlib.Path,required=True)
    p.add_argument("--out",type=pathlib.Path,required=True)
    p.add_argument("--expected-apk-sha256",default=EXPECTED_APK_HASH)
    p.add_argument("--aapt",type=pathlib.Path,help="Required for fresh CI build digest")
    p.add_argument("--virtual-silence-host-mic-disabled",action="store_true",required=True)
    a=p.parse_args()
    import hashlib
    if not re.fullmatch(r"emulator-[0-9]+",a.serial):
        raise SystemExit("Explicit emulator serial required; physical devices forbidden.")
    def adb(*args,timeout=40):
        return subprocess.check_output(["adb","-s",a.serial,*args],timeout=timeout)
    if adb("shell","getprop","ro.kernel.qemu").strip()!=b"1":
        raise SystemExit("Android emulator property not present.")
    if not re.fullmatch(r"[0-9a-f]{64}",a.expected_apk_sha256) or hashlib.sha256(a.apk.read_bytes()).hexdigest()!=a.expected_apk_sha256:
        raise SystemExit("Unexpected APK hash.")
    if a.expected_apk_sha256!=EXPECTED_APK_HASH:
        if a.aapt is None:raise SystemExit("Fresh build requires manifest verification.")
        verify_manifest_permissions(subprocess.check_output([str(a.aapt),"dump","permissions",str(a.apk)],timeout=30).decode("utf-8"))
    a.out.mkdir(parents=True,exist_ok=False)
    def state():
        adb("shell","uiautomator","dump","/sdcard/capture-lab-journey.xml",timeout=12)
        raw=adb("exec-out","cat","/sdcard/capture-lab-journey.xml",timeout=5)
        tree=ET.fromstring(raw)
        return tree,raw
    def texts(tree):
        return [n.attrib.get("text","") for n in tree.iter("node")]
    current_stage="INSTALL"
    def stage(name,event="BEGIN"):
        nonlocal current_stage
        if name not in STAGES or event not in ("BEGIN","PASS","TIMEOUT","FAILED"):raise AssertionError("bad stage")
        current_stage=name
        print("LAB_STAGE:"+name+":"+event,flush=True)
    def safe_state():
        try:return state()
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError,ET.ParseError):return None
    def swipe(tree, toward_top):
        bounds=scroll_bounds(tree)
        if bounds is None:return False
        x1,y1,x2,y2=bounds;x=(x1+x2)//2
        hi=y1+(y2-y1)//5;lo=y2-(y2-y1)//5
        adb("shell","input","swipe",str(x),str(hi if toward_top else lo),str(x),str(lo if toward_top else hi),"300",timeout=5)
        return True
    def tap(text):
        # Search current screen, then towards top, then towards bottom.
        for direction in (True,False):
            for _ in range(6):
                observed=safe_state()
                if observed is None:continue
                tree,_=observed;n=exact_control(tree,text)
                if n is not None:
                    points=re.findall(r"[0-9]+",n.attrib.get("bounds",""))
                    if len(points)!=4:break
                    x1,y1,x2,y2=map(int,points)
                    if x2<=x1 or y2<=y1:break
                    # Consent checkbox may already be checked on an interrupted
                    # retry; never toggle a confirmed box off unintentionally.
                    if n.attrib.get("class")=="android.widget.CheckBox" and n.attrib.get("checked")=="true":return
                    adb("shell","input","tap",str((x1+x2)//2),str((y1+y2)//2),timeout=5);return
                if not swipe(tree,direction):break
        stage(current_stage,"TIMEOUT");raise RuntimeError("UI control unavailable")
    def wait(text,name,seconds=90,*,exact=False,predicate=None,down=False):
        deadline=time.monotonic()+seconds;scrolls=0
        while time.monotonic()<deadline:
            observed=safe_state()
            if observed is None:time.sleep(.5);continue
            tree,raw=observed;visible=texts(tree)
            if any("REVIEW REQUIRED" in s or s=="INTERRUPTED" or s=="RELEASE UNKNOWN" or s.startswith("HOLD ·") for s in visible):
                (a.out/(name+"-hold.xml")).write_bytes(raw)
                (a.out/(name+"-hold.png")).write_bytes(adb("exec-out","screencap","-p"))
                stage(current_stage,"FAILED");raise RuntimeError("Lab reported HOLD")
            if (predicate(visible) if predicate else exact_status(tree,text) if exact else any(s.startswith(text) for s in visible)):
                (a.out/(name+".xml")).write_bytes(raw)
                (a.out/(name+".png")).write_bytes(adb("exec-out","screencap","-p"));return visible
            # An offscreen status does not constitute capture failure. Return
            # to top to observe exact status; receipt/preflight results below
            # fold use a bounded downward search.
            if exact and not status_visible(tree) and scrolls<5:
                if swipe(tree,True):scrolls+=1
            elif down and scrolls<8:
                if swipe(tree,scrolls>=4):scrolls+=1
            time.sleep(.5)
        stage(current_stage,"TIMEOUT");raise RuntimeError("Timed out waiting for exact stage evidence")
    def operation(expected,name,seconds=12):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            raw=adb("shell","cmd","appops","get",PACKAGE,"RECORD_AUDIO")
            if appops_running(raw) is expected:
                (a.out/(name+"-record-audio-appops.txt")).write_bytes(raw);return
            time.sleep(.25)
        (a.out/(name+"-record-audio-unconfirmed.txt")).write_bytes(raw)
        raise RuntimeError("RECORD_AUDIO operation evidence unavailable or unexpected: "+name)
    stage("INSTALL");adb("install",str(a.apk),timeout=120);stage("INSTALL","PASS")
    # Deterministic emulator-only permission fixture. Manual permission dialog
    # UX remains separate; the explicit consent checkbox is still exercised.
    stage("PERMISSIONS");adb("shell","pm","grant",PACKAGE,"android.permission.RECORD_AUDIO")
    adb("shell","pm","grant",PACKAGE,"android.permission.POST_NOTIFICATIONS")
    adb("shell","am","start","-n",ACTIVITY);stage("PERMISSIONS","PASS")
    try:
        stage("INITIAL");wait("NOT RECORDING","initial",exact=True);stage("INITIAL","PASS")
        stage("STORAGE_TAP");tap("Run storage self-test");stage("STORAGE_TAP","PASS")
        stage("STORAGE_PASS");wait("PASS · no microphone","storage",down=True);stage("STORAGE_PASS","PASS")
        stage("CONSENT_START");tap("I explicitly agree");stage("CONSENT_START","PASS")
        stage("START_TAP");start1=time.monotonic();tap("Start recording");stage("START_TAP","PASS")
        stage("RECORDING");wait("RECORDING","recording",exact=True);stage("RECORDING","PASS")
        stage("APP_OP_ACTIVE");operation(True,"recording");stage("APP_OP_ACTIVE","PASS")
        time.sleep(5)
        stage("LOCK");adb("shell","input","keyevent","223");time.sleep(5)
        power=adb("shell","dumpsys","power");(a.out/"locked-power.txt").write_bytes(power)
        if not screen_off(power):raise RuntimeError("Screen-off evidence not established")
        stage("LOCK","PASS")
        adb("shell","input","keyevent","224");adb("shell","wm","dismiss-keyguard")
        stage("WAKE_RECORDING");wait("RECORDING","after-lock",exact=True);stage("WAKE_RECORDING","PASS")
        stage("LOCK_APP_OP_ACTIVE");operation(True,"after-lock");stage("LOCK_APP_OP_ACTIVE","PASS")
        stage("PAUSE_TAP");tap("Pause / release microphone");stop1=time.monotonic();stage("PAUSE_TAP","PASS")
        stage("PAUSED");paused=wait("PAUSED","paused",seconds=120,exact=True);stage("PAUSED","PASS")
        stage("PAUSE_APP_OP_INACTIVE");operation(False,"paused");stage("PAUSE_APP_OP_INACTIVE","PASS")
        stage("FIRST_SEGMENT");detail=next((re.search(r"1 verified segment\(s\); ([0-9.]+) s decoded AAC; ([0-9]+) bytes",s) for s in paused if "1 verified segment(s);" in s),None)
        if detail is None or float(detail[1])<8 or int(detail[2])<=0:raise RuntimeError("No valid first segment evidence.")
        first_ms=round(float(detail[1])*1000);stage("FIRST_SEGMENT","PASS")
        time.sleep(5)
        stage("CONSENT_RESUME");tap("I explicitly agree");stage("CONSENT_RESUME","PASS")
        stage("RESUME_TAP");start2=time.monotonic();tap("Resume with fresh consent");stage("RESUME_TAP","PASS")
        stage("RESUMED");wait("RECORDING","resumed",exact=True);stage("RESUMED","PASS")
        stage("RESUME_APP_OP_ACTIVE");operation(True,"resumed");stage("RESUME_APP_OP_ACTIVE","PASS")
        time.sleep(5)
        stage("FINISH_TAP");tap("Finish / release microphone");stop2=time.monotonic();stage("FINISH_TAP","PASS")
        stage("SEALED");wait("SEALED","sealed",seconds=120,exact=True);stage("SEALED","PASS")
        stage("FINISH_APP_OP_INACTIVE");operation(False,"sealed");stage("FINISH_APP_OP_INACTIVE","PASS")
        stage("RECEIPT_TAP");tap("Read last stopped diagnostic");stage("RECEIPT_TAP","PASS")
        stage("RECEIPT");seen=wait("SEALED receipt","receipt",predicate=lambda vs:any(receipt_facts(s) is not None for s in vs),down=True);stage("RECEIPT","PASS")
        stage("DURATION_BOUND");result=next(receipt_facts(s) for s in seen if receipt_facts(s) is not None)
        if not (result["VERIFIED_TOTAL_MS"]>=first_ms+4000 and result["VERIFIED_TOTAL_MS"]<=int((stop1-start1+stop2-start2+3)*1000)):
            raise RuntimeError("Decoded duration did not match active-segment bounds.")
        stage("DURATION_BOUND","PASS");stage("COMPLETE","PASS")
        (a.out/"result.txt").write_text("PASS: exact UI and journal SEALED; two nonempty segments; positive decoded durations within measured active interval; RECORD_AUDIO AppOps running during capture and inactive after stops; lock/wake exercised. No claim about physical device mic indicator.\n")
        print((a.out/"result.txt").read_text().strip())
    except BaseException:
        stage(current_stage,"FAILED")
        # Explicit emulator test cleanup only. Preserve app-private failures.
        adb("shell","am","force-stop",PACKAGE)
        raise

if __name__=="__main__":
    main()
