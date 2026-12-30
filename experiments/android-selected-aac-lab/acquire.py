import urllib.request,urllib.parse,hashlib,pathlib,concurrent.futures,tempfile,hmac,re
files=[
("tools/sherpa.aar","https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.4/sherpa-onnx-2.0.4.aar","sha256","1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc"),
("tools/platform.zip","https://dl.google.com/android/repository/platform-35_r02.zip","sha1","0bb560a90a7a2cbd0dd8348224d518b638fe7949"),
("tools/buildtools.zip","https://dl.google.com/android/repository/build-tools_r35_linux.zip","sha1","2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc"),
("tools/ecj.jar","https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.39.0/ecj-3.39.0.jar","sha1","da787c5669578ffd5324bf29c18b361904a5a1bb"),
("tools/kotlin-stdlib.jar","https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-stdlib/1.7.20/kotlin-stdlib-1.7.20.jar","sha1","726594ea9ba2beb2ee113647fefa9a10f9fabe52"),
("tools/kotlin-stdlib-jdk7.jar","https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-stdlib-jdk7/1.7.20/kotlin-stdlib-jdk7-1.7.20.jar","sha1","2a729aa8763306368e665e2b747abd1dfd29b9d5"),
("tools/kotlin-stdlib-jdk8.jar","https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-stdlib-jdk8/1.7.20/kotlin-stdlib-jdk8-1.7.20.jar","sha1","0eac6656981d9d7156e838467d2d8d79093b1570")]
SIZES={"tools/sherpa.aar":58117176,"tools/platform.zip":64273788,"tools/buildtools.zip":61958799,"tools/ecj.jar":3296560,"tools/kotlin-stdlib.jar":1537347,"tools/kotlin-stdlib-jdk7.jar":45709,"tools/kotlin-stdlib-jdk8.jar":19805}
def get(row):
 name,url,algo,expected=row;p=pathlib.Path(name);h=hashlib.new(algo);size=SIZES[name]
 if urllib.parse.urlsplit(url).scheme!="https":raise ValueError("artifact HTTPS required")
 if not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{"+str(h.digest_size*2)+r"}",expected):raise ValueError("missing or invalid fixed artifact digest")
 if p.is_symlink():raise ValueError("artifact path must not be a symlink")
 if p.exists() and p.is_file() and p.stat().st_size==size and hashlib.new(algo,p.read_bytes()).hexdigest()==expected:return
 p.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile(dir=p.parent,prefix=p.name+".",suffix=".tmp",delete=False) as out:
  temp=pathlib.Path(out.name)
  try:
   count=0
   with urllib.request.urlopen(url,timeout=90) as inp:
    if urllib.parse.urlsplit(inp.geturl()).scheme!="https":raise ValueError("artifact redirect scheme")
    while b:=inp.read(1024*1024):
     count+=len(b)
     if count>size:raise ValueError("artifact size bound: "+p.name)
     h.update(b);out.write(b)
   out.flush()
   if count!=size or not hmac.compare_digest(h.hexdigest(),expected):raise ValueError("artifact checksum mismatch: "+p.name)
  except BaseException:
   temp.unlink(missing_ok=True);raise
 # File was fully verified before atomic promotion; stale partials never installed.
 try:temp.replace(p)
 finally:temp.unlink(missing_ok=True)
 print(p,p.stat().st_size,algo,expected,flush=True)

def main():
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(get,files))
if __name__=="__main__":main()
