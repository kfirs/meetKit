"""Strict finite public receipt for disposable Android synthetic journey only.
No transcripts, identifiers, fixture tokens, UI dumps or raw errors can be emitted.
"""
import argparse,re
from pathlib import Path
PREFLIGHT=('EXACT_INSTALL','PERM_DUMPSYS','UID_FRESH','ACTIVITY')
STAGES=('D1_MODEL_SETTINGS','D1_MODEL_BUTTON','D1_MODEL_CONSENT','D1_MODEL_VERIFIED','D1_MODEL_CAPTURE','D1_MODEL_INSTALLATION','COMPOSITE_WAKE_RECORDING_ABSENT','D1_WRITER_PROVENANCE','COMPOSITE_WAKE_FINISHED_ABSENT','D1_COLD_PROVENANCE','D1_FINAL_STOP')
EXPECTED=tuple('JOURNEYTEST_PREFLIGHT:'+x+':PASS' for x in PREFLIGHT)+tuple('JOURNEYTEST_STAGE:'+x+':PASS' for x in STAGES)
OUTER=frozenset({'JOURNEYTEST_PREFLIGHT:PERM_OBSERVER:PASS','JOURNEYTEST_PREFLIGHT:HOST_GUARD_TESTS:PASS'})
HOLDS=frozenset({'JOURNEYTEST_STAGE:HOLD','JOURNEYTEST_STAGE:CLEANUP:HOLD'}|{'JOURNEYTEST_PREFLIGHT:'+x+':HOLD' for x in PREFLIGHT})
MAX=1048576

def collect(text):
    seen=[];invalid=False;public=[];outer=[]
    for line in text.splitlines():
        if line in EXPECTED:seen.append(line);public.append(line)
        elif line in OUTER:outer.append(line);public.append(line)
        elif line in HOLDS:public.append(line);invalid=True
        elif line.startswith(('JOURNEYTEST_STAGE:','JOURNEYTEST_PREFLIGHT:')):invalid=True
    if len(public)>len(EXPECTED)+len(OUTER)+len(HOLDS):invalid=True;public=public[:len(EXPECTED)+len(OUTER)+len(HOLDS)]
    if len(outer)!=len(set(outer)):invalid=True
    return tuple(seen),invalid,tuple(public)

def verified(text):
    seen,invalid,_=collect(text)
    return not invalid and seen==EXPECTED

def main():
    p=argparse.ArgumentParser();p.add_argument('log',type=Path);group=p.add_mutually_exclusive_group(required=True);group.add_argument('--filter',action='store_true');group.add_argument('--require-pass',action='store_true');args=p.parse_args()
    with args.log.open('rb') as f:raw=f.read(MAX+1)
    if len(raw)>MAX:return 1
    text=raw.decode('utf-8','replace');_,_,public=collect(text)
    if args.filter:
        for line in public:print(line)
        return 0
    return 0 if verified(text) else 1
if __name__=='__main__':raise SystemExit(main())
