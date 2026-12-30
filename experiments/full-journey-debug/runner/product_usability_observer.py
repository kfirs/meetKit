"""Isolated synthetic-emulator observed touch helper. No device startup/install."""
from dataclasses import dataclass
import hashlib,re,struct,time,zlib
class Hold(RuntimeError):pass
def need(ok,reason):
 if not ok:raise Hold(reason)
def box(s):
 m=re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]",s)
 return tuple(map(int,m.groups())) if m else None
def valid(b):return b is not None and len(b)==4 and b[0]<b[2] and b[1]<b[3]
def inside(a,b):return valid(a) and valid(b) and b[0]<=a[0]<a[2]<=b[2] and b[1]<=a[1]<a[3]<=b[3]
def source_safe(raw,width,height):
 """Require observed API35 default display insets, not guessed bar heights."""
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
 pattern=r"InsetsSource id=([0-9a-f]{1,8}) type=([A-Za-z]+) frame=("+short+r")(?: visibleFrame=("+short+r"))? visible=(true|false) flags=[A-Z_|]* sideHint=(?:NONE|LEFT|TOP|RIGHT|BOTTOM|UNKNOWN:-?\d+) boundingRects="+bounds
 for line in state:
  if not line.strip().startswith("InsetsSource"):continue
  need(line.startswith(source_prefix),"INSETS_SOURCE_ROW")
  m=re.fullmatch(pattern,line[len(state_prefix)+4:])
  need(m is not None,"INSETS_SOURCE_ROW")
  identity,kind,frame,visible_frame,v=m.groups();b=box(frame)
  need(b is not None and identity not in rows,"INSETS_CONFLICT")
  occluding={"statusBars","navigationBars","displayCutout","ime","captionBar","windowDecor","systemOverlays"}
  non_occluding={"systemGestures","mandatorySystemGestures","tappableElement"}
  need(kind in occluding|non_occluding,"INSETS_FORMAT")
  # Rect permits empty or inverted coordinates. Do not interpret an inverted
  # rect as no obstruction. Empty geometry is admissible only when hidden
  # or representing a non-occluding system gesture/tappable source.
  need(b[0]<=b[2] and b[1]<=b[3],"INSETS_FRAME")
  if v=="true" and kind in occluding:need(valid(b),"INSETS_FRAME")
  if visible_frame is not None:
   visible_box=box(visible_frame)
   need(visible_box is not None and visible_box[0]<=visible_box[2] and visible_box[1]<=visible_box[3],"INSETS_FRAME")
   if v=="true" and kind in occluding:need(valid(visible_box) and inside(visible_box,b),"INSETS_FRAME")
  if kind in {"captionBar","windowDecor","systemOverlays"} and v=="true":
   raise Hold("INSETS_NONEDGE")
  rows[identity]=(kind,b,v=="true")
 visible=[(k,b) for k,b,v in rows.values() if k in {"statusBars","navigationBars","displayCutout","ime"} and v and valid(b)]
 need({"statusBars","navigationBars"}<={k for k,_ in visible},"INSETS_BARS_MISSING")
 l,t,r,b=full
 for kind,fr in visible:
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
def screenshot_hash(png,width,height):
 need(type(png) is bytes and 33<=len(png)<=12*1024*1024,"SCREENSHOT_BOUND")
 need(png[:8]==b"\x89PNG\r\n\x1a\n" and png[12:16]==b"IHDR" and struct.unpack(">II",png[16:24])==(width,height) and png[-8:-4]==b"IEND","SCREENSHOT_FORMAT")
 pos=8;count=0;seen_idat=False;ended=False
 while pos<len(png):
  need(pos+12<=len(png),"SCREENSHOT_FORMAT");size=struct.unpack(">I",png[pos:pos+4])[0];kind=png[pos+4:pos+8];end=pos+12+size
  need(end<=len(png) and count<2048,"SCREENSHOT_FORMAT")
  need(zlib.crc32(png[pos+4:end-4])&0xffffffff==struct.unpack(">I",png[end-4:end])[0],"SCREENSHOT_CRC")
  if count==0:need(kind==b"IHDR" and size==13,"SCREENSHOT_FORMAT")
  if kind==b"IDAT":seen_idat=True
  if kind==b"IEND":need(size==0 and end==len(png),"SCREENSHOT_FORMAT");ended=True
  pos=end;count+=1
 need(seen_idat and ended,"SCREENSHOT_FORMAT")
 return hashlib.sha256(png).hexdigest()
