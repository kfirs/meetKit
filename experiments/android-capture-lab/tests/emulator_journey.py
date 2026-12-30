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
    matches=[n for n in tree.iter("node") if n.attrib.get("package")==PACKAGE and n.attrib.get("class")==cls and n.attrib.get("text")==text and n.attrib.get("enabled")=="true" and n.attrib.get("clickable")=="true"]
    return matches[0] if len(matches)==1 else None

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

HOLD_STEPS=frozenset("IDLE FOREGROUND_SERVICE START_GESTURE STORE_PROVISION RUNTIME_PATH RECORDER_CREATE RECORDER_CONFIGURE RECORDER_PREPARE RECORDER_START INPUT_CONFIRM INPUT_SIGNAL RECORDING STOP_REQUEST RECORDER_STOP RECORDER_RELEASE INPUT_DRAIN SEGMENT_CLOSE AAC_FILE AAC_TRACK AAC_CODEC AAC_PACKET AAC_PCM AAC_DURATION AAC_CLEANUP AAC_VERIFIED JOURNAL_READ JOURNAL_SEAL INTERRUPTION COMPLETE".split())
HOLD_CAUSES=frozenset("GESTURE_OR_NOTICE GESTURE_EXPIRED PERMISSION_MISSING NOTICE_NOT_POSTED NOTICE_LOST FGS_REJECTED START_CANCELED START_UNCONFIRMED RECORDER_NOT_FRESH PRIOR_INPUT_UNKNOWN RECORDER_EVENT_THREAD OWN_INPUT_UNCONFIRMED OWN_INPUT_NULL INPUT_SILENCED INPUT_ABSENT INPUT_CONFIG_INVALID INPUT_CALLBACK_ERROR NATIVE_ERROR NATIVE_LIMIT CALLBACK_UNREGISTER DRAIN_TIMEOUT RELEASE_UNKNOWN RECORDER_STOP_NOT_FINALIZED HARDWARE_NOT_STOPPED NO_LIVE_SEGMENT MEDIA_FILE_INVALID MEDIA_CHANGED MEDIA_FORMAT_UNVERIFIED AAC_FILE_INVALID AAC_NOT_MP4 AAC_TRACK_COUNT AAC_NOT_AAC AAC_NOT_MONO AAC_SAMPLE_RATE AAC_TRACK_DURATION AAC_VALIDATION_TIMEOUT AAC_INPUT_BUFFER AAC_PACKET_INVALID AAC_PACKET_FLAGS AAC_TRUNCATED_PACKET AAC_PCM_FORMAT AAC_DECODER_RATE_CHANGED AAC_PCM_CONFIG AAC_PCM_BUFFER AAC_PCM_PTS AAC_DECODE_TOO_LONG AAC_EOS AAC_STALLED AAC_EMPTY_DECODE AAC_DURATION_DISAGREEMENT AAC_EMPTY_DURATION CANONICAL_DURATION STORE_REVISION STORE_ATOMIC STORE_OWNER STORE_HISTORY STORE_STATE STORE_CLOCK STORE_UNAVAILABLE NONCANONICAL_MEDIA_ROOT ANDROID_SECURITY ANDROID_STATE ANDROID_ARGUMENT ANDROID_CODEC IO_OTHER UNKNOWN".split())
DURABLE_STATES=frozenset("CREATED CAPTURE_READY OPEN_MEDIA PAUSED INTERRUPTED RECOVERY_READY SEALED UNKNOWN".split())
WINDOW_STATES=frozenset(("APP","SYSTEM_UI","PERMISSION_DIALOG","LAUNCHER","OTHER","UNKNOWN"))
HIT_STATES=frozenset(("VISIBLE","CLIPPED","AMBIGUOUS","MISSING","WRONG_WINDOW"))
def foreground_window(raw):
    text=raw.decode("utf-8","replace")
    # Current focus only, never search background activity list.
    fields=re.findall(r"(?m)^\s*mCurrentFocus=([^\n]+)\s*$",text)
    if len(fields)!=1:return "UNKNOWN"
    focus=re.fullmatch(r"Window\{[0-9a-fA-F]+ u[0-9]+ ([^{}]+)\}",fields[0].strip())
    if focus is None:return "UNKNOWN"
    # Android SystemUI's exact shade Window title may be non-component.
    # It still requires the unique SystemUI notification row + action below.
    name=focus[1]
    if name=="NotificationShade":return "SYSTEM_UI"
    component=re.fullmatch(r"([A-Za-z0-9_.]+)/[A-Za-z0-9_.$]+",name)
    if component is None:return "UNKNOWN"
    pkg=component[1]
    if pkg==PACKAGE:return "APP"
    if pkg=="com.android.systemui":return "SYSTEM_UI"
    if pkg in ("com.android.permissioncontroller","com.google.android.permissioncontroller"):return "PERMISSION_DIALOG"
    if pkg in ("com.android.launcher3","com.google.android.apps.nexuslauncher"):return "LAUNCHER"
    return "OTHER"

