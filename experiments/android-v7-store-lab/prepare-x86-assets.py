"""Explicit setup only; fixed public HE model downloads or verified exact prior APK.
No runtime network; never accepts arbitrary user media or installs native binary."""
import argparse,hashlib,json,os,pathlib,tempfile,urllib.request,urllib.parse,zipfile
R=pathlib.Path(__file__).resolve().parent
M=json.loads((R/'model-manifest.json').read_text())
def check(p,obj):
    return p.is_file() and not p.is_symlink() and p.stat().st_size==obj['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==obj['sha256']
def stage(target,prior=None):
    target=pathlib.Path(target)
    if target.exists() or target.is_symlink() or not target.parent.is_dir():raise ValueError('fresh asset dir required')
    target.mkdir()
    for rel,meta in M['source_assets'].items():
        src=R/'assets'/rel
        if not check(src,meta):raise ValueError('source asset digest')
        dst=target/rel;dst.parent.mkdir(exist_ok=True,parents=True);dst.write_bytes(src.read_bytes())
        if not check(dst,meta):raise ValueError('staged asset digest')
    models=target/'models';models.mkdir()
    priorzip=None
    if prior is not None:
        p=pathlib.Path(prior)
        if not check(p,{'bytes':85501764,'sha256':M['source_prior_apk']}):raise ValueError('exact prior APK required')
        priorzip=zipfile.ZipFile(p)
    try:
        for name,meta in M['models'].items():
            dst=models/name;tmp=dst.with_suffix(dst.suffix+'.partial')
            if priorzip:
                member='assets/models/'+name
                if priorzip.namelist().count(member)!=1 or priorzip.getinfo(member).file_size!=meta['bytes']:raise ValueError('prior member')
                inp=priorzip.open(member)
            else:
                url='https://huggingface.co/thewh1teagle/zipformer2-66m-streaming-he/resolve/'+M['model_revision']+'/sherpa-onnx/'+name
                inp=urllib.request.urlopen(url,timeout=90)
                if urllib.parse.urlsplit(inp.geturl()).scheme!="https":inp.close();raise ValueError('model redirect scheme')
            h=hashlib.sha256();n=0
            with inp,tmp.open('xb') as out:
                while b:=inp.read(65536):
                    n+=len(b)
                    if n>meta['bytes']:raise ValueError('model bound')
                    h.update(b);out.write(b)
            if n!=meta['bytes'] or h.hexdigest()!=meta['sha256']:raise ValueError('model pin mismatch')
            tmp.rename(dst)
            if not check(dst,meta):raise ValueError('model readback')
    finally:
        if priorzip:priorzip.close()
    # No extra files permitted.
    expect=set(M['source_assets'])|{'models/'+n for n in M['models']}
    actual={str(p.relative_to(target)) for p in target.rglob('*') if p.is_file()}
    if actual!=expect:raise ValueError('unexpected staged asset')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--fresh-assets-dir',required=True);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--exact-prior-apk');g.add_argument('--fetch-pinned-public-model',action='store_true');a=p.parse_args();stage(a.fresh_assets_dir,a.exact_prior_apk)
