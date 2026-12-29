"""Host parser for independent read-only local synthetic playback instrumentation."""
import base64,binascii,re,subprocess,time,xml.etree.ElementTree as ET

PRODUCT="com.inpersonmeetkit.app"
HELPER="com.meetmekit.syntheticobserver"
COMPONENT=HELPER+"/.PlaybackSnapshot"
IDS={"playback_play":"Play","playback_pause":"Pause","playback_status":"","playback_time":""}
ATTRS={"package","resource-id","class","text","content-desc","visible-to-user","enabled","clickable","bounds"}
MAX=16384
HELPER_HOLDS={"ROOT_NOT_READY","ROOT_SCOPE","NODES_MISSING","TRAVERSAL","CONNECT","HELPER_FAILURE"}
RETRYABLE={"SNAPSHOT_HELPER_ROOT_NOT_READY","SNAPSHOT_HELPER_NODES_MISSING"}

class SnapshotHold(Exception):
    def __init__(self,code):super().__init__(code);self.code=code

def need(ok,code):
    if not ok:raise SnapshotHold(code)

def parse_snapshot(output):
    need(isinstance(output,bytes) and 0<len(output)<=24576,"SNAPSHOT_OUTPUT_BOUND")
    try:s=output.decode("ascii")
    except UnicodeError:raise SnapshotHold("SNAPSHOT_OUTPUT_ENCODING") from None
    lines=s.splitlines()
    # Only a successful self-targeted instrumentation result and one bounded
    # payload. Any result/error text stays private and is not interpreted.
    payloads=[line.removeprefix("INSTRUMENTATION_RESULT: snapshot=") for line in lines if line.startswith("INSTRUMENTATION_RESULT: snapshot=")]
    codes=[x for x in lines if x.startswith("INSTRUMENTATION_CODE:")]
    results=[x for x in lines if x.startswith("INSTRUMENTATION_RESULT:")]
    need(len(codes)==1,"SNAPSHOT_CODE_COUNT")
    if codes==["INSTRUMENTATION_CODE: 0"]:
        need(len(results)==1 and not payloads and results[0].startswith("INSTRUMENTATION_RESULT: status="),"SNAPSHOT_RESULT_COUNT")
        reason=results[0].removeprefix("INSTRUMENTATION_RESULT: status=")
        need(reason in HELPER_HOLDS,"SNAPSHOT_HELPER_UNKNOWN")
        raise SnapshotHold("SNAPSHOT_HELPER_"+reason)
    need(codes==["INSTRUMENTATION_CODE: -1"],"SNAPSHOT_EXIT_CODE")
    need(len(payloads)==1 and len(results)==1,"SNAPSHOT_RESULT_COUNT")
    try:data=base64.b64decode(payloads[0],validate=True)
    except (ValueError,binascii.Error):raise SnapshotHold("SNAPSHOT_BASE64") from None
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
    need(not r.stderr,"SNAPSHOT_STDERR")
    return parse_snapshot(r.stdout)


def snapshot_fresh(serial,own_window,*,reader=snapshot,sleep=time.sleep,on_retry=lambda _:None,on_step=lambda _:None):
    """Only explicit transient helper observations may retry. No actions.
    Every attempt checks the exact own window independently, including after
    failed instrumentation. Unknown transport/receipt/scope failures stop.
    At most two retries, with a bounded teardown settle between attempts.
    """
    for attempt in range(3):
        on_step("OWN_BEFORE");need(own_window() is True,"SNAPSHOT_WINDOW")
        try:
            on_step("INSTRUMENT");result=reader(serial)
        except SnapshotHold as exc:
            on_step("OWN_FAILURE");need(own_window() is True,"SNAPSHOT_WINDOW")
            if exc.code not in RETRYABLE or attempt==2:raise
            on_step("RETRY_WAIT");on_retry(exc.code)
            sleep(0.35)
            continue
        on_step("OWN_AFTER");need(own_window() is True,"SNAPSHOT_WINDOW")
        return result
    raise AssertionError("unreachable")

def wait_playback_ready(read,resource,label,*,dpi,clock=time.monotonic,sleep=time.sleep):
    """Read-only bounded modal readiness; no alternate node or touch.
    The reader must provide a fresh exact owned and validated snapshot.
    """
    need(resource in {"playback_play","playback_pause"} and IDS[resource]==label and 160<=dpi<=640,"SNAPSHOT_SCOPE")
    deadline=clock()+12
    reason="PLAYBACK_TARGET_MISSING"
    for attempt in range(4):
        if clock()>=deadline:break
        tree=read()
        nodes=[n for n in tree if n.get("resource-id")==PRODUCT+":id/"+resource]
        need(len(nodes)<=1,"SNAPSHOT_SCOPE")
        if nodes:
            n=nodes[0]
            need(n.get("package")==PRODUCT and n.get("text")==label and n.get("clickable") in {"true","false"},"PLAYBACK_TARGET_IDENTITY")
            b=re.fullmatch(r"\[([0-9]{1,5}),([0-9]{1,5})\]\[([0-9]{1,5}),([0-9]{1,5})\]",n.get("bounds",""))
            need(b is not None,"PLAYBACK_TARGET_GEOMETRY")
            x,y,z,w=map(int,b.groups())
            need(0<=x<z<=10000 and 0<=y<w<=10000 and (z-x)*160>=48*dpi and (w-y)*160>=48*dpi,"PLAYBACK_TARGET_GEOMETRY")
            if n.get("enabled")=="true":
                need(n.get("clickable")=="true","PLAYBACK_TARGET_IDENTITY");return tree
            need(n.get("enabled")=="false","PLAYBACK_TARGET_IDENTITY")
            reason="PLAYBACK_TARGET_DISABLED"
        else:reason="PLAYBACK_TARGET_MISSING"
        if attempt<3:sleep(.3)
    raise SnapshotHold(reason)
