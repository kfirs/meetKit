#!/usr/bin/env python3
"""Explicit developer-only fetch of pinned public model assets; imports locally supplied synthetic fixtures."""
import argparse,hashlib,json,pathlib,urllib.request,shutil
ROOT=pathlib.Path(__file__).resolve().parent
def verify(p,sha,size=None):
    if not p.is_file():return False
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()==sha and (size is None or p.stat().st_size==size)
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--fixtures",type=pathlib.Path,required=True,help="Directory with the exact three supplied neural synthetic WAVs");ap.add_argument("--download-model",action="store_true",help="Explicitly fetch pinned public model bytes (69 MiB)");a=ap.parse_args()
    m=json.loads((ROOT/"assets/benchmark.json").read_text())
    for item in m["fixtures"]:
        src=a.fixtures/pathlib.Path(item["path"]).name
        if not verify(src,item["sha256"]):raise SystemExit("Missing/mismatched fixture: "+src.name)
        dest=ROOT/"assets"/item["path"];dest.parent.mkdir(exist_ok=True);shutil.copyfile(src,dest)
    for name,obj in m["models"].items():
        p=ROOT/"assets/models"/name;p.parent.mkdir(exist_ok=True)
        if verify(p,obj["sha256"],obj["bytes"]):continue
        if not a.download_model:raise SystemExit("Model missing; explicitly use --download-model for pinned test assets")
        url=f"https://huggingface.co/thewh1teagle/zipformer2-66m-streaming-he/resolve/{m['model_revision']}/sherpa-onnx/{name}"
        tmp=p.with_suffix(p.suffix+".partial");total=0
        with urllib.request.urlopen(url,timeout=90) as response,tmp.open("wb") as f:
            while b:=response.read(1024*1024):
                total+=len(b)
                if total>obj["bytes"]:raise SystemExit("Unexpected model length")
                f.write(b)
        if not verify(tmp,obj["sha256"],obj["bytes"]):raise SystemExit("Model integrity failure")
        tmp.replace(p)
if __name__=="__main__":main()
