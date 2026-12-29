"""Host-only exact two-file export after reviewed child/namespace cleanup."""
import hashlib,os,re,sys
from pathlib import Path
from product_photo_visual_evidence import valid_photo_set,NAMES
from observed_receipt import receipts

def export(source,log,destination):
    source,log,destination=map(Path,(source,log,destination))
    assert source.is_absolute() and log.is_absolute() and source.parent==log.parent
    assert log.name=="smoke.log" and log.is_file() and not log.is_symlink() and 0<log.stat().st_size<=1048576
    raw=log.read_text(encoding="utf-8");receipts(raw,photo_only=True)
    rows=valid_photo_set(source,720,1280)
    wanted=["PRODUCT_UI_PHOTO_VISUAL:"+str(x["orientation"])+":"+x["sha256"] for x in rows]
    assert [x for x in raw.splitlines() if x.startswith("PRODUCT_UI_PHOTO_VISUAL:")]==wanted
    assert destination.is_absolute() and destination.name=="meetmekit-synthetic-photos" and destination.parent.resolve()==destination.parent and destination.parent.is_dir()
    assert not destination.exists() and not destination.is_symlink()
    destination.mkdir(mode=0o700)
    written=[]
    try:
        for row,name in zip(rows,NAMES):
            data=(source/name).read_bytes()
            assert hashlib.sha256(data).hexdigest()==row["sha256"]
            out=destination/name
            fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
            written.append(out)
            with os.fdopen(fd,"wb") as f:f.write(data)
            assert out.read_bytes()==data
        assert set(x.name for x in destination.iterdir())==set(NAMES)
    except BaseException:
        for f in written:f.unlink(missing_ok=True)
        destination.rmdir()
        raise

if __name__=="__main__":
    try:
        assert len(sys.argv)==4
        export(*sys.argv[1:])
    except Exception:raise SystemExit(1)
