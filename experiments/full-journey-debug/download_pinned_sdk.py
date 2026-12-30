"""Serial acquisition of the exact approved official SDK archive pins.
No alternate host, credentials, raw HTTP body/header output or cache trust.
Confirmed 429 permits one bounded Retry-After-aware wait/retry only.
"""
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import hashlib, math, os, pathlib, re, subprocess, sys, tempfile, time

@dataclass(frozen=True)
class Artifact:
    name: str
    url: str
    path: str
    digest: str

PINNED=(
    Artifact('PLATFORM','https://dl.google.com/android/repository/platform-35_r02.zip','tools/platform.zip','0bb560a90a7a2cbd0dd8348224d518b638fe7949'),
    Artifact('BUILDTOOLS','https://dl.google.com/android/repository/build-tools_r35_linux.zip','tools/buildtools.zip','2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc'),
    Artifact('ECJ','https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.39.0/ecj-3.39.0.jar','tools/ecj.jar','da787c5669578ffd5324bf29c18b361904a5a1bb'),
    Artifact('EMULATOR','https://dl.google.com/android/repository/emulator-linux_x64-17302827.zip','emulator.zip','353722f5ea175d007df3dab42df06b362f51bead'),
    Artifact('PLATFORM_TOOLS','https://dl.google.com/android/repository/platform-tools_r37.0.4-linux.zip','platform-tools.zip','ea47cb02c83c6194957d618fe62c3d68bccd7f38'),
    Artifact('SYSTEM_IMAGE','https://dl.google.com/android/repository/sys-img/android/x86_64-35_r02.zip','image.zip','2d857d170c0d1b827149565da34b3383e5306f7f'),
)
MAX_WAIT=30
class Hold(Exception):pass

def final_retry_after(raw:bytes):
    if len(raw)>65536:raise Hold('HEADERS')
    blocks=[x for x in re.split(rb'\r?\n\r?\n',raw) if x.startswith(b'HTTP/')]
    if not blocks:raise Hold('HEADERS')
    lines=blocks[-1].splitlines()
    if not re.fullmatch(rb'HTTP/[0-9.]+ 429(?: [^\r\n]*)?',lines[0]):raise Hold('HEADERS')
    vals=[]
    for line in lines[1:]:
        if line.startswith((b' ',b'\t')):raise Hold('HEADERS')
        if b':' not in line:raise Hold('HEADERS')
        name,val=line.split(b':',1)
        if name.lower()==b'retry-after':vals.append(val.strip().decode('ascii','strict'))
    if len(vals)>1:raise Hold('HEADERS')
    return vals[0] if vals else None

def retry_seconds(value,now):
    if value is None:return 8
    if re.fullmatch(r'[0-9]{1,9}',value):wait=int(value)
    else:
        try:
            t=parsedate_to_datetime(value)
            if t.tzinfo is None:raise ValueError
            wait=math.ceil(t.timestamp()-now)
        except (ValueError,TypeError,OverflowError):raise Hold('RETRY_AFTER') from None
    if wait>MAX_WAIT:raise Hold('RETRY_AFTER_LIMIT')
    return max(1,wait)

def sha1_file(path):
    h=hashlib.sha1()
    with pathlib.Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def fetch(a,body,headers):
    # -q disables ~/.curlrc; no curl auto retry. Status is private.
    cmd=['curl','-q','--silent','--location','--proto','=https','--proto-redir','=https','--max-redirs','3','--connect-timeout','20','--max-time','280','--max-filesize','3000000000','--output',str(body),'--dump-header',str(headers),'--write-out','%{http_code}',a.url]
    try:r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=285,check=False)
    except (OSError,subprocess.SubprocessError):raise Hold('TRANSPORT') from None
    if r.returncode!=0 or not re.fullmatch(rb'[1-5][0-9]{2}',r.stdout):raise Hold('TRANSPORT')
    return int(r.stdout)

def acquire(root,a,*,get=fetch,sleep=time.sleep,now=time.time,mark=print):
    base=pathlib.Path(root);target=base/a.path
    if not target.parent.is_dir() or target.exists() or target.is_symlink():raise Hold('DESTINATION')
    with tempfile.TemporaryDirectory(dir=base,prefix='.pinned-sdk-') as tmp:
        body=pathlib.Path(tmp)/'body';headers=pathlib.Path(tmp)/'headers'
        for attempt in (1,2):
            body.unlink(missing_ok=True);headers.unlink(missing_ok=True)
            status=get(a,body,headers)
            if status==429:
                if attempt==2:raise Hold('RATE_LIMIT_PERSISTS')
                try:
                    if not headers.is_file() or headers.is_symlink() or headers.stat().st_size>65536:raise Hold('HEADERS')
                    delay=retry_seconds(final_retry_after(headers.read_bytes()),now())
                except (OSError,UnicodeError):raise Hold('HEADERS') from None
                mark('JOURNEYTEST_SDK_PIN:'+a.name+':RATE_LIMIT_WAIT')
                sleep(delay);continue
            if status!=200:raise Hold('HTTP_STATUS')
            if not body.is_file() or body.is_symlink() or not 0<body.stat().st_size<=3000000000:raise Hold('BODY')
            if sha1_file(body)!=a.digest:raise Hold('CHECKSUM')
            os.replace(body,target)
            mark('JOURNEYTEST_SDK_PIN:'+a.name+':PASS');return
    raise Hold('RATE_LIMIT_PERSISTS')

def acquire_all(root,artifacts=PINNED,*,get=fetch,sleep=time.sleep,now=time.time,mark=print):
    for a in artifacts:
        try:acquire(root,a,get=get,sleep=sleep,now=now,mark=mark)
        except Hold as ex:
            code=str(ex)
            if code not in {'HEADERS','RETRY_AFTER','RETRY_AFTER_LIMIT','TRANSPORT','DESTINATION','RATE_LIMIT_PERSISTS','HTTP_STATUS','BODY','CHECKSUM'}:code='UNKNOWN'
            mark('JOURNEYTEST_SDK_PIN:'+a.name+':HOLD_'+code);return False
        except (OSError,ValueError,TypeError):
            mark('JOURNEYTEST_SDK_PIN:'+a.name+':HOLD_UNKNOWN');return False
    return True

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit(1)
    base=pathlib.Path(sys.argv[1]);st=base.stat()
    if not base.is_dir() or base.is_symlink() or st.st_uid!=os.getuid() or st.st_mode&0o077:raise SystemExit(1)
    raise SystemExit(0 if acquire_all(base,mark=lambda s:print(s,flush=True)) else 1)
