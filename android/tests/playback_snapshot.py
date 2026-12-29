"""Host parser for independent read-only local synthetic playback instrumentation."""
import base64,binascii,re,subprocess,xml.etree.ElementTree as ET

PRODUCT="com.inpersonmeetkit.app"
HELPER="com.meetmekit.syntheticobserver"
COMPONENT=HELPER+"/.PlaybackSnapshot"
IDS={"playback_play":"Play","playback_pause":"Pause","playback_status":"","playback_time":""}
ATTRS={"package","resource-id","class","text","content-desc","visible-to-user","enabled","clickable","bounds"}
MAX=16384

class SnapshotHold(Exception):
    def __init__(self,code):super().__init__(code);self.code=code

def need(ok,code):
    if not ok:raise SnapshotHold(code)

def parse_snapshot(output):
    need(isinstance(output,bytes) and 0<len(output)<=24576,"SNAPSHOT_RECEIPT")
    try:s=output.decode("ascii")
    except UnicodeError:raise SnapshotHold("SNAPSHOT_RECEIPT") from None
    lines=s.splitlines()
    # Only a successful self-targeted instrumentation result and one bounded
    # payload. Any result/error text stays private and is not interpreted.
    payloads=[line.removeprefix("INSTRUMENTATION_RESULT: snapshot=") for line in lines if line.startswith("INSTRUMENTATION_RESULT: snapshot=")]
    need(len(payloads)==1 and lines.count("INSTRUMENTATION_CODE: -1")==1 and len([x for x in lines if x.startswith("INSTRUMENTATION_CODE:")])==1,"SNAPSHOT_RECEIPT")
    try:data=base64.b64decode(payloads[0],validate=True)
    except (ValueError,binascii.Error):raise SnapshotHold("SNAPSHOT_RECEIPT") from None
    need(0<len(data)<=MAX and b"<!DOCTYPE" not in data and b"<!ENTITY" not in data,"SNAPSHOT_SCHEMA")
    try:root=ET.fromstring(data)
    except ET.ParseError:raise SnapshotHold("SNAPSHOT_SCHEMA") from None
    need(root.tag=="hierarchy" and not root.attrib and 1<=len(root)<=len(IDS),"SNAPSHOT_SCHEMA")
    seen=set()
    for n in root:
        need(n.tag=="node" and len(n)==0 and set(n.attrib)==ATTRS and n.get("package")==PRODUCT,"SNAPSHOT_SCOPE")
        resource=n.get("resource-id","");key=resource.removeprefix(PRODUCT+":id/")
        need(resource==PRODUCT+":id/"+key and key in IDS and key not in seen,"SNAPSHOT_SCOPE")
        seen.add(key)
        need(n.get("visible-to-user")=="true" and n.get("enabled") in {"true","false"} and n.get("clickable") in {"true","false"},"SNAPSHOT_SCHEMA")
        b=re.fullmatch(r"\[([0-9]{1,5}),([0-9]{1,5})\]\[([0-9]{1,5}),([0-9]{1,5})\]",n.get("bounds",""))
        need(b is not None,"SNAPSHOT_GEOMETRY");x,y,z,w=map(int,b.groups());need(0<=x<z<=10000 and 0<=y<w<=10000,"SNAPSHOT_GEOMETRY")
        text,desc,klass=n.get("text"),n.get("content-desc"),n.get("class")
        if key=="playback_status":
            good=klass=="android.widget.TextView" and desc=="" and text in {"Playing","Ready or paused","Preparing audio…","Unable to play this local audio. Original file retained."}
        elif key=="playback_time":
            good=klass=="android.widget.TextView" and desc=="" and re.fullmatch(r"Position [0-9]{1,2}:[0-5][0-9] · Duration [0-9]{1,2}:[0-5][0-9]",text) is not None
        else:good=klass=="android.widget.Button" and desc=="" and text==IDS[key]
        need(good,"SNAPSHOT_VALUE")
    need({"playback_status","playback_time"}<=seen,"SNAPSHOT_MISSING")
    return root

def snapshot(serial,runner=subprocess.run):
    need(serial=="emulator-5554","SNAPSHOT_SCOPE")
    try:
        r=runner(["adb","-s",serial,"shell","-T","am","instrument","-w","-r",COMPONENT],
                 input=b"",stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=8)
    except subprocess.TimeoutExpired:raise SnapshotHold("SNAPSHOT_TIMEOUT") from None
    except subprocess.CalledProcessError:raise SnapshotHold("SNAPSHOT_COMMAND") from None
    except OSError:raise SnapshotHold("SNAPSHOT_READ") from None
    need(not r.stderr,"SNAPSHOT_RECEIPT")
    return parse_snapshot(r.stdout)
