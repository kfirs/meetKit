"""Strict owned, synthetic-only note observation. The caller performs physical UI taps."""
import base64,binascii,re,subprocess,time,xml.etree.ElementTree as ET
PACKAGE="com.inpersonmeetkit.app";HELPER="com.meetmekit.syntheticnote"
ATTRS={"package","resource-id","class","text","content-desc","visible-to-user","clickable","enabled","focused","focusable","scrollable","bounds"}
IDS={"capture_add_note":("android.widget.Button",{"Add note"},""),"capture_note":("android.widget.EditText",{"","Quick note","Synthetic fixture note A"},"Quick note"),"capture_save_note":("android.widget.Button",{"Save note"},""),"capture_mark":("android.widget.Button",{"Mark important moment"},"")}
ACTIVE_FAILURES=frozenset({"ACTIVE_MISSING","ACTIVE_SETTLING","ACTIVE_BOUND","ACTIVE_FOREIGN","ACTIVE_EDIT_FOCUS","ACTIVE_DUPLICATE","ACTIVE_CLASS","ACTIVE_STATUS_DESC","ACTIVE_STATUS","ACTIVE_TIMER","ACTIVE_ACTION","ACTIVE_BOUNDS"})
class NoteSnapshotHold(Exception):pass
def need(ok,code):
    if not ok:raise NoteSnapshotHold(code)
def parse(raw,active=False,adaptive=False):
    need(not adaptive or active,"SCOPE")
    need(type(raw) is bytes and 0<len(raw)<=24576,"OUTPUT")
    try:lines=raw.decode("ascii").splitlines()
    except UnicodeError:raise NoteSnapshotHold("ENCODING") from None
    codes=[x for x in lines if x.startswith("INSTRUMENTATION_CODE:")]
    results=[x for x in lines if x.startswith("INSTRUMENTATION_RESULT:")]
    need(len(codes)==len(results)==1,"RECEIPT_COUNT")
    if codes==["INSTRUMENTATION_CODE: 0"]:
        status=results[0].removeprefix("INSTRUMENTATION_RESULT: status=")
        need(status in {"CONNECT","ROOT_QUERY","ROOT_NOT_READY","ROOT_SCOPE","TRAVERSAL"} or active and status in ACTIVE_FAILURES,"HELPER_UNKNOWN")
        raise NoteSnapshotHold("HELPER_"+status)
    need(codes==["INSTRUMENTATION_CODE: -1"] and results[0].startswith("INSTRUMENTATION_RESULT: snapshot="),"RECEIPT_STATUS")
    try:b=base64.b64decode(results[0].split("snapshot=",1)[1],validate=True)
    except (ValueError,binascii.Error):raise NoteSnapshotHold("BASE64") from None
    need(0<len(b)<=16384 and b"<!DOCTYPE" not in b and b"<!ENTITY" not in b,"SCHEMA")
    try:root=ET.fromstring(b)
    except ET.ParseError:raise NoteSnapshotHold("SCHEMA") from None
    need(root.tag=="hierarchy" and not root.attrib and (8<=len(root)<=10 if adaptive else len(root)==(7 if active else 1)),"SCHEMA")
    region=root[0];seen=set()
    def shape(n):
        need(n.tag=="node" and set(n.attrib)==ATTRS and n.get("package")==PACKAGE and n.get("visible-to-user")=="true","SCOPE")
        need(all(n.get(k) in {"true","false"} for k in ("clickable","enabled","focused","focusable","scrollable")),"SCHEMA")
        m=re.fullmatch(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]",n.get("bounds",""))
        need(m is not None,"GEOMETRY");x,y,z,w=map(int,m.groups());need(0<=x<z<=720 and 0<=y<w<=1280,"GEOMETRY")
    if active:
        labels={"capture_photo":"Take photo","capture_add_note":"Add note","capture_mark":"Mark important moment","capture_pause":"Pause microphone","capture_finish":"Finish meeting"}
        extras=set()
        for n in root:
            shape(n);rid=n.get("resource-id");key=rid.removeprefix(PACKAGE+":id/")
            if adaptive and rid=="":
                txt=n.get("text");desc=n.get("content-desc")
                need(len(n)==0 and n.get("class")=="android.widget.TextView" and n.get("clickable")=="false","SCOPE")
                if txt=="Meeting elapsed (includes breaks)":
                    need(desc=="" and "caption" not in extras,"VALUE");extras.add("caption");continue
                m=re.fullmatch(r"Persisted (note|highlight) entry, meeting elapsed (unavailable|(?:0|[1-9][0-9]{0,5}) seconds including breaks)",desc)
                need(m is not None and m[1] not in extras,"VALUE");extra_type="Note" if m[1]=="note" else "Mark"
                if m[2]=="unavailable":want=extra_type+"\nTime ?"
                else:
                    seconds=int(m[2].split()[0]);need(seconds<360000,"VALUE")
                    offset=f"{seconds//60:02d}:{seconds%60:02d}" if seconds<3600 else f"{seconds//3600}h{seconds%3600//60:02d}m"
                    want=extra_type+"\n+"+offset
                need(txt==want,"VALUE");extras.add(m[1]);continue
            need(len(n)==0 and rid==PACKAGE+":id/"+key and key not in seen,"SCOPE");seen.add(key)
            txt=n.get("text");desc=n.get("content-desc");cls=n.get("class")
            if key=="capture_status":
                need(cls=="android.widget.TextView" and desc=="" and txt in {"Microphone recording\nSynthetic product capture A","Paused · microphone off\nSynthetic product capture A"},"VALUE")
            elif key=="capture_elapsed":
                need(cls=="android.widget.TextView" and re.fullmatch(r"(?:[0-9]{2,}:)?[0-5][0-9]:[0-5][0-9]",txt) and desc=="Meeting elapsed (includes breaks): "+txt,"VALUE")
            else:
                need(key in labels and cls=="android.widget.Button" and desc=="" and (txt==labels[key] or key=="capture_pause" and txt=="Resume recording"),"VALUE")
        need(seen==set(labels)|{"capture_status","capture_elapsed"} and (not adaptive or "caption" in extras),"SCOPE")
        return root
    shape(region);need(region.get("class")=="android.widget.ScrollView" and region.get("scrollable") in {"true","false"} and region.get("resource-id")==region.get("text")==region.get("content-desc")=="" and len(region)<=4,"SCOPE")
    for n in region:
        shape(n);rid=n.get("resource-id");k=rid.removeprefix(PACKAGE+":id/")
        need(len(n)==0 and rid==PACKAGE+":id/"+k and k in IDS and k not in seen,"SCOPE");seen.add(k)
        cls,text,desc=IDS[k];need(n.get("class")==cls and n.get("text") in text and n.get("content-desc")==desc,"VALUE")
    return root
