#!/usr/bin/env python3
"""Actual product capture qualification, NOT a lab recorder or physical-device tool.

Run only on an authorized fresh isolated API35 KVM emulator with virtual silence,
no host microphone/camera and explicit host-only egress confinement. No raw data or UI dumps are logged.
The wrapper owns emulator startup/teardown; this script never starts an emulator.
"""
import argparse
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import resource
import stat
import subprocess
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET

PACKAGE="com.inpersonmeetkit.app"
TITLE="Synthetic product capture A"
NOTE="Synthetic fixture note A"
VIRTUAL_AUDIO="unix:/nonexistent-meetkit-ci-audio"
RECORD="android.permission.RECORD_AUDIO"
NOTIFY="android.permission.POST_NOTIFICATIONS"
PERMISSION_PACKAGES={"com.android.permissioncontroller","com.google.android.permissioncontroller"}
STAGES=("ISOLATION","INSTALL","UNCONSENTED","START","ACTIVE","NOTE","LOCK","WAKE","PAUSE","BREAK","RESUME","FINISH","SEALED","MEDIA","HISTORY","REOPEN","COMPLETE")
ACTIONS={"Start meeting","Everyone agrees to recording and photos","Pause microphone","Resume recording","Finish meeting","Quick note","Save note","Mark important moment","Meeting title (optional)","Meetings","Open meeting: "+TITLE}
UUID_RE=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
SHA_RE=re.compile(r"[0-9a-f]{64}")
MAX_MANIFEST=128*1024
MAX_SEGMENT=4*1024*1024
SCREEN_W,SCREEN_H,DPI=720,1280,320

class Hold(Exception):
    pass

def require(value,code):
    if not value:raise Hold(code)

def valid_id(value):
    return isinstance(value,str) and UUID_RE.fullmatch(value) is not None and value!=str(uuid.UUID(int=0))

def rect(node):
    match=re.fullmatch(r"\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]",node.get("bounds",""))
    return tuple(map(int,match.groups())) if match else None

def exact_nodes(tree,label,package=PACKAGE,cls=None,first_line=False):
    nodes=[]
    for node in tree.iter("node"):
        if node.get("package")!=package or node.get("visible-to-user")=="false" or cls and node.get("class")!=cls:continue
        text=node.get("text","").split("\n",1)[0] if first_line else node.get("text","")
        if text==label or not first_line and node.get("content-desc")==label:nodes.append(node)
    return nodes

