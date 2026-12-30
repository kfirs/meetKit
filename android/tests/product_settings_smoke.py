#!/usr/bin/env python3
"""Actual product no-mic smoke: exact APK, fresh externally isolated emulator.
Never installs, grants permissions, checks capture consent, authorizes upload,
launches camera or accesses real data. No recording qualification is implied.
"""
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
from contextlib import contextmanager
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = "com.inpersonmeetkit.app"
LABEL = "MeetMeKit"
FIXTURE_ORIGIN = "https://fixture.invalid"
FIXTURE_ID = "9f564a10-46bc-4cde-8ce1-004aa0000001"
BOUNDS = re.compile(r"^\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]$")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


MEDIA_STEPS=("IMPORT","DIRECTORY","MANIFEST","MANIFEST_SCOPE","EXACT_FILES","LOCAL_BYTES","SHELL_V2","CREATE_DIR","COPY_AUDIO","COPY_PHOTO6","COPY_PHOTO8","COPY_MANIFEST","READ_AUDIO","READ_PHOTO6","READ_PHOTO8","READ_MANIFEST","LIST_REFRESH","MEDIA_RANGE","PLAY_PROGRESS","PAUSED_STABLE","PHOTO6_PROOF","PHOTO8_PROOF","PHOTO6_RETURN","PHOTO8_RETURN")
MEDIA_ERRORS=("PREDICATE","COMMAND","READ","PARSE","IMPORT","CONTRACT","SHELL_V2_UNAVAILABLE","PATH_SCOPE","WRITE_RECEIPT","READ_STDERR","SIZE_FORMAT","SIZE_MISMATCH","HASH_FORMAT","HASH_MISMATCH","BYTE_MISMATCH")

class MediaTransferHold(Exception):pass

def media_error(exc):
    if isinstance(exc,MediaTransferHold):return str(exc) if str(exc) in MEDIA_ERRORS else "CONTRACT"
    if isinstance(exc,ImportError):return "IMPORT"
    if isinstance(exc,subprocess.SubprocessError):return "COMMAND"
    if isinstance(exc,OSError):return "READ"
    if isinstance(exc,(ValueError,ET.ParseError,UnicodeError)):return "PARSE"
    if isinstance(exc,AssertionError):return "PREDICATE"
    return "CONTRACT"

@contextmanager
def media_step(step):
    require(step in MEDIA_STEPS,"Media stage scope")
    print("PRODUCT_UI_MEDIA_STEP:"+step+":BEGIN",flush=True)
    try:yield
    except Exception as exc:
        print("PRODUCT_UI_MEDIA_STEP_HOLD:"+step+":"+media_error(exc),flush=True);raise
    else:print("PRODUCT_UI_MEDIA_STEP:"+step+":PASS",flush=True)

def verify_local_fixture(media,meeting_id,title,audio_id,photo6_id,photo8_id):
    """Load exact bounded synthetic bytes before any history actions; no guest writes."""
    with media_step("DIRECTORY"):
        require(media.name=="media-fixture" and media.is_dir() and not media.is_symlink(),"Synthetic fixture directory")
    manifest_file=media/"meeting.json"
    with media_step("MANIFEST"):
        require(manifest_file.is_file() and not manifest_file.is_symlink() and 0<manifest_file.stat().st_size<=8192,"Synthetic fixture manifest")
        with manifest_file.open("rb") as stream:raw=stream.read(8193)
        require(0<len(raw)<=8192,"Synthetic fixture manifest bounds")
        manifest=json.loads(raw)
    with media_step("MANIFEST_SCOPE"):
        require(isinstance(manifest,dict) and manifest.get("meeting_id")==meeting_id and manifest.get("title")==title and manifest.get("state")=="finished" and manifest.get("consent") is True and manifest.get("automatic_upload") is False and manifest.get("endpoint")==manifest.get("token_key")=="" and manifest.get("delivery")=="local","Synthetic fixture scope")
    exact={audio_id+".m4a":("AUDIO",audio_id,"audio","audio/mp4"),photo6_id+".jpg":("PHOTO6",photo6_id,"photo","image/jpeg"),photo8_id+".jpg":("PHOTO8",photo8_id,"photo","image/jpeg")}
    with media_step("EXACT_FILES"):
        items=manifest.get("items")
        require(isinstance(items,list) and len(items)==3 and all(isinstance(i,dict) for i in items) and {i.get("filename") for i in items}==set(exact) and {x.name for x in media.iterdir()}==set(exact)|{"meeting.json"},"Synthetic fixture exact files")
    prepared=[]
    with media_step("LOCAL_BYTES"):
        for item in items:
            name=item["filename"];role,ident,kind,mime=exact[name]
            require(item.get("id")==ident and item.get("kind")==kind and item.get("mime")==mime,"Synthetic fixture item type")
            src=media/name;require(src.is_file() and not src.is_symlink() and 0<src.stat().st_size<=2*1024*1024,"Synthetic fixture file scope")
            with src.open("rb") as stream:data=stream.read(2*1024*1024+1)
            digest=hashlib.sha256(data).hexdigest()
            require(0<len(data)<=2*1024*1024 and digest==item.get("sha256") and type(item.get("size_bytes")) is int and len(data)==item["size_bytes"],"Synthetic fixture hash")
            prepared.append((role,name,data,digest))
        prepared.append(("MANIFEST","meeting.json",raw,hashlib.sha256(raw).hexdigest()))
    return tuple(prepared)

# Exact synthetic fixture namespace and role mapping. No caller-selected paths.
MEDIA_FIXTURE_DIR="files/meetings/9f564a10-46bc-4cde-8ce1-004ab0000001"
MEDIA_FIXTURE_NAMES={"AUDIO":"9f564a10-46bc-4cde-8ce1-004ab0000002.m4a","PHOTO6":"9f564a10-46bc-4cde-8ce1-004ab0000003.jpg","PHOTO8":"9f564a10-46bc-4cde-8ce1-004ab0000004.jpg","MANIFEST":"meeting.json"}

def transfer_need(value,reason):
    if not value:raise MediaTransferHold(reason)

