#!/usr/bin/env python3
"""Actual product capture qualification, NOT a lab recorder or physical-device tool.

Run only on an authorized fresh isolated API35 KVM emulator with virtual silence,
no host microphone/camera and explicit host-only egress confinement. No raw data or UI dumps are logged.
The wrapper owns emulator startup/teardown; this script never starts an emulator.
"""
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import stat
import subprocess
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET

PACKAGE="com.inpersonmeetkit.app"
TITLE="Synthetic product capture A"
NOTE="Synthetic fixture note A"
VIRTUAL_AUDIO="unix:/nonexistent-meetkit-ci-audio"
RECORD="android.permission.RECORD_AUDIO"
NOTIFY="android.permission.POST_NOTIFICATIONS"
PERMISSION_PACKAGES={"com.android.permissioncontroller","com.google.android.permissioncontroller"}
STAGES=("ISOLATION","INSTALL","UNCONSENTED","START","ACTIVE","NOTE","LOCK","WAKE","PAUSE","BREAK","RESUME","FINISH","SEALED","MEDIA","HISTORY","REOPEN","COMPLETE")
ACTIONS={"Add note","Upload options","Start meeting","Everyone agrees to recording and photos","Pause microphone","Resume recording","Finish meeting","Quick note","Save note","Mark important moment","Meeting title (optional)","Meetings","Open meeting: "+TITLE}
# Names of test-owned controls only, never text from actual UI.
CONTROL_REASON={"Add note":"ADD_NOTE","Upload options":"UPLOAD_OPTIONS","Meeting title (optional)":"TITLE","Everyone agrees to recording and photos":"CONSENT","Start meeting":"START","While using the app":"MIC_PERMISSION","Allow":"NOTIFICATION_PERMISSION","Quick note":"NOTE","Save note":"SAVE_NOTE","Mark important moment":"HIGHLIGHT","Pause microphone":"PAUSE","Resume recording":"RESUME","Finish meeting":"FINISH","Meetings":"MEETINGS","Open meeting: "+TITLE:"MEETING"}
EDITABLE_FIELDS={"Meeting title (optional)","Quick note"}
UUID_RE=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
SHA_RE=re.compile(r"[0-9a-f]{64}")
MAX_MANIFEST=128*1024
MAX_SEGMENT=4*1024*1024
SCREEN_W,SCREEN_H,DPI=720,1280,320

class Hold(Exception):
    pass

def require(value,code):
    if not value:raise Hold(code)

def valid_id(value):
    return isinstance(value,str) and UUID_RE.fullmatch(value) is not None and value!=str(uuid.UUID(int=0))

def rect(node):
    match=re.fullmatch(r"\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]",node.get("bounds",""))
    return tuple(map(int,match.groups())) if match else None

def exact_nodes(tree,label,package=PACKAGE,cls=None,first_line=False):
    nodes=[]
    for node in tree.iter("node"):
        if node.get("package")!=package or node.get("visible-to-user")=="false" or cls and node.get("class")!=cls:continue
        text=node.get("text","").split("\n",1)[0] if first_line else node.get("text","")
        if text==label or not first_line and node.get("content-desc")==label:nodes.append(node)
    return nodes

