"""Read-only exact source inventory validator; no network and no repository mutation."""
import argparse, hashlib, json, os, re, stat
from pathlib import Path

class Hold(Exception): pass
def need(ok,code):
    if not ok:raise Hold(code)
def safe(repo,rel):
    path=repo
    for part in Path(rel).parts:
        need(part not in ("",".","..") and not Path(part).is_absolute(),"SOURCE_PATH")
        path=path/part
        need(not path.is_symlink(),"SOURCE_SYMLINK")
    return path
def verify(repo,pins):
    root=safe(repo,"android/app/src/main")
    need(root.is_dir() and not root.is_symlink(),"APP_ROOT")
    expected=pins["app_files"]
    actual=set()
    for current,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:
            p=Path(current)/name
            need(not p.is_symlink(),"APP_SYMLINK")
        for name in files:
            p=Path(current)/name
            need(stat.S_ISREG(p.lstat().st_mode),"APP_TYPE")
            actual.add(p.relative_to(repo).as_posix())
            need(len(actual)<=128,"APP_BOUND")
    need(actual==set(expected),"APP_INVENTORY")
    need(len([x for x in actual if x.endswith(".java")])==89,"JAVA_INVENTORY")
    for rel,row in {**expected,**pins["runtime"]}.items():
        p=safe(repo,rel)
        need(not p.is_symlink() and p.is_file() and p.stat().st_size==row["bytes"],"SOURCE_SIZE")
        need(hashlib.sha256(p.read_bytes()).hexdigest()==row["sha256"],"SOURCE_HASH")
    return True

def main():
    ap=argparse.ArgumentParser();ap.add_argument("repo",type=Path);args=ap.parse_args()
    try:
        pins=json.loads(Path(__file__).with_name("d1-main-snapshot-pins.json").read_text())
        verify(args.repo.resolve(),pins)
    except (Hold,OSError,KeyError,ValueError):
        print("D1_MAIN_SNAPSHOT:HOLD");return 1
    print("D1_MAIN_SNAPSHOT:PASS");return 0
if __name__=="__main__":raise SystemExit(main())
