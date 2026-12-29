"""Pure synthetic provider and safe visible selector/ZIP proof; not a camera API."""
import base64,hashlib,io,json,re,shlex,zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

PACKAGE="com.inpersonmeetkit.app"
FIXTURE="com.meetmekit.syntheticcamera"
FIXTURE_LABEL="MeetMeKit synthetic camera fixture"
TITLE="Synthetic product capture A"
FIXTURE_COMPONENT=FIXTURE+"/.SyntheticCameraActivity"
RESOLVER_COMPONENT="android/com.android.internal.app.ResolverActivity"
DOCUMENTS_COMPONENTS={"com.android.documentsui/.picker.PickActivity","com.android.documentsui/com.android.documentsui.picker.PickActivity","com.google.android.documentsui/.picker.PickActivity","com.google.android.documentsui/com.android.documentsui.picker.PickActivity"}
ID=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
MAX_MANIFEST=128*1024
MAX_ZIP=10*1024*1024

class CameraHold(Exception):pass

def require(ok,reason):
    if not ok:raise CameraHold(reason)

def valid_id(value):
    return isinstance(value,str) and ID.fullmatch(value) is not None and value!="00000000-0000-0000-0000-000000000000"

def fixture_bytes():
    path=Path(__file__).resolve().parents[2]/"experiments/product-camera-provider-smoke/fixture/fixture.json"
    f=json.loads(path.read_text())
    jpeg=base64.b64decode(f["jpeg_b64"],validate=True);late=bytes.fromhex(f["late_hex"])
    require((f["width"],f["height"])==(160,120) and 4<len(jpeg)<16384 and jpeg[:2]==b"\xff\xd8" and jpeg[-2:]==b"\xff\xd9" and hashlib.sha256(jpeg).hexdigest()==f["sha256"] and late==b"MEETMEKIT_SYNTHETIC_LATE_FD","FIXTURE_BYTES")
    return jpeg,late

def journal(raw,meeting):
    require(valid_id(meeting) and len(raw)<=MAX_MANIFEST,"CAMERA_JOURNAL_LIMIT")
    try:j=json.loads(raw)
    except (ValueError,UnicodeError):raise CameraHold("CAMERA_JOURNAL_INVALID") from None
    require(isinstance(j,dict) and j.get("meeting_id")==meeting and j.get("title")==TITLE and j.get("consent") is True and j.get("automatic_upload") is False and not j.get("endpoint") and not j.get("token_key"),"CAMERA_JOURNAL_SCOPE")
    require(j.get("recovery_required") is True and j.get("camera_original_upload_opt_in") is False,"CAMERA_LOCAL_ONLY")
    items=j.get("items");sources=j.get("retained_camera_sources")
    require(isinstance(items,list) and len(items)<=8 and all(isinstance(i,dict) for i in items) and isinstance(sources,list) and 1<=len(sources)<=2 and all(isinstance(x,dict) and set(x)=={"id","retention"} and valid_id(x["id"]) and x["retention"]=="unverified camera source; no cleanup proof" for x in sources),"CAMERA_RETAINED_METADATA")
    ids=[r["id"] for r in sources];require(len(set(ids))==len(ids),"CAMERA_SOURCE_DUPLICATE")
    return j,ids

def pending(raw,meeting,previous):
    j,ids=journal(raw,meeting);p=j.get("open_photo")
    require(j.get("state")=="recording" and isinstance(p,dict) and p.get("stage_version")==1 and valid_id(p.get("id")) and type(p.get("request")) is int and 0x4000<=p["request"]<=0x7fff and p.get("filename")==p["id"]+".jpg","CAMERA_REQUEST")
    require(ids==[x[0] for x in previous]+[p["id"]] and (not previous or p["request"]>previous[-1][1]),"CAMERA_REQUEST_STALE")
    require(not any(i.get("id")==p["id"] for i in j["items"]),"CAMERA_PREMATURE_COMMIT")
    return p["id"],p["request"]