def read(serial,own,runner=subprocess.run,*,active=False,adaptive=False):
    need(not adaptive or active,"SCOPE")
    need(serial=="emulator-5554" and own() is True,"WINDOW")
    cmd=["adb","-s",serial,"shell","-T","am","instrument","-w","-r"]+(["-e","mode","adaptive" if adaptive else "active"] if active else [])+[HELPER+"/.NoteSnapshot"]
    try:r=runner(cmd,input=b"",stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=8)
    except subprocess.TimeoutExpired:raise NoteSnapshotHold("TIMEOUT") from None
    except subprocess.CalledProcessError:raise NoteSnapshotHold("COMMAND") from None
    except OSError:raise NoteSnapshotHold("READ") from None
    need(not r.stderr,"STDERR")
    tree=parse(r.stdout,active=active,adaptive=adaptive);need(own() is True,"WINDOW")
    return tree

def read_fresh(serial,own,*,reader=read,sleep=time.sleep,on_retry=lambda _:None,active=False):
    """Bounded fresh retry only after explicit null-root result. No gestures."""
    for attempt in range(3):
        need(own() is True,"WINDOW")
        try:result=reader(serial,own)
        except NoteSnapshotHold as exc:
            need(own() is True,"WINDOW")
            if str(exc) not in ({"HELPER_ROOT_NOT_READY","HELPER_ACTIVE_MISSING","HELPER_ACTIVE_SETTLING"} if active else {"HELPER_ROOT_NOT_READY"}) or attempt==2:raise
            on_retry(str(exc));sleep(.35);continue
        need(own() is True,"WINDOW")
        return result
    raise AssertionError("unreachable")
