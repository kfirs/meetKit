"""No network. Stage exact public model/synthetic Hebrew bytes from approved prior APK only."""
import argparse,hashlib,pathlib,zipfile,shutil,tempfile
APK="825bbebe28cd1b07c3c2eb96533121afd19dfef881eb50aaa23e78521c4d5ba3"
PINNED={
 "models/encoder.int8.onnx":(70478964,"6c6febcb74a09435315a1d872a6539f6e7fc2c333533f14c74edc0e85c49ffcd"),
 "models/decoder.int8.onnx":(1049105,"feb03e7c8aa761593a9284a6fa1e91259be3702de75f630062256c1a59c5a906"),
 "models/joiner.int8.onnx":(771805,"1d2c6d8e6dabc5eb52de52e95718e9bdfbffbfe7ead3808fb5ffd74e83bd9cae"),
 "models/tokens.txt":(17086,"e4ebb5e72a6aeef47437a55fa2308ebbedb7c51c557de7a89bf965c23ea9af4a"),
 "fixtures/hebrew.wav":(509624,"b92abc43cd82afbb9bb8a876690cfcfc0c1ddd1e3123ac3cf6b7876d1715a838")}
LICENSES=("CC-BY-4.0.txt","icefall-Apache-2.0.txt","kotlin-Apache-2.0.txt","onnxruntime-MIT.txt","onnxruntime-third-party.txt","sherpa-Apache-2.0.txt","zipformer-model-card.md")
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(65536),b''):h.update(b)
 return h.hexdigest()
def stage(apk,target):
 apk=pathlib.Path(apk);target=pathlib.Path(target)
 if not apk.is_file() or apk.is_symlink() or apk.stat().st_size!=85501764 or digest(apk)!=APK:raise ValueError('prior exact APK required')
 if target.exists() or target.is_symlink() or not target.parent.is_dir() or target.parent.is_symlink():raise ValueError('fresh owned target directory required')
 temp=pathlib.Path(tempfile.mkdtemp(prefix='file-asr-assets-',dir=target.parent))
 try:
  with zipfile.ZipFile(apk) as z:
   names=z.namelist()
   for rel,(size,sha) in PINNED.items():
    member='assets/'+rel
    if names.count(member)!=1 or z.getinfo(member).file_size!=size:raise ValueError('asset size/inventory mismatch')
    dst=temp/rel;dst.parent.mkdir(exist_ok=True);h=hashlib.sha256();total=0
    with z.open(member) as inp,dst.open('xb') as out:
     for b in iter(lambda:inp.read(65536),b''):
      total+=len(b)
      if total>size:raise ValueError('bounded asset size exceeded')
      h.update(b);out.write(b)
    if total!=size or h.hexdigest()!=sha:raise ValueError('pinned digest mismatch')
   for rel in ['licenses/'+n for n in LICENSES]+['NOTICES.txt']:
    member='assets/'+rel
    if names.count(member)!=1 or z.getinfo(member).file_size>400000:raise ValueError('license inventory mismatch')
    dst=temp/rel;dst.parent.mkdir(exist_ok=True);dst.write_bytes(z.read(member))
   with (temp/'NOTICES.txt').open('a',encoding='utf-8') as f:f.write('\nFile-backed derivative lab: only the exact synthetic Hebrew fixture is included. No other clip or product integration; file-based device runtime qualification pending.\n')
  if target.exists() or target.is_symlink():raise ValueError('target changed')
  temp.rename(target)
 finally:
  if temp.exists():shutil.rmtree(temp)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--prior-lab-apk',required=True);p.add_argument('--fresh-assets-dir',required=True);a=p.parse_args();stage(a.prior_lab_apk,a.fresh_assets_dir)
