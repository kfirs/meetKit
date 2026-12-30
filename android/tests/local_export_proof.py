"""No-mic synthetic local export verification. No ADB or real data access here."""
import io,json,hashlib,zipfile,re
class Hold(RuntimeError): pass
def need(ok,why):
 if not ok:raise Hold(why)
MAX_ZIP=8*1024*1024
MAX_MEMBER=2*1024*1024
FIELDS=("meeting_id","title","started_at","ended_at","consent","items")
def exact_zip(data,fixture,media):
 """Fixture and media are exact trusted local synthetic inputs; media maps fixed
 names to bytes; no extraction or arbitrary archive paths."""
 need(type(data) is bytes and 0<len(data)<=MAX_ZIP,"ZIP_BOUND")
 need(type(media) is dict and len(media)<=3 and all(re.fullmatch(r"[0-9a-f-]{36}\.(m4a|jpg)",k) and type(v) is bytes and 0<len(v)<=MAX_MEMBER for k,v in media.items()),"FIXTURE")
 need(fixture.get("state")=="finished" and fixture.get("automatic_upload") is False and fixture.get("delivery")=="local" and fixture.get("endpoint")==fixture.get("token_key")=="","FIXTURE_SCOPE")
 expected={k:fixture[k] for k in FIELDS}
 # Current camera-retention product emits a count only when positive. The
 # actual regression fixture has no retained stage; pure positive tests bind
 # the count to trusted synthetic manifest data, never accept arbitrary metadata.
 retained=fixture.get("retained_camera_sources",[]);pending=fixture.get("open_photo")
 need(type(retained) is list and len(retained)<=64 and all(type(x) is dict for x in retained),"FIXTURE_SCOPE")
 need(pending is None or type(pending) is dict and ("stage_version" not in pending or type(pending["stage_version"]) is int),"FIXTURE_SCOPE")
 retained_count=len(retained)+(1 if pending is not None and pending.get("stage_version",0)!=1 else 0)
 if retained_count:expected["retained_unverified_camera_source_count"]=retained_count
 need(type(fixture.get("recovery_required",False)) is bool,"FIXTURE_SCOPE")
 expected.update(unverified_local_media=[],recovery_required=fixture.get("recovery_required",False))
 try:
  with zipfile.ZipFile(io.BytesIO(data)) as z:
   entries=z.infolist()
   need(len(entries)==1+len(media) and {i.filename for i in entries}=={"meeting.json"}|set(media),"ZIP_MEMBERS")
   for i in entries:
    need(not i.is_dir() and 0<i.file_size<=MAX_MEMBER and not(i.flag_bits&1),"ZIP_MEMBER_BOUND")
    with z.open(i) as f:raw=f.read(MAX_MEMBER+1)
    need(len(raw)==i.file_size,"ZIP_SIZE")
    if i.filename=="meeting.json":
     def pairs(p):
      need(len({k for k,_ in p})==len(p),"JSON_DUPLICATE")
      return dict(p)
     manifest=json.loads(raw.decode("utf8","strict"),object_pairs_hook=pairs)
     need(type(manifest) is dict and type(manifest.get("recovery_required")) is bool,"ZIP_MANIFEST")
     if "retained_unverified_camera_source_count" in manifest:need(type(manifest["retained_unverified_camera_source_count"]) is int and manifest["retained_unverified_camera_source_count"]>0,"ZIP_MANIFEST")
     need(manifest==expected,"ZIP_MANIFEST")
    else:need(hashlib.sha256(raw).digest()==hashlib.sha256(media[i.filename]).digest(),"ZIP_MEDIA")
 except (zipfile.BadZipFile,UnicodeError,ValueError,KeyError,RuntimeError) as exc:
  if isinstance(exc,Hold):raise
  raise Hold("ZIP_INVALID") from None
 return hashlib.sha256(data).hexdigest()

# Expected stage order, checked before receipt; actual adapter supplies observations.
STAGES=("SETTINGS_OPEN","AGENT_NAME_FOCUS","AGENT_NAME_READBACK","AGENT_ADD",
 "AGENT_SELECT","LANGUAGE_SELECT","PREF_CONFIRM","PREF_READBACK","PREF_COLD_REOPEN",
 "EXPORT_OPEN","EXPORT_CONFIRM_CANCEL","EXPORT_OPEN_AGAIN","PICKER_CANCEL",
 "EXPORT_OPEN_FINAL","PICKER_LOCAL_SAVE","ZIP_VERIFIED","HISTORY_UNCHANGED")
def verify_stages(stages):
 need(tuple(stages)==STAGES,"INCOMPLETE_JOURNEY")
 return True

