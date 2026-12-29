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
 expected.update(unverified_local_media=[],recovery_required=False)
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
def picker_component(component):
    if not isinstance(component,str) or not re.fullmatch(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+",component):return None
    pkg,cls=component.split("/",1)
    if pkg not in PICKERS or cls not in (".picker.PickActivity",pkg+".picker.PickActivity","com.android.documentsui.picker.PickActivity"):return None
    return pkg

def picker_window(raw):
    """Both focused native window and owning Activity must agree on known system picker."""
    win=re.findall(r"(?m)^\s*mCurrentFocus=Window\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+)\}\s*$",raw)
    app=re.findall(r"(?m)^\s*mFocusedApp=ActivityRecord\{[0-9a-fA-F]+ u0 ([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+) t[0-9]+\}\s*$",raw)
    if len(win)!=1 or len(app)!=1 or win[0]!=app[0]:return None
    return picker_component(win[0])
def picker_save_target(tree,pkg,filename,safe,dpi):
    """Only fresh exact local Downloads UI and exact generated name.
    Positive native DocumentsUI root and resource IDs; no other provider,
    no navigation to another root and no permission dialog.
    """
    from product_usability_observer import box,inside
    need(pkg in PICKERS and re.fullmatch(r"meetkit-[0-9a-f-]{36}\.zip",filename),"PICKER_SCOPE")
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
