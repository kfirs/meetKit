"""Dedicated exact stock Camera2 / software-only emulator scope. Not a physical camera tool."""
import hashlib,io,json,os,re,subprocess,tempfile,zipfile
from pathlib import Path
import product_camera_provider_contract as C
import product_usability_observer as U

STOCK="com.android.camera2"
STOCK_COMPONENT=STOCK+"/com.android.camera.CaptureActivity"
STOCK_BRANCH="refs/heads/codex/meetmekit-stock-camera-qualification"
MAX_JPEG=32*1024*1024
MAX_ZIP=42*1024*1024
class Hold(RuntimeError):pass
def need(ok,reason):
    if not ok:raise Hold(reason)

def stock_resolver(raw,system_list,paths):
    parts=raw.strip().splitlines()
    need(bool(parts) and parts[-1]==STOCK_COMPONENT and system_list.strip()=="package:"+STOCK,"STOCK_CAMERA_RESOLVER")
    p=paths.strip().splitlines()
    need(len(p)==1 and re.fullmatch(r"package:/(?:system(?:/product|/system_ext)?|product|system_ext)/(?:app|priv-app)/Camera2/Camera2\.apk",p[0]),"STOCK_CAMERA_NOT_PREINSTALLED")
    return STOCK_COMPONENT

def launch_args(args,avd):
    expected=["-avd",avd,"-no-metrics","-no-window","-accel","on","-gpu","swiftshader_indirect","-no-snapshot","-no-boot-anim","-camera-back","virtualscene","-camera-front","none","-port","5554"]
    return len(args)==len(expected)+1 and args[1:]==expected

def verify_stock_host_emulator(pid,netns,avd,serial,sdk):
    from product_settings_smoke import (_same_host_namespace,_host_privilege,_host_executable,_host_env,verify_isolated_network,network_lines,HostBoundaryHold)
    # Exact original capture boundary; the ONLY additional permitted media source
    # here is fixed pinned SDK software virtualscene. No shared verifier changes.
    stage="IDENTITY"
    try:
        need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="kfirs/meetKit" and os.environ.get("GITHUB_REF")==STOCK_BRANCH and type(pid) is int and pid>1 and serial=="emulator-5554" and avd=="MeetMeKitVirtualCapture" and re.fullmatch(r"[A-Za-z0-9_-]+",netns),"Identity")
        sdk=sdk.resolve(strict=True);proc=Path("/proc")/str(pid)
        def identity(p):
            st=p.stat();return st.st_dev,st.st_ino
        stage="NAMESPACE";need(_same_host_namespace(identity(Path("/proc/self/ns/net")),identity(proc/"ns/net"),identity(Path("/run/netns")/netns)),"Namespace")
        stage="PRIVILEGE";uid=os.getuid();need(os.geteuid()==uid,"UID")
        _host_privilege(Path("/proc/self/status").read_text(),uid);_host_privilege((proc/"status").read_text(),uid)
        stage="EXECUTABLE";executable=(proc/"exe").resolve(strict=True);need(_host_executable(executable,sdk),"Executable")
        stage="ARGV";args=(proc/"cmdline").read_bytes().decode().rstrip("\0").split("\0")
        need(Path(args[0]).resolve()==executable and launch_args(args,avd),"Exact virtualscene args")
        stage="MEDIA";need(not Path("/dev/snd").exists() and not list(Path("/dev").glob("video*")) and not list(Path("/dev").glob("media*")) and not Path("/dev/v4l").exists(),"Host media")
        stage="ENVIRONMENT"
        with (proc/"environ").open("rb") as f:raw=f.read(65537)
        _host_env(raw,pid,sdk,True)
        stage="ADB_OVERRIDE";need(not any(os.environ.get(k) for k in ("ADB_SERVER_SOCKET","ANDROID_ADB_SERVER_ADDRESS","ANDROID_ADB_SERVER_PORT","ADB_SERVER_HOST","ADB_SERVER_PORT")),"ADB")
        stage="HOST_NETWORK";out=lambda *a:subprocess.check_output(["ip",*a],text=True,timeout=5)
        links=out("-o","link","show");need(len(network_lines(links,"host links"))==1,"Host only loopback")
        verify_isolated_network(links,out("-o","-4","addr","show"),out("-o","-6","addr","show"),out("-o","-4","route","show","table","all"),out("-o","-6","route","show","table","all"))
        return True
    except (Hold,AssertionError,OSError,UnicodeError,ValueError,subprocess.SubprocessError):raise HostBoundaryHold(stage) from None