def exact_action(tree,label,package=PACKAGE):
    nodes=exact_nodes(tree,label,package)
    require(len(nodes)<=1,"AMBIGUOUS_CONTROL")
    if not nodes:return None
    node=nodes[0];b=rect(node)
    if node.get("enabled")!="true" or node.get("clickable")!="true" or b is None:return None
    if not (0<=b[0]<b[2]<=SCREEN_W and 0<=b[1]<b[3]<=SCREEN_H and b[2]-b[0]>=96 and b[3]-b[1]>=96):return None
    return ((b[0]+b[2])//2,(b[1]+b[3])//2)

def focus_package(raw):
    lines=re.findall(r"(?m)^\s*mCurrentFocus=([^\n]+)",raw)
    if len(lines)!=1:return None
    m=re.fullmatch(r"Window\{[0-9a-fA-F]+ u[0-9]+ ([A-Za-z0-9_.]+)/[A-Za-z0-9_.$]+\}",lines[0].strip())
    return m[1] if m else None

def appops(raw):
    values=[line.strip() for line in raw.splitlines() if re.match(r"^\s*RECORD_AUDIO:\s*allow(?:;|$)",line)]
    if len(values)!=1:return None
    line=values[0]
    if re.search(r"\brunning(?:=true|(?=\s*[;)]?\s*$))",line,re.I):return True
    if re.search(r"\bduration=[+]?[0-9]",line) and (not re.search(r"\brunning",line,re.I) or re.search(r"\brunning=false\b",line,re.I)):return False
    return None

def permissions(raw):
    pairs=re.findall(r"(android\.permission\.(?:RECORD_AUDIO|POST_NOTIFICATIONS)): granted=(true|false)",raw)
    found={}
    for key,value in pairs:
        require(key not in found or found[key]==(value=="true"),"AMBIGUOUS_PERMISSION")
        found[key]=value=="true"
    require(set(found)=={RECORD,NOTIFY},"PERMISSION_EVIDENCE_MISSING")
    return found

def notification_present(raw):
    # Exact package/id key, no content or notification strings logged.
    keys=[line.strip().split("|") for line in raw.splitlines() if line.strip()]
    require(all(len(key)>=5 for key in keys),"NOTIFICATION_UNKNOWN")
    own=[key for key in keys if key[1]==PACKAGE]
    require(len(own)<=1 and all(key[2]=="50" for key in own),"NOTIFICATION_SCOPE")
    return len(own)==1

def loopback_network(token,version):
    try:
        address=ipaddress.ip_network(token,strict=False)
        return address.version==version and address.subnet_of(ipaddress.ip_network("127.0.0.0/8" if version==4 else "::1/128"))
    except ValueError:return False

def verify_offline(links,addr4,addr6,route4,route6):
    """Only explicit loopback state; reject missing evidence or routable non-loopback."""
    seen=set();indices={}
    for line in links.splitlines():
        m=re.match(r"^(\d+):[ \t]+([^:\s]+):[ \t]+<([^>]*)>.*\bstate[ \t]+([A-Z_]+)(?:[ \t]|$)",line.strip())
        require(m is not None,"NETWORK_LINK_UNKNOWN")
        index=int(m[1]);raw_name=m[2];name=raw_name.split("@",1)[0];flags=set(m[3].split(","))
        require(index>0 and index not in indices and name not in seen,"NETWORK_LINK_DUPLICATE")
        seen.add(name);indices[index]=name
        require((raw_name=="lo" and "LOOPBACK" in flags and "UP" in flags) if name=="lo" else ("UP" not in flags and "LOWER_UP" not in flags and m[4]=="DOWN"),"NETWORK_LINK_ACTIVE")
    require("lo" in seen,"NETWORK_LOOPBACK_MISSING")
    for ver,addresses,routes in ((4,addr4,route4),(6,addr6,route6)):
        found=False
        for line in addresses.splitlines():
            # iproute2 -o aligns columns with horizontal whitespace (e.g.
            # "1: lo    inet ..."). Match the full line and separately
            # validate exact loopback link index, name, family and address.
            m=re.fullmatch(r"(\d+):[ \t]+([^\s]+)[ \t]+(inet6?)[ \t]+([^\s]+)(?:[ \t]+([^\r\n]*))?",line.strip())
            require(m is not None,"NETWORK_ADDRESS_UNKNOWN")
            require(indices.get(int(m[1]))=="lo" and m[2]=="lo" and m[3]==("inet" if ver==4 else "inet6") and "/" in m[4] and loopback_network(m[4],ver),"NETWORK_ADDRESS_ACTIVE")
            # Complete stock loopback suffix grammar. The oneline backslash
            # is allowed only before the optional complete lifetime pair.
            # Unknown labels, flags, peer/anycast, duplicate metadata and
            # malformed lifetimes must never become positive evidence.
            suffix=re.fullmatch(
                r"(?:brd[ \t]+([^\s]+)[ \t]+)?scope[ \t]+host"
                r"(?:[ \t]+nodad)?(?:[ \t]+permanent)?(?:[ \t]+noprefixroute)?"
                r"(?:[ \t]+proto[ \t]+kernel_lo)?(?:[ \t]+lo)?"
                r"(?:(?:[ \t]*\\[ \t]+|[ \t]+)valid_lft[ \t]+(forever|[0-9]+sec)"
                r"[ \t]+preferred_lft[ \t]+(forever|[0-9]+sec))?",
                m[5] or "")
            require(suffix is not None,"NETWORK_ADDRESS_UNKNOWN")
            if suffix[1] is not None:
                # Broadcast is one IPv4 host address, never a prefix.
                try:broadcast=ipaddress.ip_address(suffix[1])
                except ValueError:raise Hold("NETWORK_ADDRESS_ACTIVE")
                require(ver==4 and broadcast.version==4 and broadcast.is_loopback,"NETWORK_ADDRESS_ACTIVE")
            if suffix[2] is not None and suffix[2]!="forever":
                require(suffix[3]!="forever" and int(suffix[3][:-3])<=int(suffix[2][:-3]),"NETWORK_ADDRESS_UNKNOWN")
            found=True
        require(found,"NETWORK_ADDRESS_UNKNOWN")
        found=False
        for line in routes.splitlines():
            fields=line.split();require(bool(fields),"NETWORK_ROUTE_UNKNOWN")
            require(not {"via","nexthop","encap","nhid"}.intersection(fields),"NETWORK_NEXT_HOP")
            devices=[fields[i+1] for i,v in enumerate(fields[:-1]) if v=="dev"]
            require(fields.count("dev")==len(devices) and all(d=="lo" for d in devices),"NETWORK_ROUTE_ACTIVE")
            if fields[0] in {"unreachable","prohibit","blackhole","throw"}:
                require(len(fields)>1,"NETWORK_ROUTE_UNKNOWN")
                # blocked routes aren't a forwarding path; any next hop/device already rejected
                continue
            target=fields[1] if fields[0] in {"local","broadcast","unicast"} and len(fields)>1 else fields[0]
            require(devices==["lo"] and loopback_network(target,ver),"NETWORK_ROUTE_ACTIVE");found=True
        require(found,"NETWORK_ROUTE_UNKNOWN")

def verify_manifest(data,meeting,state,expected_audio):
    """Canonical legacy selected local synthetic journal only, no paths returned."""
    require(valid_id(meeting) and len(data)<=MAX_MANIFEST,"JOURNAL_LIMIT")
    try:j=json.loads(data)
    except (ValueError,UnicodeError):raise Hold("JOURNAL_INVALID")
    require(isinstance(j,dict) and j.get("meeting_id")==meeting and j.get("title")==TITLE and j.get("state")==state,"JOURNAL_SCOPE")
    require(j.get("consent") is True and j.get("automatic_upload") is False and not j.get("endpoint") and not j.get("token_key"),"JOURNAL_TRANSFER")
    require(not any(key in j for key in ("open_segment","open_photo")) and not j.get("recovery_required"),"JOURNAL_UNSEALED")
    if state=="finished":require(j.get("delivery")=="local" and isinstance(j.get("ended_at"),str),"JOURNAL_NOT_LOCAL")
    items=j.get("items");require(isinstance(items,list) and len(items)<=8 and all(isinstance(x,dict) for x in items),"JOURNAL_ITEMS")
    ids=[i.get("id") for i in items];require(all(valid_id(i) for i in ids) and len(set(ids))==len(ids),"JOURNAL_DUPLICATE")
    audio=[i for i in items if i.get("kind")=="audio"]
    notes=[i for i in items if i.get("kind")=="note"];highlights=[i for i in items if i.get("kind")=="highlight"]
    require(len(audio)==expected_audio and len(notes)==len(highlights)==1 and notes[0].get("text")==NOTE and highlights[0].get("text")=="Important moment","JOURNAL_COUNTS")
    breaks=[i for i in items if i.get("kind")=="break"]
    expected_breaks=["Pause","Resume"] if state=="finished" else ["Pause"]
    require([i.get("text") for i in breaks]==expected_breaks and len(items)==len(audio)+2+len(expected_breaks),"JOURNAL_COUNTS")
    require(items.index(audio[0])<items.index(breaks[0]),"JOURNAL_ORDER")
    if state=="finished":require(items.index(breaks[0])<items.index(breaks[1])<items.index(audio[1]),"JOURNAL_ORDER")
    for i in audio:
        require(i.get("filename")==i["id"]+".m4a" and i.get("mime")=="audio/mp4" and type(i.get("size_bytes")) is int and 0<i["size_bytes"]<=MAX_SEGMENT and isinstance(i.get("sha256"),str) and SHA_RE.fullmatch(i["sha256"]),"MEDIA_METADATA")
    return audio

MAX_PCM=180*44100*2+8192
MAX_PROBE=2*1024*1024

def strict_media_command(args,output_limit,stdout_path,runner=subprocess.run):
    """A failing decoder or any stderr is HOLD, even with zero exit status.
    Bound the complete decode/output at OS level, never use ffmpeg -t/-fs clipping.
    The injected runner is for pure host tests; main uses subprocess.run.
    """
    def limit():
        resource.setrlimit(resource.RLIMIT_FSIZE,(output_limit,output_limit))
    try:
        with stdout_path.open("wb") as out:
            result=runner(args,stdout=out,stderr=subprocess.PIPE,timeout=30,check=False,preexec_fn=limit)
    except (OSError,subprocess.SubprocessError):raise Hold("MEDIA_DECODER_HOLD")
    require(result.returncode==0 and result.stderr==b"","MEDIA_DECODER_HOLD")

def media_facts(probe,frames_bytes,receipt,lower,upper):
    """Complete independent frame accounting and PCM decode; duration alone cannot prove a valid tail."""
    streams=probe.get("streams",[]);fmt=probe.get("format",{})
    require(len(streams)==1 and streams[0].get("codec_name")=="aac" and streams[0].get("codec_type")=="audio" and streams[0].get("channels")==1 and str(streams[0].get("sample_rate"))=="44100","MEDIA_TRACK")
    stream=streams[0]
    require("mp4" in fmt.get("format_name","").split(",") or "m4a" in fmt.get("format_name","").split(","),"MEDIA_CONTAINER")
    try:
        duration=float(fmt["duration"]);track_duration=float(stream["duration"])
        frame_count=int(stream["nb_read_frames"]);packet_count=int(stream["nb_read_packets"])
        duration_ticks=int(stream["duration_ts"]);num,den=map(int,stream["time_base"].split("/"))
    except (KeyError,TypeError,ValueError):raise Hold("MEDIA_DURATION")
    require(0<duration<=180 and 0<track_duration<=180 and num>0 and den>0 and duration_ticks>0 and abs(duration-track_duration)<=.2 and abs(duration_ticks*num/den-track_duration)<=.002 and max(.1,lower-2)<=duration<=upper+2,"MEDIA_DURATION")
    frames=probe.get("frames",[])
    require(isinstance(frames,list) and 0<frame_count==len(frames)<=8192 and frame_count<=packet_count<=frame_count+4,"MEDIA_FRAME_COUNT")
    samples=0
    for frame in frames:
        n=frame.get("nb_samples") if isinstance(frame,dict) else None
        require(type(n) is int and 0<n<=2048,"MEDIA_FRAME_SAMPLES")
        samples+=n
    require(0<samples<=MAX_PCM//2 and abs(samples-track_duration*44100)<=4096,"MEDIA_SAMPLE_DURATION")
    require(type(frames_bytes) is int and frames_bytes==samples*2 and frames_bytes<=MAX_PCM,"MEDIA_DECODE")
    return round(duration*1000)

def validate_audio(src,receipt,lower,upper,folder):
    probe_path=folder/"probe.json";pcm=folder/"synthetic.pcm";unused=folder/"decoder.stdout"
    strict_media_command(["ffprobe","-v","error","-err_detect","explode","-protocol_whitelist","file,pipe",
        "-count_frames","-count_packets","-show_frames","-show_entries",
        "format=duration,format_name:stream=codec_name,codec_type,sample_rate,channels,duration,nb_read_frames,nb_read_packets,time_base,duration_ts:frame=nb_samples",
        "-of","json",str(src)],MAX_PROBE,probe_path)
    require(0<probe_path.stat().st_size<=MAX_PROBE,"MEDIA_PROBE_LIMIT")
    try:probe=json.loads(probe_path.read_bytes())
    except (ValueError,UnicodeError):raise Hold("MEDIA_PROBE_INVALID")
    # Validate pre-decode frame and duration bounds; do not even start full PCM decode for a hostile/excessive probe.
    frames=probe.get("frames",[]) if isinstance(probe,dict) else []
    require(isinstance(frames,list) and 0<len(frames)<=8192,"MEDIA_FRAME_COUNT")
    expected_samples=sum(frame.get("nb_samples",0) for frame in frames if isinstance(frame,dict) and type(frame.get("nb_samples")) is int and 0<frame["nb_samples"]<=2048)
    media_facts(probe,expected_samples*2,receipt,lower,upper)
    strict_media_command(["ffmpeg","-v","error","-xerror","-err_detect","explode","-nostdin","-protocol_whitelist","file,pipe",
        "-i",str(src),"-map","0:a:0","-f","s16le","-y",str(pcm)],MAX_PCM,unused)
    require(pcm.is_file(),"MEDIA_DECODE")
    ms=media_facts(probe,pcm.stat().st_size,receipt,lower,upper)
    probe_path.unlink();unused.unlink();pcm.unlink();return ms

def no_service(raw):
    lines=[line.strip() for line in raw.splitlines() if line.strip()]
    # Exact affirmative ActivityManager empty-filter receipt; unknown formats hold.
    return lines in [["ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)"],
                     ["ACTIVITY MANAGER SERVICES (dumpsys activity services)","No services match: "+PACKAGE]]

def verify_unconsented(tree,package_focus,grants,operation,service_dump,notification):
    consent=exact_nodes(tree,"Everyone agrees to recording and photos",cls="android.widget.CheckBox")
    share=exact_nodes(tree,"Allow automatic upload for this meeting",cls="android.widget.CheckBox")
    require(len(consent)==len(share)==1 and consent[0].get("checked")=="false" and share[0].get("checked")=="false" and share[0].get("enabled")=="false","NEGATIVE_CONSENT")
    require(package_focus==PACKAGE and grants=={RECORD:False,NOTIFY:False} and operation is not True and no_service(service_dump) and notification is False,"NEGATIVE_CONSENT")

GUEST_BOUNDARY_STATES={"GUEST_LOOPBACK_ONLY_HOST_BOUNDARY","GUEST_VIRTUAL_ROUTES_RETAINED"}

def same_host_namespace(current,actual,named):
    require((current.st_dev,current.st_ino)==(actual.st_dev,actual.st_ino)==(named.st_dev,named.st_ino),"HOST_NAMESPACE")

def verify_host_links_only(links):
    rows=links.splitlines()
    require(len(rows)==1 and re.match(r"^\d+:[ \t]+lo:[ \t]+<",rows[0].strip()) is not None,"HOST_LINKS")

def verify_capture_boundary(host_check,guest_uid,airplane,wifi,mobile,read_guest,classify):
    """The host namespace is the actual synthetic egress boundary. Never infer guest loopback."""
    require(host_check() is True,"HOST_NAMESPACE")
    require(guest_uid()=="2000","GUEST_UID")
    require((airplane(),wifi(),mobile())==("1","0","0"),"GUEST_RADIO")
    try:
        state=classify(*read_guest())
    except (AssertionError,ValueError,TypeError,OSError):
        raise Hold("GUEST_NETWORK_UNKNOWN")
    require(state in GUEST_BOUNDARY_STATES,"GUEST_NETWORK_UNKNOWN")
    # Reaffirm host process/netns after the guest observations; no stale proof.
    require(host_check() is True,"HOST_NAMESPACE")
    require(guest_uid()=="2000","GUEST_UID")
    require((airplane(),wifi(),mobile())==("1","0","0"),"GUEST_RADIO")
    return state

def verify_host_process(pid,netns,avd,serial,sdk):
    """Actual selected emulator process and named loopback-only host namespace, not flag-only proof."""
    require(type(pid) is int and pid>1 and re.fullmatch(r"[A-Za-z0-9_-]+",netns),"HOST_NAMESPACE")
    proc=Path("/proc")/str(pid)
    try:
        current=Path("/proc/self/ns/net").stat();actual=(proc/"ns/net").stat();named=(Path("/run/netns")/netns).stat()
        same_host_namespace(current,actual,named)
        require(not Path("/dev/snd").exists() and not list(Path("/dev").glob("video*")),"HOST_MEDIA")
        executable=(proc/"exe").resolve(strict=True)
        require(executable.is_relative_to(sdk.resolve()/"emulator") and executable.name in {"emulator","qemu-system-x86_64","qemu-system-x86_64-headless"},"HOST_EMULATOR_EXECUTABLE")
        args=(proc/"cmdline").read_bytes().decode().rstrip("\0").split("\0")
        for flag,value in (("-avd",avd),("-port",serial.split("-")[-1]),("-camera-back","none"),("-camera-front","none")):
            require(args.count(flag)==1 and args.index(flag)+1<len(args) and args[args.index(flag)+1]==value,"HOST_EMULATOR_ARGS")
        require(not set(args).intersection({"-qemu","-audio","-audio-in","-audio-out","-audiodev","-allow-host-audio","-webcam"}),"HOST_MEDIA_OVERRIDE")
        # The selected synthetic process must be launched with scrubbed env.
        # Read only bounded proc data; never log other values.
        with (proc/"environ").open("rb") as f:raw=f.read(65537)
        require(len(raw)<=65536,"HOST_EMULATOR_ENV")
        keys={};allowed={"HOME","PATH","ANDROID_HOME","ANDROID_SDK_ROOT","ANDROID_USER_HOME","ANDROID_AVD_HOME","QEMU_AUDIO_DRV","PULSE_SERVER","LANG","LC_ALL","TMPDIR","LD_LIBRARY_PATH","QT_QPA_PLATFORM"}
        for field in raw.rstrip(b"\0").split(b"\0"):
            k,sep,v=field.partition(b"=");key=k.decode()
            require(sep==b"=" and key in allowed and key not in keys,"HOST_EMULATOR_ENV")
            keys[key]=v
        require(keys.get("QEMU_AUDIO_DRV")==b"none" and keys.get("PULSE_SERVER")==VIRTUAL_AUDIO.encode(),"HOST_AUDIO")
        require(not any(os.environ.get(k) for k in ("ADB_SERVER_SOCKET","ANDROID_ADB_SERVER_ADDRESS","ANDROID_ADB_SERVER_PORT","ADB_SERVER_HOST","ADB_SERVER_PORT")),"HOST_ADB_OVERRIDE")
        output=lambda *args:run_cmd(["ip",*args],timeout=5).decode()
        host_links=output("-o","link","show");verify_host_links_only(host_links)
        verify_offline(host_links,output("-o","-4","addr","show"),output("-o","-6","addr","show"),output("-4","route","show","table","all"),output("-6","route","show","table","all"))
        return True
    except (OSError,UnicodeError,ValueError):raise Hold("HOST_NAMESPACE")

def parse_screen(power,display):
    lab=Path(__file__).resolve().parents[2]/"experiments/android-capture-lab/tests/emulator_journey.py"
    spec=importlib.util.spec_from_file_location("synthetic_screen_parser",lab)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.screen_evidence(power.encode(),display.encode())

def emit(stage,status):
    require(stage in STAGES and status in {"BEGIN","PASS","HOLD"},"MARKER")
    print("PRODUCT_CAPTURE:"+stage+":"+status,flush=True)

def run_cmd(args,timeout=8,input_data=None):
    try:return subprocess.run(args,input=input_data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=True).stdout
    except (OSError,subprocess.SubprocessError):raise Hold("COMMAND_HOLD")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial",required=True)
    parser.add_argument("--apk",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--signer-sha256",required=True)
    parser.add_argument("--aapt",type=Path,required=True)
    parser.add_argument("--apksigner",type=Path,required=True)
    parser.add_argument("--avd",required=True)
    parser.add_argument("--emulator-pid",required=True,type=int)
    parser.add_argument("--netns",required=True)
    parser.add_argument("--virtual-silence-host-mic-disabled",action="store_true",required=True)
    a=parser.parse_args()
    stage="ISOLATION";installed=False;journey_complete=False
    def adb(*args,timeout=8):return run_cmd(["adb","-s",a.serial,*args],timeout=timeout)
    def sh(*args,timeout=8):return adb("shell",*args,timeout=timeout).decode("utf-8","strict")
    def dump():
        sh("uiautomator","dump","/data/local/tmp/meetkit-product-capture.xml",timeout=8)
        data=adb("exec-out","cat","/data/local/tmp/meetkit-product-capture.xml",timeout=5)
        require(0<len(data)<=2*1024*1024,"UI_DUMP_LIMIT")
        try:return ET.fromstring(data)
        except ET.ParseError:raise Hold("UI_DUMP_INVALID")
    def focus():return focus_package(sh("dumpsys","window",timeout=5))
    def perm():return permissions(sh("dumpsys","package",PACKAGE))
    def op():return appops(sh("cmd","appops","get",PACKAGE,"RECORD_AUDIO",timeout=5))
    def notice(expected):require(notification_present(sh("cmd","notification","list",timeout=5)) is expected,"NOTIFICATION_UNCONFIRMED")
    def assert_op(expected):
        require(op() is expected,"APPOPS_UNCONFIRMED")
    def assert_offline():
        # Shared rootless guest classifier: successful complete syntactic readback
        # only; retained guest virtual routes are not guest-loopback proof.
        from product_settings_smoke import classify_guest_network
        def host_and_sole():
            require(verify_host_process(a.emulator_pid,a.netns,a.avd,a.serial,Path(os.environ["ANDROID_HOME"])) is True,"HOST_NAMESPACE")
            require(run_cmd(["adb","devices"]).decode().split()==["List","of","devices","attached",a.serial,"device"],"EMULATOR_SOLE")
            return True
        return verify_capture_boundary(
            host_and_sole,
            lambda:sh("id","-u").strip(),
            lambda:sh("settings","get","global","airplane_mode_on").strip(),
            lambda:sh("settings","get","global","wifi_on").strip(),
            lambda:sh("settings","get","global","mobile_data").strip(),
            lambda:(sh("ip","-o","link","show"),sh("ip","-o","-4","addr","show"),sh("ip","-o","-6","addr","show"),sh("ip","-4","route","show","table","all"),sh("ip","-6","route","show","table","all")),
            classify_guest_network)
    def status(tree,label):return len(exact_nodes(tree,label,cls="android.widget.TextView",first_line=True))==1
    def scroll(tree,top):
        require(focus()==PACKAGE,"UI_FOCUS")
        nodes=[n for n in tree.iter("node") if n.get("package")==PACKAGE and n.get("class")=="android.widget.ScrollView" and n.get("scrollable")=="true"]
        if len(nodes)!=1:return False
        b=rect(nodes[0]);require(b is not None and 0<=b[0]<b[2]<=SCREEN_W and 0<=b[1]<b[3]<=SCREEN_H and b[3]-b[1]>=240,"SCROLL_BOUNDS")
        x=(b[0]+b[2])//2;y1=b[1]+(b[3]-b[1])//4;y2=b[3]-(b[3]-b[1])//4
        sh("input","swipe",str(x),str(y1 if top else y2),str(x),str(y2 if top else y1),"300",timeout=5)
        return True
    def tap(label,package=PACKAGE):
        require(package in {PACKAGE}|PERMISSION_PACKAGES and (label in ACTIONS or package in PERMISSION_PACKAGES and label in {"While using the app","Allow"}),"ACTION_SCOPE")
        for direction in (True,False):
            for _ in range(5 if package==PACKAGE else 1):
                tree=dump();require(focus()==package,"UI_FOCUS")
                point=exact_action(tree,label,package)
                if point:
                    fresh=dump();require(focus()==package,"UI_FOCUS")
                    latest=exact_action(fresh,label,package)
                    if latest!=point:continue
                    started=time.monotonic();sh("input","tap",str(point[0]),str(point[1]),timeout=5)
                    return started
                if package!=PACKAGE or not scroll(tree,direction):break
        raise Hold("CONTROL_MISSING")
    def find(label,first_line=False,enabled=None):
        for direction in (True,False):
            for _ in range(6):
                tree=dump();require(focus()==PACKAGE,"UI_FOCUS")
                nodes=exact_nodes(tree,label,first_line=first_line)
                if len(nodes)==1 and (enabled is None or nodes[0].get("enabled")==enabled):return nodes[0]
                require(len(nodes)<=1,"AMBIGUOUS_CONTROL")
                if not scroll(tree,direction):break
        raise Hold("UI_MISSING")
    def top():
        for _ in range(5):
            tree=dump()
            if not scroll(tree,True):break
    def wait_status(label,seconds=45):
        tree=dump();require(focus()==PACKAGE,"UI_FOCUS")
        if status(tree,label):return
        top()
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            tree=dump();require(focus()==PACKAGE,"UI_FOCUS")
            if status(tree,label):return
            if any(status(tree,bad) for bad in ("Microphone status unconfirmed · Pause available","Interrupted · review local evidence","Capture status unavailable")):raise Hold("UI_INTERRUPTED")
            time.sleep(.3)
        raise Hold("STATUS_TIMEOUT")
    def wait_op(expected,seconds=20):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if op() is expected:
                if expected is False:
                    time.sleep(1);assert_op(False)
                return time.monotonic()
            time.sleep(.3)
        raise Hold("APPOPS_UNCONFIRMED")
    def type_fixture(field,content):
        tap(field);sh("input","text",content.replace(" ","%s"),timeout=5)
        ime=sh("dumpsys","input_method",timeout=5)
        if re.search(r"(?m)^\s*mInputShown=true(?:\s|$)",ime):sh("input","keyevent","4",timeout=5)
        require(focus()==PACKAGE,"UI_FOCUS")
    def selected_meeting():
        raw=sh("run-as",PACKAGE,"ls","-1","files/meetings").splitlines()
        require(len(raw)==1 and valid_id(raw[0]),"MEETING_SCOPE")
        return raw[0]
    def manifest(meeting):
        require(valid_id(meeting),"MEETING_SCOPE")
        data=adb("exec-out","run-as",PACKAGE,"head","-c",str(MAX_MANIFEST+1),"files/meetings/"+meeting+"/meeting.json",timeout=10)
        require(len(data)<=MAX_MANIFEST,"JOURNAL_LIMIT");return data
    def stage_begin(value):
        nonlocal stage;stage=value;emit(stage,"BEGIN");assert_offline()
    def stage_pass():assert_offline();emit(stage,"PASS")
    try:
        emit(stage,"BEGIN")
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_OS")=="Linux" and os.environ.get("RUNNER_ARCH")=="X64" and os.environ.get("GITHUB_REPOSITORY")=="kfirs/meetKit" and os.environ.get("GITHUB_REF")=="refs/heads/codex/meetkit-wave2-3-adapters","RUNNER_SCOPE")
        require(Path("/dev/kvm").exists() and stat.S_ISCHR(Path("/dev/kvm").stat().st_mode) and not Path("/dev/snd").exists() and not list(Path("/dev").glob("video*")),"HOST_MEDIA_OR_KVM")
        require(os.environ.get("QEMU_AUDIO_DRV")=="none" and os.environ.get("PULSE_SERVER")==VIRTUAL_AUDIO,"HOST_AUDIO")
        require(re.fullmatch(r"emulator-[0-9]+",a.serial) is not None and re.fullmatch(r"[A-Za-z0-9_-]+",a.avd) is not None,"EMULATOR_SCOPE")
        require(run_cmd(["adb","devices"]).decode().split()==["List","of","devices","attached",a.serial,"device"],"EMULATOR_SOLE")
        require(sh("getprop","ro.kernel.qemu").strip()=="1" and sh("getprop","ro.build.version.sdk").strip()=="35","EMULATOR_IDENTITY")
        require(adb("emu","avd","name").decode().splitlines()==[a.avd,"OK"],"AVD_IDENTITY")
        avd_home=Path(os.environ["ANDROID_AVD_HOME"]);config=(avd_home/(a.avd+".avd")/"config.ini").read_text()
        config_lines=config.splitlines()
        for item in ("hw.audioInput=yes","hw.audioOutput=no","hw.camera.back=none","hw.camera.front=none"):
            key=item.split("=")[0];require([line for line in config_lines if line.startswith(key+"=")]==[item],"AVD_MEDIA_SCOPE")
        assert_offline()
        require(sh("wm","size").strip()=="Physical size: 720x1280" and sh("wm","density").strip()=="Physical density: 320","VIEWPORT")
        require(SHA_RE.fullmatch(a.sha256) and SHA_RE.fullmatch(a.signer_sha256) and hashlib.sha256(a.apk.read_bytes()).hexdigest()==a.sha256,"APK_IDENTITY")
        certs=run_cmd([str(a.apksigner),"verify","--print-certs",str(a.apk)],timeout=30).decode()
        require(re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([0-9a-f]{64})$",certs,re.M)==[a.signer_sha256],"APK_SIGNER")
        badging=run_cmd([str(a.aapt),"dump","badging",str(a.apk)],timeout=20).decode()
        require(re.search(r"^package: name='com\.inpersonmeetkit\.app'",badging,re.M) and "application-label:'MeetMeKit'" in badging and "launchable-activity: name='com.inpersonmeetkit.app.MainActivity'" in badging and "application-debuggable" in badging,"APK_MANIFEST")
        require(not sh("pm","list","packages",PACKAGE).strip(),"PACKAGE_EXISTS")
        stage_pass()
        stage_begin("INSTALL")
        require(adb("install",str(a.apk),timeout=30).strip() in {b"Success",b"Performing Streamed Install\nSuccess"},"INSTALL_HOLD");installed=True
        require(perm()=={RECORD:False,NOTIFY:False},"FRESH_PERMISSION")
        require(re.fullmatch(r"[0-9]+",sh("run-as",PACKAGE,"id","-u").strip()) is not None,"DEBUG_ONLY")
        require("files" not in sh("run-as",PACKAGE,"ls","-1",".").splitlines(),"FRESH_DATA")
        sh("am","start","-W","-n",PACKAGE+"/.MainActivity",timeout=20)
        wait_status("Microphone not observed")
        stage_pass()
        stage_begin("UNCONSENTED")
        require(find("Everyone agrees to recording and photos").get("checked")=="false","CONSENT_DEFAULT")
        share=find("Allow automatic upload for this meeting")
        require(share.get("checked")=="false" and share.get("enabled")=="false","UPLOAD_DEFAULT")
        tap("Start meeting");time.sleep(1)
        # Re-find exact UI controls after the negative gesture; no permission dialog.
        find("Everyone agrees to recording and photos");find("Allow automatic upload for this meeting")
        verify_unconsented(dump(),focus(),perm(),op(),sh("dumpsys","activity","services",PACKAGE),notification_present(sh("cmd","notification","list",timeout=5)))
        stage_pass()
        stage_begin("START")
        type_fixture("Meeting title (optional)",TITLE)
        tap("Everyone agrees to recording and photos")
        require(find("Everyone agrees to recording and photos").get("checked")=="true","CONSENT_UNCONFIRMED")
        for _ in range(3):
            assert_offline();start_tap=tap("Start meeting")
            time.sleep(.8);pkg=focus()
            if pkg in PERMISSION_PACKAGES:
                tree=dump();words=" ".join(n.get("text","") for n in tree.iter("node") if n.get("package")==pkg)
                require("MeetMeKit" in words,"PERMISSION_SCOPE")
                if "record audio" in words.lower() and not perm()[RECORD]:tap("While using the app",pkg)
                elif "notification" in words.lower() and not perm()[NOTIFY]:tap("Allow",pkg)
                else:raise Hold("PERMISSION_SCOPE")
                for _ in range(10):
                    if focus()==PACKAGE:break
                    time.sleep(.3)
                else:raise Hold("PERMISSION_RETURN")
                continue
            require(pkg==PACKAGE,"UI_FOCUS");break
        else:raise Hold("PERMISSION_SEQUENCE")
        stage_pass()
        stage_begin("ACTIVE")
        wait_status("Microphone recording");assert_op(True);notice(True);first_active=time.monotonic();assert_offline()
        meeting=selected_meeting();stage_pass()
        stage_begin("NOTE")
        type_fixture("Quick note",NOTE);tap("Save note");tap("Mark important moment");assert_op(True)
        stage_pass()
        stage_begin("LOCK")
        require(parse_screen(sh("dumpsys","power"),sh("dumpsys","display"))=="ON","SCREEN_ON_UNCONFIRMED")
        sh("input","keyevent","223",timeout=5)
        for _ in range(10):
            if parse_screen(sh("dumpsys","power"),sh("dumpsys","display"))=="OFF":break
            time.sleep(.5)
        else:raise Hold("SCREEN_OFF_UNCONFIRMED")
        assert_op(True);time.sleep(5)
        require(parse_screen(sh("dumpsys","power"),sh("dumpsys","display"))=="OFF","SCREEN_DWELL")
        assert_op(True);stage_pass()
        stage_begin("WAKE")
        sh("input","keyevent","224",timeout=5);sh("wm","dismiss-keyguard",timeout=5)
        for _ in range(10):
            if parse_screen(sh("dumpsys","power"),sh("dumpsys","display"))=="ON":break
            time.sleep(.5)
        else:raise Hold("SCREEN_WAKE_UNCONFIRMED")
        wait_status("Microphone recording");assert_op(True);notice(True);stage_pass()
        stage_begin("PAUSE")
        assert_op(True);first_last=time.monotonic();tap("Pause microphone")
        first_release=wait_op(False);wait_status("Paused · microphone off")
        first_manifest=manifest(meeting);verify_manifest(first_manifest,meeting,"paused",1)
        stage_pass()
        stage_begin("BREAK");time.sleep(5);assert_op(False)
        require(manifest(meeting)==first_manifest,"BREAK_JOURNAL_CHANGED");assert_offline();stage_pass()
        stage_begin("RESUME")
        assert_offline();second_start=tap("Resume recording");wait_status("Microphone recording");assert_op(True);notice(True);second_active=time.monotonic();stage_pass()
        time.sleep(10)
        stage_begin("FINISH");assert_op(True);second_last=time.monotonic();tap("Finish meeting")
        second_release=wait_op(False);wait_status("Microphone not observed");notice(False);stage_pass()
        stage_begin("SEALED")
        stored=manifest(meeting);audio=verify_manifest(stored,meeting,"finished",2)
        assert_offline();stage_pass()
        stage_begin("MEDIA")
        intervals=[(first_last-first_active,first_release-start_tap),(second_last-second_active,second_release-second_start)]
        with tempfile.TemporaryDirectory(prefix="meetkit-synthetic-only-") as d:
            for i,item in enumerate(audio):
                data=adb("exec-out","run-as",PACKAGE,"head","-c",str(MAX_SEGMENT+1),"files/meetings/"+meeting+"/"+item["filename"],timeout=20)
                require(len(data)==item["size_bytes"] and hashlib.sha256(data).hexdigest()==item["sha256"],"MEDIA_DIGEST")
                src=Path(d)/"synthetic.m4a";src.write_bytes(data)
                ms=validate_audio(src,item,*intervals[i],Path(d))
                print("PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:"+str(ms),flush=True)
                src.unlink()
        stage_pass()
        stage_begin("HISTORY")
        def history():
            tap("Meetings");tap("Open meeting: "+TITLE)
            selected=find("Finished local record",first_line=True)
            require("Stored locally" in selected.get("text","").splitlines(),"HISTORY_LOCAL")
            find("Evidence 1–4 of 4")
            # Verify original evidence labels through per-page displayed text; no playback/export.
            seen_audio=set();seen_text=set()
            for direction in (True,False):
                for _ in range(6):
                    tree=dump();require(focus()==PACKAGE,"UI_FOCUS")
                    for n in tree.iter("node"):
                        if n.get("package")!=PACKAGE:continue
                        text=n.get("text","");desc=n.get("content-desc","")
                        lines=text.splitlines()
                        if lines and lines[0].startswith("Saved local audio · "):seen_audio.add(lines[0])
                        if len(lines)==2 and lines[0].startswith("Saved note · ") and lines[1]==NOTE:seen_text.add("note")
                        if len(lines)==2 and lines[0].startswith("Marked moment · ") and lines[1]=="Important moment":seen_text.add("highlight")
                        if desc.startswith("Listen to local audio, Saved local audio, "):seen_audio.add("control:"+desc)
                    if len([x for x in seen_audio if x.startswith("control:")])==2 and seen_text=={"note","highlight"}:break
                    if not scroll(tree,direction):break
            require(len([x for x in seen_audio if x.startswith("control:")])==2 and seen_text=={"note","highlight"},"HISTORY_EVIDENCE")
            find("Send to agent",enabled="false")
        history();stage_pass()
        stage_begin("REOPEN")
        sh("am","force-stop",PACKAGE,timeout=5);wait_op(False)
        sh("am","start","-W","-n",PACKAGE+"/.MainActivity",timeout=20);history()
        require(manifest(meeting)==stored,"HISTORY_JOURNAL_CHANGED");assert_offline();stage_pass()
        stage_begin("COMPLETE");journey_complete=True;return 0
    except Hold as exc:
        emit(stage,"HOLD")
        code=str(exc);print("PRODUCT_CAPTURE_HOLD:"+stage+":"+(code if re.fullmatch(r"[A-Z_]+",code) else "CONTRACT_HOLD"),flush=True)
        return 1
    except (KeyError,ValueError,UnicodeError,ET.ParseError,OSError,subprocess.SubprocessError,TypeError,ImportError):
        emit(stage,"HOLD");print("PRODUCT_CAPTURE_HOLD:"+stage+":CONTRACT_HOLD",flush=True)
        return 1
    finally:
        if installed:
            # Only the exact newly-installed synthetic package; never resume or
            # bypass visible recording activation. Wrapper must destroy emulator
            # on any HOLD, and not run another capture route if release unknown.
            clean=False
            try:
                sh("am","force-stop",PACKAGE,timeout=5)
                if op() is False:
                    time.sleep(1);clean=op() is False and not notification_present(sh("cmd","notification","list",timeout=5))
                    if clean:assert_offline()
            except Exception:clean=False
            print("PRODUCT_CAPTURE_CLEANUP:"+("INACTIVE" if clean else "UNKNOWN"),flush=True)
            if not clean:
                if journey_complete:emit("COMPLETE","HOLD")
                return 1
            if journey_complete:emit("COMPLETE","PASS")

if __name__=="__main__":raise SystemExit(main())