def control_hit(tree,node,*,viewport=(0,0,720,1280)):
    if node is None:return "MISSING",None
    bounds=re.fullmatch(r"\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]",node.attrib.get("bounds",""))
    if not bounds:return "CLIPPED",None
    x1,y1,x2,y2=map(int,bounds.groups())
    vx1,vy1,vx2,vy2=viewport
    # 320dpi runner: 48dp minimum visible intersection in both axes.
    a,b,c,d=max(x1,vx1),max(y1,vy1),min(x2,vx2),min(y2,vy2)
    if c-a<96 or d-b<96:return "CLIPPED",None
    return "VISIBLE",((a+c)//2,(b+d)//2)

NOTIFICATION_STATES=frozenset(("ROW_MISSING","ROW_AMBIGUOUS","PRESENT_COLLAPSED","EXPAND_AMBIGUOUS",
                               "EXPAND_CLIPPED","ACTION_MISSING","ACTION_AMBIGUOUS","ACTION_CLIPPED","ACTION_VISIBLE"))
SYSTEM_UI="com.android.systemui"
ROW_ID=SYSTEM_UI+":id/expandableNotificationRow"
EXPAND_IDS=frozenset(("android:id/expand_button",SYSTEM_UI+":id/expand_button"))
EXPAND_LABELS=frozenset(("Expand","Expand notification"))
NOTIFICATION_TITLE="MeetKit Capture Lab · RECORDING"
def own_notification_row(tree):
    """Exactly one SystemUI notification row with the own complete recording title."""
    candidates=[]
    for row in tree.iter("node"):
        if row.attrib.get("package")!=SYSTEM_UI or row.attrib.get("resource-id")!=ROW_ID:continue
        titles=[n for n in row.iter("node") if n.attrib.get("package")==SYSTEM_UI and n.attrib.get("text")==NOTIFICATION_TITLE]
        if len(titles)>1:return "ROW_AMBIGUOUS",None
        if len(titles)==1:candidates.append(row)
    if len(candidates)>1:return "ROW_AMBIGUOUS",None
    if not candidates:return "ROW_MISSING",None
    return None,candidates[0]

def notification_control(tree,label):
    _,row=own_notification_row(tree)
    if row is None:return None
    actions=[n for n in row.iter("node") if n.attrib.get("package")==SYSTEM_UI and n.attrib.get("text")==label]
    if len(actions)!=1:return None
    action=actions[0]
    return action if action.attrib.get("clickable")=="true" and action.attrib.get("enabled")=="true" else None

def bounds_of(node):
    m=re.fullmatch(r"\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]",node.attrib.get("bounds",""))
    return tuple(map(int,m.groups())) if m else None

def notification_target(tree,label):
    """Return allowlisted observation and optional exact visible gesture target; no raw UI output."""
    reason,row=own_notification_row(tree)
    if row is None:return reason,None,None
    nodes=list(row.iter("node"))
    action_matches=[n for n in nodes if n.attrib.get("package")==SYSTEM_UI and n.attrib.get("text")==label]
    if len(action_matches)>1:return "ACTION_AMBIGUOUS",None,None
    rect=bounds_of(row)
    viewport=(max(rect[0],0),max(rect[1],0),min(rect[2],720),min(rect[3],1280)) if rect else (0,0,0,0)
    if action_matches:
        action=notification_control(tree,label)
        if action is None:return "ACTION_MISSING",None,None
        hit,point=control_hit(tree,action,viewport=viewport)
        return ("ACTION_VISIBLE","action",point) if hit=="VISIBLE" else ("ACTION_CLIPPED",None,None)
    # Only an exact own row's explicit Expand affordance may be tapped.
    # The system affordance may be smaller than our app's 48dp action
    # targets; require full visibility, at least 24dp (48px), and exact
    # resource ID + localized English expand label. Never tap the row body.
    expand=[n for n in nodes if n.attrib.get("package")==SYSTEM_UI
            and n.attrib.get("resource-id") in EXPAND_IDS and n.attrib.get("content-desc") in EXPAND_LABELS]
    if len(expand)>1:return "EXPAND_AMBIGUOUS",None,None
    if not expand:return "ACTION_MISSING",None,None
    e=expand[0]
    if e.attrib.get("clickable")!="true" or e.attrib.get("enabled")!="true":return "ACTION_MISSING",None,None
    r=bounds_of(e)
    if r is None or r[2]-r[0]<48 or r[3]-r[1]<48 or not (viewport[0]<=r[0]<r[2]<=viewport[2] and viewport[1]<=r[1]<r[3]<=viewport[3]):
        return "EXPAND_CLIPPED",None,None
    return "PRESENT_COLLAPSED","expand",((r[0]+r[2])//2,(r[1]+r[3])//2)

def notification_gesture(label,observe,tap,emit,delay):
    """One visible own-row expansion at most, then unique action. Fresh focus and identical target on each gesture."""
    expanded=False
    for _ in range(6):
        first=observe()
        if first is None:continue
        tree,focus=first;emit("LAB_WINDOW:"+focus)
        if focus!="SYSTEM_UI":continue
        target=notification_target(tree,label);emit("LAB_NOTIFICATION:"+target[0])
        if target[1] is None or target[1]=="expand" and expanded:
            delay(.5);continue
        fresh=observe()
        if fresh is None:continue
        current,current_focus=fresh;emit("LAB_WINDOW:"+current_focus)
        if current_focus!="SYSTEM_UI":continue
        latest=notification_target(current,label);emit("LAB_NOTIFICATION:"+latest[0])
        if latest!=target:continue
        if target[1]=="expand":
            expanded=True;tap(target[2]);delay(.5);continue
        tap(target[2]);return True
    return False

def safe_progress(lines):
    # Fixed allowlist; never echo subprocess errors, UI text, paths or XML.
    seen=[]
    for line in lines:
        match=re.fullmatch(r"LAB_STAGE:([A-Z_]+):(BEGIN|PASS|TIMEOUT|FAILED)",line.strip())
        if match and match[1] in STAGES and len(seen)<len(STAGES)*2+2:
            seen.append("LAB_STAGE:"+match[1]+":"+match[2])
        hold=re.fullmatch(r"LAB_HOLD:([A-Z_]+):([A-Z_]+)",line.strip())
        if hold and hold[1] in HOLD_STEPS and hold[2] in HOLD_CAUSES and len(seen)<len(STAGES)*2+4:
            seen.append("LAB_HOLD:"+hold[1]+":"+hold[2])
        durable=re.fullmatch(r"LAB_JOURNAL:([A-Z_]+)",line.strip())
        if durable and durable[1] in DURABLE_STATES and len(seen)<len(STAGES)*2+4:
            seen.append("LAB_JOURNAL:"+durable[1])
        screen=re.fullmatch(r"LAB_SCREEN:([A-Z_]+)",line.strip())
        if screen and screen[1] in SCREEN_STATES and len(seen)<len(STAGES)*2+8:
            seen.append("LAB_SCREEN:"+screen[1])
        pause=re.fullmatch(r"LAB_PAUSE:([A-Z_]+):([A-Z_]+):([A-Z_]+):([A-Z_]+)",line.strip())
        if pause and pause[1] in PAUSE_WHEN and pause[2] in PAUSE_STATES and pause[3] in PAUSE_PHASES and pause[4] in PAUSE_APPOPS:
            seen.append("LAB_PAUSE:"+":".join(pause.groups()))
        w=re.fullmatch(r"LAB_WINDOW:([A-Z_]+)",line.strip())
        if w and w[1] in WINDOW_STATES:seen.append("LAB_WINDOW:"+w[1])
        note=re.fullmatch(r"LAB_NOTIFICATION:([A-Z_]+)",line.strip())
        if note and note[1] in NOTIFICATION_STATES:seen.append("LAB_NOTIFICATION:"+note[1])
        hit=re.fullmatch(r"LAB_HIT:([A-Z_]+)",line.strip())
        if hit and hit[1] in HIT_STATES:seen.append("LAB_HIT:"+hit[1])
    return seen

def diagnostic_codes(tree,*,receipt_only=False):
    holds=set();journals=set()
    for node in tree.iter("node"):
        if node.attrib.get("package")!=PACKAGE or node.attrib.get("class")!="android.widget.TextView":continue
        lines=node.attrib.get("text","").splitlines()
        # Journal proof is accepted only from the explicit persisted receipt.
        is_receipt=bool(lines and lines[0].startswith("Last stopped UI result: "))
        if is_receipt!=receipt_only:continue
        if receipt_only and not re.fullmatch(r"Last stopped UI result: (NOT_STARTED|INTERRUPTED|REVIEW_REQUIRED|UNKNOWN)",lines[0]):continue
        for line in lines:
            hold=re.fullmatch(r"First hold: ([A-Z_]+) / ([A-Z_]+)",line)
            if hold and hold[1] in HOLD_STEPS and hold[2] in HOLD_CAUSES :holds.add((hold[1],hold[2]))
            journal=re.fullmatch(r"Observed journal state: ([A-Z_]+)",line)
            if is_receipt and journal and journal[1] in DURABLE_STATES:journals.add(journal[1])
    return (next(iter(holds)) if len(holds)==1 else None,
            next(iter(journals)) if len(journals)==1 else None)

PAUSE_WHEN=frozenset(("BEFORE_TAP","AFTER_TAP","WAIT","TIMEOUT"))
PAUSE_STATES=frozenset(s.replace(" ","_") for s in STATES)|{"UI_UNKNOWN"}
PAUSE_PHASES=HOLD_STEPS|{"UNKNOWN"}
PAUSE_APPOPS=frozenset(("ACTIVE","INACTIVE","UNKNOWN"))

def pause_snapshot(tree,raw_ops):
    status=[];phases=set()
    if tree is not None:
        status=[s.replace(" ","_") for s in STATES if exact_status(tree,s)]
        for node in tree.iter("node"):
            if node.attrib.get("package")!=PACKAGE or node.attrib.get("class")!="android.widget.TextView":continue
            lines=node.attrib.get("text","").splitlines()
            if lines and lines[0].startswith("Last stopped UI result: "):continue
            for line in lines:
                phase=re.fullmatch(r"Phase: ([A-Z_]+)",line)
                if phase and phase[1] in HOLD_STEPS:phases.add(phase[1])
    ops=appops_running(raw_ops) if raw_ops is not None else None
    return (status[0] if len(status)==1 else "UI_UNKNOWN",next(iter(phases)) if len(phases)==1 else "UNKNOWN",
            "ACTIVE" if ops is True else "INACTIVE" if ops is False else "UNKNOWN")

SCREEN_STATES=frozenset(("OFF","ON","DOZE","TRANSITION","UNKNOWN","CONFLICT","MULTIPLE_DISPLAYS","QUERY_FAILED"))
def screen_evidence(power,display):
    # Android 15's Display Power callback string no longer contains an actual
    # state. Use the installed single internal emulator display's committed
    # state, not merely global wakefulness or desired policy.
    p=power.decode("utf-8","replace");d=display.decode("utf-8","replace")
    sizes=re.findall(r"(?m)^\s*Display Devices: size=([0-9]+)\s*$",d)
    if sizes!=["1"]:return "MULTIPLE_DISPLAYS" if sizes else "UNKNOWN"
    # DMS prints the authoritative repository device immediately following
    # the size line. Do not match cached copies elsewhere in the dump.
    devices=re.findall(r'(?m)^ *Display Devices: size=1 *\r?\n *(DisplayDeviceInfo\{[^\r\n]+\}) *\r?$',d)
    if len(devices)!=1:return "UNKNOWN"
    default_state=re.findall(r"(?m)^ *Display States: size=1 *\r?\n *Display Id=0 *\r?\n *Display State=([A-Z_]+) *\r?$",d)
    if len(default_state)!=1:return "UNKNOWN"
    device=devices[0]
    if not re.search(r", type INTERNAL(?:,|\s*\})",device):return "UNKNOWN"
    requested=re.findall(r", state ([A-Z_]+)(?=,|\s*\})",device)
    committed=re.findall(r", committedState ([A-Z_]+)(?=,|\s*\})",device)
    if len(requested)!=1 or len(committed)!=1:return "UNKNOWN"
    if requested!=committed or committed!=default_state:return "TRANSITION"
    status=committed[0]
    explicit=re.findall(r"(?mi)^\s*Display Power: state=([A-Z_]+)\s*$",p)
    controller=re.findall(r"(?m)^\s*m(?:Actual|Pending|Screen)State=([A-Z_]+)\s*$",d)
    interactive=re.findall(r"(?mi)^\s*mInteractive=(true|false)\s*$",p)
    ready=re.findall(r"(?mi)^\s*mScreenReady=(true|false)\s*$",d)
    changing=re.findall(r"(?mi)^\s*mStateChangeInProgress=(true|false)\s*$",d)
    if any(v.lower()=="false" for v in ready) or any(v.lower()=="true" for v in changing):return "TRANSITION"
    if any(v.upper()!=status for v in explicit+controller):return "CONFLICT"
    if status=="OFF" and any(v.lower()=="true" for v in interactive):return "CONFLICT"
    if status=="ON" and any(v.lower()=="false" for v in interactive):return "CONFLICT"
    if status in ("DOZE","DOZE_SUSPEND","ON_SUSPEND"):return "DOZE"
    return status if status in ("OFF","ON") else "UNKNOWN"

def screen_off(power,display=b""):
    return screen_evidence(power,display)=="OFF"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--serial",required=True)
    p.add_argument("--journey",choices=("foreground","lock","notification"),default="lock")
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
    def state(timeout=12):
        adb("shell","uiautomator","dump","/sdcard/capture-lab-journey.xml",timeout=timeout)
        raw=adb("exec-out","cat","/sdcard/capture-lab-journey.xml",timeout=min(5,timeout))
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
    def safe_state(timeout=12):
        try:return state(timeout)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError,ET.ParseError):return None
    def swipe(tree, toward_top):
        bounds=scroll_bounds(tree)
        if bounds is None:return False
        x1,y1,x2,y2=bounds;x=(x1+x2)//2
        hi=y1+(y2-y1)//5;lo=y2-(y2-y1)//5
        adb("shell","input","swipe",str(x),str(hi if toward_top else lo),str(x),str(lo if toward_top else hi),"300",timeout=5)
        return True
    def window():
        try:return foreground_window(adb("shell","dumpsys","window",timeout=4))
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError):return "UNKNOWN"
    def tap(text):
        # The runner's fixed viewport and density are explicitly checked
        # before relying on 48dp-equivalent visible intersection.
        if adb("shell","wm","size",timeout=4).strip()!=b"Physical size: 720x1280" or adb("shell","wm","density",timeout=4).strip()!=b"Physical density: 320":
            raise RuntimeError("Unexpected emulator viewport")
        # Search current screen, then towards top, then towards bottom.
        for direction in (True,False):
            for _ in range(6):
                observed=safe_state()
                if observed is None:continue
                tree,_=observed;n=exact_control(tree,text)
                if n is not None:
                    focus=window();print("LAB_WINDOW:"+focus,flush=True)
                    if focus!="APP":print("LAB_HIT:WRONG_WINDOW",flush=True);raise RuntimeError("Own app not focused")
                    # Re-read immediately after focus observation; stale or moved
                    # coordinates are never used. Intersect with own ScrollView.
                    fresh=safe_state(timeout=4)
                    if fresh is None:continue
                    current,_=fresh;n=exact_control(current,text)
                    bounds=scroll_bounds(current)
                    hit,point=control_hit(current,n,viewport=bounds or (0,0,0,0))
                    print("LAB_HIT:"+hit,flush=True)
                    if point is not None:
                        if n.attrib.get("class")=="android.widget.CheckBox" and n.attrib.get("checked")=="true":return
                        adb("shell","input","tap",str(point[0]),str(point[1]),timeout=5);return
                    tree=current
                if not swipe(tree,direction):break
        stage(current_stage,"TIMEOUT");raise RuntimeError("UI control unavailable")
    def tap_notification(label):
        # Exact visible SystemUI own-row action only. No direct service intent.
        adb("shell","cmd","statusbar","expand-notifications",timeout=5)
        def observe():
            observed=safe_state(timeout=4)
            return None if observed is None else (observed[0],window())
        def touch(point):
            adb("shell","input","tap",str(point[0]),str(point[1]),timeout=5)
        if not notification_gesture(label,observe,touch,lambda marker:print(marker,flush=True),time.sleep):
            raise RuntimeError("Exact visible notification action unavailable")
        adb("shell","cmd","statusbar","collapse",timeout=5)

    def emit_hold_diagnostic(tree):
        first,_=diagnostic_codes(tree);persisted=None;journal=None
        if first:print("LAB_HOLD:"+first[0]+":"+first[1],flush=True)
        # Live status already carries the first cause. Only attempt read-only
        # receipt navigation if terminal AND AppOps affirmatively inactive.
        # A release-unknown or unconfirmed capture proceeds directly to force-stop.
        try:
            terminal=any(exact_status(tree,state) for state in ("INTERRUPTED","REVIEW REQUIRED","NOT STARTED"))
            if terminal and appops_running(adb("shell","cmd","appops","get",PACKAGE,"RECORD_AUDIO",timeout=4)) is False:
                deadline=time.monotonic()+20;clicked=False
                for i in range(6):
                    if time.monotonic()>=deadline:break
                    observed=safe_state(timeout=min(4,max(.1,(deadline-time.monotonic())/2)))
                    if observed is None:continue
                    current,_=observed
                    if clicked:
                        persisted,journal=diagnostic_codes(current,receipt_only=True)
                        if journal is not None:break
                    else:
                        node=exact_control(current,"Read last stopped diagnostic")
                        if node is not None:
                            coords=re.findall(r"[0-9]+",node.attrib.get("bounds",""))
                            if len(coords)==4:
                                x1,y1,x2,y2=map(int,coords)
                                if x2>x1 and y2>y1:
                                    adb("shell","input","tap",str((x1+x2)//2),str((y1+y2)//2),timeout=4)
                                    clicked=True;continue
                    if not swipe(current,False):break
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError,ET.ParseError):
            pass
        if persisted is None or first is None or first!=persisted:
            journal=None # no exact matching persisted hold; stale/contradictory receipt cannot prove journal
        if journal:print("LAB_JOURNAL:"+journal,flush=True)

    last_pause=None;pause_emitted=0
    def emit_pause(when,tree=None,*,fetch=False):
        nonlocal last_pause,pause_emitted
        if fetch:
            observed=safe_state(timeout=4);tree=observed[0] if observed is not None else None
        try:raw_ops=adb("shell","cmd","appops","get",PACKAGE,"RECORD_AUDIO",timeout=3)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError):raw_ops=None
        snapshot=pause_snapshot(tree,raw_ops)
        # Bounded change-only pending snapshots; always retain final timeout.
        if when!="WAIT" or (snapshot!=last_pause and pause_emitted<8):
            print("LAB_PAUSE:"+when+":"+":".join(snapshot),flush=True);print("LAB_WINDOW:"+window(),flush=True);pause_emitted+=1
        last_pause=snapshot
    def wait(text,name,seconds=90,*,exact=False,predicate=None,down=False):
        deadline=time.monotonic()+seconds;scrolls=0
        while time.monotonic()<deadline:
            observed=safe_state()
            if observed is None:
                if name=="paused":emit_pause("WAIT")
                time.sleep(.5);continue
            tree,raw=observed;visible=texts(tree)
            if name=="paused":emit_pause("WAIT",tree)
            if any(exact_status(tree,state) for state in ("REVIEW REQUIRED","INTERRUPTED","RELEASE UNKNOWN","NOT STARTED")) or any(s.startswith("HOLD ·") for s in visible):
                stage(current_stage,"FAILED")
                emit_hold_diagnostic(tree)
                raise RuntimeError("Lab reported HOLD")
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
        if name=="paused":emit_pause("TIMEOUT",fetch=True)
        stage(current_stage,"TIMEOUT");raise RuntimeError("Timed out waiting for exact stage evidence")
    def observe_screen():
        try:
            power=adb("shell","dumpsys","power",timeout=3)
            display=adb("shell","dumpsys","display",timeout=3)
            return screen_evidence(power,display)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError):return "QUERY_FAILED"
    def require_screen_off(seconds=20):
        deadline=time.monotonic()+seconds;observed="UNKNOWN"
        while time.monotonic()<deadline:
            observed=observe_screen()
            if observed=="OFF":break
            time.sleep(.5)
        print("LAB_SCREEN:"+observed,flush=True)
        if observed!="OFF":raise RuntimeError("Screen-off evidence not established")
    def operation(expected,name,seconds=12):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            raw=adb("shell","cmd","appops","get",PACKAGE,"RECORD_AUDIO")
            if appops_running(raw) is expected:
                (a.out/(name+"-record-audio-appops.txt")).write_bytes(raw);return
            time.sleep(.25)
        (a.out/(name+"-record-audio-unconfirmed.txt")).write_bytes(raw)
        raise RuntimeError("RECORD_AUDIO operation evidence unavailable or unexpected: "+name)
    stage("INSTALL")
    # Fresh synthetic package only; do not overwrite any existing lab install.
    packages=adb("shell","pm","list","packages",PACKAGE).decode("utf-8","replace").splitlines()
    if "package:"+PACKAGE in packages:raise RuntimeError("Synthetic package already installed")
    adb("install",str(a.apk),timeout=120);stage("INSTALL","PASS")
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
        if a.journey=="lock":
            time.sleep(5)
            stage("LOCK")
            before=observe_screen();print("LAB_SCREEN:"+before,flush=True)
            if before!="ON":raise RuntimeError("Screen-on control not established")
            adb("shell","input","keyevent","223",timeout=5)
            require_screen_off()
            operation(True,"while-locked")
            time.sleep(5)
            after=observe_screen();print("LAB_SCREEN:"+after,flush=True)
            if after!="OFF":raise RuntimeError("Screen-off dwell not established")
            operation(True,"still-locked")
            stage("LOCK","PASS")
            adb("shell","input","keyevent","224",timeout=5);adb("shell","wm","dismiss-keyguard",timeout=5)
            stage("WAKE_RECORDING");wait("RECORDING","after-lock",exact=True);stage("WAKE_RECORDING","PASS")
            stage("LOCK_APP_OP_ACTIVE");operation(True,"after-lock");stage("LOCK_APP_OP_ACTIVE","PASS")
        else:
            time.sleep(10)
        stage("PAUSE_TAP");emit_pause("BEFORE_TAP",fetch=True);(tap_notification("Pause / release mic") if a.journey=="notification" else tap("Pause / release microphone"));stop1=time.monotonic();stage("PAUSE_TAP","PASS");emit_pause("AFTER_TAP",fetch=True)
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
        stage("FINISH_TAP");(tap_notification("Finish / release mic") if a.journey=="notification" else tap("Finish / release microphone"));stop2=time.monotonic();stage("FINISH_TAP","PASS")
        stage("SEALED");wait("SEALED","sealed",seconds=120,exact=True);stage("SEALED","PASS")
        stage("FINISH_APP_OP_INACTIVE");operation(False,"sealed");stage("FINISH_APP_OP_INACTIVE","PASS")
        stage("RECEIPT_TAP");tap("Read last stopped diagnostic");stage("RECEIPT_TAP","PASS")
        stage("RECEIPT");seen=wait("SEALED receipt","receipt",predicate=lambda vs:any(receipt_facts(s) is not None for s in vs),down=True);stage("RECEIPT","PASS")
        stage("DURATION_BOUND");result=next(receipt_facts(s) for s in seen if receipt_facts(s) is not None)
        if not (result["VERIFIED_TOTAL_MS"]>=first_ms+4000 and result["VERIFIED_TOTAL_MS"]<=int((stop1-start1+stop2-start2+3)*1000)):
            raise RuntimeError("Decoded duration did not match active-segment bounds.")
        stage("DURATION_BOUND","PASS");stage("COMPLETE","PASS")
        (a.out/"result.txt").write_text("PASS: exact UI and journal SEALED; two nonempty segments; positive decoded durations within measured active interval; RECORD_AUDIO AppOps running during capture and inactive after stops; "+("lock/wake exercised." if a.journey=="lock" else "foreground only.")+" No claim about physical device mic indicator.\n")
        print((a.out/"result.txt").read_text().strip())
    except BaseException:
        stage(current_stage,"FAILED")
        # Explicit emulator test cleanup only. Preserve app-private failures.
        adb("shell","am","force-stop",PACKAGE,timeout=5)
        raise

if __name__=="__main__":
    main()
