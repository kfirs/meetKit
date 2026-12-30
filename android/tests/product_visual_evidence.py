"""Five allowlisted synthetic native UI screenshot receipts; no app or network IO.
Call only from the exact fresh disposable no-mic runner after fixture proof.
The caller owns actual trusted own-window, boundary and checkpoint verification.
"""
import hashlib,json,os,re,stat,struct,zlib,time,subprocess
from pathlib import Path
STAGES=('idle-capture','history-list','history-detail','saved-photo','settings')
NARROW_STAGES=('idle-capture','history-list','settings')
MAX_PNG=12*1024*1024
PNG=b'\x89PNG\r\n\x1a\n'
class VisualHold(ValueError):pass
def need(ok,code="VISUAL_EVIDENCE_HOLD"):
    if not ok:raise VisualHold(code)
def exact_fixture_read(payload,read_once,scope,*,sleep=time.sleep):
    """No writes. Retry only an exact strict prefix of the original declared bytes.
    Caller proves fresh exact app/private regular-file ownership before and after reads.
    Unknown/foreign, command failure, extra or nonprefix bytes HOLD immediately.
    """
    need(type(payload) is bytes and 0<len(payload)<16384,"FIXTURE_PAYLOAD_BOUND")
    for attempt in range(5):
        scope()
        try:actual=read_once()
        except (OSError,subprocess.SubprocessError):raise VisualHold("FIXTURE_READ_COMMAND") from None
        scope()
        need(type(actual) is bytes and len(actual)<=16385,"FIXTURE_READ_BOUND")
        if actual==payload:return "EXACT_FIRST" if attempt==0 else "EXACT_AFTER_PREFIX"
        need(len(actual)<len(payload) and payload.startswith(actual),"FIXTURE_BYTES_MISMATCH")
        if attempt<4:sleep(.25)
    raise VisualHold("FIXTURE_PREFIX_SHORT")
def sanitized_png(raw,width,height):
    """Preserve image bytes and safe color chunks, strip ancillary metadata.
    Reject unknown critical chunks, invalid CRC, duplicate headers and trailing bytes.
    """
    need(type(raw) is bytes and 33<=len(raw)<=MAX_PNG and raw.startswith(PNG),"PNG_HEADER_OR_BOUND")
    need(type(width) is int and type(height) is int and 1<=width<=4096 and 1<=height<=4096,"PNG_DIMENSIONS")
    pos=8;chunks=[];seen=set();idat=False;ended=False;count=0
    critical={b'IHDR',b'PLTE',b'IDAT',b'IEND'};color={b'sRGB':1,b'gAMA':4,b'cHRM':32,b'tRNS':None}
    while pos<len(raw):
        need(not ended and count<2048 and pos+12<=len(raw));size=struct.unpack('>I',raw[pos:pos+4])[0];kind=raw[pos+4:pos+8];end=pos+12+size
        need(end<=len(raw) and re.fullmatch(rb'[A-Za-z]{4}',kind) is not None and not kind[2]&32 and ((kind[0]&32)!=0 or kind in critical))
        payload=raw[pos+8:end-4];need(zlib.crc32(kind+payload)&0xffffffff==struct.unpack('>I',raw[end-4:end])[0]);need(count>0 or kind==b'IHDR')
        if kind==b'IHDR':need(kind not in seen and size==13 and struct.unpack('>II',payload[:8])==(width,height) and payload[10:13]==b'\x00\x00\x00')
        if kind==b'PLTE':need(kind not in seen and not idat and 0<size<=768 and size%3==0)
        if kind==b'IDAT':idat=True
        if kind==b'IEND':need(size==0 and idat and end==len(raw));ended=True
        if kind in color:need(kind not in seen and not idat and (color[kind] is None and 0<size<=256 or color[kind] is not None and size==color[kind]))
        if kind in critical or kind in color:chunks.append(raw[pos:end])
        seen.add(kind);pos=end;count+=1
    need(ended,"PNG_INCOMPLETE");result=PNG+b''.join(chunks);need(len(result)<=MAX_PNG);return result

def sha(b):return hashlib.sha256(b).hexdigest()
class VisualEvidence:
    def __init__(self,folder,width,height,stages=STAGES):
        need(stages in (STAGES,NARROW_STAGES));self.stages=stages
        self.folder=Path(folder);need(self.folder.is_absolute() and self.folder.name=='visual-png' and self.folder.parent.resolve()==self.folder.parent and self.folder.parent.is_dir(),"OUTPUT_PATH")
        need(not self.folder.exists() and not self.folder.is_symlink(),"OUTPUT_EXISTS");self.folder.mkdir(mode=0o700);self.width=width;self.height=height;self.receipts=[]
    def take(self,stage,*,boundary,own_window,checkpoint,screenshot):
        need(len(self.receipts)<len(self.stages) and stage==self.stages[len(self.receipts)],"STAGE_ORDER")
        # These callbacks must be the existing actual trusted runner checks,
        # not caller-provided fixture text or a synthetic Boolean in production.
        boundary();need(own_window() is True,"WINDOW_BEFORE");need(checkpoint() is True,"CHECKPOINT_BEFORE")
        image=sanitized_png(screenshot(),self.width,self.height)
        need(own_window() is True,"WINDOW_AFTER");need(checkpoint() is True,"CHECKPOINT_AFTER");boundary()
        name=stage+'.png';path=self.folder/name
        flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0)
        fd=os.open(path,flags,0o600)
        with os.fdopen(fd,'wb') as out:out.write(image)
        need(path.is_file() and not path.is_symlink() and path.read_bytes()==image,"IMAGE_READBACK")
        self.receipts.append({'stage':stage,'name':name,'width':self.width,'height':self.height,'sha256':sha(image)})
    def finish(self):
        need(tuple(x['stage'] for x in self.receipts)==self.stages,"RECEIPT_INCOMPLETE")
        need(set(p.name for p in self.folder.iterdir())=={x['name'] for x in self.receipts})
        for r in self.receipts:
            path=self.folder/r['name'];need(not path.is_symlink() and stat.S_ISREG(path.stat().st_mode) and sha(path.read_bytes())==r['sha256'])
        return tuple(dict(x) for x in self.receipts)

def valid_set(folder,width,height,stages=STAGES):
    need(stages in (STAGES,NARROW_STAGES))
    """Revalidate exactly five sanitized PNGs before host artifact copy, no raw files."""
    p=Path(folder);need(p.is_absolute() and p.name=='visual-png' and p.resolve()==p and p.is_dir())
    need(set(x.name for x in p.iterdir())=={x+'.png' for x in stages})
    result=[]
    for stage in stages:
        f=p/(stage+'.png');need(not f.is_symlink() and stat.S_ISREG(f.stat().st_mode) and 33<=f.stat().st_size<=MAX_PNG)
        b=f.read_bytes();need(sanitized_png(b,width,height)==b);result.append({'stage':stage,'sha256':sha(b)})
    return tuple(result)