def media_adb(serial,*args,data=b"",runner=subprocess.run):
    transfer_need(serial=="emulator-5554","PATH_SCOPE")
    result=runner(["adb","-s",serial,*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=15)
    transfer_need(not result.stderr,"READ_STDERR")
    return result.stdout

def shell_v2_required(serial,runner=subprocess.run):
    # ADB shell -T disables PTY; shell_v2 retains remote exit status.
    # Legacy exec-in does not establish the same remote command completion.
    out=media_adb(serial,"features",runner=runner)
    # ADB client prints one common feature name per line (not the
    # comma-separated transport handshake string).
    lines=out.splitlines()
    transfer_need(len(out)<=4096 and all(re.fullmatch(rb"[a-zA-Z0-9_]+",x) for x in lines) and lines.count(b"shell_v2")==1,"SHELL_V2_UNAVAILABLE")

def fixture_target(role,name,data,digest):
    transfer_need(MEDIA_FIXTURE_NAMES.get(role)==name and type(data) is bytes and 0<len(data)<= (8192 if role=="MANIFEST" else 2*1024*1024) and hashlib.sha256(data).hexdigest()==digest,"PATH_SCOPE")
    return MEDIA_FIXTURE_DIR+"/"+name

def copy_fixture(serial,role,name,data,digest,runner=subprocess.run):
    target=fixture_target(role,name,data,digest)
    # One new private file, exact path, shell noclobber. No retries.
    out=media_adb(serial,"shell","-T",f"run-as {PACKAGE} sh -c 'umask 077; set -C; cat > {target}'",data=data,runner=runner)
    transfer_need(out==b"","WRITE_RECEIPT")

def readback_fixture(serial,role,name,data,digest,runner=subprocess.run):
    target=fixture_target(role,name,data,digest)
    size=media_adb(serial,"shell","-T","run-as",PACKAGE,"stat","-c","%s",target,runner=runner).strip()
    transfer_need(re.fullmatch(rb"[0-9]{1,7}",size) is not None,"SIZE_FORMAT")
    transfer_need(int(size)==len(data),"SIZE_MISMATCH")
    checksum=media_adb(serial,"shell","-T","run-as",PACKAGE,"sha256sum",target,runner=runner).strip()
    match=re.fullmatch(rb"([0-9a-f]{64}) +"+re.escape(target.encode()),checksum)
    transfer_need(match is not None,"HASH_FORMAT")
    transfer_need(match[1].decode()==digest,"HASH_MISMATCH")
    # Read no more than expected+1 bytes, exact compare catches any
    # shell/transport transformations despite matching on-device receipt.
    received=media_adb(serial,"shell","-T","run-as",PACKAGE,"head","-c",str(len(data)+1),target,runner=runner)
    transfer_need(received==data,"BYTE_MISMATCH")

def visual_fixture_target(folder,name,data):
    # Exact synthetic scope only, no caller-supplied directory or filename.
    transfer_need(folder=="files/meetings/"+FIXTURE_ID and name in {"9f564a10-46bc-4cde-8ce1-004aa0000013.jpg","meeting.json"} and type(data) is bytes and 0<len(data)<16384,"PATH_SCOPE")
    return folder+"/"+name

def visual_fixture_write(serial,folder,name,data,scope,runner=subprocess.run):
    target=visual_fixture_target(folder,name,data)
    scope()
    for check in (("!","-e",target),("!","-L",target)):
        transfer_need(media_adb(serial,"shell","-T","run-as",PACKAGE,"test",*check,runner=runner)==b"","PATH_SCOPE")
    out=media_adb(serial,"shell","-T",f"run-as {PACKAGE} sh -c 'umask 077; set -C; cat > {target}'",data=data,runner=runner)
    transfer_need(out==b"","WRITE_RECEIPT")
    scope()

def visual_fixture_read(serial,folder,name,data,scope,runner=subprocess.run,sleep=time.sleep):
    from product_visual_evidence import exact_fixture_read
    target=visual_fixture_target(folder,name,data)
    def checked_scope():
        scope()
        for check in (("-f",target),("!","-L",target)):
            transfer_need(media_adb(serial,"shell","-T","run-as",PACKAGE,"test",*check,runner=runner)==b"","PATH_SCOPE")
        size=media_adb(serial,"shell","-T","run-as",PACKAGE,"stat","-c","%s",target,runner=runner).strip()
        transfer_need(re.fullmatch(rb"[0-9]{1,5}",size) is not None and int(size)==len(data),"SIZE_MISMATCH")
        checksum=media_adb(serial,"shell","-T","run-as",PACKAGE,"sha256sum",target,runner=runner).strip()
        transfer_need(re.fullmatch(rb"([0-9a-f]{64}) +"+re.escape(target.encode()),checksum) is not None and checksum.split()[0].decode()==hashlib.sha256(data).hexdigest(),"HASH_MISMATCH")
    # Only an error-free remote shell_v2 read with exact surrounding
    # size/hash/regular-file receipts may qualify as a strict prefix.
    return exact_fixture_read(data,lambda:media_adb(serial,"shell","-T","run-as",PACKAGE,"head","-c",str(len(data)+1),target,runner=runner),checked_scope,sleep=sleep)

def last_number(output, label):
    values = re.findall(rf"{label}:\s*(\d+)", output)
    if not values:
        raise ValueError("Missing " + label)
    return int(values[-1])


def viewport(size, density, scale):
    sizes = re.findall(r"(\d+)x(\d+)", size)
    if not sizes:
        raise ValueError("Missing display size")
    width, height = map(int, sizes[-1])
    dpi = last_number(density, r"(?:Physical|Override) density")
    font = float(scale.strip()) if scale.strip() != "null" else 1.0
    if not all(v > 0 for v in (width, height, dpi, font)):
        raise ValueError("Invalid viewport")
    return width, height, dpi, font


def check_profile(profile, width, height, dpi, font, rtl):
    dp = width * 160 / dpi
    require(height >= width, "Portrait profile required")
    if profile == "phone":
        require(360 <= dp <= 440 and 0.9 <= font <= 1.2 and not rtl, "Expected standard phone profile")
    else:
        require(300 <= dp <= 360 and 1.5 <= font <= 2.1, "Expected narrow large-text profile")
        require(rtl == (profile == "rtl-large"), "RTL profile mismatch")
    return dp


def rect(node):
    match = BOUNDS.fullmatch(node.get("bounds", ""))
    return tuple(map(int, match.groups())) if match else None


def visible_rect(node, width, height, min_height=1):
    b = rect(node)
    if b is None:
        return None
    x1,y1,x2,y2=b
    return b if 0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height and y2-y1 >= min_height and x2-x1 >= min_height else None


PHOTO_CLOSE_CODES=frozenset({"READY","ID_MISSING","ID_AMBIGUOUS","CLASS","LABEL_CASE","LABEL_OTHER","HIDDEN","DISABLED","NOT_CLICKABLE","BOUNDS","UNDERSIZED","OCCLUDED","OVERLAY"})
def photo_close_evidence(tree,width,height,dpi,safe):
    """Read-only finite modal diagnosis; never emits label or geometry."""
    if any(n.get("package","").endswith("permissioncontroller") for n in tree.iter("node")):return "OVERLAY"
    nodes=[n for n in tree.iter("node") if n.get("package")==PACKAGE and n.get("resource-id")==PACKAGE+":id/photo_close"]
    if len(nodes)!=1:return "ID_MISSING" if not nodes else "ID_AMBIGUOUS"
    n=nodes[0]
    if n.get("class")!="android.widget.Button":return "CLASS"
    label=n.get("text","")
    if label!="Close":return "LABEL_CASE" if label.casefold()=="close" else "LABEL_OTHER"
    if n.get("visible-to-user")=="false":return "HIDDEN"
    if n.get("enabled")!="true":return "DISABLED"
    if n.get("clickable")!="true":return "NOT_CLICKABLE"
    b=visible_rect(n,width,height)
    if b is None:return "BOUNDS"
    minimum=round(dpi*48/160)
    if min(b[2]-b[0],b[3]-b[1])<minimum:return "UNDERSIZED"
    if not(safe[0]<=b[0]<b[2]<=safe[2] and safe[1]<=b[1]<b[3]<=safe[3]):return "OCCLUDED"
    return "READY"


PHOTO_RETURN_CODES=frozenset({"MODAL_PRESENT","OVERLAY","WRONG_HEADING","AMBIGUOUS","ROW_VISIBLE","HEADER_BACK_VISIBLE","DETAIL_NOT_VISIBLE"})
def photo_return_evidence(tree,row_desc,title,width,height):
    """Affirmative same selected synthetic detail after native Close.
    Scroll can legitimately leave the heading and Back above the viewport.
    Modal absence alone or generic Back presence never qualifies.
    """
    if any(n.get("package","").endswith("permissioncontroller") for n in tree.iter("node")):return "OVERLAY"
    own=[n for n in tree.iter("node") if n.get("package")==PACKAGE]
    def byid(rid):return [n for n in own if n.get("resource-id")==PACKAGE+":id/"+rid]
    if byid("photo_image") or byid("photo_close"):return "MODAL_PRESENT"
    def visible(n):return n.get("visible-to-user")!="false" and visible_rect(n,width,height) is not None
    headings=[n for n in byid("history_selected_heading") if visible(n)]
    if len(headings)>1:return "AMBIGUOUS"
    if headings and headings[0].get("text")!=title:return "WRONG_HEADING"
    rows=[n for n in byid("photo_view") if n.get("content-desc")==row_desc]
    backs=[n for n in byid("history_back") if n.get("text")=="Back to previous meetings"]
    if len(rows)>1 or len(backs)>1:return "AMBIGUOUS"
    if len(rows)==1 and visible(rows[0]) and rows[0].get("enabled")=="true" and rows[0].get("clickable")=="true":return "ROW_VISIBLE"
    if len(headings)==1 and len(backs)==1 and visible(backs[0]) and backs[0].get("enabled")=="true" and backs[0].get("clickable")=="true":return "HEADER_BACK_VISIBLE"
    return "DETAIL_NOT_VISIBLE"


def find_control(root, text, width, height, match="exact", action=False, min_height=1):
    parents = {c:p for p in root.iter() for c in p}
    results = {}
    for node in root.iter("node"):
        if node.get("package") != PACKAGE or node.get("visible-to-user")=="false":
            continue
        values=(node.get("text",""),node.get("content-desc",""))
        matches = any(v==text if match=="exact" else v.endswith(text) if match=="suffix" else " ".join(v.split())==" ".join(text.split()) if match=="normalized" else text in v for v in values)
        if not matches:
            continue
        if action:
            target=node
            while target is not None and target.get("clickable")!="true":
                target=parents.get(target)
            if target is None or target.get("package")!=PACKAGE or target.get("enabled")!="true" or node.get("enabled")!="true":
                continue
            # Tap the matched child, never center an entire clickable dropdown
            # list ancestor. Require the actual visible target itself to fit.
            ancestor=visible_rect(target,width,height,min_height)
            matched=visible_rect(node,width,height,min_height)
            if ancestor is None or matched is None or not (ancestor[0]<=matched[0]<matched[2]<=ancestor[2] and ancestor[1]<=matched[1]<matched[3]<=ancestor[3]):
                continue
        b=visible_rect(node,width,height,min_height if action else 1)
        if b is not None:
            results[b]=node
    if len(results)>1:
        raise AssertionError("Ambiguous visible control: "+text)
    return next(iter(results.values()),None)



UI_STAGES=('PREFLIGHT','LAUNCH','INITIAL_CAPTURE','UNCONSENTED_START','HISTORY_EMPTY','FIXTURE','HISTORY_DETAIL','SETTINGS_AGENT','SETTINGS_LANGUAGE','PREFERENCE_SAVE','REOPEN','SERVER_ORIGIN','SERVER_TOKEN','SERVER_SAVE','FINAL','CLEANUP')
EDITABLE_FIELDS={'Add agent display name':'AGENT_NAME','HTTPS server origin (optional)':'SERVER_ORIGIN','Writer token (never displayed or sent except to this server)':'SERVER_TOKEN'}


def emit_ui_stage(stage,status):
    require(stage in UI_STAGES and status in {'BEGIN','PASS','HOLD'},"Invalid stage marker")
    print('PRODUCT_UI_STAGE:'+stage+':'+status,flush=True)


def exact_editable(tree,label,width,height,dpi,min_dp=32):
    """Functional native input target only, not a 48dp action qualification."""
    require(label in EDITABLE_FIELDS,"Unknown editable field")
    found=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.EditText' and n.get('visible-to-user')!='false' and label in {n.get('text',''),n.get('content-desc','')}]
    require(len(found)<=1,"Ambiguous editable field")
    if not found:return None
    node=found[0]
    if node.get('enabled')!='true' or node.get('clickable')!='true' or node.get('focusable')!='true':return None
    return node if visible_rect(node,width,height,max(1,round(dpi*min_dp/160))) is not None else None


def verify_editable_focus(tree,label,expected,width,height,dpi,min_dp=32,focused_required=True):
    node=exact_editable(tree,label,width,height,dpi,min_dp)
    require(node is not None and (not focused_required or node.get('focused')=='true'),"Editable focus unconfirmed")
    focused=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.EditText' and n.get('focused')=='true']
    require((len(focused)==1 and focused[0] is node) if focused_required else (not focused or (len(focused)==1 and focused[0] is node)),"Ambiguous editable focus")
    text=node.get('text','')
    if label=='Writer token (never displayed or sent except to this server)':
        require(node.get('password')=='true',"Password field not protected")
        if expected is None:require(text in {'',label},"Unexpected existing token")
        else:require(len(text)==len(expected) and all(c in {'•','●','*'} for c in text),"Masked synthetic token readback unconfirmed")
    else:require(text in {'',label} if expected is None else text==expected,"Editable value unconfirmed")
    return True



# Separate touch geometry from read-only focus evidence. The target must be
# fully inside the app's visible scroll region and at least 48dp before tap.
def editable_action_target(tree,label,width,height,dpi):
    node=exact_editable(tree,label,width,height,dpi,48)
    region=scroll_region(tree,width,height,dpi)
    if node is None or region is None:return None
    x1,y1,x2,y2=rect(node);a,b,c,d=region
    return node if a<=x1<x2<=c and b<=y1<y2<=d else None

def editable_clip_direction(tree,label,width,height,dpi):
    # Identify only the exact field; deliberately do not accept a clipped tap.
    nodes=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.EditText' and n.get('visible-to-user')!='false' and label in {n.get('text',''),n.get('content-desc','')}]
    if len(nodes)>1:raise FieldHold('FIELD_AMBIGUOUS')
    if not nodes:return None
    node=nodes[0];region=scroll_region(tree,width,height,dpi);bound=rect(node)
    if region is None or bound is None:raise FieldHold('TARGET_SCROLL_REGION')
    if any(node.get(k)!='true' for k in ('enabled','clickable','focusable')):raise FieldHold('TARGET_48DP')
    a,b,c,d=region;x1,y1,x2,y2=bound;minimum=round(dpi*48/160)
    if not (a<=x1<x2<=c and x2-x1>=minimum and y1<y2 and y1<d and y2>b):raise FieldHold('TARGET_48DP')
    if y1<=b and y2<d:return 'down'
    if y2>=d and y1>b:return 'up'
    raise FieldHold('TARGET_INTERIOR_UNDERSIZED')

FIELD_HOLD_CODES=frozenset({'TARGET_48DP','TARGET_SCROLL_REGION','TARGET_INTERIOR_UNDERSIZED','TARGET_CLIPPED','DUMP_UNAVAILABLE','PERMISSION_OVERLAY','WINDOW_UNKNOWN','WINDOW_FOREIGN','IME_UNKNOWN','IME_RELATION','FIELD_AMBIGUOUS','FIELD_WRONG_FOCUS','FIELD_NOT_PROTECTED','FIELD_EXISTING_VALUE','FIELD_NO_VISIBLE','FIELD_NOT_FOCUSED','FIELD_UNCONFIRMED_VALUE','FOCUS_TIMEOUT','IME_NOT_HIDDEN'})
class FieldHold(AssertionError):
    def __init__(self,code):
        require(code in FIELD_HOLD_CODES,'Unknown field HOLD code');self.code=code;super().__init__(code)

# Reuse exact reviewed capture parser; no guesses about unfamiliar keyboards.
def settings_ime_evidence(raw,field):
    require(field in EDITABLE_FIELDS,"Unknown settings editor")
    from product_capture_smoke import note_ime_evidence
    return note_ime_evidence(raw,expected_hint=field)

def settings_window_evidence(raw):
    from product_capture_smoke import note_window_evidence,KNOWN_NOTE_IMES
    top,activity=note_window_evidence(raw)
    owner=None
    if top=='IME_COMPONENT':
        matches=re.findall(r"(?m)^[ \t]*mCurrentFocus=Window\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+)/[A-Za-z0-9_.$]+\}[ \t]*$",raw)
        if len(matches)!=1 or matches[0] not in KNOWN_NOTE_IMES:return 'UNKNOWN',activity,None
        owner=matches[0]
    return top,activity,owner

OWN_SETTINGS_WINDOW=('OWN','OWN',None)

def wait_settings_own_focus(read_window,read_ime,read_tree,label,expected,width,height,dpi,*,focused_required=True,sleep=time.sleep,clock=time.monotonic):
    from product_capture_smoke import KNOWN_NOTE_IMES
    deadline=clock()+12
    reason='FOCUS_TIMEOUT'
    def check_window(window,evidence):
        top,activity,component=window;state,owner=evidence
        if activity!='OWN' or top not in {'OWN','IME_WINDOW','IME_COMPONENT'}:
            raise FieldHold('WINDOW_UNKNOWN' if top in {'UNKNOWN','NONE','OTHER_WINDOW'} or activity in {'UNKNOWN','NONE'} else 'WINDOW_FOREIGN')
        if state not in {'HIDDEN','OWN_SHOWN'}:raise FieldHold('IME_UNKNOWN')
        if state=='OWN_SHOWN' and owner not in KNOWN_NOTE_IMES:raise FieldHold('IME_RELATION')
        if top!='OWN':
            if state!='OWN_SHOWN' or (top=='IME_COMPONENT' and owner!=component):raise FieldHold('IME_RELATION')
            return False # owned visible IME permits waiting only, not hierarchy or input
        if window!=OWN_SETTINGS_WINDOW:raise FieldHold('WINDOW_UNKNOWN')
        return True
    for attempt in range(5):
        if clock()>=deadline:raise FieldHold(reason)
        window=read_window();evidence=read_ime()
        if not check_window(window,evidence):reason='FOCUS_TIMEOUT'
        else:
            try:tree=read_tree()
            except (OSError,subprocess.SubprocessError,UnicodeError,ET.ParseError):reason='DUMP_UNAVAILABLE'
            else:
                if any(n.get('package','').endswith('permissioncontroller') for n in tree.iter('node')):raise FieldHold('PERMISSION_OVERLAY')
                current=read_window();evidence2=read_ime()
                if not check_window(current,evidence2) or evidence!=evidence2:reason='FOCUS_TIMEOUT'
                else:
                    candidates=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.EditText' and n.get('visible-to-user')!='false' and label in {n.get('text',''),n.get('content-desc','')}]
                    focused=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.EditText' and n.get('focused')=='true']
                    if len(candidates)>1 or len(focused)>1:raise FieldHold('FIELD_AMBIGUOUS')
                    if focused and label not in {focused[0].get('text',''),focused[0].get('content-desc','')}:raise FieldHold('FIELD_WRONG_FOCUS')
                    if label.startswith('Writer token') and candidates and candidates[0].get('password')!='true':raise FieldHold('FIELD_NOT_PROTECTED')
                    # Only a read with same positively verified app-owned shown
                    # keyboard on both sides can use nonzero clipped geometry.
                    min_dp=0 if evidence[0]=='OWN_SHOWN' else 32
                    node=exact_editable(tree,label,width,height,dpi,min_dp)
                    if node is None:reason='FIELD_NO_VISIBLE'
                    elif focused_required and node.get('focused')!='true':reason='FIELD_NOT_FOCUSED'
                    elif expected is None and node.get('text','') not in {'',label}:raise FieldHold('FIELD_EXISTING_VALUE')
                    else:
                        try:verify_editable_focus(tree,label,expected,width,height,dpi,min_dp,focused_required)
                        except AssertionError:reason='FIELD_UNCONFIRMED_VALUE'
                        else:
                            if clock()>=deadline:raise FieldHold('FOCUS_TIMEOUT')
                            return True
        if attempt<4 and clock()<deadline:sleep(.3)
    raise FieldHold(reason)

# Native product Spinner uses simple_spinner_dropdown_item (CheckedTextView)
# with 48dp rows. AOSP PopupWindow names its focused window PopupWindow:<hex>.
# WindowState identifies the actual owner UID and package in its own block.
SPINNER_FIXTURES={"Preferred agent":"FixtureAgent","Preferred transcript language":"Hebrew"}
SPINNER_REASON={'Preferred agent':'AGENT','Preferred transcript language':'LANGUAGE'}
POPUP_CODES=frozenset({'WINDOW_UNKNOWN','WINDOW_FOREIGN','OWNER_MISMATCH','PERMISSION_OVERLAY','ROW_AMBIGUOUS','ROW_NOT_VISIBLE','ROW_CHANGED','READBACK_UNCONFIRMED','TIMEOUT'})
class PopupHold(AssertionError):
    def __init__(self,code):
        require(code in POPUP_CODES,'Unknown popup HOLD code');self.code=code;super().__init__(code)

def spinner_window_evidence(raw,uid):
    from product_capture_smoke import note_window_evidence
    top,activity=note_window_evidence(raw)
    if activity!='OWN':raise PopupHold('WINDOW_FOREIGN' if activity=='FOREIGN' else 'WINDOW_UNKNOWN')
    if top=='OWN':return ('ACTIVITY',None)
    if top!='OTHER_WINDOW':raise PopupHold('WINDOW_FOREIGN' if top in {'FOREIGN','CONTROLLER','IME_WINDOW','IME_COMPONENT'} else 'WINDOW_UNKNOWN')
    current=re.findall(r'(?m)^[ \t]*mCurrentFocus=(Window\{[0-9a-fA-F]+ u0 PopupWindow:[0-9a-fA-F]+\})[ \t]*$',raw)
    if len(current)!=1:raise PopupHold('WINDOW_FOREIGN' if top in {'FOREIGN','CONTROLLER','IME_WINDOW','IME_COMPONENT'} else 'WINDOW_UNKNOWN')
    # Same WindowState identity/title, not a previous or another window's UID.
    sections=list(re.finditer(r'(?m)^[ \t]*Window #\d+ (Window\{[^{}\r\n]+\}):[ \t]*$',raw))
    matches=[i for i,m in enumerate(sections) if m[1]==current[0]]
    if len(matches)!=1:raise PopupHold('OWNER_MISMATCH')
    i=matches[0];body=raw[sections[i].end():sections[i+1].start() if i+1<len(sections) else len(raw)]
    owners=re.findall(r'(?m)^[ \t]*mOwnerUid=(\d+) showForAllUsers=(true|false) package=([A-Za-z0-9_.]+) appop=[A-Z0-9_]+[ \t]*$',body)
    if owners!=[(str(uid),'false',PACKAGE)]:raise PopupHold('OWNER_MISMATCH')
    return ('POPUP',current[0])

def popup_spinner_row(tree,field,width,height,dpi):
    require(field in SPINNER_FIXTURES,'Unknown fixture spinner')
    if any(n.get('package','').endswith('permissioncontroller') for n in tree.iter('node')):raise PopupHold('PERMISSION_OVERLAY')
    parents={c:p for p in tree.iter() for c in p};minimum=round(dpi*48/160)
    rows=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.CheckedTextView' and n.get('resource-id')=='android:id/text1' and n.get('text')==SPINNER_FIXTURES[field] and n.get('visible-to-user')!='false']
    if len(rows)>1:raise PopupHold('ROW_AMBIGUOUS')
    if not rows:return None
    row=rows[0];parent=parents.get(row)
    while parent is not None and parent.get('class')!='android.widget.ListView':
        if parent.get('package')!=PACKAGE:return None
        parent=parents.get(parent)
    if parent is None or parent.get('package')!=PACKAGE or parent.get('enabled')!='true' or row.get('enabled')!='true':return None
    if row.get('clickable')!='true' and parent.get('clickable')!='true':return None
    bound=visible_rect(row,width,height,minimum);region=visible_rect(parent,width,height,minimum)
    if not bound or not region:return None
    x1,y1,x2,y2=bound;a,b,c,d=region
    return bound if a<=x1<x2<=c and b<=y1<y2<=d else None

def selected_spinner_value(tree,field,width,height,dpi):
    if any(n.get('package','').endswith('permissioncontroller') for n in tree.iter('node')):raise PopupHold('PERMISSION_OVERLAY')
    nodes=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.Spinner' and n.get('content-desc')==field and n.get('enabled')=='true' and n.get('visible-to-user')!='false' and visible_rect(n,width,height,1)]
    if len(nodes)>1:raise PopupHold('ROW_AMBIGUOUS')
    return len(nodes)==1 and any(n.get('package')==PACKAGE and n.get('text')==SPINNER_FIXTURES[field] and n.get('visible-to-user')!='false' and visible_rect(n,width,height,1) for n in nodes[0].iter('node'))

def select_owned_spinner(read_window,read_tree,tap_once,field,width,height,dpi,*,clock=time.monotonic,sleep=time.sleep):
    require(field in SPINNER_FIXTURES,'Unknown fixture spinner')
    deadline=clock()+15;previous=None;reason='ROW_NOT_VISIBLE';selected=False
    for _ in range(6):
        if clock()>=deadline:break
        window=read_window()
        if window[0]=='ACTIVITY':previous=None
        else:
            tree=read_tree();current=read_window()
            if current!=window:previous=None;reason='ROW_CHANGED'
            else:
                bound=popup_spinner_row(tree,field,width,height,dpi)
                if bound is None:previous=None;reason='ROW_NOT_VISIBLE'
                elif previous==(window,bound):
                    if read_window()!=window:raise PopupHold('ROW_CHANGED')
                    if clock()>=deadline:raise PopupHold('TIMEOUT')
                    tap_once((bound[0]+bound[2])//2,(bound[1]+bound[3])//2)
                    selected=True
                    break # never repeat selection
                else:previous=(window,bound);reason='ROW_CHANGED'
        sleep(.3)
    else:raise PopupHold(reason)
    if not selected:raise PopupHold(reason)
    # No post-selection gestures; confirm the popup closed and exact spinner
    # contains its newly selected fixture value in the own Activity.
    deadline=clock()+12
    for _ in range(5):
        if clock()>=deadline:break
        if read_window()[0]=='ACTIVITY':
            tree=read_tree()
            if read_window()[0]=='ACTIVITY' and selected_spinner_value(tree,field,width,height,dpi):return
        sleep(.3)
    raise PopupHold('READBACK_UNCONFIRMED')

SETTINGS_DETAILS=('OPEN','AGENT_UNCONNECTED','AGENT_ADD','AGENT_SPINNER','AGENT_SELECT','LANGUAGE_SPINNER','LANGUAGE_SELECT','LANGUAGE_DISCLAIMER','PREFERENCE_SAVE','PREFERENCE_CONFIRM','PREFERENCE_READBACK','REOPEN_READBACK','SERVER_OPEN','SERVER_SAVE','SERVER_CONFIRM','SERVER_READBACK')
FIELD_STEPS=('TAP','FOCUS','INPUT','READBACK','IME_DISMISS')

@contextmanager
def settings_detail_step(step):
    require(step in SETTINGS_DETAILS,'Unknown settings detail')
    print('PRODUCT_UI_SETTINGS:'+step+':BEGIN',flush=True)
    try:yield
    except PopupHold as exc:
        print('PRODUCT_UI_POPUP_HOLD:'+step+':'+exc.code,flush=True)
        print('PRODUCT_UI_SETTINGS:'+step+':HOLD',flush=True);raise
    except Exception:
        print('PRODUCT_UI_SETTINGS:'+step+':HOLD',flush=True);raise
    else:print('PRODUCT_UI_SETTINGS:'+step+':PASS',flush=True)

@contextmanager
def field_step(field,step):
    require(field in EDITABLE_FIELDS and step in FIELD_STEPS,'Unknown field detail')
    prefix='PRODUCT_UI_FIELD:'+EDITABLE_FIELDS[field]+':'+step+':'
    print(prefix+'BEGIN',flush=True)
    try:yield
    except FieldHold as exc:
        print('PRODUCT_UI_FIELD_HOLD:'+EDITABLE_FIELDS[field]+':'+exc.code,flush=True)
        print(prefix+'HOLD',flush=True);raise
    except Exception:
        print(prefix+'HOLD',flush=True);raise
    else:print(prefix+'PASS',flush=True)


def focus_package(raw):
    lines=re.findall(r'(?m)^\s*mCurrentFocus=([^\n]+)',raw)
    if len(lines)!=1:return None
    match=re.fullmatch(r'Window\{[0-9a-fA-F]+ u[0-9]+ ([A-Za-z0-9_.]+)/[A-Za-z0-9_.$]+\}',lines[0].strip())
    return match[1] if match else None


def scroll_region(tree,width,height,dpi):
    nodes=[n for n in tree.iter('node') if n.get('package')==PACKAGE and n.get('class')=='android.widget.ScrollView' and n.get('scrollable')=='true' and n.get('visible-to-user')!='false']
    if len(nodes)!=1:return None
    return visible_rect(nodes[0],width,height,round(dpi*100/160))

HISTORY_DETAIL_STEPS=('OPEN','READY','PAGE_ONE','NOTE_ONE','NEXT_PAGE','NOTE_TWELVE','PREVIOUS_PAGE','REFRESH','TRANSCRIPT','AGENT_DISABLED','BACK_TAP','BACK_LIST','REOPEN_TAP','REOPEN_READY','LIST_RETURN','DETAIL_ANCHOR','DETAIL_TITLE','DETAIL_STATUS')


@contextmanager
def history_detail_step(step):
    require(step in HISTORY_DETAIL_STEPS,'Unknown history step')
    print('PRODUCT_UI_HISTORY:'+step+':BEGIN',flush=True)
    try:yield
    except Exception:
        print('PRODUCT_UI_HISTORY:'+step+':HOLD',flush=True);raise
    else:print('PRODUCT_UI_HISTORY:'+step+':PASS',flush=True)


def fixture_locale_and_timezone(config, locale, zone):
    # A fresh emulator must prove its effective en-US locale; don't invent a
    # localized expected string from observed UI text.
    require(re.search(r"(?:^|[- ])(?:en-rUS|b\+en\+US)(?:[- ]|$)",config) is not None,
            "Unsupported fixture locale")
    require(locale.strip() in {"", "en-US", "en_US"}, "Unsupported fixture locale")
    zone=zone.strip()
    require(bool(zone) and re.fullmatch(r"[A-Za-z0-9_+./-]{1,80}",zone) is not None,"Fixture timezone unavailable")
    try:ZoneInfo(zone)
    except Exception:raise AssertionError("Unsupported fixture timezone")
    return zone


def fixture_note_label(number, zone="UTC"):
    require(number in {1,12},'Unexpected note fixture index')
    item=fixture()["items"][number-1]
    require(item["kind"]=="note" and item["text"]=="Synthetic note "+str(number),"Fixture provenance mismatch")
    value=datetime.fromisoformat(item["captured_at"].replace("Z","+00:00")).astimezone(ZoneInfo(zone))
    # Deliberately independent of Android display text (fixed en-US pattern).
    months=("Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec")
    local=f"{months[value.month-1]} {value.day}, {value.year}, {value.hour%12 or 12}:{value.minute:02d} {'AM' if value.hour<12 else 'PM'}"
    return "Saved note · "+local+"\n"+item["text"]


def selected_fixture_ready(tree,width,height):
    if find_control(tree,'Selected meeting unavailable',width,height) is not None:raise AssertionError('Selected local record unavailable')
    return (find_control(tree,'Synthetic prior meeting',width,height) is not None and
            find_control(tree,'Finished local record',width,height,match='contains') is not None)



def history_list_fixture_ready(tree,width,height,dpi):
    """The same fixture title also appears in selected detail: insufficient alone."""
    return (find_control(tree,'Previous meetings',width,height) is not None and
            find_control(tree,'Open meeting: Synthetic prior meeting',width,height,action=True,min_height=round(dpi*48/160)) is not None)


PREFLIGHT_STEPS=('APK','HOST_BOUNDARY','PACKAGE_PATH','PACKAGE_SHA','LAUNCHER','FRESHNESS','PERMISSIONS','VIEWPORT')
PERMISSION_CODES=frozenset({'PERMISSION_EVIDENCE_FORMAT','PERMISSION_RECORD_INVALID','PERMISSION_NOTIFY_INVALID','PERMISSION_RECORD_AMBIGUOUS','PERMISSION_NOTIFY_AMBIGUOUS','PERMISSION_RECORD_UNEXPECTED_GRANTED','PERMISSION_NOTIFY_UNEXPECTED_GRANTED','PERMISSION_BOTH_MISSING','PERMISSION_RECORD_MISSING','PERMISSION_NOTIFY_MISSING','PERMISSION_READ_UNAVAILABLE'})


@contextmanager
def ui_preflight_step(step):
    require(step in PREFLIGHT_STEPS,'Unknown preflight step')
    print('PRODUCT_UI_PREFLIGHT:'+step+':BEGIN',flush=True)
    try:yield
    except Exception:
        print('PRODUCT_UI_PREFLIGHT:'+step+':HOLD',flush=True);raise
    else:print('PRODUCT_UI_PREFLIGHT:'+step+':PASS',flush=True)


def permissions_from_dump(output):
    # Reuse the already-reviewed capture package-manager parser. Retain
    # this adapter's string-valued public result for existing UI checks.
    from product_capture_smoke import permissions,Hold
    try:result=permissions(output)
    except Hold as exc:raise ValueError(str(exc)) from None
    return {key:str(value).lower() for key,value in result.items()}


def ui_denied_permissions(read,sleep=time.sleep):
    """Both permission booleans explicitly denied in one complete snapshot.
    Shared capture retry semantics, no mutations or absent-as-denied inference.
    """
    from product_capture_smoke import wait_permission_evidence,Hold
    def receipt():
        try:return read()
        except (OSError,subprocess.SubprocessError,UnicodeError):raise Hold('COMMAND_HOLD') from None
    try:result=wait_permission_evidence(receipt,sleep=sleep,expect_denied=True)
    except Hold as exc:
        code=str(exc)
        require(code in PERMISSION_CODES,'Unexpected permission failure')
        print('PRODUCT_UI_PERMISSION_HOLD:'+code,flush=True);raise
    return {key:str(value).lower() for key,value in result.items()}


def network_lines(output, kind):
    lines=[line.strip() for line in output.splitlines() if line.strip()]
    require(bool(lines), "Missing " + kind + " evidence")
    return lines


def loopback_network(value, version):
    try:
        network=ipaddress.ip_network(value,strict=False)
        allowed=ipaddress.ip_network("127.0.0.0/8" if version==4 else "::1/128")
        return network.version==version and network.subnet_of(allowed)
    except ValueError:
        return False


def verify_isolated_network(links, address4, address6, routes4, routes6):
    """Fail closed: only loopback is up/addressed/routable; no host-policy inference.
    Requiring explicit loopback evidence for both families rejects truncated/unsupported output.
    """
    found_lo=False;seen={}
    for line in network_lines(links,"links"):
        match=re.match(r"^([0-9]+):[ \t]+([^:\s]+):[ \t]+<([^>]*)>.*\bstate[ \t]+([A-Z_]+)(?:\s|$)",line)
        require(match is not None,"Unrecognized interface evidence")
        index=int(match[1]);name=match[2].split("@",1)[0];flags=set(match[3].split(","));state=match[4]
        require(index>0 and name not in seen and index not in seen.values(),"Duplicate or invalid interface evidence")
        seen[name]=index
        if name=="lo":
            require(match[2]=="lo" and "LOOPBACK" in flags and "UP" in flags,"Loopback interface not confirmed")
            found_lo=True
        else:
            require("UP" not in flags and "LOWER_UP" not in flags and state=="DOWN","Non-loopback interface is not down: "+name)
    require(found_lo,"Missing loopback interface evidence")

    for version,addresses,routes in ((4,address4,routes4),(6,address6,routes6)):
        found_address=False
        for line in network_lines(addresses,f"IPv{version} addresses"):
            # iproute2 v6.8 prints four spaces before the family in -o
            # mode; Android variants print one. Field boundaries, exact
            # interface identity/family and loopback-only CIDR stay required.
            match=re.fullmatch(r"([0-9]+):[ \t]+([^\s]+)[ \t]+(inet6?)[ \t]+([^\s]+)(?:[ \t]+(.*))?",line)
            require(match is not None,"Unrecognized IPv address evidence")
            index=int(match[1]);name=match[2];family=match[3];address=match[4]
            require(name in seen and seen[name]==index and family==("inet" if version==4 else "inet6"),"Interface/address family mismatch")
            require(name=="lo" and "/" in address and loopback_network(address,version),"Non-loopback or unrecognized address: "+name)
            # iproute2 v6.8 print_addrinfo emits broadcast, scope,
            # ordered flags/proto/label, then the -o backslash and lifetimes.
            # Accept only benign loopback grammar; no unknown alias/flags,
            # peer/anycast, duplicate fields or incomplete lifetime pair.
            suffix=re.fullmatch(
                r"(?:brd[ \t]+([^\s]+)[ \t]+)?scope[ \t]+host"
                r"(?:[ \t]+nodad)?(?:[ \t]+permanent)?(?:[ \t]+noprefixroute)?"
                r"(?:[ \t]+proto[ \t]+kernel_lo)?(?:[ \t]+lo)?"
                r"(?:(?:[ \t]*\\[ \t]+|[ \t]+)valid_lft[ \t]+(forever|[0-9]+sec)"
                r"[ \t]+preferred_lft[ \t]+(forever|[0-9]+sec))?",match[5] or "")
            require(suffix is not None,"Unrecognized or malformed loopback address attributes")
            broadcast=suffix[1]
            if broadcast is not None:
                require(version==4 and "/" not in broadcast and loopback_network(broadcast,4),"Non-loopback or malformed broadcast address")
            valid_lft,preferred_lft=suffix[2],suffix[3]
            if valid_lft is not None and valid_lft!="forever":
                require(preferred_lft!="forever" and int(preferred_lft[:-3])<=int(valid_lft[:-3]),"Inconsistent loopback address lifetimes")
            found_address=True
        require(found_address,f"Missing IPv{version} loopback address")
        found_route=False
        for line in network_lines(routes,f"IPv{version} routes"):
            parts=line.split()
            nonforwarding=parts[0] in ("unreachable","prohibit","blackhole","throw")
            # Even blocked routes must have no non-loopback device or next hop.
            require(not {"via","nexthop","encap","nhid"}.intersection(parts),"External/ambiguous route next hop")
            devices=[parts[i+1] for i,word in enumerate(parts[:-1]) if word=="dev"]
            require(parts.count("dev")==len(devices) and all(device=="lo" for device in devices),"Non-loopback or malformed route device")
            if nonforwarding:
                require(len(parts)>1 and (parts[1]=="default" or loopback_network(parts[1],version) or _valid_network(parts[1],version)),"Malformed blocked route")
                continue
            destination=parts[1] if parts[0] in ("local","broadcast","unicast") and len(parts)>1 else parts[0]
            require(len(devices)==1 and loopback_network(destination,version),"Usable non-loopback or unrecognized route")
            found_route=True
        require(found_route,f"Missing IPv{version} loopback route")


def _valid_network(value,version):
    try:return ipaddress.ip_network(value,strict=False).version==version
    except ValueError:return False



def classify_guest_network(links,address4,address6,routes4,routes6):
    """Describe guest networking only; caller independently proves host boundary.
    Virtual routes may be present; malformed/missing receipt is never positive.
    """
    try:
        verify_isolated_network(links,address4,address6,routes4,routes6)
    except AssertionError:
        pass
    else:
        return "GUEST_LOOPBACK_ONLY_HOST_BOUNDARY"
    seen={};indices=set()
    for line in network_lines(links,"guest links"):
        m=re.fullmatch(r"([0-9]+):[ \t]+([A-Za-z0-9_.-]+)(?:@([A-Za-z0-9_.-]+))?:[ \t]+<([A-Z_,]+)>.*\bstate[ \t]+([A-Z_]+)(?:[ \t]+.*)?",line)
        require(m is not None,"Malformed guest link receipt")
        n=int(m[1]);name=m[2];flags=m[4].split(',')
        require(n>0 and n not in indices and name not in seen and len(flags)==len(set(flags)),"Duplicate guest link")
        if name=="lo":require(m[3] is None and "LOOPBACK" in flags and "UP" in flags,"Guest loopback missing")
        seen[name]=n;indices.add(n)
    require("lo" in seen,"Guest loopback missing")
    lo_rows=[[],[],[],[],[]];lo_rows[0]=[line for line in network_lines(links,"guest links") if re.match(r"^\d+:[ \t]+lo:",line)]
    for v,addresses,routes,ai,ri in ((4,address4,routes4,1,3),(6,address6,routes6,2,4)):
        for line in network_lines(addresses,"guest addresses"):
            m=re.fullmatch(r"([0-9]+):[ \t]+([^\s]+)[ \t]+(inet6?)[ \t]+([^\s]+)[ \t]+(.*)",line)
            require(m is not None and m[2] in seen and seen[m[2]]==int(m[1]) and m[3]==("inet" if v==4 else "inet6") and '/' in m[4] and _valid_network(m[4],v),"Malformed guest address")
            if m[2]=="lo":lo_rows[ai].append(line);continue
            # Known stock Android iproute output; non-loopback address data is
            # informational and never a grant of external connectivity.
            suffix=re.fullmatch(r"(?:brd[ \t]+([^\s]+)[ \t]+)?scope[ \t]+(?:host|link|global|site)(?:[ \t]+(?:secondary|temporary|dynamic|deprecated|tentative|dadfailed|nodad|mngtmpaddr|noprefixroute|permanent))*"+r"(?:[ \t]+proto[ \t]+(?:kernel_ra|kernel_ll))?(?:[ \t]+"+re.escape(m[2])+r")?(?:(?:[ \t]*\\[ \t]+|[ \t]+)valid_lft[ \t]+(forever|[0-9]+sec)[ \t]+preferred_lft[ \t]+(forever|[0-9]+sec))?",m[5])
            require(suffix is not None,"Unknown guest address metadata")
            if suffix[1]:require(v==4 and '/' not in suffix[1] and _valid_network(suffix[1],4),"Malformed guest broadcast")
            if suffix[2] and suffix[2]!="forever":require(suffix[3]!="forever" and int(suffix[3][:-3])<=int(suffix[2][:-3]),"Malformed guest lifetime")
        for line in network_lines(routes,"guest routes"):
            parts=line.split();kind="unicast"
            if parts[0] in ("local","broadcast","unicast","multicast","unreachable","prohibit","blackhole","throw","anycast"):
                kind=parts.pop(0)
            require(bool(parts),"Missing guest route destination");target=parts.pop(0)
            require(target=="default" or _valid_network(target,v),"Malformed guest route destination")
            attrs={};flags=set()
            while parts:
                key=parts.pop(0)
                if key in {"linkdown","onlink"}:
                    require(key not in flags,"Duplicate guest route flag");flags.add(key);continue
                require(key in {"dev","via","table","proto","scope","src","metric","pref","expires","mtu","uid"} and key not in attrs and bool(parts),"Unknown guest route metadata")
                value=parts.pop(0);attrs[key]=value
                if key=="dev":require(value in seen,"Unknown guest route interface")
                elif key in {"via","src"}:require('/' not in value and _valid_network(value,v),"Malformed guest route address")
                elif key in {"metric","mtu","uid"}:require(value.isdigit(),"Malformed guest route numeric value")
                elif key=="expires":require(re.fullmatch(r"[0-9]+sec",value),"Malformed guest route expiry")
                elif key=="pref":require(value in {"low","medium","high"},"Malformed guest preference")
                else:require(re.fullmatch(r"[A-Za-z0-9_.-]+",value),"Malformed guest route attribute")
            if attrs.get("dev")=="lo" and "via" not in attrs and loopback_network(target,v):lo_rows[ri].append(line)
            else:require("dev" in attrs or kind in {"unreachable","prohibit","blackhole","throw"},"Missing guest route interface")
    verify_isolated_network(*['\n'.join(rows) for rows in lo_rows])
    return "GUEST_VIRTUAL_ROUTES_RETAINED"



GUEST_TOPOLOGY_STATES=frozenset({'GUEST_LOOPBACK_ONLY_HOST_BOUNDARY','GUEST_VIRTUAL_ROUTES_RETAINED','GUEST_TOPOLOGY_UNAVAILABLE'})


def observe_guest_topology(sh,*,failure_types=()):
    """Optional diagnostic, never host proof. No privileged fallback.
    Unprivileged shell may be forbidden to read netlink. Failed/malformed
    receipts are not relabeled loopback-only.
    """
    commands=(('ip','-o','link','show'),('ip','-o','-4','address','show'),('ip','-o','-6','address','show'),('ip','-o','-4','route','show','table','all'),('ip','-o','-6','route','show','table','all'))
    try:receipts=tuple(sh(*command) for command in commands)
    except (OSError,subprocess.SubprocessError,UnicodeError)+failure_types:return 'GUEST_TOPOLOGY_UNAVAILABLE'
    try:return classify_guest_network(*receipts)
    except AssertionError:return 'GUEST_TOPOLOGY_UNAVAILABLE'


GUEST_RADIO_STATES=frozenset({'RADIO_OFF_VERIFIED','RADIO_UNAVAILABLE','RADIO_OTHER'})


def observe_guest_radios(sh,*,failure_types=()):
    """Optional virtual guest radio diagnostic, never host egress proof."""
    names=('airplane_mode_on','wifi_on','mobile_data')
    try:values=tuple(sh('settings','get','global',name).strip() for name in names)
    except (OSError,subprocess.SubprocessError,UnicodeError)+failure_types:return 'RADIO_UNAVAILABLE'
    if any(value not in {'0','1'} for value in values):return 'RADIO_UNAVAILABLE'
    return 'RADIO_OFF_VERIFIED' if values==('1','0','0') else 'RADIO_OTHER'


def verify_ui_external_boundary(host,inventory,sh,probe):
    """Host kernel boundary and exact unprivileged guest identity mandatory.
    Repeat positive evidence after optional virtual radio/topology diagnostics.
    """
    def required():
        require(host() is True,"Host boundary not confirmed")
        require(inventory()=="List of devices attached\nemulator-5554\tdevice","Sole emulator required")
        require(sh('id','-u')=='2000',"Guest shell must be unprivileged")
        require(sh('getprop','ro.build.version.sdk')=='35' and sh('getprop','ro.kernel.qemu')=='1',"Guest identity mismatch")
    required()
    radio=observe_guest_radios(probe)
    classification=observe_guest_topology(probe)
    required()
    require(classification in GUEST_TOPOLOGY_STATES and radio in GUEST_RADIO_STATES,"Unknown diagnostic classification")
    return classification,radio

HOST_BOUNDARY_CODES=frozenset({'IDENTITY','NAMESPACE','PRIVILEGE','EXECUTABLE','ARGV','MEDIA','ENVIRONMENT','ENV_FORMAT','ENV_PATHS','ENV_AUDIO','ENV_OVERRIDE','ENV_LIBRARY','ENV_ENGINE','ADB_OVERRIDE','HOST_NETWORK'})


class HostBoundaryHold(Exception):
    def __init__(self,code):
        if code not in HOST_BOUNDARY_CODES:raise ValueError('Unknown boundary receipt')
        self.code=code
        super().__init__(code)


def _host_env(raw,pid,sdk,audio_capture):
    """Check security-relevant runtime environment, not exact engine metadata.

    The reviewed launch command uses env -i and a fresh private HOME. Android's
    pinned launcher then execv()s its SDK engine, which may add unrelated fields.
    The kernel namespace/privilege/executable checks are the egress proof.
    """
    stage='ENV_FORMAT'
    try:
        require(0<len(raw)<=65536 and raw.endswith(b'\0'),"Environment length")
        values={}
        for field in raw[:-1].split(b'\0'):
            k,sep,v=field.partition(b'=');key=k.decode('ascii')
            require(sep==b'=' and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',key) and key not in values,"Malformed/duplicate environment key")
            values[key]=v
        def exact(key,value):
            require(values.get(key)==str(value).encode(),"Essential environment mismatch")
        stage='ENV_PATHS'
        exact('HOME',sdk.parent/'home');exact('ANDROID_USER_HOME',sdk.parent/'home')
        exact('ANDROID_HOME',sdk);exact('ANDROID_SDK_ROOT',sdk)
        exact('ANDROID_AVD_HOME',sdk.parent/'avd');exact('TMPDIR',sdk.parent/'tmp')
        stage='ENV_AUDIO'
        exact('QEMU_AUDIO_DRV','none')
        exact('PULSE_SERVER','unix:/nonexistent-meetkit-ci-audio' if audio_capture else 'unix:/nonexistent-meetmekit-ui-audio')
        # Preserve both runner launch PATH recipes; any extra executable path
        # must be inside the same pinned SDK. Empty/relative entries are unsafe.
        stage='ENV_PATHS'
        paths=values.get('PATH',b'').decode('utf-8').split(':')
        require(str(sdk/'platform-tools') in paths,"SDK tools path missing")
        for entry in paths:
            path=Path(entry);require(path.is_absolute() and (entry in {'/usr/local/bin','/usr/bin','/bin'} or path.resolve().is_relative_to(sdk)),"Unsafe PATH entry")
        stage='ENV_ENGINE'
        if 'ANDROID_EMULATOR_WRAPPER_PID' in values:exact('ANDROID_EMULATOR_WRAPPER_PID',pid)
        if 'ANDROID_EMULATOR_LAUNCHER_DIR' in values:exact('ANDROID_EMULATOR_LAUNCHER_DIR',sdk/'emulator')
        # No environment-based alternate ADB service, dynamic loader/injection,
        # language startup or external plugin/driver location is accepted.
        stage='ENV_OVERRIDE'
        deny={'ADB_SERVER_SOCKET','ANDROID_ADB_SERVER_ADDRESS','ANDROID_ADB_SERVER_PORT','ADB_SERVER_HOST','ADB_SERVER_PORT','LD_PRELOAD','LD_AUDIT','LD_ORIGIN_PATH','GCONV_PATH','BASH_ENV','ENV','PYTHONPATH','PYTHONHOME','RUBYLIB','PERL5LIB'}
        require(not any(values.get(key) for key in deny),"Forbidden environment override")
        stage='ENV_LIBRARY'
        for key in ('LD_LIBRARY_PATH','QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH','LIBGL_DRIVERS_PATH','VK_ICD_FILENAMES','VK_DRIVER_FILES','VK_ADD_DRIVER_FILES','VK_LAYER_PATH','VK_ADD_LAYER_PATH','__EGL_VENDOR_LIBRARY_FILENAMES','__EGL_VENDOR_LIBRARY_DIRS'):
            if values.get(key):
                for entry in values[key].decode('utf-8').split(':'):
                    path=Path(entry);require(path.is_absolute() and path.resolve().is_relative_to(sdk/'emulator'),"Unsafe SDK library/plugin path")
        # Unrelated engine-owned values do not escape the fixed launch/actual
        # process proof; never log them and never treat them as auth or isolation.
        return True
    except (AssertionError,UnicodeError,ValueError,OSError):raise HostBoundaryHold(stage) from None

def _host_privilege(status,uid):
    require(type(uid) is int and uid>0,"Host must be unprivileged")
    for key in ('Uid','CapEff','CapPrm','CapAmb'):
        matches=re.findall(r'^'+key+r':\s*([^\n]+)$',status,re.M)
        require(len(matches)==1,"Missing/duplicate privilege evidence")
        if key=='Uid':require(matches[0].split()==[str(uid)]*4,"Process UID mismatch")
        else:require(re.fullmatch(r'[0-9a-fA-F]{16}',matches[0].strip()) and int(matches[0],16)==0,"Process has capabilities")
    return True


def _same_host_namespace(current,emulator,named):
    return current==emulator==named


def _host_executable(executable,sdk):
    root=sdk/'emulator'
    return executable in {root/'emulator',root/'qemu/linux-x86_64/qemu-system-x86_64',root/'qemu/linux-x86_64/qemu-system-x86_64-headless'}


def verify_host_emulator(pid,netns,avd,serial,sdk,*,audio_capture=False):
    """Kernel external-egress boundary proof, not complete guest isolation.
    Fixed error codes only; no process dump or env value leaves the verifier.
    """
    stage='IDENTITY'
    try:
        expected_avd='MeetMeKitVirtualCapture' if audio_capture else 'MeetMeKitUI'
        require(type(pid) is int and pid>1 and serial=='emulator-5554' and avd==expected_avd and re.fullmatch(r"[A-Za-z0-9_-]+",netns),"Emulator identity")
        sdk=sdk.resolve(strict=True);proc=Path('/proc')/str(pid)
        def identity(p):
            st=p.stat();return st.st_dev,st.st_ino
        stage='NAMESPACE'
        require(_same_host_namespace(identity(Path('/proc/self/ns/net')),identity(proc/'ns/net'),identity(Path('/run/netns')/netns)),"Namespace mismatch")
        stage='PRIVILEGE';uid=os.getuid();require(os.geteuid()==uid,"Runner effective UID")
        _host_privilege(Path('/proc/self/status').read_text(),uid);_host_privilege((proc/'status').read_text(),uid)
        stage='EXECUTABLE';executable=(proc/'exe').resolve(strict=True);require(_host_executable(executable,sdk),"Executable mismatch")
        stage='ARGV';args=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
        require(Path(args[0]).resolve()==executable,"Engine argv0 mismatch")
        for flag,value in (('-avd',avd),('-port','5554'),('-camera-back','none'),('-camera-front','none')):
            require(args.count(flag)==1 and args.index(flag)+1<len(args) and args[args.index(flag)+1]==value,"Emulator argument mismatch")
        stage='MEDIA';require(args.count('-no-audio')==(0 if audio_capture else 1) and not set(args).intersection({'-qemu','-audio','-audio-in','-audio-out','-audiodev','-allow-host-audio','-webcam'}),"Media override")
        require(not Path('/dev/snd').exists() and not list(Path('/dev').glob('video*')),"Unexpected host media device")
        stage='ENVIRONMENT'
        with (proc/'environ').open('rb') as f:raw=f.read(65537)
        _host_env(raw,pid,sdk,audio_capture)
        stage='ADB_OVERRIDE';require(not any(os.environ.get(k) for k in ('ADB_SERVER_SOCKET','ANDROID_ADB_SERVER_ADDRESS','ANDROID_ADB_SERVER_PORT','ADB_SERVER_HOST','ADB_SERVER_PORT')),"ADB override")
        stage='HOST_NETWORK';output=lambda *a:subprocess.check_output(['ip',*a],text=True,timeout=5)
        links=output('-o','link','show');require(len(network_lines(links,'host links'))==1,"Host only loopback")
        verify_isolated_network(links,output('-o','-4','addr','show'),output('-o','-6','addr','show'),output('-o','-4','route','show','table','all'),output('-o','-6','route','show','table','all'))
        return True
    except (AssertionError,OSError,UnicodeError,ValueError,subprocess.SubprocessError):raise HostBoundaryHold(stage) from None


def verify_ui_host_boundary(pid,netns,avd,serial,sdk):
    return verify_host_emulator(pid,netns,avd,serial,sdk,audio_capture=False)


INSTALL_CODES=frozenset({'INSTALL_EXEC','INSTALL_TIMEOUT','INSTALL_EXIT','INSTALL_PACKAGE_REJECTED','INSTALL_RECEIPT_REJECTED','INSTALL_PACKAGE_QUERY','INSTALL_PACKAGE_PATH','INSTALL_HASH_QUERY','INSTALL_HASH_MISMATCH'})


class InstallHold(Exception):
    def __init__(self,code):
        if code not in INSTALL_CODES:raise ValueError('Unknown install code')
        self.code=code
        super().__init__(code)


def install_exact_ui_apk(serial,apk,runner=subprocess.run):
    """One fresh streamed install; authority is exit status + exact bytes.
    Call only inside the already-proven disposable rootless boundary and
    after package absence. Never retry/replace, grant permissions, or launch.
    Human-readable adb output is diagnostic only, not install success proof.
    """
    if serial!='emulator-5554':raise InstallHold('INSTALL_EXEC')
    try:
        with apk.open('rb') as f:expected=hashlib.file_digest(f,'sha256').hexdigest()
        result=runner(['adb','-s',serial,'install','--streaming','--no-incremental',str(apk)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45,check=False)
    except subprocess.TimeoutExpired:raise InstallHold('INSTALL_TIMEOUT') from None
    except (OSError,subprocess.SubprocessError):raise InstallHold('INSTALL_EXEC') from None
    output=result.stdout.replace(b'\r\n',b'\n').strip();error=result.stderr
    denied=bool(re.search(rb'Failure\s*\[INSTALL_|INSTALL_(?:FAILED|PARSE_FAILED)_[A-Z_]+|adb: failed to install',output+b'\n'+error))
    if result.returncode!=0:raise InstallHold('INSTALL_PACKAGE_REJECTED' if denied else 'INSTALL_EXIT')
    if denied or re.search(rb'(?m)^Failure(?:\s|$)',output+b'\n'+error):raise InstallHold('INSTALL_RECEIPT_REJECTED')
    # No stdout variant can qualify without the package manager's exact
    # installed base path and independently measured candidate SHA256.
    def sh(code,*args):
        try:
            result=runner(['adb','-s',serial,'shell',*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10,check=False)
            if result.returncode!=0:raise InstallHold(code)
            return result.stdout.decode('utf-8','strict').strip()
        except (OSError,UnicodeError,subprocess.SubprocessError):raise InstallHold(code) from None
    paths=sh('INSTALL_PACKAGE_QUERY','pm','path',PACKAGE).splitlines()
    if len(paths)!=1 or not re.fullmatch(r'package:/data/app/[A-Za-z0-9_./=~-]+/base\.apk',paths[0]):raise InstallHold('INSTALL_PACKAGE_PATH')
    path=paths[0].removeprefix('package:')
    h=sh('INSTALL_HASH_QUERY','sha256sum',path)
    if not re.fullmatch(re.escape(expected)+r'[ \t]+'+re.escape(path),h):raise InstallHold('INSTALL_HASH_MISMATCH')
    return 'INSTALL_KNOWN_RECEIPT' if output in {b'Success',b'Performing Streamed Install\nSuccess'} else 'INSTALL_EXACT_BYTES_RECEIPT'

def apk_identity(badging):
    require(re.search(r"^package: name='"+re.escape(PACKAGE)+r"'(?:\s|$)",badging,re.M),"Unexpected APK package")
    require(re.search(r"^application-label:'MeetMeKit'$",badging,re.M),"Unexpected APK label")
    require(re.search(r"^application: .*icon='[^']*meetmekit_launcher\.xml'",badging,re.M),"Unexpected APK launcher icon")
    require(re.search(r"^launchable-activity: name='"+re.escape(PACKAGE)+r"\.MainActivity'",badging,re.M),"Unexpected APK activity")


def fixture():
    timestamp="2026-12-29T10:00:00Z"
    return {"meeting_id":FIXTURE_ID,"title":"Synthetic prior meeting","state":"finished",
            "started_at":timestamp,"ended_at":timestamp,"consent":True,
            "automatic_upload":False,"delivery":"local","endpoint":"","token_key":"",
            "items":[{"id":f"9f564a10-46bc-4cde-8ce1-004aa000{i:04d}","kind":"note",
                      "captured_at":timestamp,"text":f"Synthetic note {i}"} for i in range(1,13)]}


def main():
    stage="PREFLIGHT"
    emit_ui_stage(stage,"BEGIN")
    def advance(value):
        nonlocal stage
        emit_ui_stage(stage,"PASS");stage=value;emit_ui_stage(stage,"BEGIN")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial",required=True)
    parser.add_argument("--fresh-disposable-emulator",action="store_true",required=True)
    parser.add_argument("--apk",type=Path,required=True,help="Exact already-installed candidate APK")
    parser.add_argument("--aapt2",required=True,help="Verified Android SDK build-tools aapt2 executable")
    parser.add_argument("--emulator-pid",type=int,required=True)
    parser.add_argument("--netns",required=True)
    parser.add_argument("--profile",choices=("phone","narrow-large","rtl-large"),required=True)
    scope=parser.add_mutually_exclusive_group()
    scope.add_argument("--local-preferences-only",action="store_true",help="Explicit local preferences only; no export or server setup")
    scope.add_argument("--settings-only",action="store_true",help="Compatibility alias for explicit local-preferences-only; no server setup")
    scope.add_argument("--observe-history",action="store_true",help="Independent actual visual local-history journey; no server setup")
    scope.add_argument("--observe-visual-only",action="store_true",help="Five synthetic native app screenshots; no recording or preferences writes")
    parser.add_argument("--visual-output",type=Path)
    scope.add_argument("--observe-media-only",action="store_true",help="Independent actual local-media journey; notes history not re-exercised")
    scope.add_argument("--insets-diagnostic-only",action="store_true",help="Fresh empty guest geometry only; no touches or media qualification")
    parser.add_argument("--synthetic-media-fixture",type=Path)
    args=parser.parse_args()
    require(args.local_preferences_only or args.settings_only or args.observe_history or args.observe_media_only or args.insets_diagnostic_only or args.observe_visual_only,"Choose explicit supported synthetic scope; legacy implicit settings/server route is disabled")
    require(not (args.observe_history or args.observe_media_only) or args.synthetic_media_fixture is not None,"Exact synthetic media fixture required")
    require(not (args.local_preferences_only or args.settings_only) or (args.profile=="phone" and args.synthetic_media_fixture is None),"Exact preference-only scope")
    require(args.observe_visual_only==(args.visual_output is not None) and (not args.observe_visual_only or (args.profile=="narrow-large" and args.synthetic_media_fixture is None)),"Exact visual-only scope")
    require(not args.insets_diagnostic_only or (args.profile=="phone" and args.synthetic_media_fixture is None),"Exact diagnostic scope")
    with ui_preflight_step("APK"):
        require(args.serial=="emulator-5554","Dedicated disposable emulator serial only")
        with args.apk.open("rb") as apk_file:
            expected_sha=hashlib.file_digest(apk_file,"sha256").hexdigest()
        badging=subprocess.check_output([args.aapt2,"dump","badging",str(args.apk)],text=True,timeout=30)
        apk_identity(badging)

    def sh(*cmd):
        return subprocess.check_output(["adb","-s",args.serial,"shell",*cmd],text=True,timeout=30).strip()

    def permissions():
        return ui_denied_permissions(lambda:subprocess.check_output(["adb","-s",args.serial,"shell","dumpsys","package",PACKAGE],text=True,stderr=subprocess.PIPE,timeout=4))

    def offline(stage,emit=True):
        try:
            classification,radio=verify_ui_external_boundary(
                lambda:verify_ui_host_boundary(args.emulator_pid,args.netns,"MeetMeKitUI",args.serial,Path(os.environ["ANDROID_HOME"])),
                lambda:subprocess.check_output(["adb","devices"],text=True,timeout=5).strip(),sh,
                lambda *cmd:subprocess.check_output(["adb","-s",args.serial,"shell",*cmd],text=True,timeout=4,stderr=subprocess.PIPE).strip())
        except HostBoundaryHold as exc:
            print("HOST_BOUNDARY_HOLD:"+exc.code,flush=True);raise
        if emit:print("OFFLINE verified:",stage,classification,radio)

    with ui_preflight_step("HOST_BOUNDARY"):
        require(sh("getprop","ro.kernel.qemu")=="1","Not an emulator")
        offline("before launch")
    with ui_preflight_step("PACKAGE_PATH"):
        paths=sh("pm","path",PACKAGE).splitlines()
        require(len(paths)==1 and re.fullmatch(r"package:/data/app/[A-Za-z0-9_./=~-]+/base\.apk",paths[0]),"Expected one installed base APK")
        installed=paths[0].removeprefix("package:")
    with ui_preflight_step("PACKAGE_SHA"):
        require(sh("sha256sum",installed).split()[0]==expected_sha,"Installed APK does not match candidate")
    with ui_preflight_step("LAUNCHER"):
        resolved=sh("cmd","package","resolve-activity","--brief","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",PACKAGE)
        require(resolved.splitlines()[-1] in (PACKAGE+"/.MainActivity",PACKAGE+"/"+PACKAGE+".MainActivity"),"Launcher does not resolve to product Activity")
    # No listing/reading preexisting records; fresh data is a prerequisite.
    with ui_preflight_step("FRESHNESS"):
        sh("run-as",PACKAGE,"sh","-c","'test ! -e files/meetings && test ! -e shared_prefs'")
    with ui_preflight_step("PERMISSIONS"):
        initial=permissions()
        require(initial.get("android.permission.RECORD_AUDIO")=="false" and initial.get("android.permission.POST_NOTIFICATIONS")=="false","Fresh mic and notification permissions must be denied")
    with ui_preflight_step("VIEWPORT"):
        width,height,dpi,font=viewport(sh("wm","size"),sh("wm","density"),sh("settings","get","system","font_scale"))
        rtl=sh("settings","get","global","debug.force_rtl")=="1" or sh("getprop","debug.force_rtl")=="true"
        dp_width=check_profile(args.profile,width,height,dpi,font,rtl)
        if args.observe_history or args.observe_media_only or args.local_preferences_only or args.settings_only or args.insets_diagnostic_only or args.observe_visual_only:require(sh("settings","get","secure","navigation_mode")=="0","Expected actual three-button navigation")
        print(json.dumps({"apk_sha256":expected_sha,"profile":args.profile,"width_px":width,"height_px":height,"width_dp":dp_width,"density":dpi,"font_scale":font,"rtl":rtl}))
    dump_path="/data/local/tmp/meetmekit-product-smoke.xml"

    def focus():return focus_package(sh("dumpsys","window"))

    def raw_tree(read=sh):
        read("rm","-f",dump_path) # no stale previous dump accepted
        read("uiautomator","dump",dump_path)
        return ET.fromstring(read("cat",dump_path))

    def xml():
        tree=raw_tree()
        require(focus()==PACKAGE,"Product Activity not focused")
        require(not any(n.get("package","").endswith("permissioncontroller") for n in tree.iter("node")),"Unexpected permission dialog")
        return tree

    def reveal(text,match="exact",action=False,editable=False):
        # Bounded search within exact app scrolling region; no blindly
        # repeated screen swipes or raw labels in public diagnostics.
        deadline=time.monotonic()+40
        clip_swipes=0
        for direction in ("up","down"):
            last_signature=None
            for _ in range(6):
                if time.monotonic()>deadline:break
                tree=xml()
                node=editable_action_target(tree,text,width,height,dpi) if editable else find_control(tree,text,width,height,match,action,round(dpi*48/160))
                if node is not None:return node
                region=scroll_region(tree,width,height,dpi)
                if editable:
                    clip=editable_clip_direction(tree,text,width,height,dpi)
                    if clip is not None:
                        if clip_swipes>=3:raise FieldHold('TARGET_CLIPPED')
                        if settings_window_evidence(sh("dumpsys","window"))!=OWN_SETTINGS_WINDOW:raise FieldHold('WINDOW_FOREIGN')
                        x1,y1,x2,y2=region;center=(y1+y2)//2;delta=min(round(dpi*72/160),(y2-y1)//4)
                        first,last=(center+delta//2,center-delta//2) if clip=='up' else (center-delta//2,center+delta//2)
                        sh("input","swipe",str((x1+x2)//2),str(first),str((x1+x2)//2),str(last),"350")
                        clip_swipes+=1;time.sleep(.4);last_signature=None;continue
                if region is None:break
                signature=tuple((n.get('text'),n.get('content-desc'),n.get('bounds')) for n in tree.iter('node') if n.get('package')==PACKAGE)
                if signature==last_signature:break
                last_signature=signature
                x1,y1,x2,y2=region;first=y1+(y2-y1)//4;last=y2-(y2-y1)//4
                if direction=='down':first,last=last,first
                sh("input","swipe",str((x1+x2)//2),str(first),str((x1+x2)//2),str(last),"240")
                if editable:time.sleep(.4)
        if editable:raise FieldHold("TARGET_48DP")
        raise AssertionError("Missing or undersized exact control")

    def tap(text,editable=False):
        # An asynchronous redraw may move an otherwise valid control. Re-find
        # a bounded number of times, but never tap stale coordinates.
        for _ in range(3):
            node=reveal(text,action=not editable,editable=editable)
            before=rect(node);fresh=xml()
            target=editable_action_target(fresh,text,width,height,dpi) if editable else find_control(fresh,text,width,height,'exact',True,round(dpi*48/160))
            if target is None or rect(target)!=before:continue
            x1,y1,x2,y2=before
            if editable:
                require(min(x2-x1,y2-y1)>=round(dpi*48/160),"Fully visible 48dp field required")
                if settings_window_evidence(sh("dumpsys","window"))!=OWN_SETTINGS_WINDOW:raise FieldHold("WINDOW_FOREIGN")
            sh("input","tap",str((x1+x2)//2),str((y1+y2)//2));time.sleep(.5);return
        raise AssertionError("Visible control changed before action")

    def select_spinner(field):
        uid_raw=sh("run-as",PACKAGE,"id","-u")
        if not re.fullmatch(r'[1-9][0-9]{4,}',uid_raw):raise PopupHold('OWNER_MISMATCH')
        def read(*cmd):return subprocess.check_output(["adb","-s",args.serial,"shell",*cmd],text=True,stderr=subprocess.PIPE,timeout=4).strip()
        window=lambda:spinner_window_evidence(read("dumpsys","window"),int(uid_raw))
        select_owned_spinner(window,lambda:raw_tree(read),lambda x,y:sh("input","tap",str(x),str(y)),field,width,height,dpi)

    def wait_list_fixture():
        # The selected detail and list row deliberately share a title. Verify
        # actual list heading + enabled 48dp Open action, never title alone.
        deadline=time.monotonic()+12
        for _ in range(4):
            if time.monotonic()>deadline:break
            if history_list_fixture_ready(xml(),width,height,dpi):return
            time.sleep(.3)
        reveal("Previous meetings")
        reveal("Open meeting: Synthetic prior meeting",action=True)

    def wait_selected_fixture():
        # Async selected detail may finish with a different scroll offset
        # after Back/reopen. First try the same-snapshot check; if necessary
        # navigate the actual pane rather than requiring two labels to fit in
        # one viewport. No second Open tap, no relaxed action target.
        deadline=time.monotonic()+12
        for _ in range(4):
            if time.monotonic()>deadline:break
            if selected_fixture_ready(xml(),width,height):return
            time.sleep(.4)
        with history_detail_step("DETAIL_ANCHOR"):
            reveal("Back to previous meetings",action=True)
        with history_detail_step("DETAIL_TITLE"):
            # Worker first displays Loading selected meeting… then exactly the
            # fixture title. Poll with no gesture while the heading is loading.
            deadline=time.monotonic()+15
            for _ in range(4):
                if time.monotonic()>deadline:break
                tree=xml()
                if find_control(tree,"Selected meeting unavailable",width,height) is not None:raise AssertionError("Selected local record unavailable")
                if find_control(tree,"Synthetic prior meeting",width,height) is not None:break
                time.sleep(.4)
            reveal("Synthetic prior meeting")
        with history_detail_step("DETAIL_STATUS"):
            reveal("Finished local record","contains")
            # A final detail-only anchor prevents list-title false positives.
            reveal("Back to previous meetings",action=True)

    def type_text(field,value):
        require((field,value) in {('Add agent display name','FixtureAgent'),('HTTPS server origin (optional)',FIXTURE_ORIGIN),('Writer token (never displayed or sent except to this server)','synthetic-fixture-only')},"Unexpected fixture field")
        def field_read(*cmd):return subprocess.check_output(["adb","-s",args.serial,"shell",*cmd],text=True,stderr=subprocess.PIPE,timeout=4).strip()
        field_window=lambda:settings_window_evidence(field_read("dumpsys","window"))
        read_ime=lambda:settings_ime_evidence(field_read("dumpsys","input_method"),field)
        def confirm(expected,focused=True):return wait_settings_own_focus(field_window,read_ime,lambda:raw_tree(field_read),field,expected,width,height,dpi,focused_required=focused)
        with field_step(field,"TAP"):tap(field,editable=True)
        with field_step(field,"FOCUS"):confirm(None)
        with field_step(field,"INPUT"):
            confirm(None)
            if field_window()!=OWN_SETTINGS_WINDOW:raise FieldHold('WINDOW_FOREIGN')
            sh("input","text",value.replace(' ','%s')) # exactly one fixture input
        with field_step(field,"READBACK"):
            if field=="Writer token (never displayed or sent except to this server)":time.sleep(2)
            confirm(value)
        with field_step(field,"IME_DISMISS"):
            state,owner=read_ime()
            if state=='OWN_SHOWN':
                confirm(value)
                if read_ime()!=('OWN_SHOWN',owner) or field_window()!=OWN_SETTINGS_WINDOW:raise FieldHold('IME_RELATION')
                sh("input","keyevent","4") # positive owned keyboard, once only
                confirm(value,focused=False)
                if read_ime()[0]!='HIDDEN':raise FieldHold('IME_NOT_HIDDEN')
            elif state!='HIDDEN':raise FieldHold('IME_UNKNOWN')
            if field_window()!=OWN_SETTINGS_WINDOW:raise FieldHold('WINDOW_FOREIGN')

    def observe_narrow_large():
        from product_visual_evidence import VisualEvidence,NARROW_STAGES
        from product_usability_observer import app_semantic_node,box,source_safe,observed_touch
        from narrow_visual_geometry import foreign_guard,nav_region,reachable,scroll_points
        require((width,height,dpi,font,rtl)==(640,1280,320,1.5,False),"Exact 320dp font1.5 profile")
        print("PRODUCT_UI_NARROW:PROFILE:PASS",flush=True)
        evidence=VisualEvidence(args.visual_output,width,height,stages=NARROW_STAGES)
        def own():return settings_window_evidence(sh("dumpsys","window"))==OWN_SETTINGS_WINDOW
        def tree():
            require(own(),"Own narrow window");t=raw_tree();require(own(),"Narrow window changed")
            require(not any(n.get("package","").endswith("permissioncontroller") for n in t.iter("node")),"No permission overlay");foreign_guard(t,safe());return t
        def boundary():
            offline("narrow visual",emit=False);require(permissions()==initial,"Permission changed")
            require("ServiceRecord{" not in sh("dumpsys","activity","services",PACKAGE+"/.CaptureService"),"Unexpected service")
            source_safe(sh("dumpsys","window","displays"),width,height)
        def shot():return subprocess.check_output(["adb","-s",args.serial,"exec-out","screencap","-p"],stderr=subprocess.PIPE,timeout=5)
        def safe():return source_safe(sh("dumpsys","window","displays"),width,height)
        def geometry(t):return nav_region(t,safe(),dpi)
        def seen(t,rid,label,desc=False):return app_semantic_node(t,rid,label,description=desc) is not None
        def phase(name,fn):
            print("PRODUCT_UI_NARROW:"+name+":BEGIN",flush=True)
            try:fn()
            except Exception:print("PRODUCT_UI_NARROW:"+name+":HOLD",flush=True);raise
            print("PRODUCT_UI_NARROW:"+name+":PASS",flush=True)
        def reach(rid,label,**kw):
            # Each target is allowed to need scrolling. No all-above-fold claim.
            deadline=time.monotonic()+40
            for direction in ("up","down"):
                for step in range(6):
                    require(time.monotonic()<deadline,"Narrow target deadline")
                    boundary();t=tree();c=geometry(t);r=reachable(t,c,dpi,rid,label,**kw)
                    if r is not None:
                        fresh=tree();require(geometry(fresh)==c,"Narrow geometry changed")
                        require(reachable(fresh,c,dpi,rid,label,**kw)==r,"Narrow target changed")
                        boundary();return
                    points=scroll_points(t,c,dpi,direction)
                    if points is None or step==5:break
                    fresh=tree();require(geometry(fresh)==c and scroll_points(fresh,c,dpi,direction)==points and own(),"Narrow scroll changed")
                    sh("input","swipe",*(str(x) for x in points),"250");time.sleep(.25)
            raise AssertionError("Narrow control not safely reachable")
        def nav(stage,rid,label,post):
            def target(t):
                geometry(t);n=app_semantic_node(t,rid,label,action=True)
                return (box(n.get("bounds","")),(rid,label)) if n is not None else None
            observed_touch(stage,width=width,height=height,dpi=dpi,read_insets=lambda:sh("dumpsys","window","displays"),read_own_tree=tree,own_window=own,screenshot=shot,exact_target=target,touch=lambda x,y:sh("input","tap",str(x),str(y)),postcondition=post,check_boundary=boundary)
        def capture(stage,check):
            evidence.take(stage,boundary=boundary,own_window=own,checkpoint=lambda:check(tree()) is True,screenshot=shot)
            print("PRODUCT_UI_VISUAL:"+stage+":PASS",flush=True)
        advance("INITIAL_CAPTURE")
        phase("CAPTURE_NAV",lambda:geometry(tree()))
        phase("LOCAL_BADGE",lambda:reach("capture_privacy_badge","Local only",action=False,minimum_dp=1))
        phase("CONSENT_UNCHECKED",lambda:reach("capture_consent","Everyone agrees to recording and photos",expected_checked="false"))
        phase("UPLOAD_COLLAPSED",lambda:reach("capture_upload_options","Upload options",expected_description="Upload options, collapsed"))
        phase("START_REACHABLE",lambda:reach("capture_start","Start meeting"))
        capture("idle-capture",lambda t:reachable(t,geometry(t),dpi,"capture_start","Start meeting") is not None)
        advance("HISTORY_EMPTY")
        empty=lambda t:seen(t,"history_list_state","No finished meetings in the loaded local list.")
        phase("MEETINGS_TOUCH",lambda:nav("MEETINGS","nav_meetings","Meetings",empty))
        phase("HISTORY_NAV",lambda:geometry(tree()))
        capture("history-list",empty)
        advance("SETTINGS_AGENT")
        # The heading is not required to share a viewport with the Save control.
        def setting(t):return seen(t,"settings_agent_name","Add agent display name",True) or seen(t,"settings_save_preferences","Save agent and language preferences")
        phase("SETTINGS_TOUCH",lambda:nav("SETTINGS","nav_settings","Settings",setting))
        phase("SETTINGS_NAV",lambda:geometry(tree()))
        phase("NAME_REACHABLE",lambda:reach("settings_agent_name","Add agent display name",description=True,action=False))
        phase("ADD_REACHABLE",lambda:reach("settings_agent_add","Add named agent"))
        phase("SAVE_REACHABLE",lambda:reach("settings_save_preferences","Save agent and language preferences"))
        capture("settings",lambda t:reachable(t,geometry(t),dpi,"settings_save_preferences","Save agent and language preferences") is not None)
        advance("FINAL");boundary()
        for r in evidence.finish():print("PRODUCT_UI_VISUAL_IMAGE:"+r['stage']+":"+str(r['width'])+":"+str(r['height'])+":"+r['sha256'],flush=True)
        emit_ui_stage(stage,"PASS");print("PRODUCT_UI_SCOPE:NARROW_LARGE_VISUAL_PASS",flush=True)

    def observe_visual_only():
        from product_visual_evidence import VisualEvidence,VisualHold,exact_fixture_read
        from product_usability_observer import app_semantic_node,box,source_safe,inside,observed_touch,Hold
        from dataclasses import asdict
        def visual_reason(exc):
            if isinstance(exc,VisualHold):
                code=str(exc)
                return code if code in {"VISUAL_EVIDENCE_HOLD","PNG_HEADER_OR_BOUND","PNG_DIMENSIONS","PNG_INCOMPLETE","OUTPUT_PATH","OUTPUT_EXISTS","STAGE_ORDER","WINDOW_BEFORE","CHECKPOINT_BEFORE","WINDOW_AFTER","CHECKPOINT_AFTER","IMAGE_READBACK","RECEIPT_INCOMPLETE","FIXTURE_PAYLOAD_BOUND","FIXTURE_READ_COMMAND","FIXTURE_READ_BOUND","FIXTURE_BYTES_MISMATCH","FIXTURE_PREFIX_SHORT","FIXTURE_SCOPE"} else "VISUAL_EVIDENCE_HOLD"
            if isinstance(exc,Hold):return "OBSERVED_TOUCH"
            if isinstance(exc,subprocess.TimeoutExpired):return "TIMEOUT"
            if isinstance(exc,subprocess.CalledProcessError):return "COMMAND"
            if isinstance(exc,OSError):return "IO"
            if isinstance(exc,ET.ParseError):return "XML_PARSE"
            return "PREDICATE"
        from contextlib import contextmanager
        @contextmanager
        def visual_phase(name):
            print("PRODUCT_UI_VISUAL_PHASE:"+name+":BEGIN",flush=True)
            try:yield
            except Exception as exc:
                print("PRODUCT_UI_VISUAL_PHASE_HOLD:"+name+":"+visual_reason(exc),flush=True);raise
            else:print("PRODUCT_UI_VISUAL_PHASE:"+name+":PASS",flush=True)
        with visual_phase("INIT_PROFILE"):
            require((width,height,dpi,font,rtl)==(720,1280,320,1.0,False),"Exact 360dp portrait visual profile")
        with visual_phase("INIT_OUTPUT"):
            evidence=VisualEvidence(args.visual_output,width,height)
        def own():return settings_window_evidence(sh("dumpsys","window"))==OWN_SETTINGS_WINDOW
        def tree():
            require(own(),"Visual own window");t=raw_tree();require(own(),"Visual own window changed");require(not any(n.get("package","").endswith("permissioncontroller") for n in t.iter("node")),"Visual permission overlay");return t
        def boundary():
            offline("visual screenshot",emit=False);require(permissions()==initial,"Permission state changed")
            require("ServiceRecord{" not in sh("dumpsys","activity","services",PACKAGE+"/.CaptureService"),"Capture service unexpectedly running")
            source_safe(sh("dumpsys","window","displays"),width,height)
        def shot():return subprocess.check_output(["adb","-s",args.serial,"exec-out","screencap","-p"],stderr=subprocess.PIPE,timeout=5)
        def node(t,rid,label,desc=False,action=False):return app_semantic_node(t,rid,label,description=desc,action=action)
        def seen(t,rid,label,desc=False):return node(t,rid,label,desc) is not None
        def capture(stage,checkpoint,screenshot=shot):
            with visual_phase({"idle-capture":"IDLE","history-list":"LIST_IMAGE","history-detail":"DETAIL_IMAGE","settings":"SETTINGS_IMAGE","saved-photo":"PHOTO_IMAGE"}[stage]):
                evidence.take(stage,boundary=boundary,own_window=own,checkpoint=lambda:checkpoint(tree()),screenshot=screenshot)
            print("PRODUCT_UI_VISUAL:"+stage+":PASS",flush=True)
        def transition(stage,rid,label,post,desc=False):
            with visual_phase(stage+"_REVEAL"):reveal(label,action=True)
            def target(t):
                n=node(t,rid,label,desc,True);return (box(n.get('bounds','')),(rid,label)) if n is not None else None
            with visual_phase(stage+"_TOUCH"):
                obtained=observed_touch(stage,width=width,height=height,dpi=dpi,read_insets=lambda:sh("dumpsys","window","displays"),read_own_tree=tree,own_window=own,screenshot=shot,exact_target=target,touch=lambda x,y:sh("input","tap",str(x),str(y)),postcondition=post,check_boundary=boundary)
            print("PRODUCT_UI_OBSERVATION:"+json.dumps(asdict(obtained),separators=(',',':')),flush=True)
            print("PRODUCT_UI_VISUAL_TOUCH:"+stage+":PASS",flush=True)
        def above_nav(t,n,min_dp=1):
            # Geometry qualification is distinct from the privacy-checked
            # screenshot evidence. Preserve failing screenshots for visual review.
            if n is None:return False
            rect=box(n.get('bounds',''));nav=node(t,"nav_capture","Capture")
            if nav is None:return False
            nav_bounds=box(nav.get('bounds',''));safe=source_safe(sh("dumpsys","window","displays"),width,height)
            return rect is not None and nav_bounds is not None and inside(rect,safe) and rect[3]<=nav_bounds[1] and (rect[3]-rect[1])>=min_dp*dpi/160 and (rect[2]-rect[0])>=min_dp*dpi/160
        def comfort(stage,check):
            # No gesture or scrolling for a claimed first-viewport pass.
            # Any missed target is a visual ergonomics HOLD, not proof of success.
            passed=False
            for attempt in range(3):
                try:passed=bool(check(tree()))
                except Exception:passed=False
                if passed:break
                if attempt<2:time.sleep(.4)
            print("PRODUCT_UI_ERGONOMICS:"+stage+(":PASS" if passed else ":HOLD"),flush=True)
        # Capture only after the existing denied-consent Start and microphone-off checks.
        with visual_phase("IDLE_REVEAL"):
            # Existing denied-consent checks may have scrolled; re-enter the
            # app-owned, already visible Capture tab; no test search/scroll.
            t=tree();n=node(t,"nav_capture","Capture",action=True);safe=source_safe(sh("dumpsys","window","displays"),width,height);rect=box(n.get('bounds','')) if n is not None else None
            require(rect is not None and inside(rect,safe) and rect[3]-rect[1]>=48*dpi/160 and rect[2]-rect[0]>=48*dpi/160,"Exact visible Capture tab")
            sh("input","tap",str((rect[0]+rect[2])//2),str((rect[1]+rect[3])//2));time.sleep(.4)
        def idle(t):
            rows=[n for n in t.iter('node') if n.get('package')==PACKAGE and n.get('resource-id')==PACKAGE+':id/capture_status' and n.get('visible-to-user')!='false']
            return len(rows)==1 and rows[0].get('text','')=="Ready · no meeting recording" and seen(t,"nav_meetings","Meetings") and seen(t,"capture_privacy_badge","Local only")
        def idle_comfort(t):
            toggle=node(t,"capture_upload_options","Upload options",action=True)
            hidden=not any(n.get('resource-id')==PACKAGE+':id/capture_upload_consent' and n.get('visible-to-user')!='false' for n in t.iter('node'))
            return above_nav(t,node(t,"capture_start","Start meeting",action=True),48) and above_nav(t,node(t,"capture_consent","Everyone agrees to recording and photos",action=True),48) and toggle is not None and toggle.get('content-desc')=="Upload options, collapsed" and above_nav(t,toggle,48) and hidden
        def nav_comfort(t):
            safe=source_safe(sh("dumpsys","window","displays"),width,height)
            rows=[]
            for rid,label in (("nav_capture","Capture"),("nav_meetings","Meetings"),("nav_settings","Settings")):
                n=node(t,rid,label,action=True)
                if n is None:return False
                b=box(n.get("bounds",""))
                if not inside(b,safe) or min(b[2]-b[0],b[3]-b[1])*160<48*dpi:return False
                rows.append(b)
            return rows[0][2]<=rows[1][0] and rows[1][2]<=rows[2][0]
        comfort("NAV_IDLE",nav_comfort)
        comfort("IDLE_PRIMARY",idle_comfort)
        capture("idle-capture",idle)
        advance("HISTORY_EMPTY")
        transition("MEETINGS","nav_meetings","Meetings",lambda t:seen(t,"history_list_state","No finished meetings in the loaded local list."))
        advance("FIXTURE");offline("before synthetic fixture")
        with visual_phase("FIXTURE_WRITE"):
            from local_media_fixture import synthetic_photo,media_item,photo_orientation_oracle
            import tempfile
            folder="files/meetings/"+FIXTURE_ID
            photo_id="9f564a10-46bc-4cde-8ce1-004aa0000013"
            photo_name=photo_id+".jpg";photo_stamp="2026-12-29T10:00:00Z"
            with tempfile.TemporaryDirectory(prefix="meetmekit-synthetic-photo-") as tmp:
                p=Path(tmp)/photo_name;synthetic_photo(p,6);photo_bytes=p.read_bytes()
                m=fixture();m["items"].insert(1,media_item(p,"photo",photo_id,photo_stamp))
            payload=json.dumps(m).encode();require(0<len(payload)<16384 and 0<len(photo_bytes)<16384,"Fixture bound")
            shell_v2_required(args.serial)
            require(media_adb(args.serial,"shell","-T","run-as",PACKAGE,"mkdir",folder)==b"","New exact fixture directory")
            def fixture_folder_scope():
                boundary();require(own(),"Exact fixture owner window")
                for check in (("-d",folder),("!","-L",folder)):
                    require(media_adb(args.serial,"shell","-T","run-as",PACKAGE,"test",*check)==b"","Exact fixture directory")
            for name,data in ((photo_name,photo_bytes),("meeting.json",payload)):
                visual_fixture_write(args.serial,folder,name,data,fixture_folder_scope)
        with visual_phase("FIXTURE_READ"):
            def exact_original(name,data):
                return visual_fixture_read(args.serial,folder,name,data,fixture_folder_scope)
            print("PRODUCT_UI_FIXTURE_READ:"+exact_original(photo_name,photo_bytes),flush=True)
            print("PRODUCT_UI_FIXTURE_READ:"+exact_original("meeting.json",payload),flush=True)
        with visual_phase("LIST_REFRESH"):
            t=tree();n=node(t,"history_refresh","Refresh local meetings",action=True);require(above_nav(t,n,48),"Visible empty-list Refresh")
            rect=box(n.get('bounds',''));sh("input","tap",str((rect[0]+rect[2])//2),str((rect[1]+rect[3])//2))
        description="Open meeting: Synthetic prior meeting"
        comfort("HISTORY_SINGLE_PAGE",lambda t:above_nav(t,node(t,"history_row",description,True,True),48) and not any(n.get('resource-id') in {PACKAGE+':id/history_prev',PACKAGE+':id/history_next'} and n.get('visible-to-user')!='false' for n in t.iter('node')))
        # Reveal only AFTER an independently recorded first-viewport result.
        with visual_phase("LIST_REVEAL"):reveal(description,action=True)
        capture("history-list",lambda t:seen(t,"history_row",description,True) and not seen(t,"history_selected_heading","Synthetic prior meeting"))
        advance("HISTORY_DETAIL")
        transition("OPEN","history_row",description,lambda t:seen(t,"history_selected_heading","Synthetic prior meeting"),True)
        zone=fixture_locale_and_timezone(sh("am","get-config"),sh("getprop","persist.sys.locale"),sh("getprop","persist.sys.timezone"))
        def first_note(t):
            matches=[n for n in t.iter('node') if n.get('package')==PACKAGE and n.get('visible-to-user')!='false' and " ".join(n.get('text','').split())==" ".join(fixture_note_label(1,zone).split())]
            return len(matches)==1 and above_nav(t,matches[0],28)
        comfort("DETAIL_FIRST_EVIDENCE",first_note)
        comfort("DETAIL_ACTIONS",lambda t:above_nav(t,node(t,"history_back","Back to previous meetings",action=True),48) and above_nav(t,node(t,"history_export","Export local ZIP",action=True),48))
        # All first-viewport checks precede any reveal, scroll or screenshot checkpoint.
        row_desc="View local photo, Saved local photo, "+photo_stamp
        comfort("DETAIL_PHOTO_FIRST_VIEW",lambda t:above_nav(t,node(t,"photo_view",row_desc,True,True),48))
        with visual_phase("DETAIL_REVEAL"):reveal("Synthetic prior meeting")
        capture("history-detail",lambda t:seen(t,"history_selected_heading","Synthetic prior meeting") and not seen(t,"history_row",description,True))
        # Selected synthetic saved image only; no camera intent or permission.
        transition("PHOTO6_OPEN","photo_view",row_desc,lambda t:seen(t,"photo_image","Saved local photo",True),True)
        def photo_checkpoint(t):
            n=node(t,"photo_image","Saved local photo",True)
            if n is None:return False
            bounds=box(n.get("bounds",""));safe=source_safe(sh("dumpsys","window","displays"),width,height)
            return inside(bounds,safe) and photo_close_evidence(t,width,height,dpi,safe)=="READY"
        def photo_shot():
            t=tree();require(photo_checkpoint(t),"Exact photo viewport")
            n=node(t,"photo_image","Saved local photo",True)
            png=shot();require(photo_orientation_oracle(png,box(n.get("bounds","")),6),"Exact synthetic image")
            require(own(),"Photo window changed")
            return png
        capture("saved-photo",photo_checkpoint,photo_shot)
        transition("PHOTO6_CLOSE","photo_close","Close",lambda t:photo_return_evidence(t,row_desc,"Synthetic prior meeting",width,height) in {"ROW_VISIBLE","HEADER_BACK_VISIBLE"})
        with visual_phase("ORIGINALS_READ"):
            exact_original(photo_name,photo_bytes);exact_original("meeting.json",payload)
        advance("SETTINGS_AGENT")
        transition("SETTINGS","nav_settings","Settings",lambda t:seen(t,"settings_agent_name","Add agent display name",True))
        comfort("SETTINGS_ADD",lambda t:above_nav(t,node(t,"settings_agent_add","Add named agent",action=True),48) and above_nav(t,node(t,"settings_agent_name","Add agent display name",True),48))
        comfort("SETTINGS_SAVE",lambda t:above_nav(t,node(t,"settings_save_preferences","Save agent and language preferences",action=True),48))
        capture("settings",lambda t:seen(t,"settings_agent_name","Add agent display name",True))
        advance("FINAL");offline("after visual screenshots");boundary()
        with visual_phase("FINAL_RECEIPT"):receipts=evidence.finish()
        for r in receipts:print("PRODUCT_UI_VISUAL_IMAGE:"+r['stage']+":"+str(r['width'])+":"+str(r['height'])+":"+r['sha256'],flush=True)
        emit_ui_stage(stage,"PASS");print("PRODUCT_UI_SCOPE:VISUAL_ONLY_PASS",flush=True)

    def observe_local_history(media_only=False):
        from dataclasses import asdict
        from product_usability_observer import observed_touch,app_semantic_node,box,Hold,OBSERVED_STAGES,playback_seek_node,wait_playback_seek
        from playback_snapshot import snapshot_fresh,wait_playback_ready,SnapshotHold
        stages=[]
        phase="BEFORE";active_stage=None;checkpoint_name="NONE";snapshot_checkpoint="NONE"
        def command_failure(kind,exc):
            if active_stage is not None:
                reason="TIMEOUT" if isinstance(exc,subprocess.TimeoutExpired) else "EXIT" if isinstance(exc,subprocess.CalledProcessError) else "READ"
                print("PRODUCT_UI_OBSERVED_COMMAND_HOLD:"+active_stage+":"+phase+":"+kind+":"+reason,flush=True)
        def read(*cmd):
            kind="WINDOW" if cmd[:2]==("dumpsys","window") and len(cmd)==2 else "INSETS" if cmd[:3]==("dumpsys","window","displays") else "DUMP" if cmd and cmd[0]=="uiautomator" else "TREE_READ" if cmd and cmd[0]=="cat" else "TREE_CLEAN" if cmd and cmd[0]=="rm" else "TAP" if cmd[:2]==("input","tap") else "OTHER"
            try:return subprocess.check_output(["adb","-s",args.serial,"shell",*cmd],text=True,stderr=subprocess.PIPE,timeout=5).strip()
            except (subprocess.SubprocessError,OSError) as exc:command_failure(kind,exc);raise
        def own():return settings_window_evidence(read("dumpsys","window"))==OWN_SETTINGS_WINDOW
        def tree():
            require(own(),"Observed window not owned");result=raw_tree(read);require(own(),"Observed window changed");return result
        def boundary():
            offline("observed touch",emit=False)
            require(permissions()==initial,"Permission state changed")
            require("ServiceRecord{" not in read("dumpsys","activity","services",PACKAGE+"/.CaptureService"),"Capture service unexpectedly running")
        def shot():
            try:return subprocess.check_output(["adb","-s",args.serial,"exec-out","screencap","-p"],stderr=subprocess.PIPE,timeout=5)
            except (subprocess.SubprocessError,OSError) as exc:command_failure("SCREENSHOT",exc);raise
        def playback_tree():
            nonlocal snapshot_checkpoint
            snapshot_checkpoint="OWN_BEFORE"
            require(own(),"Observed playback window not owned")
            def snapshot_step(code):
                nonlocal snapshot_checkpoint
                snapshot_checkpoint=code
            try:result=snapshot_fresh(args.serial,own,on_step=snapshot_step,on_retry=lambda code:print("PRODUCT_UI_PLAYBACK_SNAPSHOT_RETRY:"+(active_stage or "PROGRESS")+":"+phase+":"+code,flush=True))
            except SnapshotHold as exc:
                print("PRODUCT_UI_PLAYBACK_SNAPSHOT_HOLD:"+(active_stage or "PROGRESS")+":"+phase+":"+exc.code,flush=True);raise
            snapshot_checkpoint="OWN_AFTER"
            require(own(),"Observed playback window changed")
            snapshot_checkpoint="NONE"
            print("PRODUCT_UI_PLAYBACK_SNAPSHOT:"+(active_stage or "PROGRESS")+":PASS",flush=True)
            return result
        def seen(root,rid,text,desc=False):return app_semantic_node(root,rid,text,description=desc) is not None
        def observe(stage,rid,label,post,desc=False,seek=False):
            nonlocal phase,active_stage,checkpoint_name,snapshot_checkpoint
            phase="BEFORE";active_stage=stage;checkpoint_name="REVEAL";snapshot_checkpoint="NONE"
            def checkpoint(code):
                nonlocal checkpoint_name,snapshot_checkpoint
                checkpoint_name=code;snapshot_checkpoint="NONE"
            def diagnostic(exc):
                kind=next((label for cls,label in ((UnboundLocalError,"UNBOUND"),(NameError,"NAME"),(TypeError,"TYPE"),(AttributeError,"ATTRIBUTE"),(KeyError,"KEY"),(IndexError,"INDEX"),(StopIteration,"STOP"),(AssertionError,"ASSERTION"),(SnapshotHold,"SNAPSHOT"),(Hold,"OBSERVED"),(RuntimeError,"RUNTIME")) if isinstance(exc,cls)),"OTHER")
                print("PRODUCT_UI_OBSERVED_CHECKPOINT_HOLD:"+stage+":"+checkpoint_name+":"+snapshot_checkpoint+":"+kind,flush=True)
            non_idle=stage in {"MEDIA_PLAY","MEDIA_PAUSE"}
            # The active playback dialog is non-scrolling. Its positive
            # snapshot has exact app-owned button identity/geometry; no idle
            # dump or scroll while live progress is updating.
            try:
                if stage in {"PHOTO6_CLOSE","PHOTO8_CLOSE"}:
                    require(rid=="photo_close" and label=="Close" and not desc,"Photo close target scope")
                    safe=source_safe(read("dumpsys","window","displays"),width,height)
                    evidence=photo_close_evidence(tree(),width,height,dpi,safe)
                    require(evidence in PHOTO_CLOSE_CODES,"Photo close diagnostic scope")
                    print("PRODUCT_UI_PHOTO_CLOSE_DIAG:"+stage+":"+evidence,flush=True)
                    require(evidence=="READY" and own(),"Photo close evidence unavailable")
                elif non_idle:
                    try:wait_playback_ready(playback_tree,rid,label,dpi=dpi)
                    except SnapshotHold as exc:
                        if exc.code.startswith("PLAYBACK_TARGET_"):print("PRODUCT_UI_PLAYBACK_READY_HOLD:"+stage+":"+exc.code,flush=True)
                        raise
                elif seek:
                    require(stage=="MEDIA_SEEK" and rid=="playback_seek" and label=="Playback position" and desc,"Exact seek scope")
                    try:wait_playback_seek(tree,dpi)
                    except Hold as exc:
                        print("PRODUCT_UI_OBSERVED_HOLD:"+stage+":"+str(exc),flush=True);raise
                else:reveal(label,action=True)
            except Exception as exc:
                diagnostic(exc)
                print("PRODUCT_UI_OBSERVED_PHASE_HOLD:"+stage+":REVEAL:"+media_error(exc),flush=True);raise
            def target(root):
                n=playback_seek_node(root,dpi) if seek else app_semantic_node(root,rid,label,action=True,description=desc)
                return (box(n.get('bounds','')),(rid,label)) if n is not None else None
            def one_touch(x,y):
                nonlocal phase
                phase="TAP";read("input","tap",str(x),str(y));phase="AFTER"
                print("PRODUCT_UI_OBSERVED_ACTION:"+stage+":TAP_SENT",flush=True)
            try:
                item=observed_touch(stage,width=width,height=height,dpi=dpi,read_insets=lambda:read("dumpsys","window","displays"),read_own_tree=playback_tree if non_idle else tree,own_window=own,screenshot=shot,exact_target=target,touch=one_touch,postcondition=post,check_boundary=boundary,seek=seek,checkpoint=checkpoint)
            except Hold as exc:
                diagnostic(exc)
                print("PRODUCT_UI_OBSERVED_HOLD:"+stage+":"+str(exc),flush=True);raise
            except Exception as exc:
                diagnostic(exc)
                print("PRODUCT_UI_OBSERVED_PHASE_HOLD:"+stage+":OBSERVATION:"+media_error(exc),flush=True);raise
            stages.append(stage);print("PRODUCT_UI_OBSERVATION:"+json.dumps(asdict(item),separators=(',',':')),flush=True);print("PRODUCT_UI_OBSERVED:"+stage+":PASS",flush=True)
            active_stage=None;phase="AFTER"
        with media_step("IMPORT"):
            from local_media_fixture import MEETING_ID,TITLE as MEDIA_TITLE,AUDIO_ID,PHOTO6_ID,PHOTO8_ID,player_time,progress_proof,paused_proof,seek_proof,photo_orientation_oracle
            from product_usability_observer import source_safe,inside,screenshot_hash
        prepared=verify_local_fixture(args.synthetic_media_fixture,MEETING_ID,MEDIA_TITLE,AUDIO_ID,PHOTO6_ID,PHOTO8_ID)
        advance("HISTORY_EMPTY")
        observe("MEETINGS","nav_meetings","Meetings",lambda t:seen(t,"history_list_state","No finished meetings in the loaded local list."))
        advance("FIXTURE");offline("before synthetic fixture")
        if not media_only:
            folder="files/meetings/"+FIXTURE_ID
            sh("run-as",PACKAGE,"mkdir",folder)
            subprocess.run(["adb","-s",args.serial,"exec-in",f"run-as {PACKAGE} sh -c 'cat > {folder}/meeting.json'"],input=json.dumps(fixture()).encode(),check=True,timeout=15)
            tap("Refresh local meetings");reveal("Synthetic prior meeting")
            advance("HISTORY_DETAIL")
            title="Synthetic prior meeting";description="Open meeting: "+title
            observe("OPEN","history_row",description,lambda t:seen(t,"history_selected_heading",title),True)
            fixture_zone=fixture_locale_and_timezone(sh("am","get-config"),sh("getprop","persist.sys.locale"),sh("getprop","persist.sys.timezone"))
            reveal("Evidence 1–10 of 12","contains");reveal(fixture_note_label(1,fixture_zone),"normalized")
            observe("NEXT","history_evidence_next","Next evidence page",lambda t:seen(t,"history_evidence_range","Evidence 11–12 of 12"))
            reveal(fixture_note_label(12,fixture_zone),"normalized")
            observe("PREVIOUS","history_evidence_prev","Previous evidence page",lambda t:seen(t,"history_evidence_range","Evidence 1–10 of 12"))
            observe("BACK","history_back","Back to previous meetings",lambda t:seen(t,"history_row",description,True))
            observe("REOPEN","history_row",description,lambda t:seen(t,"history_selected_heading",title),True)
        # Novel second fixture only; exact bytes already verified on host.
        # Never inspect or overwrite existing meetings. Each transfer and
        # digest readback reports a distinct finite synthetic role.
        require("files/meetings/"+MEETING_ID==MEDIA_FIXTURE_DIR,"Synthetic fixture path")
        boundary()
        with media_step("SHELL_V2"):shell_v2_required(args.serial)
        with media_step("CREATE_DIR"):sh("run-as",PACKAGE,"mkdir",MEDIA_FIXTURE_DIR)
        for role,name,data,digest in prepared:
            with media_step("COPY_"+role):copy_fixture(args.serial,role,name,data,digest)
            with media_step("READ_"+role):readback_fixture(args.serial,role,name,data,digest)
        boundary()
        if media_only:
            advance("HISTORY_DETAIL")
        else:
            # Combined scope returns through real Back; media-only is already
            # on the exact observed fresh Meetings list.
            observe("MEDIA_LIST","history_back","Back to previous meetings",lambda t:seen(t,"history_row",description,True))
        with media_step("LIST_REFRESH"):tap("Refresh local meetings");reveal(MEDIA_TITLE)
        med_desc="Open meeting: "+MEDIA_TITLE
        observe("MEDIA_OPEN","history_row",med_desc,lambda t:seen(t,"history_selected_heading",MEDIA_TITLE),True)
        with media_step("MEDIA_RANGE"):reveal("Evidence 1–3 of 3","contains")
        audio_desc="Listen to local audio, Saved local audio, 2026-12-29T10:00:00Z"
        def state(t,text):return seen(t,"playback_status",text)
        def player_label(t):
            rows=[n for n in t.iter('node') if n.get('package')==PACKAGE and n.get('resource-id')==PACKAGE+':id/playback_time' and n.get('visible-to-user')!='false']
            require(len(rows)==1,"Synthetic player time unavailable");label=rows[0].get('text','');player_time(label);return label
        def ready(t):
            if not state(t,"Ready or paused"):return False
            try:player_label(t);return True
            except AssertionError:return False
        observe("MEDIA_AUDIO","audio_play",audio_desc,ready,True)
        observe("MEDIA_PLAY","playback_play","Play",lambda t:state(t,"Playing"))
        def sample_player(expected):
            current=playback_tree();require(state(current,expected),"Synthetic playback state mismatch")
            return player_label(current)
        with media_step("PLAY_PROGRESS"):
            first=sample_player("Playing");started=time.monotonic();time.sleep(2.2);second=sample_player("Playing");progress_proof(first,second,time.monotonic()-started)
        print("PRODUCT_UI_MEDIA_PROOF:PLAY_PROGRESS",flush=True)
        observe("MEDIA_PAUSE","playback_pause","Pause",ready)
        with media_step("PAUSED_STABLE"):
            first=sample_player("Ready or paused");started=time.monotonic();time.sleep(2.2);second=sample_player("Ready or paused");paused_proof(first,second,time.monotonic()-started)
        print("PRODUCT_UI_MEDIA_PROOF:PAUSED_STABLE",flush=True)
        def seek_done(t):
            try:return ready(t) and seek_proof(second,player_label(t),18)
            except AssertionError:return False
        observe("MEDIA_SEEK","playback_seek","Playback position",seek_done,True,seek=True)
        print("PRODUCT_UI_MEDIA_PROOF:SEEK_POSITION",flush=True)
        def detail(t):return seen(t,"history_selected_heading",MEDIA_TITLE) or seen(t,"history_back","Back to previous meetings")
        observe("MEDIA_STOP","playback_stop","Stop",detail)
        observe("MEDIA_AUDIO_REOPEN","audio_play",audio_desc,ready,True)
        observe("MEDIA_CLOSE","playback_close","Close",detail)
        for orientation,stamp in ((6,"2026-12-29T10:00:08Z"),(8,"2026-12-29T10:00:16Z")):
            row_desc="View local photo, Saved local photo, "+stamp
            def photo_visible(t):return seen(t,"photo_image","Saved local photo",True)
            observe("PHOTO"+str(orientation)+"_OPEN","photo_view",row_desc,photo_visible,True)
            with media_step("PHOTO"+str(orientation)+"_PROOF"):
                photo=app_semantic_node(tree(),"photo_image","Saved local photo",description=True);require(photo is not None,"Synthetic photo image missing")
                bounds=box(photo.get('bounds',''));safe=source_safe(read("dumpsys","window","displays"),width,height);require(inside(bounds,safe),"Synthetic photo clipped")
                png=shot();screenshot_hash(png,width,height);photo_orientation_oracle(png,bounds,orientation)
            print("PRODUCT_UI_MEDIA_PROOF:EXIF"+str(orientation),flush=True)
            last_return=["DETAIL_NOT_VISIBLE"]
            def returned(t):
                last_return[0]=photo_return_evidence(t,row_desc,MEDIA_TITLE,width,height)
                return last_return[0] in {"ROW_VISIBLE","HEADER_BACK_VISIBLE"}
            try:observe("PHOTO"+str(orientation)+"_CLOSE","photo_close","Close",returned)
            except Exception:
                print("PRODUCT_UI_PHOTO_RETURN_DIAG:PHOTO"+str(orientation)+"_CLOSE:"+last_return[0],flush=True);raise
            print("PRODUCT_UI_PHOTO_RETURN_DIAG:PHOTO"+str(orientation)+"_CLOSE:"+last_return[0],flush=True)
            with media_step("PHOTO"+str(orientation)+"_RETURN"):
                reveal(row_desc,action=True)
                require(photo_return_evidence(tree(),row_desc,MEDIA_TITLE,width,height)=="ROW_VISIBLE","Same selected photo row not confirmed")
                boundary()
                for role,name,data,digest in prepared:
                    if role in {"PHOTO"+str(orientation),"MANIFEST"}:readback_fixture(args.serial,role,name,data,digest)
        observe("SETTINGS","nav_settings","Settings",lambda t:seen(t,"settings_agent_name","Add agent display name",True))
        advance("FINAL");offline("after observed history");boundary()
        expected=tuple(x for x in OBSERVED_STAGES if x not in {"OPEN","NEXT","PREVIOUS","BACK","REOPEN","MEDIA_LIST"}) if media_only else OBSERVED_STAGES
        require(tuple(stages)==expected,"Incomplete observed stages")
        emit_ui_stage(stage,"PASS");print("PRODUCT_UI_SCOPE:"+("OBSERVED_MEDIA_ONLY_PASS" if media_only else "OBSERVED_HISTORY_MEDIA_PASS"),flush=True)

    def upload_options(expanded):
        toggle=reveal("Upload options",action=True)
        state=toggle.get("content-desc")
        require(state in {"Upload options, collapsed","Upload options, expanded"},"Upload options state unavailable")
        wanted="Upload options, "+("expanded" if expanded else "collapsed")
        if state!=wanted:tap("Upload options")
        require(reveal("Upload options",action=True).get("content-desc")==wanted,"Upload options state mismatch")
    def local_preferences_only():
        from contextlib import contextmanager
        from settings_choice_proof import launcher,choice,save_launcher,confirm_save,settings_scroll_proof,Hold as ChoiceHold,FIELDS
        from product_usability_observer import source_safe
        order=("OPEN","NAME_ADD","AGENT_CANCEL_OPEN","AGENT_CANCEL","AGENT_CANCEL_READBACK","AGENT_OPEN","AGENT_SELECT","AGENT_DRAFT_READBACK","LANGUAGE_OPEN","LANGUAGE_SELECT","LANGUAGE_DRAFT_READBACK","DRAFT_NOT_SAVED","DRAFT_REOPEN","SAVE_OPEN","SAVE_CONFIRM","SAVED_READBACK","COLD_REOPEN")
        done=[];codes={"FIELD","VALUE","FOREIGN_OVERLAY","IDENTITY","ACTIONABLE","TARGET_48DP","DIALOG_TITLE","DIALOG_PRESENT","LABEL","CURRENT_OPTION","OPTION_IDENTITY","PREFERENCES_CONFIRMATION","OWNER","CHANGED","CONTRACT","SETTINGS_SCOPE","SETTINGS_SCROLL_SCOPE"}
        @contextmanager
        def phase(name):
            require(name==order[len(done)],"Preference journey order")
            marker="PRODUCT_UI_LOCAL_PREFERENCES:"+name+":";print(marker+"BEGIN",flush=True)
            try:yield
            except Exception as e:
                code=str(e) if isinstance(e,ChoiceHold) and str(e) in codes else "CONTRACT"
                print(marker+"HOLD_"+code,flush=True);raise
            done.append(name);print(marker+"PASS",flush=True)
        def no_capture():
            offline("local preferences boundary",emit=False);require(permissions()==initial,"Permission state changed")
            require("ServiceRecord{" not in sh("dumpsys","activity","services",PACKAGE+"/.CaptureService"),"Capture service unexpectedly running")
        def read(*cmd):return subprocess.check_output(["adb","-s",args.serial,"shell",*cmd],text=True,stderr=subprocess.PIPE,timeout=5).strip()
        def own():return settings_window_evidence(read("dumpsys","window"))==OWN_SETTINGS_WINDOW
        def snapshot(selector):
            if not own():raise ChoiceHold("OWNER")
            safe=source_safe(read("dumpsys","window","displays"),width,height);result=selector(raw_tree(read),safe)
            if not own():raise ChoiceHold("OWNER")
            return safe,result
        def wait_proof(selector,scroll_target=None):
            deadline=time.monotonic()+18;reason="CONTRACT";swipes=0;previous=None
            for _ in range(5):
                if time.monotonic()>=deadline:break
                try:return snapshot(selector)
                except ChoiceHold as e:
                    if str(e) not in ("IDENTITY","DIALOG_TITLE","DIALOG_PRESENT","LABEL","CURRENT_OPTION","OPTION_IDENTITY","TARGET_48DP","ACTIONABLE"):raise
                    reason=str(e)
                    if scroll_target is not None and reason in ("IDENTITY","TARGET_48DP") and swipes<2:
                        reveal=lambda tree,safe:settings_scroll_proof(tree,scroll_target,safe,dpi)
                        first=snapshot(reveal);second=snapshot(reveal)
                        if first!=second or first==previous or not own():raise ChoiceHold("CHANGED")
                        x,start,end,_,_=second[1];read("input","swipe",str(x),str(start),str(x),str(end),"350");previous=first;swipes+=1
                time.sleep(.35)
            raise ChoiceHold(reason)
        def act(selector,scroll_target=None):
            no_capture();first=wait_proof(selector,scroll_target);second=snapshot(selector)
            if first!=second or not own():raise ChoiceHold("CHANGED")
            point=second[1][0];read("input","tap",str(point[0]),str(point[1]))
        def launch(field,value):return lambda tree,safe:launcher(tree,field,value,safe,dpi)
        def option(field,action,current):return lambda tree,safe:choice(tree,field,action,current,safe,dpi)
        old_agent,new_agent=FIELDS["agent"][4:];old_lang,new_lang=FIELDS["language"][4:]
        def capture_summary(agent,lang):
            tap("Capture");upload_options(True)
            reveal("Agent preference: "+agent,"contains");reveal("Transcript language preference: "+lang,"contains")
            reveal("No matching verified private server","contains");require(reveal("Allow automatic upload for this meeting").get("enabled")=="false","Unconfigured upload enabled");capture_idle();no_capture()
        def choose_heading():reveal("No verified agent connection is available here yet.","contains")
        advance("SETTINGS_AGENT")
        with phase("OPEN"):tap("Settings");choose_heading();no_capture()
        with phase("NAME_ADD"):type_text("Add agent display name","FixtureAgent");tap("Add named agent");no_capture()
        with phase("AGENT_CANCEL_OPEN"):act(launch("agent",old_agent),"agent")
        with phase("AGENT_CANCEL"):act(option("agent","cancel",old_agent))
        with phase("AGENT_CANCEL_READBACK"):wait_proof(launch("agent",old_agent),"agent");no_capture()
        with phase("AGENT_OPEN"):act(launch("agent",old_agent),"agent")
        with phase("AGENT_SELECT"):act(option("agent","choose",old_agent))
        with phase("AGENT_DRAFT_READBACK"):wait_proof(launch("agent",new_agent),"agent")
        advance("SETTINGS_LANGUAGE")
        with phase("LANGUAGE_OPEN"):act(launch("language",old_lang),"language")
        with phase("LANGUAGE_SELECT"):act(option("language","choose",old_lang))
        with phase("LANGUAGE_DRAFT_READBACK"):
            wait_proof(launch("language",new_lang),"language");reveal("Hebrew offline model requires device and app qualification.","contains")
        with phase("DRAFT_NOT_SAVED"):capture_summary(old_agent,old_lang)
        with phase("DRAFT_REOPEN"):
            tap("Settings");choose_heading();wait_proof(launch("agent",new_agent),"agent");wait_proof(launch("language",new_lang),"language")
        advance("PREFERENCE_SAVE")
        with phase("SAVE_OPEN"):act(lambda tree,safe:save_launcher(tree,safe,dpi),"save")
        with phase("SAVE_CONFIRM"):act(lambda tree,safe:confirm_save(tree,"save",safe,dpi))
        with phase("SAVED_READBACK"):
            wait_proof(lambda tree,safe:save_launcher(tree,safe,dpi),"save");capture_summary(new_agent+" (not connected)",new_lang)
        advance("REOPEN")
        with phase("COLD_REOPEN"):
            no_capture();sh("am","force-stop",PACKAGE);sh("am","start","-W","-n",PACKAGE+"/.MainActivity");upload_options(True)
            reveal("Agent preference: FixtureAgent (not connected)","contains");reveal("Transcript language preference: Hebrew","contains")
            reveal("No matching verified private server","contains");require(reveal("Allow automatic upload for this meeting").get("enabled")=="false","Unconfigured upload enabled");capture_idle();no_capture()
        require(tuple(done)==order,"Incomplete local preferences journey");advance("FINAL");no_capture();emit_ui_stage(stage,"PASS");print("PRODUCT_UI_SCOPE:LOCAL_PREFERENCES_ONLY_PASS",flush=True)

    def capture_idle():
        require(permissions()==initial,"Permission state changed")
        require("ServiceRecord{" not in sh("dumpsys","activity","services",PACKAGE+"/.CaptureService"),"Capture service unexpectedly running")
        reveal("Ready · no meeting recording")
        require(reveal("Everyone agrees to recording and photos").get("checked")=="false","Consent unexpectedly checked")
        upload_options(True);require(reveal("Allow automatic upload for this meeting").get("checked")=="false","Upload unexpectedly approved")

    try:
        advance("LAUNCH")
        sh("am","start","-W","-n",PACKAGE+"/.MainActivity");time.sleep(2)
        offline("after launch")
        if args.insets_diagnostic_only:
            from insets_diagnostic import report
            # Before any UI touch and before fixture insertion. Fresh empty
            # package, denied microphone/notification, exact app window.
            require(permissions()==initial,"Permission state changed")
            require("ServiceRecord{" not in sh("dumpsys","activity","services",PACKAGE+"/.CaptureService"),"Capture service unexpectedly running")
            sh("run-as",PACKAGE,"sh","-c","'if test -d files/meetings; then items=$(ls -A files/meetings) || exit 1; test -z \"$items\"; else test ! -e files/meetings; fi'")
            require(settings_window_evidence(sh("dumpsys","window"))==OWN_SETTINGS_WINDOW,"Diagnostic app window")
            raw=subprocess.check_output(["adb","-s",args.serial,"shell","dumpsys","window","displays"],text=True,stderr=subprocess.PIPE,timeout=5)
            receipt=report(raw,width,height)
            require(settings_window_evidence(sh("dumpsys","window"))==OWN_SETTINGS_WINDOW and permissions()==initial,"Diagnostic app state changed")
            offline("after diagnostic")
            for row in receipt:print(row,flush=True)
            emit_ui_stage(stage,"PASS");print("PRODUCT_UI_SCOPE:INSETS_DIAGNOSTIC_ONLY",flush=True);return
        if args.observe_visual_only and args.profile=="narrow-large":
            observe_narrow_large();return
        advance("INITIAL_CAPTURE")
        reveal(LABEL)
        upload_options(True);reveal("Agent preference: No default (local only)","contains")
        reveal("No matching verified private server","contains")
        require(reveal("Allow automatic upload for this meeting").get("enabled")=="false","Unconfigured upload enabled")
        capture_idle();advance("UNCONSENTED_START");tap("Start meeting");capture_idle();offline("after unconsented Start")
        if args.observe_visual_only:
            upload_options(False);observe_visual_only();return
        if args.local_preferences_only or args.settings_only:
            local_preferences_only();return
        if args.observe_history or args.observe_media_only:
            upload_options(False);observe_local_history(media_only=args.observe_media_only);return
        # Previous implicit legacy history+server route intentionally disabled;
        # current explicit observed history/media routes above are unchanged.
        raise AssertionError("Unsupported synthetic scope")

    except Exception:
        emit_ui_stage(stage,"HOLD");raise
    finally:
        emit_ui_stage("CLEANUP","BEGIN")
        try:
            try:offline("final cleanup")
            finally:sh("rm","-f",dump_path)
        except Exception:
            emit_ui_stage("CLEANUP","HOLD");raise
        else:emit_ui_stage("CLEANUP","PASS")


if __name__=="__main__":
    main()
