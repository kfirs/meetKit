"""Six exact allowlisted synthetic-only screenshots and ring-pixel motion evidence."""
import hashlib,os,stat,subprocess,time
from pathlib import Path
from product_visual_evidence import sanitized_png,need,VisualHold,MAX_PNG
NAMES=tuple(f"{phase}-{n}.png" for phase in ("recording","paused","finished") for n in (1,2))
WIDTH,HEIGHT=720,1280
FRAME_BYTES=WIDTH*HEIGHT*3

def rgb(png):
    """Existing qualified local ffmpeg binary; clipped dimensions/output."""
    try:r=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-threads","1","-f","image2pipe","-i","pipe:0","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],input=png,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=8,check=True)
    except (OSError,subprocess.SubprocessError):raise VisualHold("ANIMATION_DECODE") from None
    need(len(r.stdout)==FRAME_BYTES,"ANIMATION_DECODE");return r.stdout

def ring_delta(a,b,bounds,expected_size=352):
    """Compare only the native frame annulus, excluding changing center timer/text."""
    need(len(a)==len(b)==FRAME_BYTES,"ANIMATION_FRAME")
    x,y,x2,y2=bounds
    need(0<=x<x2<=WIDTH and 0<=y<y2<=HEIGHT and type(expected_size) is int and expected_size in {320,352,384} and x2-x==y2-y==expected_size,"ANIMATION_BOUNDS")
    size=x2-x;cx=x+size/2;cy=y+size/2
    lo=(size*.33)**2;hi=(size*.43)**2
    changed=0;total=0
    for yy in range(y,y2):
        for xx in range(x,x2):
            d=(xx+.5-cx)**2+(yy+.5-cy)**2
            if lo<=d<=hi:
                i=(yy*WIDTH+xx)*3;total+=1
                changed+=max(abs(a[i+k]-b[i+k]) for k in range(3))>=12
    need(total>10000,"ANIMATION_BOUNDS")
    return changed,total

class Evidence:
    def __init__(self,folder,expected_size=352):
        self.path=Path(folder);need(self.path.is_absolute() and self.path.name=="animation-png" and self.path.parent.resolve()==self.path.parent and self.path.parent.is_dir() and not self.path.exists(),"ANIMATION_PATH")
        need(expected_size in {320,352,384},"ANIMATION_BOUNDS");self.expected_size=expected_size;self.path.mkdir(mode=0o700);self.receipts=[]
    def take(self,phase,*,boundary,checkpoint,own_window,screenshot,sleep=time.sleep):
        index=len(self.receipts);need(index in (0,2,4) and NAMES[index].startswith(phase+"-"),"ANIMATION_ORDER")
        boundary();before=checkpoint();need(before is not None if phase!="finished" else before=="FINISHED","ANIMATION_CHECKPOINT")
        images=[]
        for n in (1,2):
            need(own_window() is True,"ANIMATION_WINDOW_BEFORE")
            image=sanitized_png(screenshot(),WIDTH,HEIGHT)
            need(own_window() is True,"ANIMATION_WINDOW_AFTER");images.append(image)
            if n==1:sleep(.58)
        after=checkpoint();boundary();need(after==before,"ANIMATION_CHECKPOINT")
        if phase!="finished":
            changed,total=ring_delta(rgb(images[0]),rgb(images[1]),before,self.expected_size)
            # 0.3% requires actual hundreds of changed annulus pixels. Pause
            # tolerates <=0.1% tiny compositor differences; timer excluded entirely.
            need(changed*1000>=total*3 if phase=="recording" else changed*1000<=total,"ANIMATION_MOTION" if phase=="recording" else "ANIMATION_PAUSE_MOTION")
        else:
            # Finished hero intentionally shrinks/hides elapsed anchor: exact
            # terminal state screenshots only; no false pixel-static claim.
            rgb(images[0]);rgb(images[1])
        for n,image in enumerate(images,1):
            name=f"{phase}-{n}.png";fd=os.open(self.path/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
            with os.fdopen(fd,"wb") as f:f.write(image)
            self.receipts.append((name,hashlib.sha256(image).hexdigest()))
    def finish(self):
        need(tuple(n for n,_ in self.receipts)==NAMES,"ANIMATION_ORDER")
        need(validate(self.path)==tuple(self.receipts),"ANIMATION_RECEIPT")
        return tuple(self.receipts)

def validate(folder):
    p=Path(folder);need(p.is_absolute() and p.name=="animation-png" and p.resolve()==p and p.is_dir() and not p.is_symlink(),"ANIMATION_PATH")
    need(set(x.name for x in p.iterdir())==set(NAMES),"ANIMATION_RECEIPT")
    out=[]
    for name in NAMES:
        f=p/name;need(not f.is_symlink() and stat.S_ISREG(f.stat().st_mode) and 33<=f.stat().st_size<=MAX_PNG,"ANIMATION_RECEIPT")
        image=f.read_bytes();need(sanitized_png(image,WIDTH,HEIGHT)==image,"ANIMATION_RECEIPT");out.append((name,hashlib.sha256(image).hexdigest()))
    return tuple(out)