def exact_action(tree,label,package=PACKAGE):
    nodes=exact_nodes(tree,label,package)
    require(len(nodes)<=1,"AMBIGUOUS_CONTROL")
    if not nodes:return None
    node=nodes[0];b=rect(node)
    if node.get("enabled")!="true" or node.get("clickable")!="true" or b is None:return None
    if not (0<=b[0]<b[2]<=SCREEN_W and 0<=b[1]<b[3]<=SCREEN_H and b[2]-b[0]>=96 and b[3]-b[1]>=96):return None
    return ((b[0]+b[2])//2,(b[1]+b[3])//2)

def exact_editable(tree,label):
    """Select only the app's exact editable field, never a button or ancestor."""
    require(label in EDITABLE_FIELDS,"ACTION_SCOPE")
    nodes=exact_nodes(tree,label,PACKAGE,cls="android.widget.EditText")
    suffix=CONTROL_REASON[label]
    require(len(nodes)<=1,"AMBIGUOUS_CONTROL_"+suffix)
    if not nodes:return None
    node=nodes[0];b=rect(node)
    if node.get("enabled")!="true" or node.get("clickable")!="true" or node.get("focusable")!="true" or b is None:return None
    # Text entry is not a consent or action-target usability test. A native
    # single-line EditText can be shorter than the 48dp button gate.
    if not (0<=b[0]<b[2]<=SCREEN_W and 0<=b[1]<b[3]<=SCREEN_H and b[2]-b[0]>=64 and b[3]-b[1]>=64):return None
    return node

def exact_editable_action(tree,label):
    node=exact_editable(tree,label)
    if node is None:return None
    b=rect(node)
    return ((b[0]+b[2])//2,(b[1]+b[3])//2)

def note_scroll_region(tree):
    """Only the exact app's one visible scrolling viewport."""
    regions=[n for n in tree.iter("node") if n.get("package")==PACKAGE and n.get("class")=="android.widget.ScrollView" and n.get("scrollable") in {"true","false"} and n.get("visible-to-user")!="false"]
    if len(regions)!=1:return None
    b=rect(regions[0])
    if not (b and 0<=b[0]<b[2]<=SCREEN_W and 0<=b[1]<b[3]<=SCREEN_H and b[2]-b[0]>=200 and b[3]-b[1]>=240):return None
    return regions[0],b

def note_action_geometry(tree):
    """Unlike read-only field evidence, a real note touch needs full 48dp."""
    node=exact_editable(tree,"Quick note");region=note_scroll_region(tree)
    if node is None or region is None:return None
    parent,b=region;f=rect(node)
    if not any(n is node for n in parent.iter("node")):return None
    # Clip boundaries can masquerade as visible nodes. Require a full 48dp
    # target strictly inside the viewport vertically, not at its edges.
    if not(f[2]-f[0]>=96 and f[3]-f[1]>=96 and b[0]<=f[0]<f[2]<=b[2] and b[1]+4<=f[1]<f[3]<=b[3]-4):return None
    return f,b

def touch_note_field(read_tree,read_window,swipe,touch,*,clock=time.monotonic,sleep=time.sleep,diagnose=lambda *_:None):
    """Bounded own-viewport reveal, one fresh stable touch, no retries after it."""
    deadline=clock()+30
    def own():
        raw=read_window()
        if not note_own_window(raw):
            diagnose(*note_window_evidence(raw),"NOT_INSPECTED")
            raise Hold("NOTE_FIELD_TAP_FOCUS")
    def current():
        own()
        tree=read_tree()
        own()
        return tree
    for direction in (True,False):
        last=None
        for attempt in range(6):
            if clock()>=deadline:raise Hold("NOTE_FIELD_TARGET_TIMEOUT")
            tree=current();geometry=note_action_geometry(tree)
            if geometry is not None:
                fresh=current()
                if note_action_geometry(fresh)!=geometry:continue
                require(clock()<deadline,"NOTE_FIELD_TARGET_TIMEOUT")
                own()
                f,_=geometry
                touch((f[0]+f[2])//2,(f[1]+f[3])//2)
                return
            region=note_scroll_region(tree)
            if region is None or region[0].get("scrollable")!="true":break
            signature=tuple((n.get("class"),n.get("content-desc"),rect(n)) for n in region[0].iter("node") if n.get("package")==PACKAGE)
            if signature==last:break
            last=signature
            # Take another fresh own-app snapshot before moving anything.
            fresh=current();new=note_scroll_region(fresh)
            if new is None or new[1]!=region[1]:continue
            if note_action_geometry(fresh) is not None:continue
            b=new[1];x=(b[0]+b[2])//2;y1=b[1]+(b[3]-b[1])//4;y2=b[3]-(b[3]-b[1])//4
            require(clock()<deadline,"NOTE_FIELD_TARGET_TIMEOUT")
            own()
            swipe(x,y1 if direction else y2,y2 if direction else y1)
            sleep(.25)
    raise Hold("NOTE_FIELD_TARGET_48DP")

def verify_editable_focus(tree,label,expected):
    suffix=CONTROL_REASON.get(label,"FIELD")
    node=exact_editable(tree,label)
    require(node is not None and node.get("focused")=="true","EDITABLE_FOCUS_"+suffix)
    focused=[n for n in tree.iter("node") if n.get("package")==PACKAGE and n.get("class")=="android.widget.EditText" and n.get("focused")=="true"]
    require(len(focused)==1 and focused[0] is node,"EDITABLE_FOCUS_"+suffix)
    text=node.get("text","")
    require(text in {"",label} if expected is None else text==expected,"EDITABLE_VALUE_"+suffix)
    return True

KNOWN_NOTE_IMES={"com.android.inputmethod.latin","com.google.android.inputmethod.latin"}
KNOWN_IME_HINTS=frozenset({"Quick note","Add agent display name","HTTPS server origin (optional)","Writer token (never displayed or sent except to this server)"})
NOTE_PHASES={"AFTER_FIELD_TAP","BEFORE_TEXT","AFTER_TEXT","BEFORE_IME_DISMISS","AFTER_IME_DISMISS"}
NOTE_APP_COMPONENT=re.escape(PACKAGE)+r"/(?:\.MainActivity|"+re.escape(PACKAGE)+r"\.MainActivity)"
NOTE_IME_COMPONENTS={
    pkg+"/"+cls for pkg in KNOWN_NOTE_IMES
    for cls in (".LatinIME",pkg+".LatinIME","com.android.inputmethod.latin.LatinIME")
}
def note_component_category(name):
    if re.fullmatch(NOTE_APP_COMPONENT,name):return "OWN"
    if name in NOTE_IME_COMPONENTS:return "IME_COMPONENT"
    if re.fullmatch(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+",name):
        pkg=name.split("/",1)[0]
        if pkg in PERMISSION_PACKAGES:return "CONTROLLER"
        if pkg in {"com.android.launcher3","com.google.android.apps.nexuslauncher"}:return "LAUNCHER"
        if pkg=="com.android.systemui":return "SYSTEM_UI"
        return "FOREIGN"
    return "OTHER_WINDOW"

def note_window_evidence(raw):
    """Current focused window and app independently; fixed enums only."""
    current=re.findall(r"(?m)^[ \t]*mCurrentFocus=([^\r\n]+)$",raw)
    app=re.findall(r"(?m)^[ \t]*mFocusedApp=([^\r\n]+)$",raw)
    top="UNKNOWN";activity="UNKNOWN"
    if len(current)==1:
        value=current[0].strip()
        if value=="null":top="NONE"
        else:
            match=re.fullmatch(r"Window\{[0-9a-fA-F]+ u0 ([^{}\r\n]+)\}",value)
            if match:
                name=match[1]
                if name=="InputMethod":top="IME_WINDOW"
                else:top=note_component_category(name)
    if len(app)==1:
        value=app[0].strip()
        if value=="null":activity="NONE"
        else:
            match=re.fullmatch(r"ActivityRecord\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+) t[0-9]+\}",value)
            if match:activity=note_component_category(match[1])
    return top,activity

def note_own_window(raw):
    # Positive exact current Activity AND focused app; never infer from the
    # IME, a foreign overlay, a null window, or contradictory displays.
    return note_window_evidence(raw)==("OWN","OWN")

def note_ime_details(raw,expected_hint="Quick note"):
    """Android manager current show state + current known service EditorInfo."""
    if expected_hint not in KNOWN_IME_HINTS:return "UNKNOWN",None,"EDITOR_SCOPE"
    # API35 manager emits mInputShown inline on one exact stock status line.
    # Do not match similarly named history records or arbitrary substrings.
    standalone=r"mInputShown=(true|false)"
    stock=r"mShowRequested=(?:true|false) mShowExplicitlyRequested=(?:true|false) mShowForced=(?:true|false) mInputShown=(true|false)"
    shown=[]
    for line in raw.splitlines():
        match=re.fullmatch(standalone,line.strip()) or re.fullmatch(stock,line.strip())
        if match:shown.append(match[1])
    if len(shown)!=1:return "UNKNOWN",None,"UNKNOWN"
    if shown[0]=="false":return "HIDDEN",None,"NOT_SHOWN"
    selected=re.findall(r"(?m)^[ \t]*mCurMethodId=([^\s\r\n]+)[ \t]*$",raw)
    if len(selected)!=1:return "UNKNOWN",None,"METHOD_UNKNOWN"
    method=selected[0]
    if method not in NOTE_IME_COMPONENTS:return "UNKNOWN",None,"METHOD_OTHER"
    owner=method.split("/",1)[0]
    # AOSP current API35 InputMethodService dump includes current
    # mInputEditorInfo; manager's old mCurAttribute is not a substitute.
    headers=list(re.finditer(r"(?m)^Input method service state for ([A-Za-z0-9_.$]+)@[0-9a-fA-F]+:[ \t]*$",raw))
    if len(headers)!=1:return "UNKNOWN",None,"SERVICE_UNKNOWN"
    cls=method.split("/",1)[1];cls=owner+cls if cls.startswith(".") else cls
    if headers[0][1]!=cls:return "UNKNOWN",None,"SERVICE_MISMATCH"
    # The exact active input service block follows the known service header.
    # End at the first subsequent non-indented section. Current input and
    # visible input view must both be affirmative, not historical.
    lines=raw[headers[0].end():].splitlines()
    service=[]
    for line in lines:
        if not line:continue
        if not line.startswith((" ","\t")):break
        service.append(line)
    block="\n".join(service)
    if re.findall(r"(?m)^[ \t]*mInputStarted=(true|false) mInputViewStarted=(true|false) mCandidatesViewStarted=(?:true|false)[ \t]*$",block)!=[("true","true")]:
        return "UNKNOWN",None,"INPUT_NOT_CURRENT"
    if re.findall(r"(?m)^[ \t]*mIsInputViewShown=(true|false) mStatusIcon=[^\r\n]+$",block)!=["true"]:
        return "UNKNOWN",None,"VIEW_UNCONFIRMED"
    starts=[i for i,line in enumerate(service) if line.strip()=="mInputEditorInfo:"]
    if len(starts)!=1:return "UNKNOWN",None,"EDITOR_UNKNOWN"
    i=starts[0];indent=len(service[i])-len(service[i].lstrip());editor=[]
    for line in service[i+1:i+25]:
        if line.strip() and len(line)-len(line.lstrip())<=indent:break
        editor.append(line)
    current="\n".join(editor)
    packages=re.findall(r"(?m)^[ \t]*packageName=([A-Za-z0-9_.]+)(?=[ \t]|$)",current)
    if packages!=[PACKAGE]:return "UNKNOWN",None,"EDITOR_OTHER" if len(packages)==1 else "EDITOR_UNKNOWN"
    hints=re.findall(r"(?m)^[ \t]*hintText=([^\r\n]*) label=[^\r\n]*$",current)
    if hints!=[expected_hint]:return "UNKNOWN",None,"EDITOR_OTHER" if len(hints)==1 else "EDITOR_UNKNOWN"
    return "OWN_SHOWN",owner,"EDITOR_OWN"

def note_ime_evidence(raw,expected_hint="Quick note"):
    state,owner,_=note_ime_details(raw,expected_hint)
    return state,owner

def wait_note_own_focus(read_window,read_ime,read_field,expected,phase,*,focused=True,clock=time.monotonic,sleep=time.sleep,diagnose=lambda *_:None):
    """Bounded read-only recovery of focus; never act on non-own windows."""
    require(phase in NOTE_PHASES,"NOTE_PHASE")
    deadline=clock()+12
    last=("UNKNOWN","UNKNOWN","UNKNOWN")
    for attempt in range(8):
        if clock()>=deadline:break
        top,activity=note_window_evidence(read_window())
        if (top,activity)==("OWN","OWN"):
            tree=read_field()
            current=note_window_evidence(read_window())
            if current==("OWN","OWN"):
                if focused:verify_editable_focus(tree,"Quick note",expected)
                else:
                    node=exact_editable(tree,"Quick note")
                    require(node is not None and node.get("text","")==expected,"NOTE_"+phase+"_VALUE")
                require(clock()<deadline,"NOTE_"+phase+"_TIMEOUT")
                return
            top,activity=current
        # A foreign/null/unknown top window can be a temporary transition.
        # Inspection only: never read a foreign UI hierarchy, tap, type,
        # dismiss or invoke input while the exact own window is unconfirmed.
        _,_,ime=read_ime()
        last=top,activity,ime
        if attempt<7 and clock()<deadline:sleep(.35)
    diagnose(*last)
    raise Hold("NOTE_"+phase+"_FOCUS_TIMEOUT")

def focus_package(raw):
    lines=re.findall(r"(?m)^\s*mCurrentFocus=([^\n]+)",raw)
    if len(lines)!=1:return None
    m=re.fullmatch(r"Window\{[0-9a-fA-F]+ u[0-9]+ ([A-Za-z0-9_.]+)/[A-Za-z0-9_.$]+\}",lines[0].strip())
    return m[1] if m else None

# Actual AOSP PermissionController grant dialog IDs; not generic text taps.
PERMISSION_DIALOGS={
    RECORD:("MIC","Allow MeetMeKit to record audio?","permission_allow_foreground_only_button","While using the app"),
    NOTIFY:("NOTIFY","Allow MeetMeKit to send you notifications?","permission_allow_button","Allow"),
}
def permission_dialog_focus(raw,package):
    if package not in PERMISSION_PACKAGES:return False
    lines=re.findall(r"(?m)^\s*mCurrentFocus=([^\n]+)",raw)
    if len(lines)!=1:return False
    match=re.fullmatch(r"Window\{[0-9a-fA-F]+ u0 "+re.escape(package)+r"/([A-Za-z0-9_.$]+)\}",lines[0].strip())
    return bool(match and match[1] in {".permission.ui.GrantPermissionsActivity"}|{p+".permission.ui.GrantPermissionsActivity" for p in PERMISSION_PACKAGES})

def permission_dialog_action(tree,package,permission):
    require(package in PERMISSION_PACKAGES and permission in PERMISSION_DIALOGS,"PERMISSION_SCOPE")
    kind,expected_message,button_id,label=PERMISSION_DIALOGS[permission]
    prefix="PERMISSION_"+kind+"_"
    def resource(name):
        ids={p+":id/"+name for p in PERMISSION_PACKAGES}
        return [n for n in tree.iter("node") if n.get("package")==package and n.get("resource-id") in ids and n.get("visible-to-user")!="false"]
    def on_screen(node,min_px=1):
        b=rect(node)
        return b if b and 0<=b[0]<b[2]<=SCREEN_W and 0<=b[1]<b[3]<=SCREEN_H and b[2]-b[0]>=min_px and b[3]-b[1]>=min_px else None
    def text(value):return " ".join(value.split())
    messages=resource("permission_message")
    require(len(messages)<=1,prefix+"MESSAGE_AMBIGUOUS")
    require(len(messages)==1,prefix+"MESSAGE_MISSING")
    message=messages[0]
    require(on_screen(message) is not None and message.get("class")=="android.widget.TextView",prefix+"MESSAGE_SCOPE")
    require(text(message.get("text",""))==expected_message,prefix+"MESSAGE_MISMATCH")
    buttons=resource(button_id)
    require(len(buttons)<=1,prefix+"BUTTON_AMBIGUOUS")
    require(len(buttons)==1,prefix+"BUTTON_MISSING")
    button=buttons[0]
    allowed_classes={"android.widget.Button"}|{p+".permission.ui.widget.SecureButton" for p in PERMISSION_PACKAGES}
    require(button.get("class") in allowed_classes and button.get("enabled")=="true" and button.get("clickable")=="true",prefix+"BUTTON_SCOPE")
    labels=[text(button.get(k,"")).casefold() for k in ("text","content-desc") if text(button.get(k,""))]
    require(bool(labels) and all(v==label.casefold() for v in labels),prefix+"BUTTON_LABEL")
    # This is an OS-rendered native dialog: bounded visible >=32dp target,
    # not a pass on the product's independently enforced >=48dp buttons.
    b=on_screen(button,64)
    require(b is not None,prefix+"BUTTON_BOUNDS")
    return b

def stable_permission_dialog_action(read_tree,read_window,package,permission,sleep=time.sleep):
    """At most four read-only UI samples pairs; never a blind tap."""
    require(permission in PERMISSION_DIALOGS,"PERMISSION_SCOPE")
    prefix="PERMISSION_"+PERMISSION_DIALOGS[permission][0]+"_"
    last=prefix+"BUTTON_UNSTABLE"
    for attempt in range(4):
        require(permission_dialog_focus(read_window(),package),prefix+"WINDOW_SCOPE")
        try:
            first=permission_dialog_action(read_tree(),package,permission)
            require(permission_dialog_focus(read_window(),package),prefix+"WINDOW_SCOPE")
            second=permission_dialog_action(read_tree(),package,permission)
            require(permission_dialog_focus(read_window(),package),prefix+"WINDOW_SCOPE")
            if first==second:return second
            last=prefix+"BUTTON_UNSTABLE"
        except Hold as exc:
            if str(exc) not in {prefix+"MESSAGE_MISSING",prefix+"BUTTON_MISSING",prefix+"BUTTON_BOUNDS"}:raise
            last=str(exc)
        if attempt<3:sleep(.3)
    raise Hold(last)

def appops(raw):
    values=[line.strip() for line in raw.splitlines() if re.match(r"^\s*RECORD_AUDIO:\s*allow(?:;|$)",line)]
    if len(values)!=1:return None
    line=values[0]
    if re.search(r"\brunning(?:=true|(?=\s*[;)]?\s*$))",line,re.I):return True
    if re.search(r"\bduration=[+]?[0-9]",line) and (not re.search(r"\brunning",line,re.I) or re.search(r"\brunning=false\b",line,re.I)):return False
    return None

PERMISSION_MISSING_CODES={"PERMISSION_RECORD_MISSING","PERMISSION_NOTIFY_MISSING","PERMISSION_BOTH_MISSING"}
PERMISSION_READ_ATTEMPTS=8

# Own product UI strings only; never expose actual XML or arbitrary details.
CAPTURE_UI_CODES={
    "Microphone recording":"RECORDING",
    "Paused · microphone off":"PAUSED",
    "Microphone not observed":"NOT_OBSERVED",
    "Ready · no meeting recording":"NOT_OBSERVED",
    "Microphone status unconfirmed · Pause available":"UNCONFIRMED",
    "Interrupted · review local evidence":"INTERRUPTED",
    "Capture status unavailable":"UNAVAILABLE",
}
CAPTURE_FAILURE_CODES={
    "Capture interrupted. Review the retained local files; no automatic upload.":"INTERRUPTED",
    "Recorder input interrupted. Local evidence will be retained for review.":"INPUT_INTERRUPTED",
    "Foreground recording gesture unavailable; microphone did not start.":"GESTURE_UNAVAILABLE",
    "Microphone start unavailable; recording did not start.":"START_UNAVAILABLE",
    "Previous microphone release unconfirmed. Pause to retry; new recording is blocked.":"PREVIOUS_RELEASE",
    "Previous microphone release unconfirmed. Pause to retry.":"PREVIOUS_RELEASE",
    "Microphone release unconfirmed. Pause again; local files retained.":"RELEASE_UNCONFIRMED",
    "Microphone release unconfirmed. Pause to retry; new recording blocked.":"RELEASE_UNCONFIRMED",
}
# Finite product first-hold diagnosis contract. No journal schema change, no
# arbitrary string/exception/log forwarding. Legacy builds omit the line.
CAPTURE_DIAGNOSTIC_CODES=frozenset({
    "FOREGROUND_GESTURE_UNAVAILABLE","FOREGROUND_START_REJECTED","MIC_OR_NOTIFICATION_PERMISSION_UNAVAILABLE",
    "NOTIFICATION_NOT_POSTED","GESTURE_EXPIRED_BEFORE_RECORD","OWNER_OR_JOURNAL_UNAVAILABLE","SEGMENT_OPEN_FAILED",
    "RECORDER_CREATE_FAILED","RECORDER_CONFIG_FAILED","RECORDER_PREPARE_FAILED",
    "GESTURE_EXPIRED_AT_NATIVE_ADMISSION","NOTICE_UNAVAILABLE_AT_NATIVE_ADMISSION","NATIVE_START_FAILED",
    "OWN_INPUT_UNCONFIRMED","OWN_INPUT_SILENCED","OWN_INPUT_ABSENT","INPUT_CONFIG_INVALID","INPUT_CALLBACK_ERROR",
    "NATIVE_ERROR","NATIVE_LIMIT","NOTICE_LOST","START_CANCELED","RELEASE_UNCONFIRMED","STOP_OR_INPUT_DRAIN_FAILED",
    "AAC_VALIDATION_FAILED","SEGMENT_COMMIT_FAILED","SEAL_FAILED","SERVICE_STOPPED","UNKNOWN",
})
def capture_ui_evidence(tree):
    nodes=[]
    for n in tree.iter("node"):
        if n.get("package")!=PACKAGE or n.get("class")!="android.widget.TextView" or n.get("visible-to-user")=="false":continue
        lines=n.get("text","").splitlines()
        if lines and lines[0] in CAPTURE_UI_CODES:nodes.append(lines)
    if len(nodes)!=1:return ("AMBIGUOUS" if nodes else "UNKNOWN","UNKNOWN",False,"UNAVAILABLE")
    lines=nodes[0];kind=CAPTURE_UI_CODES[lines[0]]
    prefix="Capture diagnostic: "
    diagnostic_lines=[line for line in lines[1:] if line.startswith("Capture diagnostic:")]
    reason="UNAVAILABLE"
    details=lines
    if diagnostic_lines:
        candidate=diagnostic_lines[0]
        if len(diagnostic_lines)!=1:
            reason="AMBIGUOUS"
        elif candidate!=lines[-1] or not candidate.startswith(prefix) or candidate[len(prefix):] not in CAPTURE_DIAGNOSTIC_CODES:
            reason="UNKNOWN"
        else:
            reason=candidate[len(prefix):]
            details=lines[:-1]
    failure=("NONE" if lines==["Ready · no meeting recording"] else "UNKNOWN") if lines[0]=="Ready · no meeting recording" else "NONE" if len(details)==2 and not diagnostic_lines else "DIAGNOSTIC_PRESENT" if len(details)==2 else CAPTURE_FAILURE_CODES.get(details[-1],"UNKNOWN") if len(details)>2 else "UNKNOWN"
    preparing=kind=="UNCONFIRMED" and not diagnostic_lines and lines==["Microphone status unconfirmed · Pause available","STARTING • "+TITLE+" • 0 saved items"]
    return kind,failure,preparing,reason

CAPTURE_TARGETS={
    "Microphone recording":"RECORDING",
    "Paused · microphone off":"PAUSED",
    "Microphone not observed":"NOT_OBSERVED",
}
def accepted_capture_ui(evidence,label):
    require(label in CAPTURE_TARGETS,"UI_TARGET_UNKNOWN")
    kind,failure,_,reason=evidence
    if kind not in CAPTURE_TARGETS.values():return False
    require(failure=="NONE" and reason=="UNAVAILABLE","UI_"+kind+"_FAILURE")
    return kind==CAPTURE_TARGETS[label]

def startup_journal_evidence(meeting,data):
    if not valid_id(meeting) or not isinstance(data,bytes) or not 0<len(data)<=MAX_MANIFEST:return "INVALID"
    try:j=json.loads(data)
    except (ValueError,UnicodeError):return "INVALID"
    if not isinstance(j,dict) or j.get("meeting_id")!=meeting or j.get("title")!=TITLE or j.get("consent") is not True or j.get("automatic_upload") is not False or j.get("endpoint") or j.get("token_key") or j.get("open_photo") or j.get("recovery_required"):return "INVALID"
    state=j.get("state")
    if state not in {"starting","recording","interrupted"}:return "OTHER"
    if j.get("items")!=[]:return "OTHER"
    if "open_segment" not in j:return {"starting":"STARTING_NO_SEGMENT","interrupted":"INTERRUPTED_NO_SEGMENT","recording":"INVALID"}[state]
    segment=j.get("open_segment")
    if not isinstance(segment,dict) or not valid_id(segment.get("id")) or segment.get("filename")!=segment["id"]+".m4a" or not isinstance(segment.get("captured_at"),str) or not segment["captured_at"]:return "INVALID"
    return {"starting":"STARTING_OPEN","recording":"RECORDING_OPEN","interrupted":"INTERRUPTED_OPEN"}[state]

def live_note_evidence(meeting,data,expected_count):
    """One pinned active local record; exact intended text items only."""
    if expected_count not in (1,2) or not valid_id(meeting) or not isinstance(data,bytes) or not 0<len(data)<=MAX_MANIFEST:return "INVALID"
    try:j=json.loads(data)
    except (ValueError,UnicodeError):return "INVALID"
    if not isinstance(j,dict) or j.get("meeting_id")!=meeting or j.get("title")!=TITLE or j.get("state")!="recording" or j.get("consent") is not True or j.get("automatic_upload") is not False or j.get("endpoint") or j.get("token_key") or j.get("open_photo") or j.get("recovery_required"):return "INVALID"
    segment=j.get("open_segment")
    if not isinstance(segment,dict) or not valid_id(segment.get("id")) or segment.get("filename")!=segment["id"]+".m4a":return "INVALID"
    items=j.get("items")
    intended=[("note",NOTE),("highlight","Important moment")]
    if not isinstance(items,list) or len(items)>expected_count or any(not isinstance(x,dict) for x in items):return "INVALID"
    if [(x.get("kind"),x.get("text")) for x in items]!=intended[:len(items)]:return "INVALID"
    ids=[x.get("id") for x in items]
    if not all(valid_id(x) for x in ids) or len(set(ids))!=len(ids) or segment["id"] in ids:return "INVALID"
    return "READY" if len(items)==expected_count else "WAIT"

def wait_live_note(read,clock=time.monotonic,sleep=time.sleep):
    deadline=clock()+5
    for attempt in range(5):
        evidence=read()
        require(clock()<deadline,"NOTE_JOURNAL_TIMEOUT")
        if evidence=="READY":return
        require(evidence=="WAIT","NOTE_JOURNAL_INVALID")
        require(attempt<4,"NOTE_JOURNAL_TIMEOUT")
        sleep(.3)
    raise Hold("NOTE_JOURNAL_TIMEOUT")

def wait_preparing_ui(initial,read_ui,read_journal,read_notice,clock=time.monotonic,sleep=time.sleep):
    """No actions during the documented exact preparatory state; <=10s target."""
    deadline=clock()+10
    evidence=initial
    for attempt in range(5):
        require(clock()<deadline,"UI_UNCONFIRMED_TIMEOUT")
        kind,failure,preparing,reason=evidence
        if kind=="RECORDING" and failure=="NONE" and reason=="UNAVAILABLE":return
        require(kind=="UNCONFIRMED","UI_"+kind)
        require(preparing and failure=="NONE" and reason=="UNAVAILABLE","UI_UNCONFIRMED_TERMINAL")
        require(read_journal()=="STARTING_OPEN","UI_UNCONFIRMED_JOURNAL")
        require(read_notice() is True,"UI_UNCONFIRMED_NOTIFICATION")
        require(clock()<deadline and attempt<4,"UI_UNCONFIRMED_TIMEOUT")
        sleep(.3)
        require(clock()<deadline,"UI_UNCONFIRMED_TIMEOUT")
        evidence=read_ui()
    raise Hold("UI_UNCONFIRMED_TIMEOUT")

def wait_recording_journal(read,clock=time.monotonic,sleep=time.sleep):
    deadline=clock()+5
    for attempt in range(5):
        evidence=read()
        require(clock()<deadline,"RECORDING_JOURNAL_TIMEOUT")
        if evidence=="RECORDING_OPEN":return
        require(evidence=="STARTING_OPEN","RECORDING_JOURNAL_"+evidence)
        require(attempt<4,"RECORDING_JOURNAL_TIMEOUT")
        sleep(.25)
    raise Hold("RECORDING_JOURNAL_TIMEOUT")

def wait_finished_notification(verify_sealed,read_op,read_notice,clock=time.monotonic,sleep=time.sleep):
    """After affirmative stop, never repeat Finish or accept uncertain release."""
    deadline=clock()+5
    for attempt in range(5):
        verify_sealed()
        require(read_op() is False,"FINISH_APPOPS_UNCONFIRMED")
        visible=read_notice()
        require(clock()<deadline,"FINISH_NOTIFICATION_TIMEOUT")
        if visible is False:return
        require(visible is True,"FINISH_NOTIFICATION_UNKNOWN")
        require(attempt<4,"FINISH_NOTIFICATION_TIMEOUT")
        sleep(.3)
    raise Hold("FINISH_NOTIFICATION_TIMEOUT")

def permissions(raw,*,expect_denied=False):
    """Explicit package-manager booleans, never infer denial from absence."""
    require(isinstance(raw,str),"PERMISSION_EVIDENCE_FORMAT")
    found={}
    for key,field in ((RECORD,"RECORD"),(NOTIFY,"NOTIFY")):
        # Android dumpsys lists requested names without ': granted='; those
        # are not permission-state evidence. Anchored state lines only.
        prefix=re.compile(r"^[ \t]*"+re.escape(key)+r"[ \t]*:")
        value=re.compile(r"^[ \t]*"+re.escape(key)+r"[ \t]*:[ \t]*granted[ \t]*=[ \t]*(true|false)(?:[ \t]*,[ \t]*flags[ \t]*=[ \t]*\[[^\]\r\n]*\])?[ \t]*$")
        for line in raw.splitlines():
            if not prefix.match(line):continue
            match=value.fullmatch(line)
            require(match is not None,"PERMISSION_"+field+"_INVALID")
            state=match[1]=="true"
            require(key not in found or found[key]==state,"PERMISSION_"+field+"_AMBIGUOUS")
            require(not (expect_denied and state),"PERMISSION_"+field+"_UNEXPECTED_GRANTED")
            found[key]=state
    if not found:raise Hold("PERMISSION_BOTH_MISSING")
    if RECORD not in found:raise Hold("PERMISSION_RECORD_MISSING")
    if NOTIFY not in found:raise Hold("PERMISSION_NOTIFY_MISSING")
    return found

def wait_permission_evidence(read,sleep=time.sleep,*,expect_denied=False):
    """Bounded read-only convergence; no mutation, no partial-snapshot merge."""
    last="PERMISSION_READ_UNAVAILABLE"
    for attempt in range(PERMISSION_READ_ATTEMPTS):
        try:return permissions(read(),expect_denied=expect_denied)
        except Hold as exc:
            code=str(exc)
            # Only absence/read-command failure is retryable, not an explicit
            # malformed or conflicting boolean or any independent safety gate.
            if code=="COMMAND_HOLD":last="PERMISSION_READ_UNAVAILABLE"
            elif code in PERMISSION_MISSING_CODES:last=code
            else:raise
        if attempt+1<PERMISSION_READ_ATTEMPTS:sleep(.5)
    raise Hold(last)

# Fresh installation only: existing eight reads remain unchanged for all
# later live permission checks. Missing evidence never implies denial.
FRESH_PERMISSION_READ_ATTEMPTS=16
FRESH_PERMISSION_DEADLINE=28.0
FRESH_PERMISSION_DIAGNOSTICS=frozenset({"EXPLICIT_FIRST","EXPLICIT_AFTER_RETRY","EXPLICIT_CHECK_PERMISSION","HOLD_EMPTY","HOLD_REQUESTED_ONLY","HOLD_PACKAGE_NO_STATE","HOLD_PARTIAL","HOLD_NO_STATE","HOLD_READ_UNAVAILABLE"})
def fresh_permission_gap(raw,code):
    if code in {"PERMISSION_RECORD_MISSING","PERMISSION_NOTIFY_MISSING"}:return "HOLD_PARTIAL"
    if not raw.strip():return "HOLD_EMPTY"
    names={line.strip() for line in raw.splitlines()}
    if {RECORD,NOTIFY}<=names:return "HOLD_REQUESTED_ONLY"
    if re.search(r"(?m)^\s*Package \["+re.escape(PACKAGE)+r"\]",raw):return "HOLD_PACKAGE_NO_STATE"
    return "HOLD_NO_STATE"

def exact_fresh_package_identity(path_receipt,hash_receipt,expected_sha):
    need_path=path_receipt.strip().splitlines()
    require(len(need_path)==1 and re.fullmatch(r"package:/data/app/[A-Za-z0-9_./=~-]+/base\.apk",need_path[0]),"FRESH_PACKAGE_PATH")
    path=need_path[0].removeprefix("package:")
    require(SHA_RE.fullmatch(expected_sha) and re.fullmatch(re.escape(expected_sha)+r"[ \t]+"+re.escape(path),hash_receipt(path).strip()),"FRESH_PACKAGE_HASH")
    return path

def fresh_user0_denied(raw):
    """Explicit runtime grant lines only from the sole exact package's User 0.
    Requested names/absent runtime entries never imply denial. Scope contradictions
    fail immediately, even if both booleans elsewhere appear denied."""
    require(isinstance(raw,str) and len(raw)<=262144,"PERMISSION_EVIDENCE_FORMAT")
    lines=raw.splitlines()
    def indent(line):
        expanded=line.expandtabs(8);return len(expanded)-len(expanded.lstrip(" "))
    def end(index):
        level=indent(lines[index])
        for i in range(index+1,len(lines)):
            if lines[i].strip() and indent(lines[i])<=level:return i
        return len(lines)
    target=re.compile(r"^[ \t]*(?:"+re.escape(RECORD)+"|"+re.escape(NOTIFY)+r")[ \t]*:")
    state_lines=[i for i,line in enumerate(lines) if target.match(line)]
    for line in lines:
        for key,field in ((RECORD,"RECORD"),(NOTIFY,"NOTIFY")):
            if re.match(r"^[ \t]*"+re.escape(key)+r"(?:[ \t]+\S|[ \t]*:)",line) and not target.match(line):
                raise Hold("PERMISSION_"+field+"_INVALID")
    package_headers=[i for i,line in enumerate(lines) if re.match(r"^[ \t]*Package[ \t]+\[",line)]
    users=[i for i,line in enumerate(lines) if re.match(r"^[ \t]*User[ \t]+[0-9]+[ \t]*:",line)]
    runtime=[i for i,line in enumerate(lines) if re.fullmatch(r"[ \t]*runtime permissions:[ \t]*",line)]
    require(len(users)<=1 and all(re.match(r"^[ \t]*User[ \t]+0[ \t]*:",lines[i]) is not None for i in users),"FRESH_PERMISSION_USER_SCOPE")
    require(len(runtime)<=1,"FRESH_PERMISSION_RUNTIME_SCOPE")
    if not package_headers:
        require(not state_lines and not users and not runtime,"FRESH_PERMISSION_PACKAGE_SCOPE")
        raise Hold("FRESH_PERMISSION_SCOPE_MISSING")
    require(len(package_headers)==1,"FRESH_PERMISSION_PACKAGE_SCOPE")
    package=package_headers[0]
    require(re.fullmatch(r"[ \t]*Package[ \t]+\["+re.escape(PACKAGE)+r"\][ \t]*\([0-9a-fA-F]+\):[ \t]*",lines[package]) is not None,"FRESH_PERMISSION_PACKAGE_SCOPE")
    package_sections=[i for i,line in enumerate(lines) if line.strip()=="Packages:"]
    require(len(package_sections)==1 and package_sections[0]<package<end(package_sections[0]),"FRESH_PERMISSION_PACKAGE_SCOPE")
    package_end=end(package)
    if not users:
        require(not state_lines and not runtime,"FRESH_PERMISSION_USER_SCOPE")
        raise Hold("FRESH_PERMISSION_SCOPE_MISSING")
    require(len(users)==1 and package<users[0]<package_end,"FRESH_PERMISSION_USER_SCOPE")
    user=users[0]
    require(re.match(r"^[ \t]*User[ \t]+0[ \t]*:",lines[user]) is not None,"FRESH_PERMISSION_USER_SCOPE")
    require(re.findall(r"(?:^|[ \t])installed=(true|false)(?=[ \t]|$)",lines[user])==["true"],"FRESH_PERMISSION_USER_SCOPE")
    user_end=min(end(user),package_end)
    if not runtime:
        require(not state_lines,"FRESH_PERMISSION_RUNTIME_SCOPE")
        raise Hold("FRESH_PERMISSION_SCOPE_MISSING")
    require(len(runtime)==1 and user<runtime[0]<user_end,"FRESH_PERMISSION_RUNTIME_SCOPE")
    start=runtime[0];stop=min(end(start),user_end)
    require(all(start<i<stop for i in state_lines),"FRESH_PERMISSION_RUNTIME_SCOPE")
    scoped=[lines[i] for i in state_lines]
    for key in (RECORD,NOTIFY):
        require(sum(re.match(r"^[ \t]*"+re.escape(key)+r"[ \t]*:",x) is not None for x in scoped)<=1,"FRESH_PERMISSION_DUPLICATE")
    return permissions("\n".join(scoped),expect_denied=True)

def wait_fresh_permission_evidence(read,read_path,exact_identity,emit_diagnostic,sleep=time.sleep,clock=time.monotonic):
    """One explicit scoped snapshot, exact same installed identity, bounded
    wall time incl. commands. Callback timeout is capped at the remaining budget.
    Missing evidence never implies denial and later checks are unchanged."""
    deadline=clock()+FRESH_PERMISSION_DEADLINE
    def remaining():
        budget=deadline-clock()
        require(budget>0,"FRESH_PERMISSION_TIMEOUT")
        return budget
    expected=exact_identity(remaining())
    last="PERMISSION_READ_UNAVAILABLE";diagnostic="HOLD_READ_UNAVAILABLE"
    for attempt in range(FRESH_PERMISSION_READ_ATTEMPTS):
        if clock()>=deadline:break
        require(read_path(remaining())==expected,"FRESH_PACKAGE_CHANGED")
        raw=""
        try:
            raw=read(remaining());result=fresh_user0_denied(raw)
        except Hold as exc:
            code=str(exc)
            if code=="COMMAND_HOLD":last="PERMISSION_READ_UNAVAILABLE";diagnostic="HOLD_READ_UNAVAILABLE"
            elif code in PERMISSION_MISSING_CODES or code=="FRESH_PERMISSION_SCOPE_MISSING":last=code;diagnostic=fresh_permission_gap(raw,code)
            else:raise
        else:
            require(read_path(remaining())==expected and exact_identity(remaining())==expected,"FRESH_PACKAGE_CHANGED")
            require(clock()<deadline,"FRESH_PERMISSION_TIMEOUT")
            require(result=={RECORD:False,NOTIFY:False},"FRESH_PERMISSION")
            emit_diagnostic("EXPLICIT_FIRST" if attempt==0 else "EXPLICIT_AFTER_RETRY")
            return result
        if clock()>=deadline:break
        require(read_path(remaining())==expected,"FRESH_PACKAGE_CHANGED")
        if attempt+1<FRESH_PERMISSION_READ_ATTEMPTS and clock()<deadline:sleep(min(.75,deadline-clock()))
    # No positive result at deadline. Final identity only if budget remains;
    # failure/timeout cannot authorize launch.
    if clock()<deadline:require(exact_identity(remaining())==expected,"FRESH_PACKAGE_CHANGED")
    emit_diagnostic(diagnostic);raise Hold(last)


def corroborate_fresh_permission_snapshot(raw):
    """An optional broad snapshot cannot supply the denial. Any explicit
    grant, malformed target state, foreign user or conflicting scope holds."""
    require(isinstance(raw,str) and len(raw)<=262144,"PERMISSION_EVIDENCE_FORMAT")
    require(not re.search(r"(?im)^\s*(?:Error:|Exception|Permission Denial:)",raw),"FRESH_PERMISSION_QUERY_SNAPSHOT_ERROR")
    lines=raw.splitlines()
    users=[m[1] for line in lines if (m:=re.match(r"^[ \t]*User[ \t]+([0-9]+)[ \t]*:",line))]
    require(all(u=="0" for u in users),"FRESH_PERMISSION_USER_SCOPE")
    target=re.compile(r"^[ \t]*(?:"+re.escape(RECORD)+"|"+re.escape(NOTIFY)+r")(?:[ \t]*:|[ \t]+\S)")
    state=[line for line in lines if target.match(line)]
    if not state:
        # The broad format may omit all runtime state or have an ambiguous
        # package heading; that is not positive evidence and is never used
        # instead of the four authoritative exact user0 queries.
        return
    # Existing strict scope parser still rejects a duplicate/conflicting,
    # malformed, foreign or granted state; a valid scoped partial snapshot
    # may corroborate but can never replace one of the direct queries.
    try:fresh_user0_denied(raw)
    except Hold as exc:
        if str(exc) not in PERMISSION_MISSING_CODES:raise

def verify_requested_capture_permissions(raw):
    require(type(raw) is bytes and 0<len(raw)<=262144,"FRESH_PERMISSION_MANIFEST")
    lines=raw.decode("utf-8","strict").splitlines()
    require([l for l in lines if l.startswith("package:")]==["package: "+PACKAGE],"FRESH_PERMISSION_MANIFEST")
    for permission in (RECORD,NOTIFY):
        wanted="uses-permission: name='"+permission+"'"
        require([l for l in lines if l.startswith(wanted)]==[wanted],"FRESH_PERMISSION_MANIFEST")

def query_fresh_permission_evidence(serial,apk,aapt,expected_sha,emit_diagnostic,runner=subprocess.run,clock=time.monotonic):
    """Fresh isolated user0 only. Read-only package-manager permission API,
    exactly two explicit denied rounds; no later permission gate changes."""
    require(serial=="emulator-5554" and SHA_RE.fullmatch(expected_sha),"FRESH_PERMISSION_QUERY_SCOPE")
    deadline=clock()+FRESH_PERMISSION_DEADLINE
    def checked(args,limit=4096,timeout=4):
        remaining=deadline-clock();require(remaining>0,"FRESH_PERMISSION_TIMEOUT")
        try:r=runner(args,input=b"",stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=min(timeout,remaining))
        except (OSError,subprocess.SubprocessError):raise Hold("FRESH_PERMISSION_QUERY_COMMAND") from None
        require(r.returncode==0 and r.stderr==b"" and type(r.stdout) is bytes,"FRESH_PERMISSION_QUERY_COMMAND")
        require(len(r.stdout)<=limit and clock()<deadline,"FRESH_PERMISSION_TIMEOUT")
        return r.stdout
    def adb_checked(*args,**opts):return checked(["adb","-s",serial,*args],**opts)
    def shell(*args,**opts):return adb_checked("shell","-T",*args,**opts)
    features=adb_checked("features").splitlines()
    require(features.count(b"shell_v2")==1 and all(re.fullmatch(rb"[A-Za-z0-9_]+",x) for x in features),"FRESH_PERMISSION_SHELL_V2")
    def identity():
        require(shell("am","get-current-user")==b"0\n","FRESH_PERMISSION_USER_SCOPE")
        users=shell("pm","list","users").decode("utf-8","strict").splitlines()
        require(len(users)==2 and users[0]=="Users:" and re.fullmatch(r"[ \t]+UserInfo\{0:[^{}:\r\n]{1,48}:[0-9a-fA-F]{1,8}\}(?: running)?",users[1]),"FRESH_PERMISSION_USER_SCOPE")
        require(hashlib.sha256(apk.read_bytes()).hexdigest()==expected_sha,"FRESH_PACKAGE_HASH")
        verify_requested_capture_permissions(checked([str(aapt),"dump","permissions",str(apk)],limit=262144,timeout=8))
        path_receipt=shell("pm","path","--user","0",PACKAGE).decode("utf-8","strict")
        # Restrict the exact published path to Android's package-specific base,
        # not a directory glob or a possible other package APK.
        require(re.fullmatch(r"package:/data/app/(?:~~[A-Za-z0-9_=~-]+/)?"+re.escape(PACKAGE)+r"-[A-Za-z0-9_=~-]+/base\.apk\n",path_receipt),"FRESH_PACKAGE_PATH")
        return exact_fresh_package_identity(path_receipt,lambda p:shell("sha256sum",p,timeout=10).decode("utf-8","strict"),expected_sha)
    expected=identity()
    corroborate_fresh_permission_snapshot(shell("dumpsys","package",PACKAGE,limit=262144).decode("utf-8","strict"))
    for _ in range(2):
        for permission,field in ((RECORD,"RECORD"),(NOTIFY,"NOTIFY")):
            result=shell("dumpsys","package","check-permission",permission,PACKAGE,"0")
            require(result!=b"0\n","PERMISSION_"+field+"_UNEXPECTED_GRANTED")
            require(result==b"-1\n","FRESH_PERMISSION_QUERY_INVALID")
        require(identity()==expected,"FRESH_PACKAGE_CHANGED")
    corroborate_fresh_permission_snapshot(shell("dumpsys","package",PACKAGE,limit=262144).decode("utf-8","strict"))
    require(clock()<deadline,"FRESH_PERMISSION_TIMEOUT")
    emit_diagnostic("EXPLICIT_CHECK_PERMISSION")
    return {RECORD:False,NOTIFY:False}

def notification_present(raw):
    # Exact package/id key, no content or notification strings logged.
    keys=[line.strip().split("|") for line in raw.splitlines() if line.strip()]
    require(all(len(key)>=5 for key in keys),"NOTIFICATION_UNKNOWN")
    own=[key for key in keys if key[1]==PACKAGE]
    require(len(own)<=1 and all(key[2]=="50" for key in own),"NOTIFICATION_SCOPE")
    return len(own)==1

def verify_offline(links,addr4,addr6,route4,route6):
    """Regression adapter to the shared strict host network parser."""
    from product_settings_smoke import verify_isolated_network
    try:
        verify_isolated_network(links,addr4,addr6,route4,route6)
    except (AssertionError,ValueError,TypeError):
        raise Hold("HOST_BOUNDARY_HOST_NETWORK") from None

def verify_manifest(data,meeting,state,expected_audio,*,include_notes=True):
    """Canonical legacy selected local synthetic journal only, no paths returned."""
    require(valid_id(meeting) and len(data)<=MAX_MANIFEST,"JOURNAL_LIMIT")
    try:j=json.loads(data)
    except (ValueError,UnicodeError):raise Hold("JOURNAL_INVALID")
    require(isinstance(j,dict) and j.get("meeting_id")==meeting and j.get("title")==TITLE and j.get("state")==state,"JOURNAL_SCOPE")
    require(j.get("consent") is True and j.get("automatic_upload") is False and not j.get("endpoint") and not j.get("token_key"),"JOURNAL_TRANSFER")
    require(not any(key in j for key in ("open_segment","open_photo")) and not j.get("recovery_required"),"JOURNAL_UNSEALED")
    if state=="finished":require(j.get("delivery")=="local" and isinstance(j.get("ended_at"),str),"JOURNAL_NOT_LOCAL")
    items=j.get("items");require(isinstance(items,list) and len(items)<=8 and all(isinstance(x,dict) for x in items),"JOURNAL_ITEMS")
    ids=[i.get("id") for i in items];require(all(valid_id(i) for i in ids) and len(set(ids))==len(ids),"JOURNAL_DUPLICATE")
    audio=[i for i in items if i.get("kind")=="audio"]
    notes=[i for i in items if i.get("kind")=="note"];highlights=[i for i in items if i.get("kind")=="highlight"]
    require(len(audio)==expected_audio,"JOURNAL_COUNTS")
    if include_notes:require(len(notes)==len(highlights)==1 and notes[0].get("text")==NOTE and highlights[0].get("text")=="Important moment","JOURNAL_COUNTS")
    else:require(not notes and not highlights,"JOURNAL_COUNTS")
    breaks=[i for i in items if i.get("kind")=="break"]
    expected_breaks=["Pause","Resume"] if state=="finished" else ["Pause"]
    require([i.get("text") for i in breaks]==expected_breaks and len(items)==len(audio)+(2 if include_notes else 0)+len(expected_breaks),"JOURNAL_COUNTS")
    require(items.index(audio[0])<items.index(breaks[0]),"JOURNAL_ORDER")
    if state=="finished":require(items.index(breaks[0])<items.index(breaks[1])<items.index(audio[1]),"JOURNAL_ORDER")
    for i in audio:
        require(i.get("filename")==i["id"]+".m4a" and i.get("mime")=="audio/mp4" and type(i.get("size_bytes")) is int and 0<i["size_bytes"]<=MAX_SEGMENT and isinstance(i.get("sha256"),str) and SHA_RE.fullmatch(i["sha256"]),"MEDIA_METADATA")
    return audio

def verify_resumed_recording(data,meeting,paused,*,include_notes):
    require(type(data) is bytes and 0<len(data)<=MAX_MANIFEST,"RESUME_JOURNAL")
    verify_manifest(paused,meeting,"paused",1,include_notes=include_notes)
    try:j=json.loads(data);prior=json.loads(paused)
    except (ValueError,UnicodeError):raise Hold("RESUME_JOURNAL") from None
    require(isinstance(j,dict) and len(data)<=MAX_MANIFEST and j.get("meeting_id")==meeting and j.get("title")==TITLE and j.get("state")=="recording","RESUME_JOURNAL")
    require(j.get("consent") is True and j.get("automatic_upload") is False and not j.get("endpoint") and not j.get("token_key") and not j.get("open_photo") and not j.get("recovery_required"),"RESUME_JOURNAL")
    for key in ("started_at","meeting_id","title","consent","automatic_upload","endpoint","token_key"):
        require(j.get(key)==prior.get(key),"RESUME_OWNER")
    items=j.get("items");old=prior["items"];segment=j.get("open_segment")
    require(isinstance(items,list) and len(items)==len(old)+1 and items[:-1]==old and isinstance(items[-1],dict),"RESUME_ITEMS")
    marker=items[-1];ids={i["id"] for i in old}
    require(marker.get("kind")=="break" and marker.get("text")=="Resume" and valid_id(marker.get("id")) and marker["id"] not in ids,"RESUME_MARKER")
    ids.add(marker["id"])
    require(isinstance(segment,dict) and valid_id(segment.get("id")) and segment["id"] not in ids and segment.get("filename")==segment["id"]+".m4a" and isinstance(segment.get("captured_at"),str) and bool(segment["captured_at"]),"RESUME_SEGMENT")
    return True

def verify_history_timing(raw, text):
    """Compare displayed wall elapsed with the exact validated journal bytes."""
    try:
        stored=json.loads(raw)
        require(isinstance(stored,dict),"HISTORY_JOURNAL")
        expected=(datetime.fromisoformat(stored["ended_at"].replace("Z","+00:00"))-datetime.fromisoformat(stored["started_at"].replace("Z","+00:00"))).total_seconds()
    except (KeyError,ValueError,UnicodeError,TypeError,AttributeError):
        raise Hold("HISTORY_JOURNAL_TIMING") from None
    lines=text.splitlines()
    require("Stored locally" in lines,"HISTORY_LOCAL")
    started=[x for x in lines if x.startswith("Started: ")]
    finished=[x for x in lines if x.startswith("Finished: ")]
    require(len(started)==len(finished)==1 and all("Time not verified" not in x and not x.endswith("Z") for x in started+finished),"HISTORY_LOCAL_TIME")
    elapsed=[x for x in lines if x.startswith("Elapsed: ")]
    require(len(elapsed)==1,"HISTORY_ELAPSED")
    m=re.fullmatch(r"Elapsed: (?:(\d+)h )?(?:(\d+)m )?(\d+)s \(includes breaks\)",elapsed[0])
    require(m is not None,"HISTORY_ELAPSED")
    actual=int(m.group(1) or 0)*3600+int(m.group(2) or 0)*60+int(m.group(3))
    require(expected>=0 and abs(actual-expected)<=1.001,"HISTORY_ELAPSED")
    return True

MAX_PCM=180*44100*2+8192
MAX_PROBE=2*1024*1024

def strict_media_command(args,output_limit,stdout_path,runner=subprocess.run):
    """A failing decoder or any stderr is HOLD, even with zero exit status.
    Bound the complete decode/output at OS level, never use ffmpeg -t/-fs clipping.
    The injected runner is for pure host tests; main uses subprocess.run.
    """
    def limit():
        resource.setrlimit(resource.RLIMIT_FSIZE,(output_limit,output_limit))
    try:
        with stdout_path.open("wb") as out:
            result=runner(args,stdout=out,stderr=subprocess.PIPE,timeout=30,check=False,preexec_fn=limit)
    except (OSError,subprocess.SubprocessError):raise Hold("MEDIA_DECODER_HOLD")
    require(result.returncode==0 and result.stderr==b"","MEDIA_DECODER_HOLD")

def media_facts(probe,frames_bytes,receipt,lower,upper):
    """Complete independent frame accounting and PCM decode; duration alone cannot prove a valid tail."""
    streams=probe.get("streams",[]);fmt=probe.get("format",{})
    require(len(streams)==1 and streams[0].get("codec_name")=="aac" and streams[0].get("codec_type")=="audio" and streams[0].get("channels")==1 and str(streams[0].get("sample_rate"))=="44100","MEDIA_TRACK")
    stream=streams[0]
    require("mp4" in fmt.get("format_name","").split(",") or "m4a" in fmt.get("format_name","").split(","),"MEDIA_CONTAINER")
    try:
        duration=float(fmt["duration"]);track_duration=float(stream["duration"])
        frame_count=int(stream["nb_read_frames"]);packet_count=int(stream["nb_read_packets"])
        duration_ticks=int(stream["duration_ts"]);num,den=map(int,stream["time_base"].split("/"))
    except (KeyError,TypeError,ValueError):raise Hold("MEDIA_DURATION")
    require(0<duration<=180 and 0<track_duration<=180 and num>0 and den>0 and duration_ticks>0 and abs(duration-track_duration)<=.2 and abs(duration_ticks*num/den-track_duration)<=.002 and max(.1,lower-2)<=duration<=upper+2,"MEDIA_DURATION")
    frames=probe.get("frames",[])
    require(isinstance(frames,list) and 0<frame_count==len(frames)<=8192 and frame_count<=packet_count<=frame_count+4,"MEDIA_FRAME_COUNT")
    samples=0
    for frame in frames:
        n=frame.get("nb_samples") if isinstance(frame,dict) else None
        require(type(n) is int and 0<n<=2048,"MEDIA_FRAME_SAMPLES")
        samples+=n
    require(0<samples<=MAX_PCM//2 and abs(samples-track_duration*44100)<=4096,"MEDIA_SAMPLE_DURATION")
    require(type(frames_bytes) is int and frames_bytes==samples*2 and frames_bytes<=MAX_PCM,"MEDIA_DECODE")
    return round(duration*1000)

def validate_audio(src,receipt,lower,upper,folder):
    probe_path=folder/"probe.json";pcm=folder/"synthetic.pcm";unused=folder/"decoder.stdout"
    strict_media_command(["ffprobe","-v","error","-err_detect","explode","-protocol_whitelist","file,pipe",
        "-count_frames","-count_packets","-show_frames","-show_entries",
        "format=duration,format_name:stream=codec_name,codec_type,sample_rate,channels,duration,nb_read_frames,nb_read_packets,time_base,duration_ts:frame=nb_samples",
        "-of","json",str(src)],MAX_PROBE,probe_path)
    require(0<probe_path.stat().st_size<=MAX_PROBE,"MEDIA_PROBE_LIMIT")
    try:probe=json.loads(probe_path.read_bytes())
    except (ValueError,UnicodeError):raise Hold("MEDIA_PROBE_INVALID")
    # Validate pre-decode frame and duration bounds; do not even start full PCM decode for a hostile/excessive probe.
    frames=probe.get("frames",[]) if isinstance(probe,dict) else []
    require(isinstance(frames,list) and 0<len(frames)<=8192,"MEDIA_FRAME_COUNT")
    expected_samples=sum(frame.get("nb_samples",0) for frame in frames if isinstance(frame,dict) and type(frame.get("nb_samples")) is int and 0<frame["nb_samples"]<=2048)
    media_facts(probe,expected_samples*2,receipt,lower,upper)
    strict_media_command(["ffmpeg","-v","error","-xerror","-err_detect","explode","-nostdin","-protocol_whitelist","file,pipe",
        "-i",str(src),"-map","0:a:0","-f","s16le","-y",str(pcm)],MAX_PCM,unused)
    require(pcm.is_file(),"MEDIA_DECODE")
    ms=media_facts(probe,pcm.stat().st_size,receipt,lower,upper)
    probe_path.unlink();unused.unlink();pcm.unlink();return ms

def no_service(raw):
    lines=[line.strip() for line in raw.splitlines() if line.strip()]
    # Exact affirmative ActivityManager empty-filter receipt; unknown formats hold.
    return lines in [["ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)"],
                     ["ACTIVITY MANAGER SERVICES (dumpsys activity services)","No services match: "+PACKAGE]]

def verify_unconsented(tree,package_focus,grants,operation,service_dump,notification):
    consent=exact_nodes(tree,"Everyone agrees to recording and photos",cls="android.widget.CheckBox")
    share=exact_nodes(tree,"Allow automatic upload for this meeting",cls="android.widget.CheckBox")
    require(len(consent)==len(share)==1 and consent[0].get("checked")=="false" and share[0].get("checked")=="false" and share[0].get("enabled")=="false","NEGATIVE_CONSENT")
    require(package_focus==PACKAGE and grants=={RECORD:False,NOTIFY:False} and operation is not True and no_service(service_dump) and notification is False,"NEGATIVE_CONSENT")

GUEST_TOPOLOGY_STATES={"GUEST_LOOPBACK_ONLY_HOST_BOUNDARY","GUEST_VIRTUAL_ROUTES_RETAINED","GUEST_TOPOLOGY_UNAVAILABLE"}
GUEST_RADIO_STATES={"RADIO_OFF_VERIFIED","RADIO_UNAVAILABLE","RADIO_OTHER"}

def verify_avd_media_config(config):
    """Strict exact media settings with harmless horizontal INI padding."""
    require(isinstance(config,str) and len(config)<=262144 and "\0" not in config,"AVD_MEDIA_SCOPE_FORMAT")
    for key,wanted,field in (
        ("hw.audioInput","yes","AUDIO_INPUT"),
        ("hw.audioOutput","no","AUDIO_OUTPUT"),
        ("hw.camera.back","none","CAMERA_BACK"),
        ("hw.camera.front","none","CAMERA_FRONT"),
    ):
        candidate=re.compile(re.escape(key)+r"(?=$|[^A-Za-z0-9_.])")
        selected=[line for line in config.splitlines() if candidate.match(line.lstrip())]
        prefix="AVD_MEDIA_SCOPE_"+field
        require(bool(selected),prefix+"_MISSING")
        require(len(selected)==1,prefix+"_DUPLICATE")
        match=re.fullmatch(r"[ \t]*"+re.escape(key)+r"[ \t]*=[ \t]*([^ \t]+)[ \t]*",selected[0])
        require(match is not None,prefix+"_FORMAT")
        require(match[1]==wanted,prefix+"_VALUE")
    return True

def verify_virtual_audio_environment(environ):
    """Actual harness entry preflight: capture mode must use virtual audio."""
    require(environ.get("QEMU_AUDIO_DRV")=="none" and environ.get("PULSE_SERVER")==VIRTUAL_AUDIO,"HOST_AUDIO")

def verify_capture_boundary(host_check,guest_uid,observe_radios,observe_topology):
    """Host external-egress + ordinary guest identity mandatory; guest diagnostics only."""
    require(host_check() is True,"HOST_NAMESPACE")
    require(guest_uid()=="2000","GUEST_UID")
    radio=observe_radios()
    state=observe_topology()
    require(radio in GUEST_RADIO_STATES and state in GUEST_TOPOLOGY_STATES,"GUEST_DIAGNOSTIC_UNKNOWN")
    # Mandatory host process/netns + exact UID again, independent of diagnostics.
    require(host_check() is True,"HOST_NAMESPACE")
    require(guest_uid()=="2000","GUEST_UID")
    return radio,state

def install_capture_apk(serial,apk):
    """Shared one-shot streamed package install plus exact base APK bytes."""
    from product_settings_smoke import install_exact_ui_apk,InstallHold
    try:
        receipt=install_exact_ui_apk(serial,apk)
    except InstallHold as exc:
        raise Hold(exc.code) from None
    require(receipt in {"INSTALL_KNOWN_RECEIPT","INSTALL_EXACT_BYTES_RECEIPT"},"INSTALL_HOLD")
    return receipt

def verify_host_process(pid,netns,avd,serial,sdk):
    """Shared exact host process proof, capture mode only."""
    from product_settings_smoke import verify_host_emulator,HostBoundaryHold
    try:
        result=verify_host_emulator(pid,netns,avd,serial,sdk,audio_capture=True)
    except HostBoundaryHold as exc:
        # Only finite shared reason codes can enter the public receipt.
        raise Hold("HOST_BOUNDARY_"+exc.code) from None
    require(result is True,"HOST_BOUNDARY_IDENTITY")
    return True

def parse_screen(power,display):
    lab=Path(__file__).resolve().parents[2]/"experiments/android-capture-lab/tests/emulator_journey.py"
    spec=importlib.util.spec_from_file_location("synthetic_screen_parser",lab)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.screen_evidence(power.encode(),display.encode())

def emit(stage,status):
    require(stage in STAGES and status in {"BEGIN","PASS","HOLD"},"MARKER")
    print("PRODUCT_CAPTURE:"+stage+":"+status,flush=True)

def run_cmd(args,timeout=8,input_data=None):
    try:return subprocess.run(args,input=input_data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=True).stdout
    except (OSError,subprocess.SubprocessError):raise Hold("COMMAND_HOLD")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial",required=True)
    parser.add_argument("--apk",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--signer-sha256",required=True)
    parser.add_argument("--aapt",type=Path,required=True)
    parser.add_argument("--apksigner",type=Path,required=True)
    parser.add_argument("--avd",required=True)
    parser.add_argument("--emulator-pid",required=True,type=int)
    parser.add_argument("--netns",required=True)
    parser.add_argument("--virtual-silence-host-mic-disabled",action="store_true",required=True)
    parser.add_argument("--scope",choices=("core","full"),required=True)
    parser.add_argument("--animation-folder",type=Path)
    a=parser.parse_args();include_notes=a.scope=="full";animation=None
    stage="ISOLATION";installed=False;journey_complete=False;topology_unavailable_reported=False;radio_reported=set();observed_start_id="";pending_command_diagnostics=set()
    def adb(*args,timeout=8):
        try:return run_cmd(["adb","-s",a.serial,*args],timeout=timeout)
        except Hold as exc:
            if stage in {"NOTE","RESUME","FINISH"} and str(exc)=="COMMAND_HOLD":
                pair=args[:3]
                kind="WINDOW" if pair==("shell","dumpsys","window") else "IME" if pair==("shell","dumpsys","input_method") else "INPUT" if args[:2]==("shell","input") else "APPOPS" if pair==("shell","cmd","appops") else "NOTIFICATION" if pair==("shell","cmd","notification") else "JOURNAL" if args[:2]==("shell","run-as") else "DUMP" if pair==("shell","uiautomator","dump") else "OTHER"
                if stage=="NOTE":print("PRODUCT_CAPTURE_NOTE_COMMAND_HOLD:"+kind,flush=True)
                else:pending_command_diagnostics.add(kind)
            raise
    def sh(*args,timeout=8):return adb("shell",*args,timeout=timeout).decode("utf-8","strict")
    def dump(timeout=8):
        sh("uiautomator","dump","/data/local/tmp/meetkit-product-capture.xml",timeout=timeout)
        data=adb("exec-out","cat","/data/local/tmp/meetkit-product-capture.xml",timeout=min(timeout,5))
        require(0<len(data)<=2*1024*1024,"UI_DUMP_LIMIT")
        try:return ET.fromstring(data)
        except ET.ParseError:raise Hold("UI_DUMP_INVALID")
    def focus():return focus_package(sh("dumpsys","window",timeout=5))
    def perm(expect_denied=False):return wait_permission_evidence(lambda:sh("dumpsys","package",PACKAGE,timeout=4),expect_denied=expect_denied)
    def fresh_permission():
        require(stage=="INSTALL" and installed,"FRESH_PERMISSION_QUERY_SCOPE")
        def diag(code):
            require(code in FRESH_PERMISSION_DIAGNOSTICS,"FRESH_PERMISSION_DIAGNOSTIC")
            print("PRODUCT_CAPTURE_FRESH_PERMISSION:"+code,flush=True)
        assert_offline()
        result=query_fresh_permission_evidence(a.serial,a.apk,a.aapt,a.sha256,diag)
        assert_offline()
        return result
    def op():return appops(sh("cmd","appops","get",PACKAGE,"RECORD_AUDIO",timeout=5))
    def notice(expected):require(notification_present(sh("cmd","notification","list",timeout=5)) is expected,"NOTIFICATION_UNCONFIRMED")
    def assert_op(expected):
        require(op() is expected,"APPOPS_UNCONFIRMED")
    def assert_offline():
        # Radio and topology are diagnostic; exact host kernel confinement and
        # ordinary guest UID/identity remain mandatory before and after observation.
        nonlocal topology_unavailable_reported
        from product_settings_smoke import observe_guest_topology,observe_guest_radios
        def host_and_sole():
            require(verify_host_process(a.emulator_pid,a.netns,a.avd,a.serial,Path(os.environ["ANDROID_HOME"])) is True,"HOST_NAMESPACE")
            require(run_cmd(["adb","devices"]).decode().split()==["List","of","devices","attached",a.serial,"device"],"EMULATOR_SOLE")
            require(sh("getprop","ro.kernel.qemu",timeout=4).strip()=="1" and sh("getprop","ro.build.version.sdk",timeout=4).strip()=="35","EMULATOR_IDENTITY")
            return True
        radio,state=verify_capture_boundary(
            host_and_sole,
            lambda:sh("id","-u").strip(),
            lambda:observe_guest_radios(lambda *args:sh(*args,timeout=3).strip(),failure_types=(Hold,)),
            lambda:observe_guest_topology(lambda *args:sh(*args,timeout=3),failure_types=(Hold,)))
        if radio not in radio_reported:
            print("PRODUCT_CAPTURE_GUEST_RADIO:"+radio,flush=True)
            radio_reported.add(radio)
        if state=="GUEST_TOPOLOGY_UNAVAILABLE" and not topology_unavailable_reported:
            print("PRODUCT_CAPTURE_GUEST_TOPOLOGY:GUEST_TOPOLOGY_UNAVAILABLE",flush=True)
            topology_unavailable_reported=True
        return state
    def status(tree,label):return len(exact_nodes(tree,label,cls="android.widget.TextView",first_line=True))==1
    def scroll(tree,top):
        require(focus()==PACKAGE,"UI_FOCUS")
        nodes=[n for n in tree.iter("node") if n.get("package")==PACKAGE and n.get("class")=="android.widget.ScrollView" and n.get("scrollable")=="true"]
        if len(nodes)!=1:return False
        b=rect(nodes[0]);require(b is not None and 0<=b[0]<b[2]<=SCREEN_W and 0<=b[1]<b[3]<=SCREEN_H and b[3]-b[1]>=240,"SCROLL_BOUNDS")
        x=(b[0]+b[2])//2;y1=b[1]+(b[3]-b[1])//4;y2=b[3]-(b[3]-b[1])//4
        sh("input","swipe",str(x),str(y1 if top else y2),str(x),str(y2 if top else y1),"300",timeout=5)
        return True
    def tap(label,package=PACKAGE,editable=False,read_tree=None):
        require(package==PACKAGE and label in ACTIONS,"ACTION_SCOPE")
        require(not editable or (package==PACKAGE and label in EDITABLE_FIELDS),"ACTION_SCOPE")
        reader=read_tree or dump
        if read_tree is not None:require(stage=="NOTE" and label in {"Save note","Mark important moment"} and not editable,"NOTE_READER_SCOPE")
        def selector(tree):
            try:return exact_editable_action(tree,label) if editable else exact_action(tree,label,package)
            except Hold as exc:
                if str(exc)=="AMBIGUOUS_CONTROL":raise Hold("AMBIGUOUS_CONTROL_"+CONTROL_REASON.get(label,"UNKNOWN")) from None
                raise
        for direction in (True,False):
            for _ in range(5 if package==PACKAGE else 1):
                tree=reader();require(focus()==package,"UI_FOCUS")
                point=selector(tree)
                if point:
                    fresh=reader();require(focus()==package,"UI_FOCUS")
                    latest=selector(fresh)
                    if latest!=point:continue
                    if read_tree is not None:require(note_own_window(sh("dumpsys","window",timeout=5)),"NOTE_ACTION_WINDOW")
                    started=time.monotonic();sh("input","tap",str(point[0]),str(point[1]),timeout=5)
                    return started
                if package!=PACKAGE or not scroll(tree,direction):break
        raise Hold("CONTROL_MISSING_"+CONTROL_REASON.get(label,"UNKNOWN"))
    def tap_permission_dialog(package,permission):
        prefix="PERMISSION_"+PERMISSION_DIALOGS[permission][0]+"_"
        require(perm()[permission] is False,prefix+"ALREADY_GRANTED")
        bounds=stable_permission_dialog_action(dump,lambda:sh("dumpsys","window",timeout=5),package,permission)
        # Fresh system-window and permission state before the actual gesture.
        require(perm()[permission] is False,prefix+"ALREADY_GRANTED")
        fresh=dump()
        require(permission_dialog_focus(sh("dumpsys","window",timeout=5),package),prefix+"WINDOW_SCOPE")
        require(permission_dialog_action(fresh,package,permission)==bounds,prefix+"BUTTON_UNSTABLE")
        point=((bounds[0]+bounds[2])//2,(bounds[1]+bounds[3])//2)
        sh("input","tap",str(point[0]),str(point[1]),timeout=5)
        for _ in range(10):
            if focus()==PACKAGE:break
            time.sleep(.3)
        else:raise Hold(prefix+"RETURN")
        require(perm()[permission] is True,prefix+"NOT_GRANTED")
    def find(label,first_line=False,enabled=None):
        for direction in (True,False):
            for _ in range(6):
                tree=dump();require(focus()==PACKAGE,"UI_FOCUS")
                nodes=exact_nodes(tree,label,first_line=first_line)
                if len(nodes)==1 and (enabled is None or nodes[0].get("enabled")==enabled):return nodes[0]
                require(len(nodes)<=1,"AMBIGUOUS_CONTROL")
                if not scroll(tree,direction):break
        raise Hold("UI_MISSING")
    def open_upload_options():
        n=find("Upload options");state=n.get("content-desc")
        require(state in {"Upload options, collapsed","Upload options, expanded"},"UPLOAD_OPTIONS_STATE")
        if state=="Upload options, collapsed":tap("Upload options")
        require(find("Upload options").get("content-desc")=="Upload options, expanded","UPLOAD_OPTIONS_STATE")
    def top():
        for _ in range(5):
            tree=dump()
            if not scroll(tree,True):break
    def read_startup_journal(expected=None):
        try:
            ids=sh("run-as",PACKAGE,"ls","-1","files/meetings",timeout=2).splitlines()
            if len(ids)!=1 or not valid_id(ids[0]) or expected is not None and ids[0]!=expected:return "UNAVAILABLE"
            data=adb("exec-out","run-as",PACKAGE,"head","-c",str(MAX_MANIFEST+1),"files/meetings/"+ids[0]+"/meeting.json",timeout=2)
            return startup_journal_evidence(ids[0],data)
        except Hold:return "UNAVAILABLE"
    def startup_notice():
        try:return notification_present(sh("cmd","notification","list",timeout=2))
        except Hold:return None
    def diagnose_status(evidence):
        kind,failure,_,reason=evidence
        def marker(name,value):print("PRODUCT_CAPTURE_HOLD:"+stage+":DIAG_"+name+"_"+value,flush=True)
        marker("UI",kind);marker("FAILURE",failure);marker("REASON",reason)
        try:activity=op();marker("APPOPS","ACTIVE" if activity is True else "INACTIVE" if activity is False else "UNKNOWN")
        except Hold:marker("APPOPS","UNKNOWN")
        visible=startup_notice()
        marker("NOTIFICATION","PRESENT" if visible is True else "ABSENT" if visible is False else "UNKNOWN")
        marker("JOURNAL",read_startup_journal())
        try:
            raw=sh("dumpsys","activity","services",PACKAGE,timeout=2)
            active=re.findall(r"ServiceRecord\{[^}\r\n]*\bu0 "+re.escape(PACKAGE)+r"/(?:\.CaptureService|"+re.escape(PACKAGE)+r"\.CaptureService)(?:[ \t]|\})",raw)
            marker("SERVICE","PRESENT" if active else "ABSENT" if no_service(raw) else "UNKNOWN")
        except Hold:marker("SERVICE","UNKNOWN")
    def wait_status(label,seconds=45,*,reveal=True):
        nonlocal observed_start_id
        def get_tree():
            tree=active_tree(lambda:active_authority("recording",meeting,0,first_manifest)) if include_notes and stage=="RESUME" else dump();require(focus()==PACKAGE,"UI_FOCUS");return tree
        def inspect(tree):
            nonlocal observed_start_id
            evidence=capture_ui_evidence(tree)
            if evidence[0] in {"UNCONFIRMED","INTERRUPTED","UNAVAILABLE","AMBIGUOUS"}:
                if label=="Microphone recording" and stage=="ACTIVE" and evidence[0]=="UNCONFIRMED":
                    latest=[evidence]
                    def read_ui():
                        fresh=dump(timeout=3);require(focus_package(sh("dumpsys","window",timeout=2))==PACKAGE,"UI_FOCUS")
                        latest[0]=capture_ui_evidence(fresh);return latest[0]
                    try:
                        observed_start_id=selected_meeting()
                        wait_preparing_ui(evidence,read_ui,lambda:read_startup_journal(observed_start_id),startup_notice)
                        return True
                    except Hold:
                        diagnose_status(latest[0]);raise
                diagnose_status(evidence);raise Hold("UI_"+evidence[0])
            try:return accepted_capture_ui(evidence,label)
            except Hold:
                diagnose_status(evidence);raise
        tree=get_tree()
        if inspect(tree):return
        if reveal:top()
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            tree=get_tree()
            if inspect(tree):return
            time.sleep(.3)
        if stage=="ACTIVE":diagnose_status(capture_ui_evidence(tree))
        raise Hold("STATUS_TIMEOUT")
    def wait_op(expected,seconds=20):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if op() is expected:
                if expected is False:
                    time.sleep(1);assert_op(False)
                return time.monotonic()
            time.sleep(.3)
        raise Hold("APPOPS_UNCONFIRMED")
    def note_tree():
        from note_snapshot import read_fresh,NoteSnapshotHold
        try:
            return read_fresh(a.serial,lambda:note_own_window(sh("dumpsys","window",timeout=5)),on_retry=lambda code:print("PRODUCT_CAPTURE_NOTE_SNAPSHOT_RETRY:"+code,flush=True))
        except NoteSnapshotHold as exc:
            print("PRODUCT_CAPTURE_NOTE_SNAPSHOT_HOLD:"+str(exc),flush=True);raise Hold("NOTE_SNAPSHOT_HOLD") from None
    def active_tree(authority):
        from note_snapshot import read,read_fresh,NoteSnapshotHold,ACTIVE_FAILURES
        def current_owner():
            authority();return own_window()
        try:
            return read_fresh(a.serial,current_owner,reader=lambda serial,owner:read(serial,owner,active=True,adaptive=True),active=True)
        except NoteSnapshotHold as exc:
            code=str(exc)
            require(code in {"OUTPUT","ENCODING","RECEIPT_COUNT","HELPER_UNKNOWN","HELPER_CONNECT","HELPER_ROOT_QUERY","HELPER_ROOT_NOT_READY","HELPER_ROOT_SCOPE","HELPER_TRAVERSAL","RECEIPT_STATUS","BASE64","SCHEMA","SCOPE","GEOMETRY","VALUE","WINDOW","TIMEOUT","COMMAND","READ","STDERR"} or code in {"HELPER_"+x for x in ACTIVE_FAILURES},"ACTIVE_SNAPSHOT_UNKNOWN")
            raise Hold("ACTIVE_SNAPSHOT_"+code) from None
    def type_fixture(field,content):
        require((field,content) in {("Meeting title (optional)",TITLE),("Quick note",NOTE)},"ACTION_SCOPE")
        if field=="Quick note":
            read_window=lambda:sh("dumpsys","window",timeout=3)
            def read_ime_details():
                try:return note_ime_details(sh("dumpsys","input_method",timeout=3))
                except Hold:return "UNKNOWN",None,"UNAVAILABLE"
            def note_diagnostic(top,activity,ime):
                for key,value in (("WINDOW",top),("APP",activity),("IME",ime)):
                    print("PRODUCT_CAPTURE_HOLD:NOTE:DIAG_"+key+"_"+value,flush=True)
            def wait_note(expected,phase,focused=True):
                wait_note_own_focus(read_window,read_ime_details,note_tree,expected,phase,focused=focused,diagnose=note_diagnostic)
            touch_note_field(note_tree,read_window,
                lambda x,y1,y2:sh("input","swipe",str(x),str(y1),str(x),str(y2),"240",timeout=5),
                lambda x,y:sh("input","tap",str(x),str(y),timeout=5),diagnose=note_diagnostic)
            wait_note(None,"AFTER_FIELD_TAP")
            assert_op(True);notice(True)
            wait_note(None,"BEFORE_TEXT")
            require(note_own_window(read_window()),"NOTE_BEFORE_TEXT_WINDOW")
            sh("input","text",content.replace(" ","%s"),timeout=5)
            wait_note(content,"AFTER_TEXT")
            ime_state,owner,detail=read_ime_details()
            if ime_state=="OWN_SHOWN":
                # One ordinary Back only with affirmative exact app editor,
                # known keyboard current EditorInfo and exact own app focus.
                require(owner in KNOWN_NOTE_IMES and note_own_window(read_window()),"NOTE_IME_DISMISS_SCOPE")
                wait_note(content,"BEFORE_IME_DISMISS")
                require(read_ime_details()==("OWN_SHOWN",owner,"EDITOR_OWN") and note_own_window(read_window()),"NOTE_IME_DISMISS_SCOPE")
                sh("input","keyevent","4",timeout=5)
                wait_note(content,"AFTER_IME_DISMISS",focused=False)
                require(read_ime_details()[0]=="HIDDEN","NOTE_IME_NOT_HIDDEN")
            else:
                if ime_state!="HIDDEN":note_diagnostic(*note_window_evidence(read_window()),detail)
                require(ime_state=="HIDDEN","NOTE_IME_EVIDENCE_UNKNOWN")
            assert_op(True);notice(True)
            return
        tap(field,editable=True)
        tree=dump();require(focus()==PACKAGE,"UI_FOCUS")
        verify_editable_focus(tree,field,None)
        sh("input","text",content.replace(" ","%s"),timeout=5)
        tree=dump();require(focus()==PACKAGE,"UI_FOCUS")
        verify_editable_focus(tree,field,content)
        ime=sh("dumpsys","input_method",timeout=5)
        if re.search(r"(?m)^\s*mInputShown=true(?:\s|$)",ime):sh("input","keyevent","4",timeout=5)
        require(focus()==PACKAGE,"UI_FOCUS")
    def selected_meeting():
        raw=sh("run-as",PACKAGE,"ls","-1","files/meetings").splitlines()
        require(len(raw)==1 and valid_id(raw[0]),"MEETING_SCOPE")
        return raw[0]
    def manifest(meeting):
        require(valid_id(meeting),"MEETING_SCOPE")
        data=adb("exec-out","run-as",PACKAGE,"head","-c",str(MAX_MANIFEST+1),"files/meetings/"+meeting+"/meeting.json",timeout=10)
        require(len(data)<=MAX_MANIFEST,"JOURNAL_LIMIT");return data
    def own_window():return note_own_window(sh("dumpsys","window",timeout=5))
    def safe_rect():
        from product_usability_observer import source_safe,Hold as GeometryHold
        try:return source_safe(sh("dumpsys","window","displays",timeout=5),SCREEN_W,SCREEN_H)
        except GeometryHold as exc:raise Hold(str(exc)) from None
    def active_authority(phase,meeting,progress,paused=None):
        require(own_window() and selected_meeting()==meeting,"ACTIVE_OWNER_WINDOW")
        require(op() is (phase=="recording") and startup_notice() is True,"ACTIVE_MIC_NOTICE")
        if phase=="paused":
            verify_manifest(manifest(meeting),meeting,"paused",1,include_notes=include_notes)
        elif paused is not None:
            verify_resumed_recording(manifest(meeting),meeting,paused,include_notes=include_notes)
        elif progress:
            require(live_note_evidence(meeting,manifest(meeting),progress)=="READY","ACTIVE_NOTE_JOURNAL")
        else:require(read_startup_journal(meeting)=="RECORDING_OPEN","ACTIVE_JOURNAL")
    def active_view(phase,meeting,progress=0,paused=None):
        from product_active_ergonomics import verify_active_view
        from product_usability_observer import Hold as GeometryHold
        active_authority(phase,meeting,progress,paused);safe=safe_rect()
        tree=active_tree(lambda:active_authority(phase,meeting,progress,paused)) if include_notes and stage in {"NOTE","RESUME","FINISH"} else dump();require(own_window(),"ACTIVE_WINDOW")
        try:view=verify_active_view(tree,safe,DPI,phase,192,TITLE)
        except GeometryHold as exc:raise Hold(str(exc)) from None
        require(safe_rect()==safe,"ACTIVE_INSETS_CHANGED");active_authority(phase,meeting,progress,paused)
        from product_adaptive_orbit_proof import verify_orbit,instant
        try:
            before=manifest(meeting);guest_now=instant(sh("date","-u","+%Y-%m-%dT%H:%M:%SZ",timeout=5).strip());require(guest_now is not None,"ORBIT_CLOCK");verify_orbit(tree,view,before,meeting,expected_count=2 if include_notes and (phase=="paused" or paused is not None or progress==2) else 0,now=guest_now)
            require(manifest(meeting)==before,"ADAPTIVE_JOURNAL_CHANGED")
        except GeometryHold as exc:raise Hold(str(exc)) from None
        return view
    def settled_active_view(phase,meeting,progress=0,paused=None):
        # Read-only, bounded settling; never scroll or touch to make a target fit.
        for attempt in range(5):
            try:return active_view(phase,meeting,progress,paused)
            except Hold as exc:
                if str(exc) not in {"ACTIVE_ELAPSED","ACTIVE_TARGET_ENABLED","ACTIVE_STATUS","ACTIVE_RING_GEOMETRY","ORBIT_MARKERS_MISSING"} or attempt==4:raise
                time.sleep(.35)
        raise Hold("ACTIVE_GEOMETRY")
    def active_footer_touch(resource,phase,meeting,progress=0,paused=None):
        from product_active_ergonomics import stable_action
        from product_usability_observer import Hold as GeometryHold
        first=settled_active_view(phase,meeting,progress,paused);fresh=active_view(phase,meeting,progress,paused)
        try:point=stable_action(first,fresh,resource)
        except GeometryHold as exc:raise Hold(str(exc)) from None
        require(own_window(),"ACTIVE_TOUCH_WINDOW")
        started=time.monotonic();sh("input","tap",str(point[0]),str(point[1]),timeout=5);return started
    def tap_add_note(visible,meeting):
        # Verify the actual disclosed button in the non-idle helper twice.
        # No stock-idle wait, no scroll, no stale editor or hidden action.
        active_authority("recording",meeting,0)
        from product_usability_observer import app_semantic_node,box,inside,Hold as GeometryHold
        expected=dict(visible.controls)["capture_add_note"];safe=visible.safe
        for _ in range(2):
            active_authority("recording",meeting,0)
            try:n=app_semantic_node(note_tree(),"capture_add_note","Add note",action=True)
            except GeometryHold as exc:raise Hold(str(exc)) from None
            require(n is not None and n.get("class")=="android.widget.Button" and box(n.get("bounds",""))==expected and inside(expected,safe) and safe_rect()==safe and own_window(),"ADD_NOTE_TARGET_CHANGED")
        point=((expected[0]+expected[2])//2,(expected[1]+expected[3])//2)
        require(own_window(),"ADD_NOTE_WINDOW");sh("input","tap",str(point[0]),str(point[1]),timeout=5)
    def animation_capture(phase,meeting,progress=0):
        if animation is None:return
        from product_visual_evidence import VisualHold
        def checkpoint():
            if phase!="finished":return active_view(phase,meeting,progress).ring
            require(own_window() and selected_meeting()==meeting and op() is False and startup_notice() is False,"ANIMATION_FINISHED")
            tree=dump();require(own_window() and accepted_capture_ui(capture_ui_evidence(tree),"Microphone not observed"),"ANIMATION_FINISHED")
            verify_manifest(manifest(meeting),meeting,"finished",2,include_notes=include_notes)
            from product_usability_observer import app_semantic_node
            require(app_semantic_node(tree,"finish_saved_receipt","Meeting saved locally. Open Meetings to review.") is not None,"ANIMATION_FINISHED")
            return "FINISHED"
        try:animation.take(phase,boundary=assert_offline,checkpoint=checkpoint,own_window=own_window,screenshot=lambda:adb("exec-out","screencap","-p",timeout=8))
        except VisualHold as exc:
            code=str(exc);raise Hold(code if re.fullmatch(r"[A-Z_]+",code) else "ANIMATION_HOLD") from None
        print("PRODUCT_CAPTURE_ANIMATION:"+phase.upper()+(":TERMINAL_SCREENSHOTS" if phase=="finished" else ":PASS"),flush=True)
    def reduced_motion_capture(meeting):
        # Temporarily alter the fresh disposable guest's animator setting only;
        # preserve actual microphone/owner and geometry. PNGs remain in memory.
        from product_capture_animation import ring_delta,rgb
        from product_visual_evidence import sanitized_png,VisualHold
        require(own_window() and sh("settings","get","global","animator_duration_scale").strip() in {"1","1.0"},"REDUCED_MOTION_BASELINE")
        assert_offline()
        try:
            sh("settings","put","global","animator_duration_scale","0.0")
            require(sh("settings","get","global","animator_duration_scale").strip() in {"0","0.0"},"REDUCED_MOTION_SETTING")
            time.sleep(1.6) # two product refresh periods; no command/action to recording
            first=settled_active_view("recording",meeting)
            images=[]
            for n in (1,2):
                assert_offline();active_authority("recording",meeting,0);require(own_window(),"REDUCED_MOTION_WINDOW")
                images.append(sanitized_png(adb("exec-out","screencap","-p",timeout=8),SCREEN_W,SCREEN_H))
                require(own_window(),"REDUCED_MOTION_WINDOW");active_authority("recording",meeting,0)
                if n==1:time.sleep(.58)
            last=active_view("recording",meeting)
            require(last==first,"REDUCED_MOTION_GEOMETRY_CHANGED")
            changed,total=ring_delta(rgb(images[0]),rgb(images[1]),first.ring,384)
            require(changed*1000<=total,"REDUCED_MOTION_MOVING")
        except VisualHold:raise Hold("REDUCED_MOTION_EVIDENCE") from None
        finally:
            sh("settings","put","global","animator_duration_scale","1.0")
            require(sh("settings","get","global","animator_duration_scale").strip() in {"1","1.0"},"REDUCED_MOTION_RESTORE")
        require(own_window(),"REDUCED_MOTION_WINDOW");active_authority("recording",meeting,0);assert_offline()
        print("PRODUCT_CAPTURE_ADAPTIVE:REDUCED_MOTION_STATIC",flush=True)
    def command_diagnostics(recovered):
        # Low-level commands may be caught by optional guest probes. They
        # are classified recovered only after the complete stage and its
        # mandatory boundary succeed; a terminating exception stays HOLD.
        for kind in sorted(pending_command_diagnostics):
            marker=("PRODUCT_CAPTURE_RECOVERED_COMMAND:"+stage+":"+kind if recovered else "PRODUCT_CAPTURE_HOLD:"+stage+":COMMAND_"+kind)
            print(marker,flush=True)
        pending_command_diagnostics.clear()
    def stage_begin(value):
        nonlocal stage;require(not pending_command_diagnostics,"COMMAND_DIAGNOSTIC_UNFLUSHED");stage=value;emit(stage,"BEGIN");assert_offline()
    def stage_pass():
        assert_offline();command_diagnostics(True);emit(stage,"PASS")
    try:
        print("PRODUCT_CAPTURE_SCOPE:"+("FULL_NOTE_AND_CORE" if include_notes else "CORE_ONLY_NOTE_NOT_EXERCISED"),flush=True)
        emit(stage,"BEGIN")
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="Linux" and os.environ.get("RUNNER_ARCH")=="X64" and os.environ.get("GITHUB_REPOSITORY")=="kfirs/meetKit" and os.environ.get("GITHUB_REF")=="refs/heads/codex/meetkit-v53-native-qualification","RUNNER_SCOPE")
        require(Path("/dev/kvm").exists() and stat.S_ISCHR(Path("/dev/kvm").stat().st_mode) and not Path("/dev/snd").exists() and not list(Path("/dev").glob("video*")),"HOST_MEDIA_OR_KVM")
        verify_virtual_audio_environment(os.environ)
        require(re.fullmatch(r"emulator-[0-9]+",a.serial) is not None and re.fullmatch(r"[A-Za-z0-9_-]+",a.avd) is not None,"EMULATOR_SCOPE")
        require(run_cmd(["adb","devices"]).decode().split()==["List","of","devices","attached",a.serial,"device"],"EMULATOR_SOLE")
        require(sh("getprop","ro.kernel.qemu").strip()=="1" and sh("getprop","ro.build.version.sdk").strip()=="35","EMULATOR_IDENTITY")
        require(adb("emu","avd","name").decode().splitlines()==[a.avd,"OK"],"AVD_IDENTITY")
        avd_home=Path(os.environ["ANDROID_AVD_HOME"])
        with (avd_home/(a.avd+".avd")/"config.ini").open("rb") as f:config=f.read(262145)
        require(len(config)<=262144,"AVD_MEDIA_SCOPE_FORMAT")
        verify_avd_media_config(config.decode("utf-8","strict"))
        assert_offline()
        require(sh("wm","size").strip()=="Physical size: 720x1280" and sh("wm","density").strip()=="Physical density: 320","VIEWPORT")
        require(sh("settings","get","system","font_scale").strip() in {"1","1.0"} and sh("settings","get","global","animator_duration_scale").strip() in {"1","1.0"},"ADAPTIVE_PROFILE_SETTINGS")
        require(SHA_RE.fullmatch(a.sha256) and SHA_RE.fullmatch(a.signer_sha256) and hashlib.sha256(a.apk.read_bytes()).hexdigest()==a.sha256,"APK_IDENTITY")
        certs=run_cmd([str(a.apksigner),"verify","--print-certs",str(a.apk)],timeout=30).decode()
        require(re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([0-9a-f]{64})$",certs,re.M)==[a.signer_sha256],"APK_SIGNER")
        badging=run_cmd([str(a.aapt),"dump","badging",str(a.apk)],timeout=20).decode()
        require(re.search(r"^package: name='com\.inpersonmeetkit\.app'",badging,re.M) and "application-label:'MeetMeKit'" in badging and "launchable-activity: name='com.inpersonmeetkit.app.MainActivity'" in badging and "application-debuggable" in badging,"APK_MANIFEST")
        require(not sh("pm","list","packages",PACKAGE).strip(),"PACKAGE_EXISTS")
        stage_pass()
        if a.animation_folder:
            from product_capture_animation import Evidence
            animation=Evidence(a.animation_folder,expected_size=384)
        stage_begin("INSTALL")
        install_capture_apk(a.serial,a.apk);installed=True
        require(fresh_permission()=={RECORD:False,NOTIFY:False},"FRESH_PERMISSION")
        require(re.fullmatch(r"[0-9]+",sh("run-as",PACKAGE,"id","-u").strip()) is not None,"DEBUG_ONLY")
        require("files" not in sh("run-as",PACKAGE,"ls","-1",".").splitlines(),"FRESH_DATA")
        sh("am","start","-W","-n",PACKAGE+"/.MainActivity",timeout=20)
        wait_status("Microphone not observed")
        stage_pass()
        stage_begin("UNCONSENTED")
        require(find("Everyone agrees to recording and photos").get("checked")=="false","CONSENT_DEFAULT")
        open_upload_options();share=find("Allow automatic upload for this meeting")
        require(share.get("checked")=="false" and share.get("enabled")=="false","UPLOAD_DEFAULT")
        tap("Start meeting");time.sleep(1)
        # Re-find exact UI controls after the negative gesture; no permission dialog.
        find("Everyone agrees to recording and photos");find("Allow automatic upload for this meeting")
        verify_unconsented(dump(),focus(),perm(expect_denied=True),op(),sh("dumpsys","activity","services",PACKAGE),notification_present(sh("cmd","notification","list",timeout=5)))
        stage_pass()
        stage_begin("START")
        type_fixture("Meeting title (optional)",TITLE)
        tap("Everyone agrees to recording and photos")
        require(find("Everyone agrees to recording and photos").get("checked")=="true","CONSENT_UNCONFIRMED")
        expected={RECORD:False,NOTIFY:False}
        for requested in (RECORD,NOTIFY,None):
            # MainActivity requests mic first, notifications second, then
            # requires another deliberate user-visible Start gesture.
            require(find("Everyone agrees to recording and photos").get("checked")=="true","CONSENT_UNCONFIRMED")
            require(find("Allow automatic upload for this meeting").get("checked")=="false","UPLOAD_UNCONFIRMED")
            require(perm()==expected,"PERMISSION_SEQUENCE")
            assert_offline();start_tap=tap("Start meeting")
            time.sleep(.8);pkg=focus()
            if requested is None:
                require(pkg==PACKAGE,"UI_FOCUS")
                break
            require(pkg in PERMISSION_PACKAGES,"PERMISSION_EXPECTED_DIALOG")
            tap_permission_dialog(pkg,requested)
            expected[requested]=True
            require(perm()==expected,"PERMISSION_SEQUENCE")
        else:raise Hold("PERMISSION_SEQUENCE")
        stage_pass()
        stage_begin("ACTIVE")
        wait_status("Microphone recording",reveal=False);assert_op(True);notice(True);first_active=time.monotonic();assert_offline()
        meeting=selected_meeting();require(not observed_start_id or observed_start_id==meeting,"START_JOURNAL_OWNER_CHANGED")
        wait_recording_journal(lambda:read_startup_journal(meeting));assert_op(True);notice(True);first_view=settled_active_view("recording",meeting);animation_capture("recording",meeting);print("PRODUCT_CAPTURE_VIEWPORT:RECORDING:PASS",flush=True);print("PRODUCT_CAPTURE_ADAPTIVE:PROFILE_NORMAL_192",flush=True);reduced_motion_capture(meeting);stage_pass()
        if include_notes:
            stage_begin("NOTE")
            tap_add_note(first_view,meeting);type_fixture("Quick note",NOTE)
            tap("Save note",read_tree=note_tree)
            wait_live_note(lambda:live_note_evidence(meeting,manifest(meeting),1))
            assert_op(True);notice(True)
            tap("Mark important moment",read_tree=note_tree)
            wait_live_note(lambda:live_note_evidence(meeting,manifest(meeting),2))
            assert_op(True);notice(True);settled_active_view("recording",meeting,2);print("PRODUCT_CAPTURE_ADAPTIVE:NOTE_MARKERS_PASS",flush=True)
            stage_pass()
        # Core mode selected before launch, never fallback after a note hold.
        stage_begin("LOCK")
        require(parse_screen(sh("dumpsys","power"),sh("dumpsys","display"))=="ON","SCREEN_ON_UNCONFIRMED")
        sh("input","keyevent","223",timeout=5)
        for _ in range(10):
            if parse_screen(sh("dumpsys","power"),sh("dumpsys","display"))=="OFF":break
            time.sleep(.5)
        else:raise Hold("SCREEN_OFF_UNCONFIRMED")
        assert_op(True);time.sleep(5)
        require(parse_screen(sh("dumpsys","power"),sh("dumpsys","display"))=="OFF","SCREEN_DWELL")
        assert_op(True);stage_pass()
        stage_begin("WAKE")
        sh("input","keyevent","224",timeout=5);sh("wm","dismiss-keyguard",timeout=5)
        for _ in range(10):
            if parse_screen(sh("dumpsys","power"),sh("dumpsys","display"))=="ON":break
            time.sleep(.5)
        else:raise Hold("SCREEN_WAKE_UNCONFIRMED")
        wait_status("Microphone recording",reveal=False);assert_op(True);notice(True);stage_pass()
        stage_begin("PAUSE")
        assert_op(True);first_last=active_footer_touch("capture_pause","recording",meeting,2 if include_notes else 0)
        first_release=wait_op(False);wait_status("Paused · microphone off",reveal=False)
        first_manifest=manifest(meeting);verify_manifest(first_manifest,meeting,"paused",1,include_notes=include_notes)
        settled_active_view("paused",meeting);animation_capture("paused",meeting);print("PRODUCT_CAPTURE_VIEWPORT:PAUSED:PASS",flush=True);print("PRODUCT_CAPTURE_ADAPTIVE:PAUSED_MARKERS_PASS",flush=True);stage_pass()
        stage_begin("BREAK");time.sleep(5);assert_op(False)
        require(manifest(meeting)==first_manifest,"BREAK_JOURNAL_CHANGED");assert_offline();stage_pass()
        stage_begin("RESUME")
        assert_offline();second_start=active_footer_touch("capture_pause","paused",meeting);print("PRODUCT_CAPTURE_RESUME_TOUCH:SENT",flush=True);wait_op(True);wait_status("Microphone recording",reveal=False);assert_op(True);notice(True);second_active=time.monotonic();settled_active_view("recording",meeting,paused=first_manifest);print("PRODUCT_CAPTURE_VIEWPORT:RESUMED:PASS",flush=True);print("PRODUCT_CAPTURE_ADAPTIVE:RESUMED_MARKERS_PASS",flush=True);stage_pass()
        time.sleep(10)
        stage_begin("FINISH");assert_op(True);second_last=active_footer_touch("capture_finish","recording",meeting,paused=first_manifest)
        # A visible exact native receipt, not just backend sealing. A fast save
        # can reach the terminal local message before the first UI dump.
        from product_usability_observer import app_semantic_node
        def finish_receipt(terminal=False):
            choices=("Meeting saved locally. Open Meetings to review.",) if terminal else ("Finish requested. Saving may take a moment. Check microphone status.","Meeting saved locally. Open Meetings to review.")
            deadline=time.monotonic()+15
            for _ in range(5):
                tree=dump();require(note_own_window(sh("dumpsys","window",timeout=5)),"FINISH_RECEIPT_WINDOW")
                if any(app_semantic_node(tree,"finish_saved_receipt",text) is not None for text in choices):return
                if time.monotonic()>deadline:break
                time.sleep(.3)
            raise Hold("FINISH_RECEIPT_NOT_VISIBLE")
        finish_receipt();print("PRODUCT_CAPTURE_FINISH_UI:REQUEST_OR_SAVED_PASS",flush=True)
        second_release=wait_op(False);wait_status("Microphone not observed")
        wait_finished_notification(lambda:verify_manifest(manifest(meeting),meeting,"finished",2,include_notes=include_notes),op,startup_notice)
        finish_receipt(True);animation_capture("finished",meeting);print("PRODUCT_CAPTURE_FINISH_UI:SAVED_PASS",flush=True);stage_pass()
        stage_begin("SEALED")
        stored=manifest(meeting);audio=verify_manifest(stored,meeting,"finished",2,include_notes=include_notes)
        assert_offline();stage_pass()
        stage_begin("MEDIA")
        intervals=[(first_last-first_active,first_release-start_tap),(second_last-second_active,second_release-second_start)]
        with tempfile.TemporaryDirectory(prefix="meetkit-synthetic-only-") as d:
            for i,item in enumerate(audio):
                data=adb("exec-out","run-as",PACKAGE,"head","-c",str(MAX_SEGMENT+1),"files/meetings/"+meeting+"/"+item["filename"],timeout=20)
                require(len(data)==item["size_bytes"] and hashlib.sha256(data).hexdigest()==item["sha256"],"MEDIA_DIGEST")
                src=Path(d)/"synthetic.m4a";src.write_bytes(data)
                ms=validate_audio(src,item,*intervals[i],Path(d))
                print("PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:"+str(ms),flush=True)
                src.unlink()
        stage_pass()
        stage_begin("HISTORY")
        def history():
            tap("Meetings");tap("Open meeting: "+TITLE)
            selected=find("Finished local record",first_line=True)
            verify_history_timing(stored,selected.get("text",""))
            find("Evidence 1–4 of 4" if include_notes else "Evidence 1–2 of 2")
            # Verify original evidence labels through per-page displayed text; no playback/export.
            seen_audio=set();seen_text=set()
            for direction in (True,False):
                for _ in range(6):
                    tree=dump();require(focus()==PACKAGE,"UI_FOCUS")
                    for n in tree.iter("node"):
                        if n.get("package")!=PACKAGE:continue
                        text=n.get("text","");desc=n.get("content-desc","")
                        lines=text.splitlines()
                        if lines and lines[0].startswith("Saved local audio · "):seen_audio.add(lines[0])
                        if lines and lines[0].startswith("Saved note · "):
                            require(include_notes and len(lines)==2 and lines[1]==NOTE,"HISTORY_NOTE_SCOPE");seen_text.add("note")
                        if lines and lines[0].startswith("Marked moment · "):
                            require(include_notes and len(lines)==2 and lines[1]=="Important moment","HISTORY_HIGHLIGHT_SCOPE");seen_text.add("highlight")
                        if desc.startswith("Listen to local audio, Saved local audio, "):seen_audio.add("control:"+desc)
                    if len([x for x in seen_audio if x.startswith("control:")])==2 and seen_text==({"note","highlight"} if include_notes else set()):break
                    if not scroll(tree,direction):break
            require(len([x for x in seen_audio if x.startswith("control:")])==2 and seen_text==({"note","highlight"} if include_notes else set()),"HISTORY_EVIDENCE")
            find("Send to agent",enabled="false")
        history();stage_pass()
        stage_begin("REOPEN")
        sh("am","force-stop",PACKAGE,timeout=5);wait_op(False)
        sh("am","start","-W","-n",PACKAGE+"/.MainActivity",timeout=20);history()
        require(manifest(meeting)==stored,"HISTORY_JOURNAL_CHANGED");assert_offline();stage_pass()
        if animation is not None:
            for name,digest in animation.finish():print("PRODUCT_CAPTURE_ANIMATION_IMAGE:"+name+":"+digest,flush=True)
        stage_begin("COMPLETE");journey_complete=True;return 0
    except Hold as exc:
        command_diagnostics(False);emit(stage,"HOLD")
        code=str(exc);print("PRODUCT_CAPTURE_HOLD:"+stage+":"+(code if re.fullmatch(r"[A-Z_]+",code) else "CONTRACT_HOLD"),flush=True)
        return 1
    except (KeyError,ValueError,UnicodeError,ET.ParseError,OSError,subprocess.SubprocessError,TypeError,ImportError):
        command_diagnostics(False);emit(stage,"HOLD");print("PRODUCT_CAPTURE_HOLD:"+stage+":CONTRACT_HOLD",flush=True)
        return 1
    finally:
        if installed:
            # Only the exact newly-installed synthetic package; never resume or
            # bypass visible recording activation. Wrapper must destroy emulator
            # on any HOLD, and not run another capture route if release unknown.
            clean=False
            try:
                sh("am","force-stop",PACKAGE,timeout=5)
                if op() is False:
                    time.sleep(1);clean=op() is False and not notification_present(sh("cmd","notification","list",timeout=5))
                    if clean:assert_offline()
            except Hold as exc:
                # Cleanup boundary errors must remain visible as a fixed enum,
                # never the underlying kernel/tool exception or raw metadata.
                from product_settings_smoke import HOST_BOUNDARY_CODES
                code=str(exc)
                if code in {"HOST_BOUNDARY_"+x for x in HOST_BOUNDARY_CODES}:
                    print("PRODUCT_CAPTURE_HOLD:COMPLETE:"+code,flush=True)
                clean=False
            except Exception:clean=False
            print("PRODUCT_CAPTURE_CLEANUP:"+("INACTIVE" if clean else "UNKNOWN"),flush=True)
            if not clean:
                if journey_complete:emit("COMPLETE","HOLD")
                return 1
            if journey_complete:emit("COMPLETE","PASS")

if __name__=="__main__":raise SystemExit(main())