PICKERS=frozenset(("com.android.documentsui","com.google.android.documentsui"))
def canonical_component(component):
    if not isinstance(component,str) or not re.fullmatch(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+",component):return None
    pkg,cls=component.split("/",1)
    return pkg,pkg+cls if cls.startswith('.') else cls

def picker_identity(component):
    identity=canonical_component(component)
    if identity is None:return None
    pkg,cls=identity
    if pkg not in PICKERS or cls not in (pkg+".picker.PickActivity","com.android.documentsui.picker.PickActivity"):return None
    return identity

def picker_component(component):
    identity=picker_identity(component);return identity[0] if identity else None

def picker_window_evidence(raw):
    """Normalize short/full component only. Exact allowed canonical package AND class must agree.
    Unknown/transient topology never authorizes a touch; finite enum no raw dumps."""
    win_lines=re.findall(r"(?m)^[ \t]*mCurrentFocus=([^\r\n]+)[ \t]*$",raw)
    app_lines=re.findall(r"(?m)^[ \t]*mFocusedApp=([^\r\n]+)[ \t]*$",raw)
    if len(win_lines)!=1:return 'PICKER_WINDOW_FORMAT',None
    if len(app_lines)!=1:return 'PICKER_ACTIVITY_FORMAT',None
    win=re.fullmatch(r"Window\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+)\}",win_lines[0].strip())
    app=re.fullmatch(r"ActivityRecord\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+) t[0-9]+\}",app_lines[0].strip())
    if not win:return 'PICKER_WINDOW_FORMAT',None
    if not app:return 'PICKER_ACTIVITY_FORMAT',None
    wi,ai=canonical_component(win[1]),canonical_component(app[1]);product=('com.inpersonmeetkit.app','com.inpersonmeetkit.app.MainActivity')
    for item,raw_component in ((wi,win[1]),(ai,app[1])):
        if item==product:continue
        if item[0] not in PICKERS:return 'PICKER_FOREIGN_COMPONENT',None
        if picker_identity(raw_component) is None:return 'PICKER_COMPONENT_REJECTED',None
    if wi==ai==product:return 'PICKER_STILL_PRODUCT',None
    if product in (wi,ai):return 'PICKER_TRANSITION',None
    if wi!=ai:return 'PICKER_COMPONENT_MISMATCH',None
    return 'READY',wi

def picker_window(raw):
    reason,identity=picker_window_evidence(raw);return identity[0] if reason=='READY' else None

def picker_cancel_ready(tree,pkg,filename,safe):
    from product_usability_observer import box,inside
    need(pkg in PICKERS and re.fullmatch(r"meetkit-[0-9a-f-]{36}\.zip",filename),"PICKER_SCOPE")
    need(not any(n.get("visible-to-user")!="false" and n.get("package","").endswith("permissioncontroller") for n in tree.iter("node")),"PICKER_PERMISSION")
    try:export_no_foreign(tree,pkg,safe)
    except Hold:raise Hold("PICKER_FOREIGN_OVERLAY") from None
    names=[n for n in tree.iter('node') if n.get('visible-to-user')!='false' and n.get('package')==pkg and n.get('class')=='android.widget.EditText' and n.get('resource-id')=='android:id/title' and n.get('text')==filename]
    need(len(names)==1,"PICKER_FILENAME");b=box(names[0].get('bounds',''));need(inside(b,safe),"PICKER_TARGET");return b

def picker_save_target(tree,pkg,filename,safe,dpi):
    """Only fresh exact local Downloads UI and exact generated name.
    Positive native DocumentsUI root and resource IDs; no other provider,
    no navigation to another root and no permission dialog.
    """
    from product_usability_observer import box,inside
    need(pkg in PICKERS and re.fullmatch(r"meetkit-[0-9a-f-]{36}\.zip",filename),"PICKER_SCOPE")
    try:export_no_foreign(tree,pkg,safe)
    except Hold:raise Hold("PICKER_FOREIGN_OVERLAY") from None
    nodes=[n for n in tree.iter("node") if n.get("visible-to-user")!="false"]
    owned=[n for n in nodes if n.get("package")==pkg]
    need(not any(n.get("package","").endswith("permissioncontroller") for n in nodes),"PICKER_PERMISSION")
    roots=[n for n in owned if n.get("resource-id")==pkg+":id/toolbar" and any(x.get("package")==pkg and x.get("text")=="Downloads" for x in n.iter("node"))]
    need(len(roots)==1,"PICKER_LOCAL_ROOT")
    names=[n for n in owned if n.get("class")=="android.widget.EditText" and n.get("resource-id")=="android:id/title" and n.get("text")==filename]
    need(len(names)==1,"PICKER_FILENAME")
    rows=[n for n in owned if n.get("resource-id")=="android:id/button1" and n.get("text") in ("Save","SAVE") and n.get("enabled")=="true" and n.get("clickable")=="true"]
    need(len(rows)==1,"PICKER_SAVE")
    b=box(rows[0].get("bounds",""));need(inside(b,safe) and (b[2]-b[0])*160>=48*dpi and (b[3]-b[1])*160>=48*dpi,"PICKER_TARGET")
    return ((b[0]+b[2])//2,(b[1]+b[3])//2),b

DIALOG_TITLE="Export private meeting media?"
DIALOG_BUTTONS={"CANCEL":("android:id/button2","CANCEL"),"CHOOSE_CANCEL":("android:id/button1","CHOOSE DESTINATION"),"CHOOSE_SAVE":("android:id/button1","CHOOSE DESTINATION")}
DIALOG_HOLDS=frozenset(("PICKER_WINDOW_FORMAT","PICKER_ACTIVITY_FORMAT","PICKER_FOREIGN_COMPONENT","PICKER_COMPONENT_REJECTED","PICKER_STILL_PRODUCT","PICKER_TRANSITION","PICKER_COMPONENT_MISMATCH","PICKER_FOREIGN_OVERLAY","PICKER_SCOPE","PICKER_FILENAME","PICKER_TARGET","PICKER_PERMISSION","PICKER_LOCAL_ROOT","PICKER_SAVE","DIALOG_OWNER","DIALOG_TITLE","DIALOG_FOREIGN_OVERLAY","DIALOG_BUTTON_ID","DIALOG_BUTTON_LABEL","DIALOG_BUTTON_STATE","DIALOG_TARGET","DIALOG_CHANGED","DIALOG_RETURN","DIALOG_CONTRACT"))
def export_no_foreign(tree,pkg,safe):
    from product_usability_observer import box
    for n in tree.iter("node"):
        if n.get("package")==pkg or n.get("visible-to-user")=="false":continue
        try:b=box(n.get("bounds",""))
        except Exception:raise Hold("DIALOG_FOREIGN_OVERLAY") from None
        need(b is not None and b[0]<=b[2] and b[1]<=b[3],"DIALOG_FOREIGN_OVERLAY")
        need(not(max(b[0],safe[0])<min(b[2],safe[2]) and max(b[1],safe[1])<min(b[3],safe[3])),"DIALOG_FOREIGN_OVERLAY")

def selected_cancel_snapshot(tree,pkg,title,safe):
    from product_usability_observer import box,inside
    export_no_foreign(tree,pkg,safe)
    own=[n for n in tree.iter("node") if n.get("package")==pkg and n.get("visible-to-user")!="false"]
    need(not any(n.get("resource-id")=="android:id/alertTitle" for n in own),"DIALOG_RETURN")
    headings=[n for n in own if n.get("resource-id")==pkg+":id/history_selected_heading"]
    need(len(headings)<=1 and all(n.get("text")==title for n in headings),"DIALOG_RETURN")
    if headings and inside(box(headings[0].get("bounds","")),safe):return ("MATCH",None)
    markers=[]
    for ident,label in (("history_export","Export local ZIP"),("history_evidence_range","Evidence 1–3 of 3"),("history_back","Back to previous meetings")):
        rows=[n for n in own if n.get("resource-id")==pkg+":id/"+ident and n.get("text")==label]
        if len(rows)==1 and inside(box(rows[0].get("bounds","")),safe):markers.append(ident)
    return ("DETAIL",tuple(markers)) if markers else ("WAIT",None)

def export_dialog_target(tree,pkg,role,safe,dpi):
    """Exact API35 Material AlertDialog IDs and rendered uppercase button;
    never a generic word match or non-native dialog/foreign overlay."""
    from product_usability_observer import box,inside
    need(role in DIALOG_BUTTONS and pkg=="com.inpersonmeetkit.app","DIALOG_OWNER")
    export_no_foreign(tree,pkg,safe)
    nodes=[n for n in tree.iter("node") if n.get("visible-to-user")!="false"]
    own=[n for n in nodes if n.get("package")==pkg]
    titles=[n for n in own if n.get("resource-id")=="android:id/alertTitle"]
    need(len(titles)==1 and titles[0].get("class")=="android.widget.TextView" and titles[0].get("text")==DIALOG_TITLE,"DIALOG_TITLE")
    need(inside(box(titles[0].get("bounds","")),safe),"DIALOG_TITLE")
    # Both exact IDs and labels establish the expected confirmation, not just
    # an arbitrary CANCEL on an app-owned overlay. Only selected button tapped.
    bounds={}
    for bid,label in (("android:id/button2","CANCEL"),("android:id/button1","CHOOSE DESTINATION")):
        options=[n for n in own if n.get("resource-id")==bid]
        need(len(options)==1 and options[0].get("class")=="android.widget.Button","DIALOG_BUTTON_ID")
        n=options[0];need(n.get("text")==label,"DIALOG_BUTTON_LABEL")
        need(n.get("enabled")=="true" and n.get("clickable")=="true","DIALOG_BUTTON_STATE")
        b=box(n.get("bounds",""));need(inside(b,safe) and (b[2]-b[0])*160>=48*dpi and (b[3]-b[1])*160>=48*dpi,"DIALOG_TARGET");bounds[bid]=b
    b=bounds[DIALOG_BUTTONS[role][0]];return ((b[0]+b[2])//2,(b[1]+b[3])//2),b
