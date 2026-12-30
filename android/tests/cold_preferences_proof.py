"""Read-only exact synthetic local preference cold restart evidence."""
import hashlib,re,xml.etree.ElementTree as ET
from settings_choice_proof import nodes,no_modal,exact_id,target,Hold as ChoiceHold
from product_usability_observer import box,inside
PACKAGE="com.inpersonmeetkit.app"
STORE="shared_prefs/product-display-preferences.xml"
EXPECTED="he\nFixtureAgent\nFixtureAgent"
SUMMARY="Agent preference: FixtureAgent (not connected)\nTranscript language preference: Hebrew. Processing is unavailable."
STAGES=("STOP","PERSISTED","LAUNCH","READY","UPLOAD","UI_READBACK")
class Hold(RuntimeError):pass
def need(ok,code):
 if not ok:raise Hold(code)
def persisted_xml(raw):
 need(type(raw) is bytes and 0<len(raw)<=4096 and b'<!' not in raw,"PERSISTED_FORMAT")
 try:root=ET.fromstring(raw.decode('utf-8','strict'))
 except (ET.ParseError,UnicodeError):raise Hold("PERSISTED_FORMAT") from None
 need(root.tag=="map" and not root.attrib and (root.text or "").strip()=="" and len(root)==1,"PERSISTED_FORMAT")
 node=root[0];need(node.tag=="string" and node.attrib=={"name":"v1"} and len(node)==0 and (node.tail or "").strip()=="","PERSISTED_FORMAT")
 need(node.text==EXPECTED,"PERSISTED_MISMATCH")
 return True
# Fixed exact file guard, repeated for every read, including dangling links.
STORE_GUARD="test -f "+STORE+" && test ! -L "+STORE+" && test ! -e "+STORE+".bak && test ! -L "+STORE+".bak"
STORE_BOUNDED=STORE_GUARD+" && n=$(stat -c %s "+STORE+") && test \"$n\" -ge 1 && test \"$n\" -le 4096"
STORE_STAT=STORE_BOUNDED+" && stat -c '%d:%i:%s:%Y:%Z:%f' "+STORE+" && sha256sum "+STORE
STORE_READ=STORE_BOUNDED+" && head -c 4097 "+STORE
def stat_receipt(rc,raw,err):
 need(type(rc) is int and rc==0 and type(raw) is bytes and type(err) is bytes and not err and len(raw)<=512,"PERSISTED_STAT")
 try:text=raw.decode('ascii','strict')
 except UnicodeError:raise Hold("PERSISTED_STAT") from None
 m=re.fullmatch(r"([0-9]+):([1-9][0-9]*):([1-9][0-9]{0,3}):([0-9]+):([0-9]+):([0-9a-fA-F]+)\r?\n([0-9a-f]{64})[ \t]+"+re.escape(STORE)+r"\r?\n?",text)
 need(m is not None and 0<int(m[3])<=4096 and int(m[6],16)&0o170000==0o100000,"PERSISTED_STAT")
 return (m[1],m[2],int(m[3]),m[4],m[5],int(m[6],16),m[7])
def stable_persisted(before,rc,raw,err,after):
 need(type(rc) is int and rc==0 and type(raw) is bytes and type(err) is bytes and not err,"PERSISTED_READ")
 need(before==after and len(raw)==before[2] and len(raw)<=4096 and hashlib.sha256(raw).hexdigest()==before[-1],"PERSISTED_CHANGED")
 return persisted_xml(raw)
def process_id(rc,out,err,*,allow_absent=False):
 need(type(rc) is int and type(out) is bytes and type(err) is bytes and not err and len(out)<=32,"PROCESS_RECEIPT")
 if allow_absent and rc==1 and out==b"":return None
 need(rc==0 and re.fullmatch(rb'[1-9][0-9]{0,8}\r?\n?',out) is not None,"PROCESS_RECEIPT")
 return int(out.strip())
def new_process(before,after):
 need(type(before) is int and type(after) is int and before>0 and after>0 and before!=after,"PROCESS_NOT_NEW")
def readiness(tree,safe,dpi,expanded=False):
 try:owned=nodes(tree,safe);no_modal(owned)
 except ChoiceHold as e:raise Hold("OVERLAY") from e
 def unique(name):
  rows=[n for n in owned if n.get('resource-id')==exact_id(name)]
  need(len(rows)<=1,"CONTROL_IDENTITY");return rows[0] if rows else None
 n=unique('nav_capture');s=unique('capture_status');t=unique('capture_upload_options')
 if n is None or s is None or t is None:return None
 need(n.get('text')=="Capture" and n.get('content-desc')=="Capture, selected" and n.get('selected')=="true" and inside(box(n.get('bounds','')),safe),"CAPTURE_SCOPE")
 value=s.get('text')
 if value=="Checking local capture…":return None
 need(value=="Ready · no meeting recording","CAPTURE_STATUS")
 need(inside(box(s.get('bounds','')),safe),"CAPTURE_SCOPE")
 need(t.get('text')=="Upload options","UPLOAD_LABEL")
 state=t.get('content-desc');need(state in ("Upload options, collapsed","Upload options, expanded"),"UPLOAD_STATE")
 if state!=("Upload options, expanded" if expanded else "Upload options, collapsed"):
  if expanded:return None
  raise Hold("UPLOAD_STATE")
 try:return target(t,safe,dpi)
 except ChoiceHold as e:raise Hold("UPLOAD_TARGET") from e
