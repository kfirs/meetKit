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
    return any(n.attrib.get("class")=="android.widget.TextView" and n.attrib.get("text")==expected for n in tree.iter("node"))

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
        adb("shell","uiautomator","dump","/sdcard/capture-lab-journey.xml")
        raw=adb("exec-out","cat","/sdcard/capture-lab-journey.xml")
        tree=ET.fromstring(raw)
        return tree,raw
    def texts(tree):
        return [n.attrib.get("text","") for n in tree.iter("node")]
    def find(tree, text):
        return next((n for n in tree.iter("node") if text.casefold() in n.attrib.get("text","").casefold() and n.attrib.get("enabled","true")=="true"),None)
    def tap(text):
        for attempt in range(7):
            tree,_=state();n=find(tree,text)
            if n is not None:
                x1,y1,x2,y2=map(int,re.findall(r"\d+",n.attrib["bounds"]))
                adb("shell","input","tap",str((x1+x2)//2),str((y1+y2)//2));return
            adb("shell","input","swipe","240","700","240","300","300")
        raise RuntimeError("UI target unavailable: "+text)
    def wait(text, name, seconds=90, *, exact=False, predicate=None):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            tree,raw=state();visible=texts(tree)
            if any("REVIEW REQUIRED" in s or s=="INTERRUPTED" or s=="RELEASE UNKNOWN" or s.startswith("HOLD ·") for s in visible):
                (a.out/(name+"-hold.xml")).write_bytes(raw)
                (a.out/(name+"-hold.png")).write_bytes(adb("exec-out","screencap","-p"))
                raise RuntimeError("Lab reported HOLD; no further capture.")
            if (predicate(visible) if predicate else exact_status(tree,text) if exact else any(s.startswith(text) for s in visible)):
                (a.out/(name+".xml")).write_bytes(raw)
                (a.out/(name+".png")).write_bytes(adb("exec-out","screencap","-p"))
                return visible
            time.sleep(.5)
        raise RuntimeError("Timed out waiting for "+text)
    def operation(expected,name,seconds=12):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            raw=adb("shell","cmd","appops","get",PACKAGE,"RECORD_AUDIO")
            if appops_running(raw) is expected:
                (a.out/(name+"-record-audio-appops.txt")).write_bytes(raw);return
            time.sleep(.25)
        (a.out/(name+"-record-audio-unconfirmed.txt")).write_bytes(raw)
        raise RuntimeError("RECORD_AUDIO operation evidence unavailable or unexpected: "+name)
    adb("install",str(a.apk),timeout=120)
    # Deterministic emulator-only permission fixture. Manual permission dialog
    # UX remains separate; the explicit consent checkbox is still exercised.
    adb("shell","pm","grant",PACKAGE,"android.permission.RECORD_AUDIO")
    adb("shell","pm","grant",PACKAGE,"android.permission.POST_NOTIFICATIONS")
    adb("shell","am","start","-n",ACTIVITY)
    try:
        wait("NOT RECORDING","initial",exact=True)
        tap("Run storage self-test")
        wait("PASS · no microphone","storage")
        tap("I explicitly agree")
        start1=time.monotonic();tap("Start recording")
        wait("RECORDING","recording",exact=True);operation(True,"recording")
        time.sleep(5)
        adb("shell","input","keyevent","223")  # sleep screen
        time.sleep(5)
        (a.out/"locked-power.txt").write_bytes(adb("shell","dumpsys","power"))
        adb("shell","input","keyevent","224")  # wake
        adb("shell","wm","dismiss-keyguard")
        wait("RECORDING","after-lock",exact=True);operation(True,"after-lock")
        stop1=time.monotonic();tap("Pause / release microphone")
        paused=wait("PAUSED","paused",seconds=120,exact=True);operation(False,"paused")
        detail=next((re.search(r"1 verified segment\(s\); ([0-9.]+) s decoded AAC; ([0-9]+) bytes",s) for s in paused if "1 verified segment(s);" in s),None)
        if detail is None or float(detail[1])<8 or int(detail[2])<=0:raise RuntimeError("No valid first segment evidence.")
        first_ms=round(float(detail[1])*1000)
        time.sleep(5)
        tap("I explicitly agree")
        start2=time.monotonic();tap("Resume with fresh consent")
        wait("RECORDING","resumed",exact=True);operation(True,"resumed")
        time.sleep(5)
        stop2=time.monotonic();tap("Finish / release microphone")
        wait("SEALED","sealed",seconds=120,exact=True);operation(False,"sealed")
        tap("Read last stopped diagnostic")
        seen=wait("SEALED receipt","receipt",predicate=lambda vs:any(receipt_facts(s) is not None for s in vs))
        result=next(receipt_facts(s) for s in seen if receipt_facts(s) is not None)
        if not (result["VERIFIED_TOTAL_MS"]>=first_ms+4000 and result["VERIFIED_TOTAL_MS"]<=int((stop1-start1+stop2-start2+3)*1000)):
            raise RuntimeError("Decoded duration did not match active-segment bounds.")
        (a.out/"result.txt").write_text("PASS: exact UI and journal SEALED; two nonempty segments; positive decoded durations within measured active interval; RECORD_AUDIO AppOps running during capture and inactive after stops; lock/wake exercised. No claim about physical device mic indicator.\n")
        print((a.out/"result.txt").read_text().strip())
    except BaseException:
        # Explicit emulator test cleanup only. Preserve app-private failures.
        adb("shell","am","force-stop",PACKAGE)
        raise

if __name__=="__main__":
    main()
