"""Verify exact packaged model/license/native payloads, no bundled fixture audio."""
import argparse, hashlib, json, zipfile
from pathlib import Path

class Hold(Exception):pass
def need(ok,code):
    if not ok:raise Hold(code)
def verify(apk,pins):
    with zipfile.ZipFile(apk) as z:
        names=z.namelist()
        need(len(names)<=8192 and len(set(names))==len(names),"APK_INVENTORY")
        need(not any(n.lower().endswith((".wav",".m4a",".mp3",".aac",".opus",".ogg")) for n in names),"APK_AUDIO_PRESENT")
        files={n for n in names if n.startswith(("assets/","lib/")) and not n.endswith("/")}
        need(files==set(pins),"APK_ASSET_INVENTORY")
        for n,r in pins.items():
            info=z.getinfo(n)
            need(info.file_size==r["bytes"] and 0<info.file_size<=128*1024*1024,"APK_ASSET_SIZE")
            h=hashlib.sha256()
            with z.open(info) as f:
                for chunk in iter(lambda:f.read(65536),b""):h.update(chunk)
            need(h.hexdigest()==r["sha256"],"APK_ASSET_HASH")
    return True

def main():
    ap=argparse.ArgumentParser();ap.add_argument("apk",type=Path);a=ap.parse_args()
    try:verify(a.apk,json.loads(Path(__file__).with_name("d1-apk-asset-pins.json").read_text()))
    except (Hold,OSError,ValueError,KeyError,zipfile.BadZipFile):
        print("D1_APK_ASSETS:HOLD");return 1
    print("D1_APK_ASSETS:PASS");return 0
if __name__=="__main__":raise SystemExit(main())