def snapshot(raw,meeting,expected,state=None):
    j,ids=journal(raw,meeting)
    require("open_photo" not in j and ids==[x[0] for x in expected] and (state is None or j.get("state")==state),"CAMERA_RETURN_JOURNAL")
    photos=[i for i in j["items"] if i.get("kind")=="photo"]
    jpeg,_=fixture_bytes();p=photos[0] if len(photos)==1 else {}
    require(len(photos)==1 and p.get("id")==expected[0][0] and p.get("filename")==expected[0][0]+".jpg" and p.get("mime")=="image/jpeg" and p.get("size_bytes")==len(jpeg) and p.get("sha256")==hashlib.sha256(jpeg).hexdigest(),"CAMERA_COMMITTED_SNAPSHOT")
    return p

PRODUCT_COMPONENT=PACKAGE+"/.MainActivity"

def normalize_component(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+",value):return None
    pkg,cls=value.split("/",1)
    if cls.startswith(pkg+"."):cls=cls[len(pkg):]
    return pkg+"/"+cls

def exact_component(raw):
    """Both current native window and focused owning Activity, never package-only."""
    win=re.findall(r"(?m)^\s*mCurrentFocus=Window\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+)\}\s*$",raw)
    app=re.findall(r"(?m)^\s*mFocusedApp=ActivityRecord\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+) t[0-9]+\}\s*$",raw)
    # Duplicate or malformed focus evidence must not collapse to a positive.
    if len(re.findall(r"(?m)^\s*mCurrentFocus=",raw))!=1 or len(re.findall(r"(?m)^\s*mFocusedApp=",raw))!=1:return None
    if len(win)!=1 or len(app)!=1:return None
    a,b=normalize_component(win[0]),normalize_component(app[0])
    return a if a and a==b else None

def safe_tree(tree,pkg,safe):
    """Only owner nodes in touch-safe display; known system bars outside it."""
    from product_usability_observer import box,valid
    owned=0
    for n in tree.iter("node"):
        if n.get("visible-to-user")=="false":continue
        other=n.get("package","")
        if other==pkg:owned+=1;continue
        require(other=="com.android.systemui","CAMERA_FOREIGN_TREE")
        b=box(n.get("bounds",""))
        require(valid(b),"CAMERA_OVERLAY_BOUNDS")
        require(not (b[0]<safe[2] and safe[0]<b[2] and b[1]<safe[3] and safe[1]<b[3]),"CAMERA_OVERLAY")
    require(owned>0,"CAMERA_OWNER_TREE")
    return tree

def stable_bounds(one,two,safe1,safe2,min_dp,dpi):
    from product_usability_observer import inside
    require(safe1==safe2 and one==two and inside(two,safe2),"CAMERA_TARGET_CHANGED")
    require((two[2]-two[0])*160>=min_dp*dpi and (two[3]-two[1])*160>=min_dp*dpi,"CAMERA_TARGET_MINIMUM")
    return point(two)

def bounds(node,min_px=64):
    b=re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",node.get("bounds",""))
    if not b:return None
    x1,y1,x2,y2=map(int,b.groups())
    if not(0<=x1<x2<=720 and 0<=y1<y2<=1280 and min(x2-x1,y2-y1)>=min_px):return None
    return x1,y1,x2,y2

def point(b):return ((b[0]+b[2])//2,(b[1]+b[3])//2)

def button(tree,package,label,resource=None,min_px=64,description=None):
    # Native framework buttons can expose their all-caps painted label.
    labels={label}
    if resource in {"android:id/button1","android:id/button_once",package+":id/action_menu_save"}:labels.add(label.upper())
    found=[n for n in tree.iter("node") if n.get("package")==package and n.get("text") in labels and n.get("class")=="android.widget.Button" and n.get("visible-to-user")!="false"]
    require(len(found)<=1,"CAMERA_CONTROL_AMBIGUOUS")
    if not found:return None
    n=found[0]
    if resource and n.get("resource-id")!=resource:return None
    if description is not None and n.get("content-desc")!=description:return None
    b=bounds(n,min_px)
    return b if b and n.get("enabled")=="true" and n.get("clickable")=="true" else None

def resolver_row(tree):
    children={c:p for p in tree.iter("node") for c in p if c.tag=="node"}
    labels=[n for n in tree.iter("node") if n.get("package")=="android" and n.get("text")==FIXTURE_LABEL and n.get("visible-to-user")!="false"]
    require(len(labels)<=1,"CAMERA_RESOLVER_AMBIGUOUS")
    if not labels:return None
    n=labels[0]
    for _ in range(4):
        if n.get("package")!="android":return None
        if n.get("clickable")=="true" and n.get("enabled")=="true":
            b=bounds(n)
            if b and len([x for x in n.iter("node") if x.get("text")==FIXTURE_LABEL])==1:return b
            return None
        n=children.get(n)
        if n is None:return None
    return None

def resolver_selected(tree):
    parents={c:p for p in tree.iter("node") for c in p if c.tag=="node"}
    rows=[n for n in tree.iter("node") if n.get("package")=="android" and n.get("text")==FIXTURE_LABEL and n.get("visible-to-user")!="false"]
    require(len(rows)<=1,"CAMERA_RESOLVER_AMBIGUOUS")
    if not rows:return False
    n=rows[0]
    for _ in range(4):
        if n.get("package")!="android":return False
        if n.get("selected")=="true" or n.get("checked")=="true":return True
        if n.get("clickable")=="true":return False
        n=parents.get(n)
        if n is None:return False
    return False

def exact_visible(tree,package,text):
    return len([n for n in tree.iter("node") if n.get("package")==package and n.get("text")==text and n.get("visible-to-user")!="false" and bounds(n,1)])==1

def photo_modal(tree,safe,dpi):
    """Native saved-photo title and message intentionally have identical text.
    Recognize each exact resource plus the exact owned image and Close controls.
    """
    from product_usability_observer import inside
    owned=[n for n in tree.iter("node") if n.get("package")==PACKAGE and n.get("visible-to-user")!="false"]
    def exact(rid,cls,key,value,minimum=1):
        byid=[n for n in owned if n.get("resource-id")==rid]
        require(len(byid)<=1,"CAMERA_PHOTO_MODAL_AMBIGUOUS")
        if not byid:return None
        n=byid[0];b=bounds(n,minimum)
        if n.get("class")!=cls or n.get(key)!=value or not inside(b,safe):return None
        return b
    title=exact("android:id/alertTitle","android.widget.TextView","text","Saved local photo")
    caption=exact("android:id/message","android.widget.TextView","text","Saved local photo")
    image=exact(PACKAGE+":id/photo_image","android.widget.ImageView","content-desc","Saved local photo")
    close=button(tree,PACKAGE,"Close",PACKAGE+":id/photo_close",min_px=48*dpi//160)
    if not(title and caption and image and close and inside(close,safe)):return None
    return title,caption,image,close

def photo_return_evidence(tree,safe,row_desc):
    """Mirror prior actual photo Close proof: exact row or exact selected heading+Back.
    Do not interpret modal absence alone as a return.
    """
    from product_usability_observer import inside
    owned=[n for n in tree.iter("node") if n.get("package")==PACKAGE]
    def byid(r):return [n for n in owned if n.get("resource-id")==PACKAGE+":id/"+r]
    if byid("photo_image") or byid("photo_close"):return "MODAL"
    def visible(n):return n.get("visible-to-user")!="false" and inside(bounds(n,1),safe)
    headings=[n for n in byid("history_selected_heading") if visible(n)]
    rows=[n for n in byid("photo_view") if n.get("content-desc")==row_desc]
    backs=[n for n in byid("history_back") if n.get("text")=="Back to previous meetings"]
    require(len(headings)<=1 and len(rows)<=1 and len(backs)<=1,"CAMERA_PHOTO_RETURN_AMBIGUOUS")
    require(not headings or headings[0].get("text")==TITLE,"CAMERA_PHOTO_WRONG_MEETING")
    def actionable(n):return visible(n) and n.get("enabled")=="true" and n.get("clickable")=="true"
    if len(rows)==1 and actionable(rows[0]):return "ROW_VISIBLE"
    if len(headings)==1 and len(backs)==1 and actionable(backs[0]):return "HEADER_BACK_VISIBLE"
    return "NOT_READY"

def validate_zip(data,stored,meeting,expected):
    require(0<len(data)<=MAX_ZIP,"CAMERA_ZIP_LIMIT")
    j,ids=journal(stored,meeting)
    require(ids==[x[0] for x in expected] and j.get("state")=="finished","CAMERA_ZIP_SCOPE")
    saved={x["filename"]:x for x in j["items"] if x.get("kind") in {"audio","photo"}}
    require(len(saved)==3,"CAMERA_ZIP_COUNTS")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos=archive.infolist();names=[x.filename for x in infos]
        require(len(names)==4 and set(names)==set(saved)|{"meeting.json"} and all(not x.is_dir() for x in infos),"CAMERA_ZIP_UNEXPECTED_ENTRY")
        for x in infos:
            limit=MAX_MANIFEST if x.filename=="meeting.json" else int(saved[x.filename]["size_bytes"])
            require(0<x.file_size<=limit,"CAMERA_ZIP_SIZE")
        exported=json.loads(archive.read("meeting.json"))
        require(set(exported)=={"meeting_id","title","started_at","ended_at","consent","items","recovery_required","unverified_local_media","retained_unverified_camera_source_count"} and exported["retained_unverified_camera_source_count"]==2 and exported["unverified_local_media"]==[] and exported["recovery_required"] is True and all(exported[k]==j[k] for k in ("meeting_id","title","started_at","ended_at","consent","items")),"CAMERA_ZIP_METADATA")
        for name,item in saved.items():
            contents=archive.read(name);require(len(contents)==item["size_bytes"] and hashlib.sha256(contents).hexdigest()==item["sha256"],"CAMERA_ZIP_DIGEST")

def late_receipt(raw,accepted):
    """Finite status, never echo data or infer denial from an unknown outcome."""
    require(type(accepted) is bool,"CAMERA_RECEIPT_SCOPE")
    if raw is None or raw==b"":return "UNAVAILABLE"
    if type(raw) is not bytes or len(raw)>64:return "INVALID"
    try:status=raw.decode("ascii")
    except UnicodeError:return "INVALID"
    if re.fullmatch(r"(SAVE|CANCEL)_APPEND_(OK|FAILED)_CLOSE_(OK|FAILED)_REOPEN_(DENIED|OPEN|UNKNOWN)",status) is None:return "INVALID"
    if not status.startswith(("SAVE" if accepted else "CANCEL")+"_"):return "WRONG_PHASE"
    return status

def receipt_probe_command(pid):
    require(valid_id(pid),"CAMERA_RECEIPT_SCOPE")
    path="files/receipt-"+pid
    command=("p="+shlex.quote(path)+"; "
             "if [ -L \"$p\" ]; then printf INVALID; "
             "elif [ ! -e \"$p\" ]; then printf ABSENT; "
             "elif [ ! -f \"$p\" ]; then printf INVALID; "
             "else printf 'PRESENT\\n'; head -c 65 \"$p\"; fi")
    return command


def late_receipt_probe(raw,accepted):
    """Only explicit absent base file can be polled; empty published file is invalid."""
    require(type(accepted) is bool,"CAMERA_RECEIPT_SCOPE")
    if raw==b"ABSENT":return "ABSENT"
    if type(raw) is not bytes or not raw.startswith(b"PRESENT\n"):return "INVALID"
    result=late_receipt(raw[len(b"PRESENT\n"):],accepted)
    return "INVALID" if result=="UNAVAILABLE" else result


def late_bytes(actual,expected,initial=None):
    """Only compare bounded exact synthetic byte arrays; return no contents."""
    require(type(actual) is bytes and type(expected) is bytes and (initial is None or type(initial) is bytes),"CAMERA_DIAG_SCOPE")
    if actual==expected:return "EXACT"
    if initial is not None and actual==initial:return "INITIAL"
    return "OTHER"
