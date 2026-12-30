"""Fixed allowlist; called only after successful isolated capture and teardown."""
import argparse,os,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"android/tests"))
from product_capture_animation import validate,NAMES
from product_visual_evidence import need
from receipt_filter import collect,verified,verified_viewport,verified_adaptive
def stage(log,folder,destination,scope,require_adaptive=False):
    log=Path(log);need(log.is_file() and not log.is_symlink() and 0<log.stat().st_size<=1048576)
    raw=log.read_text(encoding="utf-8");safe,invalid=collect(raw);need(verified(safe,invalid,scope) and verified_viewport(raw) and (not require_adaptive or scope=="full" and verified_adaptive(raw)))
    lines=raw.splitlines()
    need(tuple(x for x in lines if x.startswith("PRODUCT_CAPTURE_ANIMATION:"))==("PRODUCT_CAPTURE_ANIMATION:RECORDING:PASS","PRODUCT_CAPTURE_ANIMATION:PAUSED:PASS","PRODUCT_CAPTURE_ANIMATION:FINISHED:TERMINAL_SCREENSHOTS"))
    rows=[re.fullmatch(r"PRODUCT_CAPTURE_ANIMATION_IMAGE:([a-z]+-[12]\.png):([0-9a-f]{64})",x) for x in lines if x.startswith("PRODUCT_CAPTURE_ANIMATION_IMAGE:")]
    need(len(rows)==6 and all(rows));expected=tuple((r[1],r[2]) for r in rows);receipt=validate(folder);need(receipt==expected)
    dest=Path(destination);need(dest.is_absolute() and dest.name=="meetmekit-synthetic-animation" and dest.parent.resolve()==dest.parent and dest.parent.is_dir() and not dest.exists() and not dest.is_symlink())
    dest.mkdir(mode=0o700)
    import hashlib
    for name,digest in receipt:
        b=(Path(folder)/name).read_bytes();need(hashlib.sha256(b).hexdigest()==digest)
        fd=os.open(dest/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
        with os.fdopen(fd,"wb") as f:f.write(b)
        need(hashlib.sha256((dest/name).read_bytes()).hexdigest()==digest)
    need(set(p.name for p in dest.iterdir())==set(NAMES))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("log");p.add_argument("folder");p.add_argument("destination");p.add_argument("--scope",choices=("core","full"),required=True);p.add_argument("--require-adaptive",action="store_true");a=p.parse_args()
    try:stage(a.log,a.folder,a.destination,a.scope,a.require_adaptive);print("PRODUCT_CAPTURE_ANIMATION_RECEIPT:PASS")
    except Exception:print("PRODUCT_CAPTURE_ANIMATION_RECEIPT:HOLD");raise SystemExit(1)