NATIVE_DIALOG_IDS={"android:id/alertTitle","android:id/button1","android:id/button2","android:id/button3","android:id/buttonPanel","android:id/parentPanel"}
def native_dialog_nodes(tree):
    # Treat ambiguous own native dialog evidence as blocking; only explicit
    # false visibility excludes a node. Never select a control behind a modal.
    return [n for n in tree.iter("node") if n.get("resource-id") in NATIVE_DIALOG_IDS and n.get("visible-to-user")!="false"]

# Official Camera2 resources/descriptions; no text-only or arbitrary icon fallback.
# Camera2's ShutterButton extends ImageView and inherits the framework's
# accessibility class name (android.widget.ImageView); the exact resource
# and content description still distinguish it from other clickable images.
STOCK_CONTROLS={"SHUTTER":("shutter_button","Shutter",{"android.widget.ImageButton","com.android.camera.ShutterButton","android.widget.ImageView"}),
                "DONE":("done_button","Review done",{"android.widget.ImageButton"}),
                "CANCEL":("cancel_button","Review cancel",{"android.widget.ImageButton"})}
def stock_target(tree,safe,action,dpi=320):
    need(action in STOCK_CONTROLS,"STOCK_CONTROL_SCOPE")
    need(not native_dialog_nodes(tree),"STOCK_NATIVE_DIALOG_BLOCKS_CONTROL")
    ident,desc,classes=STOCK_CONTROLS[action]
    nodes=[n for n in tree.iter("node") if n.get("package")==STOCK and n.get("resource-id")==STOCK+":id/"+ident and n.get("visible-to-user")!="false"]
    need(len(nodes)<=1,"STOCK_CONTROL_AMBIGUOUS")
    if not nodes:return None
    n=nodes[0];b=C.bounds(n,48*dpi//160)
    if n.get("class") not in classes or n.get("content-desc")!=desc or n.get("enabled")!="true" or n.get("clickable")!="true" or not U.inside(b,safe):return None
    return b

def stock_control_diagnostic(tree,safe,action,dpi=320):
    """Read-only finite reasons, NEVER selecting an alternate camera control."""
    need(action in STOCK_CONTROLS,"STOCK_CONTROL_SCOPE")
    if native_dialog_nodes(tree):return "NATIVE_DIALOG"
    ident,desc,classes=STOCK_CONTROLS[action]
    owned=[n for n in tree.iter("node") if n.get("package")==STOCK]
    visible=[n for n in owned if n.get("visible-to-user")!="false"]
    found=[n for n in owned if n.get("resource-id")==STOCK+":id/"+ident]
    rows=[n for n in found if n.get("visible-to-user")!="false"]
    if len(rows)>1:return "ID_AMBIGUOUS"
    if not rows:
        if found:return "ID_HIDDEN"
        if any(n.get("content-desc")==desc for n in visible):return "DESCRIPTION_ONLY"
        stock_ids={n.get("resource-id") for n in visible}
        if STOCK+":id/bottombar_capture" in stock_ids:return "CAPTURE_BAR_ONLY"
        if STOCK+":id/shutter_cancel_button" in stock_ids:return "CANCEL_BAR_ONLY"
        return "ID_ABSENT"
    n=rows[0]
    if n.get("class") not in classes:return "CLASS_MISMATCH"
    if n.get("content-desc")!=desc:return "DESCRIPTION_MISMATCH"
    if n.get("enabled")!="true":return "DISABLED"
    if n.get("clickable")!="true":return "NOT_CLICKABLE"
    b=C.bounds(n,1)
    if b is None:return "BOUNDS_INVALID"
    if min(b[2]-b[0],b[3]-b[1])<48*dpi//160:return "TARGET_SMALL"
    if not U.inside(b,safe):return "UNSAFE_INSETS"
    return "READY"

def location_decline(tree,safe):
    # Known first-run Camera2 prompt: explicitly refuse location tagging only.
    modal=native_dialog_nodes(tree)
    if not modal:return None
    need(all(n.get("package")==STOCK for n in modal),"STOCK_LOCATION_DIALOG")
    labels=[n for n in modal if n.get("resource-id")=="android:id/alertTitle"]
    need(len(labels)==1,"STOCK_LOCATION_DIALOG")
    title=labels[0]
    need(title.get("text")=="Remember photo locations?" and title.get("class")=="android.widget.TextView" and U.inside(C.bounds(title,1),safe),"STOCK_LOCATION_DIALOG")
    buttons=[n for n in modal if n.get("resource-id") in {"android:id/button1","android:id/button2","android:id/button3"}]
    need(len(buttons)<=2 and len({n.get("resource-id") for n in buttons})==len(buttons) and all(n.get("resource-id")!="android:id/button3" for n in buttons),"STOCK_LOCATION_DIALOG")
    rows=[n for n in buttons if n.get("resource-id")=="android:id/button2" and n.get("text") in {"No thanks","NO THANKS","No, thanks","NO, THANKS"} and n.get("class")=="android.widget.Button" and n.get("enabled")=="true" and n.get("clickable")=="true"]
    need(len(rows)==1,"STOCK_LOCATION_DECLINE")
    b=C.bounds(rows[0],64);need(U.inside(b,safe),"STOCK_LOCATION_TARGET");return b

def snapshot(raw,meeting,expected,state=None):
    j,ids=C.journal(raw,meeting)
    need("open_photo" not in j and ids==[x[0] for x in expected] and (state is None or j.get("state")==state),"STOCK_RETURN_JOURNAL")
    photos=[i for i in j["items"] if i.get("kind")=="photo"];p=photos[0] if len(photos)==1 else {}
    need(len(photos)==1 and p.get("id")==expected[0][0] and p.get("filename")==expected[0][0]+".jpg" and p.get("mime")=="image/jpeg" and type(p.get("size_bytes")) is int and 4<=p["size_bytes"]<=MAX_JPEG and isinstance(p.get("sha256"),str) and re.fullmatch(r"[0-9a-f]{64}",p["sha256"]),"STOCK_COMMITTED_PHOTO")
    return p

def verify_photo_bytes(data,item):
    need(type(data) is bytes and len(data)==item["size_bytes"] and hashlib.sha256(data).hexdigest()==item["sha256"] and data[:2]==b"\xff\xd8" and data[-2:]==b"\xff\xd9","STOCK_PHOTO_DIGEST_OR_JPEG")
    return True

def validate_jpeg(data,item):
    verify_photo_bytes(data,item)
    with tempfile.TemporaryDirectory(prefix="meetkit-stock-virtualscene-only-") as d:
        p=Path(d)/"synthetic.jpg";p.write_bytes(data)
        probe=subprocess.run(["/usr/bin/ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=codec_name,width,height","-of","json",str(p)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=False)
        need(probe.returncode==0 and not probe.stderr and 0<len(probe.stdout)<=4096,"STOCK_JPEG_PROBE")
        streams=json.loads(probe.stdout).get("streams");need(isinstance(streams,list) and len(streams)==1,"STOCK_JPEG_STREAM")
        v=streams[0];w=v.get("width");h=v.get("height")
        need(v.get("codec_name")=="mjpeg" and type(w) is int and type(h) is int and 0<w and 0<h and w*h<=20_000_000,"STOCK_JPEG_DIMENSIONS")
        result=subprocess.run(["/usr/bin/ffmpeg","-v","error","-xerror","-err_detect","explode","-i",str(p),"-map","0:v:0","-f","null","-"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=False)
        need(result.returncode==0 and not result.stdout and not result.stderr,"STOCK_JPEG_DECODE")
        return w,h

def stock_source_safe(raw,width,height):
 """Exact stock immersive insets; only positively hidden bars cease occluding."""
 box,valid,inside=U.box,U.valid,U.inside
 need(type(raw) is str and 0<len(raw)<=2000000,"INSETS_BOUNDED")
 # API35 AOSP InsetsState.dump uses Rect.toString for display frame,
 # InsetsSource.dump uses Rect.toShortString and the id/type form.
 # Scope to WindowInsetsStateController's authoritative state, not provider
 # or window-specific historical states. No inferred or guessed insets.
 lines=raw.splitlines()
 displays=[i for i,l in enumerate(lines) if re.match(r"^[ ]*Display: mDisplayId=\d+\b",l)]
 need(len(displays)==1 and re.match(r"^[ ]*Display: mDisplayId=0\b",lines[displays[0]]) is not None,"INSETS_DISPLAY")
 controllers=[i for i,l in enumerate(lines) if l.strip()=="WindowInsetsStateController"]
 need(len(controllers)==1 and controllers[0]>displays[0],"INSETS_CONTROLLER")
 c=controllers[0];prefix=lines[c][:-len("WindowInsetsStateController")]
 need(re.fullmatch(r" *",prefix) is not None and lines[displays[0]].startswith(prefix+"Display:"),"INSETS_CONTROLLER")
 # Actual API35 emulator diagnostic run52609702528 observed 2/4/6/8
 # spaces: display/controller, state/control map, fields, source rows.
 state_prefix=prefix+"  "
 need(c+1<len(lines) and lines[c+1]==state_prefix+"InsetsState" and sum(l.strip()=="InsetsState" for l in lines)==1,"INSETS_STATE_HEADER")
 end=c+2
 while end<len(lines) and lines[end].startswith(state_prefix+"  "):end+=1
 # The state dump ends before controller's Control map/provider descriptions.
 need(end<len(lines) and lines[end]==state_prefix+"Control map:","INSETS_STATE_END")
 state=lines[c+2:end];full=(0,0,width,height)
 frames=[l for l in state if l.strip().startswith("mDisplayFrame=")]
 need(len(frames)==1,"INSETS_SCREEN_MISSING_OR_DUPLICATE")
 need(re.fullmatch(r" *mDisplayFrame=Rect\(-?\d+, -?\d+ - -?\d+, -?\d+\)",frames[0]) is not None,"INSETS_SCREEN_FORMAT")
 need(frames==[state_prefix+f"  mDisplayFrame=Rect(0, 0 - {width}, {height})"],"INSETS_SCREEN")
 rows={};source_prefix=state_prefix+"    InsetsSource "
 short=r"\[-?\d+,-?\d+\]\[-?\d+,-?\d+\]"
 long=r"Rect\(-?\d+, -?\d+ - -?\d+, -?\d+\)"
 bounds=r"(?:null|\[(?:"+long+r"(?:, "+long+r")*)?\])"
 pattern=r"InsetsSource id=([0-9a-f]{1,8}) type=([A-Za-z]+) frame=("+short+r")(?: visibleFrame=("+short+r"))? visible=(true|false) flags=[A-Z_|]* sideHint=(NONE|LEFT|TOP|RIGHT|BOTTOM|UNKNOWN:-?\d+) boundingRects="+bounds
 for line in state:
  if not line.strip().startswith("InsetsSource"):continue
  need(line.startswith(source_prefix),"INSETS_SOURCE_ROW")
  m=re.fullmatch(pattern,line[len(state_prefix)+4:])
  need(m is not None,"INSETS_SOURCE_ROW")
  identity,kind,frame,visible_frame,v,hint=m.groups();b=box(frame)
  need(b is not None and identity not in rows,"INSETS_CONFLICT")
  occluding={"statusBars","navigationBars","displayCutout","ime","captionBar","windowDecor","systemOverlays"}
  non_occluding={"systemGestures","mandatorySystemGestures","tappableElement"}
  need(kind in occluding|non_occluding,"INSETS_FORMAT")
  # Rect permits empty or inverted coordinates. Do not interpret an inverted
  # rect as no obstruction. Empty geometry is admissible only when hidden
  # or representing a non-occluding system gesture/tappable source.
  need(b[0]<=b[2] and b[1]<=b[3],"INSETS_FRAME")
  if v=="true" and kind in occluding:need(valid(b),"INSETS_FRAME")
  if valid(b):need(inside(b,full),"INSETS_FRAME")
  if visible_frame is not None:
   visible_box=box(visible_frame)
   need(visible_box is not None and visible_box[0]<=visible_box[2] and visible_box[1]<=visible_box[3],"INSETS_FRAME")
   if valid(visible_box):need(inside(visible_box,b) and inside(visible_box,full),"INSETS_FRAME")
   if v=="true" and kind in occluding:need(valid(visible_box),"INSETS_FRAME")
  if kind in {"captionBar","windowDecor","systemOverlays"} and v=="true":
   raise Hold("INSETS_NONEDGE")
  rows[identity]=(kind,b,v=="true",hint)
 # Both exact bar sources must be present even when positively hidden.
 # The API35 InsetsSource visible inset returns none for mVisible=false.
 bars=[(k,b,v,h) for k,b,v,h in rows.values() if k in {"statusBars","navigationBars"}]
 need(len(bars)==2 and {k for k,_,_,_ in bars}=={"statusBars","navigationBars"} and all(valid(b) for _,b,_,_ in bars),"STOCK_INSETS_BARS")
 # Validate every bar before any visibility filtering. Hidden geometry is
 # still authoritative state evidence and cannot be malformed/interior.
 for kind,fr,_visible,hint in bars:
  need(inside(fr,full),"INSETS_FRAME")
  x1,y1,x2,y2=fr
  if kind=="statusBars":
   need(y1==0 and y2<height and hint=="TOP","STOCK_INSETS_BAR_EDGE")
  elif x2-x1>=width//2:
   need(y2==height and y1>0 and hint=="BOTTOM","STOCK_INSETS_BAR_EDGE")
  else:
   need((x1==0 and x2<width and hint=="LEFT") or (x2==width and x1>0 and hint=="RIGHT"),"STOCK_INSETS_BAR_EDGE")
 # Do not infer a gesture exclusion from missing evidence. Reserve EVERY
 # nonempty gesture/tappable/cutout frame independently of bar visibility.
 gesture={"mandatorySystemGestures","systemGestures","tappableElement"}
 for kind in gesture:
  need(sum(k==kind for k,_,_,_ in rows.values())>=2,"STOCK_INSETS_GESTURES_MISSING")
 need(any(k=="mandatorySystemGestures" and valid(b) for k,b,_,_ in rows.values()),"STOCK_INSETS_GESTURES_EMPTY")
 reserved=[(k,b,h) for k,b,v,h in rows.values() if valid(b) and ((k in {"statusBars","navigationBars","ime"} and v) or k in gesture|{"displayCutout"})]
 l,t,r,b=full
 for kind,fr,hint in reserved:
  need(inside(fr,full),"INSETS_FRAME");x1,y1,x2,y2=fr
  edges=[]
  if y1==0:edges.append(("top",y2))
  if y2==height:edges.append(("bottom",y1))
  if x1==0:edges.append(("left",x2))
  if x2==width:edges.append(("right",x1))
  if kind=="statusBars":edges=[e for e in edges if e[0]=="top"]
  elif kind=="ime":edges=[e for e in edges if e[0]=="bottom"]
  elif kind=="navigationBars":
   edges=[e for e in edges if e[0]=="bottom"] if x2-x1>=width//2 else [e for e in edges if e[0] in ("left","right")]
  elif kind in gesture:
   # A nonempty system interception/gesture region requires its exact
   # authoritative side hint and geometric edge to agree.
   edges=[e for e in edges if e[0].upper()==hint]
  else:
   if edges:edges=[min(edges,key=lambda e:{"top":e[1],"bottom":height-e[1],"left":e[1],"right":width-e[1]}[e[0]])]
  need(len(edges)==1,"INSETS_NONEDGE")
  side,limit=edges[0]
  if side=="top":t=max(t,limit)
  elif side=="bottom":b=min(b,limit)
  elif side=="left":l=max(l,limit)
  else:r=min(r,limit)
 safe=(l,t,r,b);need(inside(safe,full) and safe!=full,"INSETS_SAFE")
 return safe

def stock_window_safe(tree,display_safe,width=720,height=1280):
    # Current native hierarchy must provide exactly one visible owner window
    # root, whose actual bounds constrain the already observed display safe area.
    need(tree.tag=="hierarchy" and U.inside(display_safe,(0,0,width,height)),"STOCK_WINDOW_ROOT")
    roots=[n for n in tree if n.tag=="node" and n.get("package")==STOCK and n.get("visible-to-user")!="false"]
    need(len(roots)==1,"STOCK_WINDOW_ROOT")
    b=U.box(roots[0].get("bounds",""))
    need(U.inside(b,(0,0,width,height)),"STOCK_WINDOW_BOUNDS")
    safe=(max(b[0],display_safe[0]),max(b[1],display_safe[1]),min(b[2],display_safe[2]),min(b[3],display_safe[3]))
    need(U.inside(safe,display_safe) and U.inside(safe,b),"STOCK_WINDOW_BOUNDS")
    return safe

# Fixed diagnostic vocabulary from the existing reviewed parser; never
# serialize source rows, arbitrary errors, coordinates, or hierarchy text.
STOCK_INSET_FAILURES=frozenset({
 "INSETS_BOUNDED","INSETS_DISPLAY","INSETS_CONTROLLER","INSETS_STATE_HEADER",
 "INSETS_STATE_END","INSETS_SCREEN_MISSING_OR_DUPLICATE","INSETS_SCREEN_FORMAT",
 "INSETS_SCREEN","INSETS_SOURCE_ROW","INSETS_CONFLICT","INSETS_FORMAT",
 "INSETS_FRAME","INSETS_NONEDGE","STOCK_INSETS_BARS","STOCK_INSETS_BAR_EDGE",
 "STOCK_INSETS_GESTURES_MISSING","STOCK_INSETS_GESTURES_EMPTY","INSETS_SAFE",
 "STOCK_WINDOW_ROOT","STOCK_WINDOW_BOUNDS",
})
def stock_readonly_inset_diagnostic(read_insets,read_tree,own_component,width=720,height=1280):
    """One current stock-camera observation, no action or coordinate returned."""
    if own_component()!=STOCK_COMPONENT:return "STOCK_DIAG_OWNER"
    raw=read_insets()
    if own_component()!=STOCK_COMPONENT:return "STOCK_DIAG_OWNER"
    try:display_safe=stock_source_safe(raw,width,height)
    except Hold as exc:
        return "STOCK_DIAG_"+str(exc) if str(exc) in STOCK_INSET_FAILURES else "STOCK_DIAG_UNKNOWN"
    if own_component()!=STOCK_COMPONENT:return "STOCK_DIAG_OWNER"
    tree=read_tree()
    if own_component()!=STOCK_COMPONENT:return "STOCK_DIAG_OWNER"
    try:
        tree=C.safe_tree(tree,STOCK,display_safe)
        safe=stock_window_safe(tree,display_safe,width,height)
    except C.CameraHold:return "STOCK_DIAG_TREE_OVERLAY_OR_FOREIGN"
    except Hold as exc:
        return "STOCK_DIAG_"+str(exc) if str(exc) in STOCK_INSET_FAILURES else "STOCK_DIAG_UNKNOWN"
    # The existing parser and selector are unchanged. Even positively ready
    # evidence is diagnostic only and does not authorize touching the shutter.
    try:ready=stock_target(tree,safe,"SHUTTER") is not None
    except Hold:return "STOCK_DIAG_TARGET_HOLD"
    if own_component()!=STOCK_COMPONENT:return "STOCK_DIAG_OWNER"
    return "STOCK_DIAG_SAFE_TARGET_PRESENT" if ready else "STOCK_DIAG_TARGET_NOT_READY"

def validate_zip(data,stored,meeting,expected):
    need(0<len(data)<=MAX_ZIP,"CAMERA_ZIP_LIMIT")
    j,ids=C.journal(stored,meeting)
    need(ids==[x[0] for x in expected] and j.get("state")=="finished","CAMERA_ZIP_SCOPE")
    saved={x["filename"]:x for x in j["items"] if x.get("kind") in {"audio","photo"}}
    need(len(saved)==3,"CAMERA_ZIP_COUNTS")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos=archive.infolist();names=[x.filename for x in infos]
        need(len(names)==4 and set(names)==set(saved)|{"meeting.json"} and all(not x.is_dir() for x in infos),"CAMERA_ZIP_UNEXPECTED_ENTRY")
        for x in infos:
            limit=C.MAX_MANIFEST if x.filename=="meeting.json" else int(saved[x.filename]["size_bytes"])
            need(0<x.file_size<=limit,"CAMERA_ZIP_SIZE")
        exported=json.loads(archive.read("meeting.json"))
        need(set(exported)=={"meeting_id","title","started_at","ended_at","consent","items","recovery_required","unverified_local_media","retained_unverified_camera_source_count"} and exported["retained_unverified_camera_source_count"]==2 and exported["unverified_local_media"]==[] and exported["recovery_required"] is True and all(exported[k]==j[k] for k in ("meeting_id","title","started_at","ended_at","consent","items")),"CAMERA_ZIP_METADATA")
        for name,item in saved.items():
            contents=archive.read(name);need(len(contents)==item["size_bytes"] and hashlib.sha256(contents).hexdigest()==item["sha256"],"CAMERA_ZIP_DIGEST")