@dataclass(frozen=True)
class Observation:
 stage:str
 safe:tuple
 target:tuple
 point:tuple
 before_png:str
 after_png:str
def observed_touch(stage,*,width,height,dpi,read_insets,read_own_tree,own_window,
 screenshot,exact_target,touch,postcondition,check_boundary,
 clock=time.monotonic,sleep=time.sleep,timeout=20,seek=False,checkpoint=lambda _:None):
 """Called only within trusted disposable no-mic preflight. Command callbacks
 must have individual timeouts. Target returns unique exact app-owned enabled
 visible control bounds and stable semantic identity. Postcondition proves
 changed state, not original control presence. No blind touch or retries."""
 need(stage in OBSERVED_STAGES and 160<=dpi<=640,"STAGE")
 checkpoint("BEFORE_BOUNDARY");check_boundary()
 checkpoint("BEFORE_WINDOW");need(own_window() is True,"WINDOW")
 checkpoint("BEFORE_INSETS");safe=source_safe(read_insets(),width,height)
 checkpoint("BEFORE_TREE");initial=read_own_tree()
 checkpoint("BEFORE_STATE");need(postcondition(initial) is not True,"POSTCONDITION_ALREADY_TRUE")
 checkpoint("BEFORE_TARGET");one=exact_target(initial);need(one is not None,"TARGET")
 checkpoint("BEFORE_WINDOW");need(own_window() is True,"WINDOW")
 checkpoint("BEFORE_TREE");fresh=read_own_tree()
 checkpoint("BEFORE_TARGET");two=exact_target(fresh)
 checkpoint("BEFORE_INSETS");need(one==two and source_safe(read_insets(),width,height)==safe,"TARGET_CHANGED")
 bounds,identity=two;need(inside(bounds,safe),"TARGET_OCCLUDED")
 need((bounds[2]-bounds[0])*160>=48*dpi and (bounds[3]-bounds[1])*160>=48*dpi,"TARGET_48DP")
 need(not seek or stage=="MEDIA_SEEK","STAGE")
 point=((bounds[0]+3*bounds[2])//4 if seek else (bounds[0]+bounds[2])//2,(bounds[1]+bounds[3])//2)
 checkpoint("BEFORE_SCREENSHOT");before=screenshot_hash(screenshot(),width,height)
 checkpoint("BEFORE_WINDOW");need(own_window() is True,"WINDOW")
 checkpoint("BEFORE_INSETS");need(source_safe(read_insets(),width,height)==safe,"WINDOW")
 checkpoint("BEFORE_TREE");fresh=read_own_tree()
 checkpoint("BEFORE_TARGET");need(exact_target(fresh)==two,"TARGET_CHANGED")
 checkpoint("BEFORE_WINDOW");need(own_window() is True,"TARGET_CHANGED")
 checkpoint("TAP");touch(*point)
 checkpoint("AFTER_DEADLINE");deadline=clock()+timeout
 while clock()<deadline:
  checkpoint("AFTER_WINDOW");need(own_window() is True,"WINDOW_AFTER")
  checkpoint("AFTER_TREE");fresh=read_own_tree()
  checkpoint("AFTER_STATE")
  if postcondition(fresh) is True:
   checkpoint("AFTER_SCREENSHOT");after=screenshot_hash(screenshot(),width,height)
   need(after!=before,"SCREEN_UNCHANGED")
   checkpoint("AFTER_WINDOW");need(own_window() is True,"WINDOW_AFTER")
   checkpoint("AFTER_INSETS");source_safe(read_insets(),width,height)
   checkpoint("AFTER_BOUNDARY");check_boundary()
   return Observation(stage,safe,bounds,point,before,after)
  checkpoint("AFTER_WAIT");sleep(.25)
 raise Hold("POSTCONDITION_TIMEOUT")

OBSERVED_STAGES=('MEETINGS','OPEN','NEXT','PREVIOUS','BACK','REOPEN','MEDIA_LIST','MEDIA_OPEN','MEDIA_AUDIO','MEDIA_PLAY','MEDIA_PAUSE','MEDIA_SEEK','MEDIA_STOP','MEDIA_AUDIO_REOPEN','MEDIA_CLOSE','PHOTO6_OPEN','PHOTO6_CLOSE','PHOTO8_OPEN','PHOTO8_CLOSE','SETTINGS')
RESOURCE_PREFIX='com.inpersonmeetkit.app.journeytest:id/'
def app_semantic_node(tree,resource,expected,*,action=False,description=False):
 """Stable native resource ID and exact label; no text-only/ancestor fallback."""
 need(re.fullmatch(r"[a-z_]+",resource) is not None,"TARGET")
 nodes=[n for n in tree.iter('node') if n.get('package')=='com.inpersonmeetkit.app.journeytest' and n.get('resource-id')==RESOURCE_PREFIX+resource and n.get('visible-to-user')!='false' and n.get('content-desc' if description else 'text','')==expected and valid(box(n.get('bounds',''))) and (not action or n.get('enabled')=='true' and n.get('clickable')=='true')]
 need(len(nodes)<=1,"TARGET_AMBIGUOUS")
 if any(n.get('package','').endswith('permissioncontroller') for n in tree.iter('node')):raise Hold('PERMISSION_OVERLAY')
 return nodes[0] if nodes else None

def playback_seek_node(tree,dpi):
 """Native SeekBar consumes touches as an adjustable control, not a Button.
 Its exact Android class, owned resource, label, enabled state, and real
 48dp bounds are required. No generic clickable bypass or ancestor fallback.
 """
 need(160<=dpi<=640,"TARGET")
 if any(n.get("package","").endswith("permissioncontroller") for n in tree.iter("node")):raise Hold("PERMISSION_OVERLAY")
 nodes=[n for n in tree.iter("node") if n.get("resource-id")==RESOURCE_PREFIX+"playback_seek"]
 need(len(nodes)<=1,"TARGET_AMBIGUOUS")
 if not nodes:raise Hold("SEEK_MISSING")
 n=nodes[0]
 need(n.get("package")=="com.inpersonmeetkit.app.journeytest" and n.get("class")=="android.widget.SeekBar" and n.get("content-desc")=="Playback position","SEEK_IDENTITY")
 need(n.get("visible-to-user")!="false","SEEK_NOT_VISIBLE")
 need(n.get("enabled") in {"true","false"},"SEEK_IDENTITY")
 if n.get("enabled")!="true":raise Hold("SEEK_DISABLED")
 b=box(n.get("bounds",""))
 need(valid(b),"SEEK_GEOMETRY")
 need((b[2]-b[0])*160>=48*dpi and (b[3]-b[1])*160>=48*dpi,"TARGET_48DP")
 return n
def wait_playback_seek(read,dpi,*,clock=time.monotonic,sleep=time.sleep):
 deadline=clock()+12
 reason="SEEK_MISSING"
 for attempt in range(4):
  if clock()>=deadline:break
  try:return playback_seek_node(read(),dpi)
  except Hold as exc:
   reason=str(exc)
   if reason not in {"SEEK_MISSING","SEEK_DISABLED","SEEK_NOT_VISIBLE"}:raise
   if attempt<3:sleep(.3)
 raise Hold(reason)
