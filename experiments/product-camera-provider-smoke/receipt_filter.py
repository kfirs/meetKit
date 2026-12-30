"""Bounded public output: exact capture stage enums, durations and cleanup."""
import argparse
import re
import sys
from pathlib import Path

STAGES=("ISOLATION","INSTALL","UNCONSENTED","START","ACTIVE","PHOTO_SUCCESS","LOCK","WAKE","PHOTO_CANCEL","PAUSE","PHOTO_LATE","BREAK","RESUME","FINISH","SEALED","MEDIA","HISTORY","REOPEN","EXPORT","COMPLETE")
FINISH_UI=("PRODUCT_CAPTURE_FINISH_UI:REQUEST_OR_SAVED_PASS","PRODUCT_CAPTURE_FINISH_UI:SAVED_PASS")
SCOPE="PRODUCT_CAPTURE_SCOPE:CAMERA_PROVIDER_EXPLICIT_INSTRUMENTED_VARIANT"
MAX_BYTES=1048576
MAX_MARKERS=82
LIVENESS=("PRODUCT_CAPTURE_CAMERA_LIVENESS:SAVE:PASS","PRODUCT_CAPTURE_CAMERA_LIVENESS:CANCEL:PASS")
STAGE_PATTERN="|".join(STAGES)

def collect(text):
    safe=[];invalid=False
    for line in text.splitlines():
        stage=re.fullmatch(r"PRODUCT_CAPTURE:("+STAGE_PATTERN+"):((?:BEGIN|PASS|HOLD))",line)
        detail=re.fullmatch(r"PRODUCT_CAPTURE_HOLD:("+STAGE_PATTERN+r"):[A-Z_]{1,64}",line)
        duration=re.fullmatch(r"PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:([1-9][0-9]{0,5})",line)
        if stage or detail or (duration and int(duration[1])<=180000) or line in (SCOPE,"PRODUCT_CAPTURE_CLEANUP:INACTIVE","PRODUCT_CAPTURE_CLEANUP:UNKNOWN",*FINISH_UI,*LIVENESS):
            if len(safe)<MAX_MARKERS:safe.append(line)
            else:invalid=True
        elif line.startswith(("PRODUCT_CAPTURE:","PRODUCT_CAPTURE_HOLD:","PRODUCT_MEDIA:","PRODUCT_CAPTURE_CLEANUP:","PRODUCT_CAPTURE_SCOPE:","PRODUCT_CAPTURE_FINISH_UI:","PRODUCT_CAPTURE_CAMERA_LIVENESS:")):
            invalid=True
    return safe,invalid

def verified(safe,invalid,scope="camera-provider"):
    if invalid or scope!="camera-provider":return False
    expected=[SCOPE]
    for stage in STAGES:
        expected.append("PRODUCT_CAPTURE:"+stage+":BEGIN")
        if stage=="PHOTO_SUCCESS":expected.append(LIVENESS[0])
        if stage=="PHOTO_LATE":expected.append(LIVENESS[1])
        if stage=="FINISH":expected.extend(FINISH_UI)
        if stage=="MEDIA":expected.extend(["DURATION","DURATION"])
        if stage=="COMPLETE":expected.append("PRODUCT_CAPTURE_CLEANUP:INACTIVE")
        expected.append("PRODUCT_CAPTURE:"+stage+":PASS")
    return ["DURATION" if x.startswith("PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:") else x for x in safe]==expected

def late_diagnostics(text):
    """Allowlist only the five exact synthetic readback outcomes per phase."""
    allowed=re.compile(r"PRODUCT_CAMERA_LATE_DIAG:(SAVE|CANCEL):(?:RECEIPT:(?:UNAVAILABLE|INVALID|WRONG_PHASE|(?:SAVE|CANCEL)_APPEND_(?:OK|FAILED)_CLOSE_(?:OK|FAILED)_REOPEN_(?:DENIED|OPEN|UNKNOWN))|STAGE:(?:EXACT|INITIAL|OTHER|UNAVAILABLE)|CANONICAL:(?:EXACT|OTHER|UNAVAILABLE)|CANCELED:(?:ABSENT|PRESENT|UNAVAILABLE|NOT_APPLICABLE)|LIVENESS:(?:READY|ACTIVE|COMPLETE|TIMED_OUT|UNKNOWN|UNAVAILABLE):(?:ACTIVE_AFTER_STOP|UNKNOWN|UNAVAILABLE))")
    rows=[line for line in text.splitlines() if line.startswith("PRODUCT_CAMERA_LATE_DIAG:")]
    if len(rows)>10 or any(allowed.fullmatch(line) is None for line in rows):raise ValueError("Invalid finite camera diagnostic")
    return tuple(rows)

def signer_digest(text):
    certs=re.findall(r"^Signer #(\d+) certificate SHA-256 digest: ([0-9a-f]{64})$",text,re.M)
    if len(text)>MAX_BYTES or len(certs)!=1 or certs[0][0]!="1":raise ValueError("One exact signer required")
    return certs[0][1]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("log",nargs="?")
    p.add_argument("--scope",choices=("camera-provider",))
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--late-diagnostics",action="store_true");mode.add_argument("--filter",action="store_true");mode.add_argument("--require-pass",action="store_true");mode.add_argument("--signer",action="store_true")
    args=p.parse_args()
    if args.signer:
        print(signer_digest(sys.stdin.read(MAX_BYTES+1)));return 0
    if not args.log:return 1
    with Path(args.log).open("rb") as f:data=f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:return 1
    if args.late_diagnostics:
        try:
            for line in late_diagnostics(data.decode("utf-8","replace")):print(line)
        except ValueError:return 1
        return 0
    safe,invalid=collect(data.decode("utf-8","replace"))
    for line in safe:print(line)
    return 0 if not args.require_pass or verified(safe,invalid,args.scope) else 1

if __name__=="__main__":raise SystemExit(main())
