"""Finite public build markers, never dump raw tools/assets/errors."""
import argparse
from pathlib import Path
STAGES=("INPUTS","MODEL","NATIVE","JAVA","AAPT","DEX","SIGN","PACKAGE","ASSETS")
EXPECTED=tuple("D1_BUILD_STAGE:"+s+":PASS" for s in STAGES)
HOLDS=frozenset("D1_BUILD_STAGE:"+s+":HOLD" for s in STAGES)
def collect(text):
    observed=[];invalid=False
    for line in text.splitlines():
        if line in EXPECTED or line in HOLDS:
            observed.append(line);invalid|=line in HOLDS
        elif line.startswith("D1_BUILD_STAGE:"):invalid=True
    if len(observed)>len(EXPECTED)+len(HOLDS):invalid=True
    return tuple(observed[:len(EXPECTED)+len(HOLDS)]),invalid
def verified(text):
    seen,bad=collect(text);return not bad and seen==EXPECTED
def main():
    p=argparse.ArgumentParser();p.add_argument("log",type=Path);g=p.add_mutually_exclusive_group(required=True);g.add_argument("--filter",action="store_true");g.add_argument("--require-pass",action="store_true");a=p.parse_args()
    with a.log.open("rb") as f:raw=f.read(1048577)
    if len(raw)>1048576:return 1
    text=raw.decode("utf-8","replace")
    if a.filter:
        for line in collect(text)[0]:print(line)
        return 0
    return 0 if verified(text) else 1
if __name__=="__main__":raise SystemExit(main())
