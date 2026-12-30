"""CI-only no-microphone codec probe. Publishes fixed markers, never UI or media."""
import argparse
import hashlib
import pathlib
import re
import subprocess
import time
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"tests"))
from emulator_journey import HOLD_STEPS,HOLD_CAUSES

PACKAGE="com.inpersonmeetkit.capturetest.codecprobe"
ACTIVITY=PACKAGE+"/com.inpersonmeetkit.app.CodecProbeActivity"
PHASES=("FIXTURE","VALID_FIXTURE","MALFORMED","TRUNCATED","COMPLETE")
STATES=("CODEC_RUNNING","CODEC_PASS","CODEC_HOLD")

def observation(tree):
    status=set();phase=set();native=set();hold=set()
    for node in tree.iter("node"):
        if node.attrib.get("package")!=PACKAGE or node.attrib.get("class")!="android.widget.TextView":continue
        for line in node.attrib.get("text","").splitlines():
            if line in STATES:status.add(line)
            found=re.fullmatch(r"Probe phase: ([A-Z_]+)",line)
            if found and found[1] in PHASES:phase.add(found[1])
            n=re.fullmatch(r"Phase: ([A-Z_]+)",line)
            if n and n[1] in HOLD_STEPS:native.add(n[1])
            fault=re.fullmatch(r"First hold: ([A-Z_]+) / ([A-Z_]+)",line)
            if fault and fault[1] in HOLD_STEPS and fault[2] in HOLD_CAUSES:hold.add((fault[1],fault[2]))
    state=next(iter(status)) if len(status)==1 else "UNKNOWN"
    step=next(iter(native)) if len(native)==1 else "UNKNOWN"
    # Expected negative-control failures do not label the final PASS as a fault.
    cause="UNKNOWN"
    if state=="CODEC_HOLD" and len(hold)==1:step,cause=next(iter(hold))
    return (state,next(iter(phase)) if len(phase)==1 else "UNKNOWN",step,cause)

def packet_failure_facts(tree):
    # Only the known synthetic fixture, exact own probe TextView, bounded
    # numeric packet diagnostics; never dump any UI or raw encoded data.
    if observation(tree)[:2]!=("CODEC_HOLD","VALID_FIXTURE"):return {}
    values={}
    for node in tree.iter("node"):
        if node.attrib.get("package")!=PACKAGE or node.attrib.get("class")!="android.widget.TextView":continue
        for line in node.attrib.get("text","").splitlines():
            m=re.fullmatch(r"(FIRST_PACKET_PTS_US|LAST_PACKET_PTS_US|LAST_PACKET_BYTES): (-?[0-9]{1,11})",line)
            if not m:continue
            v=int(m[2])
            if m[1] in values:return {}
            if m[1]=="LAST_PACKET_BYTES":
                if not -1<=v<=64*1024*1024:continue
            elif not -1_000_000<=v<=3_602_000_000:continue
            values[m[1]]=v
    return values

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--serial",required=True);p.add_argument("--apk",required=True,type=pathlib.Path)
    p.add_argument("--sha256",required=True);p.add_argument("--aapt",required=True,type=pathlib.Path)
    a=p.parse_args()
    installed=False
    def cmd(*args,timeout=12):
        return subprocess.check_output(args,timeout=timeout,stderr=subprocess.DEVNULL)
    def adb(*args,timeout=12):return cmd("adb","-s",a.serial,*args,timeout=timeout)
    try:
        if not re.fullmatch(r"emulator-[0-9]+",a.serial):raise RuntimeError()
        if adb("shell","getprop","ro.kernel.qemu").strip()!=b"1" or adb("shell","getprop","ro.build.version.sdk").strip()!=b"35":raise RuntimeError()
        if hashlib.sha256(a.apk.read_bytes()).hexdigest()!=a.sha256:raise RuntimeError()
        if cmd(str(a.aapt),"dump","permissions",str(a.apk)).decode().splitlines()!=["package: "+PACKAGE]:raise RuntimeError()
        if adb("shell","pm","list","packages",PACKAGE).strip():raise RuntimeError()
        adb("install",str(a.apk),timeout=90);installed=True
        adb("shell","am","start","-n",ACTIVITY)
        end=time.monotonic()+80;previous=None;emitted=0
        while time.monotonic()<end:
            try:
                adb("shell","uiautomator","dump","/sdcard/meetkit-codec-probe.xml",timeout=5)
                tree=ET.fromstring(adb("exec-out","cat","/sdcard/meetkit-codec-probe.xml",timeout=3))
                state,phase,step,cause=observation(tree)
            except (subprocess.SubprocessError,ET.ParseError):state,phase,step,cause=("UNKNOWN",)*4
            current=(state,phase,step,cause)
            if current!=previous and (emitted<20 or state in ("CODEC_PASS","CODEC_HOLD")):
                print("LAB_CODEC:"+":".join(current),flush=True);emitted+=1
            previous=current
            if state=="CODEC_PASS" and phase=="COMPLETE":return 0
            if state=="CODEC_HOLD":
                for key,val in sorted(packet_failure_facts(tree).items()):print("LAB_CODEC_PACKET:"+key+":"+str(val),flush=True)
                return 1
            time.sleep(.5)
        print("LAB_CODEC:TIMEOUT",flush=True);return 1
    except Exception:
        print("LAB_CODEC:SETUP_HOLD",flush=True);return 1
    finally:
        if installed:
            # Only the package installed here, never other packages or data.
            try:adb("shell","am","force-stop",PACKAGE,timeout=5)
            except Exception:pass

if __name__=="__main__":raise SystemExit(main())
