"""AOSP API35 live held wake-lock inventory oracle, no raw output."""
import re
from normal_finish_oracle import Hold,need
def no_seal_lock(raw,uid):
    need(type(raw) is str and len(raw)<=1024*1024 and type(uid) is int and uid>10000,"WAKE_LOCK_SCOPE")
    lines=raw.splitlines()
    starts=[i for i,x in enumerate(lines) if re.fullmatch(r"Wake Locks: size=\d+",x.strip())]
    ends=[i for i,x in enumerate(lines) if re.fullmatch(r"Suspend Blockers: size=\d+",x.strip())]
    need(len(starts)==len(ends)==1 and starts[0]<ends[0],"WAKE_LOCK_INVENTORY")
    count=int(lines[starts[0]].strip().split("=")[1])
    rows=[x.strip() for x in lines[starts[0]+1:ends[0]] if x.strip()]
    need(count==len(rows) and count<=256,"WAKE_LOCK_INVENTORY")
    for row in rows:
        # API35 WakeLock.toString: lock level, quoted tag, flags/time, owner uid/pid.
        m=re.fullmatch(r"[A-Z_?]+ +'([^'\r\n]*)'[^\r\n]* \(uid=([0-9]+)(?: pid=[0-9]+)?(?: ws=[^\r\n]*)?\)",row)
        need(m is not None,"WAKE_LOCK_ROW")
        if m[1]=="MeetMeKit:seal":raise Hold("WAKE_LOCK_SEAL_HELD" if int(m[2])==uid else "WAKE_LOCK_SEAL_FOREIGN")
    return True
