"""Bounded public output: exact capture stage enums, durations and cleanup."""
import argparse
import re
import sys
from pathlib import Path

STAGES=("ISOLATION","INSTALL","UNCONSENTED","START","ACTIVE","NOTE","LOCK","WAKE","PAUSE","BREAK","RESUME","FINISH","SEALED","MEDIA","HISTORY","REOPEN","COMPLETE")
FINISH_UI=("PRODUCT_CAPTURE_FINISH_UI:REQUEST_OR_SAVED_PASS","PRODUCT_CAPTURE_FINISH_UI:SAVED_PASS")
SCOPE="PRODUCT_CAPTURE_SCOPE:CORE_ONLY_NOTE_NOT_EXERCISED"
FULL_SCOPE="PRODUCT_CAPTURE_SCOPE:FULL_NOTE_AND_CORE"
MAX_BYTES=1048576
MAX_MARKERS=80
VIEWPORT_MARKERS=("PRODUCT_CAPTURE_VIEWPORT:RECORDING:PASS","PRODUCT_CAPTURE_VIEWPORT:PAUSED:PASS","PRODUCT_CAPTURE_VIEWPORT:RESUMED:PASS")
ADAPTIVE_MARKERS=("PRODUCT_CAPTURE_ADAPTIVE:PROFILE_NORMAL_192","PRODUCT_CAPTURE_ADAPTIVE:REDUCED_MOTION_STATIC","PRODUCT_CAPTURE_ADAPTIVE:NOTE_MARKERS_PASS","PRODUCT_CAPTURE_ADAPTIVE:PAUSED_MARKERS_PASS","PRODUCT_CAPTURE_ADAPTIVE:RESUMED_MARKERS_PASS")
STAGE_PATTERN="|".join(STAGES)

def collect(text):
    safe=[];invalid=False
    for line in text.splitlines():
        stage=re.fullmatch(r"PRODUCT_CAPTURE:("+STAGE_PATTERN+"):((?:BEGIN|PASS|HOLD))",line)
        detail=re.fullmatch(r"PRODUCT_CAPTURE_HOLD:("+STAGE_PATTERN+r"):[A-Z_]{1,64}",line)
        duration=re.fullmatch(r"PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:([1-9][0-9]{0,5})",line)
        if stage or detail or (duration and int(duration[1])<=180000) or line in (SCOPE,FULL_SCOPE,"PRODUCT_CAPTURE_CLEANUP:INACTIVE","PRODUCT_CAPTURE_CLEANUP:UNKNOWN",*FINISH_UI):
            if len(safe)<MAX_MARKERS:safe.append(line)
            else:invalid=True
        elif line.startswith(("PRODUCT_CAPTURE:","PRODUCT_CAPTURE_HOLD:","PRODUCT_MEDIA:","PRODUCT_CAPTURE_CLEANUP:","PRODUCT_CAPTURE_SCOPE:","PRODUCT_CAPTURE_FINISH_UI:")):
            invalid=True
    return safe,invalid

def verified(safe,invalid,scope="core"):
    if invalid or scope not in {"core","full"}:return False
    expected=[FULL_SCOPE if scope=="full" else SCOPE]
    for stage in STAGES:
        if scope=="core" and stage=="NOTE":continue
        expected.append("PRODUCT_CAPTURE:"+stage+":BEGIN")
        if stage=="FINISH":expected.extend(FINISH_UI)
        if stage=="MEDIA":expected.extend(["DURATION","DURATION"])
        if stage=="COMPLETE":expected.append("PRODUCT_CAPTURE_CLEANUP:INACTIVE")
        expected.append("PRODUCT_CAPTURE:"+stage+":PASS")
    return ["DURATION" if x.startswith("PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:") else x for x in safe]==expected

def verified_viewport(text):
    lines=text.splitlines()
    if tuple(line for line in lines if line.startswith("PRODUCT_CAPTURE_VIEWPORT:"))!=VIEWPORT_MARKERS:return False
    for marker,stage in zip(VIEWPORT_MARKERS,("ACTIVE","PAUSE","RESUME")):
        begin="PRODUCT_CAPTURE:"+stage+":BEGIN";done="PRODUCT_CAPTURE:"+stage+":PASS"
        if lines.count(begin)!=1 or lines.count(done)!=1 or not lines.index(begin)<lines.index(marker)<lines.index(done):return False
    return True

def verified_adaptive(text):
    lines=text.splitlines()
    if tuple(x for x in lines if x.startswith("PRODUCT_CAPTURE_ADAPTIVE:"))!=ADAPTIVE_MARKERS:return False
    for marker,stage in zip(ADAPTIVE_MARKERS,("ACTIVE","ACTIVE","NOTE","PAUSE","RESUME")):
        begin="PRODUCT_CAPTURE:"+stage+":BEGIN";end="PRODUCT_CAPTURE:"+stage+":PASS"
        if lines.count(begin)!=1 or lines.count(end)!=1 or not lines.index(begin)<lines.index(marker)<lines.index(end):return False
    return True

def signer_digest(text):
    certs=re.findall(r"^Signer #(\d+) certificate SHA-256 digest: ([0-9a-f]{64})$",text,re.M)
    if len(text)>MAX_BYTES or len(certs)!=1 or certs[0][0]!="1":raise ValueError("One exact signer required")
    return certs[0][1]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("log",nargs="?")
    p.add_argument("--scope",choices=("core","full"));p.add_argument("--require-viewport",action="store_true");p.add_argument("--require-adaptive",action="store_true")
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--filter",action="store_true");mode.add_argument("--require-pass",action="store_true");mode.add_argument("--signer",action="store_true")
    args=p.parse_args()
    if args.signer:
        print(signer_digest(sys.stdin.read(MAX_BYTES+1)));return 0
    if not args.log:return 1
    with Path(args.log).open("rb") as f:data=f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:return 1
    safe,invalid=collect(data.decode("utf-8","replace"))
    for line in safe:print(line)
    return 0 if not args.require_pass or verified(safe,invalid,args.scope) and (not args.require_viewport or verified_viewport(data.decode("utf-8","replace"))) and (not args.require_adaptive or args.scope=="full" and verified_adaptive(data.decode("utf-8","replace"))) else 1

if __name__=="__main__":raise SystemExit(main())
