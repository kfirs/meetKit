"""Stage a separately labeled, disposable camera-fixture build from exact Git source.

Only the one existing IMAGE_CAPTURE intent in MainActivity gains an explicit
component targeting the already reviewed neutral synthetic fixture. No release
source, permissions, manifest, caller identity, flags, result or provider changes.
Never used by normal product packaging. Fail closed on any source mismatch.
"""
import argparse,hashlib,io,os,re,stat,subprocess,tarfile
from pathlib import Path,PurePosixPath
ROOTS=("android/app/src/main","android/tests","experiments/product-ui-smoke")
APP_TREE="c836c77f1e2fcb89c03f602d9981afa656036b86"
MAIN="android/app/src/main/java/com/inpersonmeetkit/app/MainActivity.java"
BEFORE="fb7b1be618429250985dcfaedf7f8adbbc95db428b31a8549f1b2aba58f4c7a6"
AFTER="91c1cf616a2b2a292ca40c83544a84e4a5e1608f33cf348940218b8b39bef3d6"
ANCHOR=b"Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT,uri);"
TARGET=b'i.setClassName("com.meetmekit.syntheticcamera","com.meetmekit.syntheticcamera.SyntheticCameraActivity");'
MAX_TOTAL=32*1024*1024
class OverlayHold(ValueError):pass
def need(ok,code="FIXTURE_OVERLAY_HOLD"):
    if not ok:raise OverlayHold(code)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode("ascii")+b"\0"+b).hexdigest()
def patch_main(raw):
    need(type(raw) is bytes and sha(raw)==BEFORE and raw.count(ANCHOR)==1 and TARGET not in raw,"FIXTURE_OVERLAY_MAIN_BASE")
    result=raw.replace(ANCHOR,ANCHOR+TARGET,1)
    need(sha(result)==AFTER and result.count(TARGET)==1 and result.replace(TARGET,b"",1)==raw,"FIXTURE_OVERLAY_MAIN_DELTA")
    return result
def git(repo,*args):
    try:return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL,timeout=30)
    except (OSError,subprocess.SubprocessError):raise OverlayHold("FIXTURE_OVERLAY_GIT") from None
def expected_files(repo):
    need(git(repo,"rev-parse","HEAD:android/app/src/main").decode().strip()==APP_TREE,"FIXTURE_OVERLAY_APP_TREE")
    rows=git(repo,"ls-tree","-r","-z","HEAD","--",*ROOTS)
    expected={}
    for row in rows.split(b"\0"):
        if not row:continue
        m=re.fullmatch(rb"(100644|100755) blob ([0-9a-f]{40})\t([A-Za-z0-9_./-]+)",row)
        need(m is not None,"FIXTURE_OVERLAY_SOURCE_TYPE")
        mode,commit,name=m.groups();name=name.decode("ascii");p=PurePosixPath(name)
        need(str(p)==name and not p.is_absolute() and ".." not in p.parts and any(name.startswith(root+"/") for root in ROOTS) and name not in expected,"FIXTURE_OVERLAY_SOURCE_PATH")
        expected[name]=(commit.decode(),int(mode,8)&0o777)
    need(MAIN in expected and 0<len(expected)<=400,"FIXTURE_OVERLAY_SOURCE_COUNT")
    return expected
def stage(repo,dest):
    repo=Path(repo);dest=Path(dest)
    need(repo.is_absolute() and repo.resolve()==repo and repo.is_dir(),"FIXTURE_OVERLAY_REPO")
    need(dest.is_absolute() and dest.name=="fixture-route-overlay" and dest.parent.resolve()==dest.parent and dest.parent.is_dir() and not dest.exists() and not dest.is_symlink(),"FIXTURE_OVERLAY_PATH")
    expected=expected_files(repo)
    archive=git(repo,"archive","--format=tar","HEAD",*ROOTS)
    need(len(archive)<=MAX_TOTAL,"FIXTURE_OVERLAY_ARCHIVE_BOUND")
    files={}
    total=0
    with tarfile.open(fileobj=io.BytesIO(archive),mode="r:") as tar:
        for entry in tar:
            n=entry.name.rstrip("/");p=PurePosixPath(n)
            need(str(p)==n and not p.is_absolute() and ".." not in p.parts,"FIXTURE_OVERLAY_ARCHIVE_PATH")
            if entry.isdir():
                need(any(root==n or root.startswith(n+"/") or n.startswith(root+"/") for root in ROOTS),"FIXTURE_OVERLAY_ARCHIVE_PATH");continue
            need(entry.isfile() and n in expected and n not in files,"FIXTURE_OVERLAY_ARCHIVE_ENTRY")
            total+=entry.size;need(0<=entry.size<=MAX_TOTAL and total<=MAX_TOTAL,"FIXTURE_OVERLAY_ARCHIVE_BOUND")
            data=tar.extractfile(entry).read(entry.size+1)
            need(len(data)==entry.size and blob(data)==expected[n][0],"FIXTURE_OVERLAY_ENTRY_DIGEST")
            files[n]=data
    need(set(files)==set(expected),"FIXTURE_OVERLAY_ARCHIVE_SET")
    raw=files[MAIN];patched=patch_main(raw)
    dest.mkdir(mode=0o700)
    for n,data in files.items():
        target=dest/n;target.parent.mkdir(parents=True,exist_ok=True)
        need(target.resolve()==target and not target.exists(),"FIXTURE_OVERLAY_OUTPUT")
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),expected[n][1]&0o700)
        with os.fdopen(fd,"wb") as out:out.write(patched if n==MAIN else data)
    actual={str(p.relative_to(dest)) for p in dest.rglob("*") if p.is_file()}
    need(actual==set(expected),"FIXTURE_OVERLAY_OUTPUT_SET")
    for n in expected:
        p=dest/n;need(p.is_file() and not p.is_symlink() and stat.S_ISREG(p.stat().st_mode),"FIXTURE_OVERLAY_OUTPUT")
        data=p.read_bytes();need(sha(data)==AFTER if n==MAIN else blob(data)==expected[n][0],"FIXTURE_OVERLAY_OUTPUT_DIGEST")
    # Checked-in product source from exact Git objects remains unchanged.
    need(git(repo,"rev-parse","HEAD:android/app/src/main").decode().strip()==APP_TREE and sha((repo/MAIN).read_bytes())==BEFORE,"FIXTURE_OVERLAY_REPO_CHANGED")
    return len(files)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("repo",type=Path);p.add_argument("destination",type=Path);args=p.parse_args()
    try:
        stage(args.repo,args.destination)
        print("CAMERA_FIXTURE_EXPLICIT_OVERLAY:PASS")
    except (OverlayHold,OSError,ValueError,tarfile.TarError):print("CAMERA_FIXTURE_EXPLICIT_OVERLAY:HOLD");raise SystemExit(1)
