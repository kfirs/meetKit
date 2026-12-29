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
 need(re.findall(r"(?m)^\s*Display:\s+mDisplayId=(\d+)\b.*$",raw)==["0"],"INSETS_DISPLAY")
 full=(0,0,width,height)
 need("mDisplayFrame="+f"[0,0][{width},{height}]" in raw,"INSETS_SCREEN")
 rows={}
 for line in raw.splitlines():
  if "InsetsSource" not in line or not any("type="+k in line for k in ("statusBars","navigationBars","displayCutout","ime")):continue
  m=re.search(r"InsetsSource:\s*\{([0-9a-fA-F]+)\s+type=(statusBars|navigationBars|displayCutout|ime)\s+frame=(\[-?\d+,-?\d+\]\[-?\d+,-?\d+\]).*?\bvisible=(true|false)\b",line)
  need(m is not None,"INSETS_FORMAT")
  identity,kind,b,v=m.groups(); b=box(b);need(b is not None,"INSETS_FRAME")
  item=(kind,b,v=="true");need(identity not in rows or rows[identity]==item,"INSETS_CONFLICT");rows[identity]=item
 visible=[(k,b) for k,b,v in rows.values() if v and valid(b)]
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
 clock=time.monotonic,sleep=time.sleep,timeout=20,seek=False):
 """Called only within trusted disposable no-mic preflight. Command callbacks
 must have individual timeouts. Target returns unique exact app-owned enabled
 visible control bounds and stable semantic identity. Postcondition proves
 changed state, not original control presence. No blind touch or retries."""
 need(re.fullmatch(r"[A-Z_]{1,48}",stage) is not None and 160<=dpi<=640,"STAGE")
 check_boundary();need(own_window() is True,"WINDOW")
 safe=source_safe(read_insets(),width,height)
 initial=read_own_tree();need(postcondition(initial) is not True,"POSTCONDITION_ALREADY_TRUE")
 one=exact_target(initial);need(one is not None,"TARGET")
 need(own_window() is True,"WINDOW")
 two=exact_target(read_own_tree())
 need(one==two and source_safe(read_insets(),width,height)==safe,"TARGET_CHANGED")
 bounds,identity=two;need(inside(bounds,safe),"TARGET_OCCLUDED")
 need((bounds[2]-bounds[0])*160>=48*dpi and (bounds[3]-bounds[1])*160>=48*dpi,"TARGET_48DP")
 need(not seek or stage=="MEDIA_SEEK","STAGE")
 point=((bounds[0]+3*bounds[2])//4 if seek else (bounds[0]+bounds[2])//2,(bounds[1]+bounds[3])//2)
 before=screenshot_hash(screenshot(),width,height)
 need(own_window() is True and source_safe(read_insets(),width,height)==safe,"WINDOW")
 need(exact_target(read_own_tree())==two and own_window() is True,"TARGET_CHANGED")
 touch(*point)
 deadline=clock()+timeout
 while clock()<deadline:
  need(own_window() is True,"WINDOW_AFTER")
  if postcondition(read_own_tree()) is True:
   after=screenshot_hash(screenshot(),width,height)
   need(after!=before,"SCREEN_UNCHANGED")
   need(own_window() is True,"WINDOW_AFTER")
   source_safe(read_insets(),width,height);check_boundary()
   return Observation(stage,safe,bounds,point,before,after)
  sleep(.25)
 raise Hold("POSTCONDITION_TIMEOUT")

OBSERVED_STAGES=('MEETINGS','OPEN','NEXT','PREVIOUS','BACK','REOPEN','MEDIA_LIST','MEDIA_OPEN','MEDIA_AUDIO','MEDIA_PLAY','MEDIA_PAUSE','MEDIA_SEEK','MEDIA_STOP','MEDIA_AUDIO_REOPEN','MEDIA_CLOSE','PHOTO6_OPEN','PHOTO6_CLOSE','PHOTO8_OPEN','PHOTO8_CLOSE','SETTINGS')
RESOURCE_PREFIX='com.inpersonmeetkit.app:id/'
def app_semantic_node(tree,resource,expected,*,action=False,description=False):
 """Stable native resource ID and exact label; no text-only/ancestor fallback."""
 need(re.fullmatch(r"[a-z_]+",resource) is not None,"TARGET")
 nodes=[n for n in tree.iter('node') if n.get('package')=='com.inpersonmeetkit.app' and n.get('resource-id')==RESOURCE_PREFIX+resource and n.get('visible-to-user')!='false' and n.get('content-desc' if description else 'text','')==expected and valid(box(n.get('bounds',''))) and (not action or n.get('enabled')=='true' and n.get('clickable')=='true')]
 need(len(nodes)<=1,"TARGET_AMBIGUOUS")
 if any(n.get('package','').endswith('permissioncontroller') for n in tree.iter('node')):raise Hold('PERMISSION_OVERLAY')
 return nodes[0] if nodes else None
