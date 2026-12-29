"""Two allowlisted synthetic saved-photo modal screenshots. No device/ADB IO.
Runner supplies actual own-window, fixture, boundary, and geometry callbacks.
"""
import hashlib, os, stat
from pathlib import Path

from product_visual_evidence import sanitized_png, MAX_PNG, need
from local_media_fixture import photo_orientation_oracle

ORIENTATIONS=(6,8)
NAMES=("photo6.png","photo8.png")

def digest(data):return hashlib.sha256(data).hexdigest()

class PhotoVisualEvidence:
    def __init__(self,folder,width,height):
        self.folder=Path(folder)
        need(self.folder.is_absolute() and self.folder.name=="photo-visual-png" and self.folder.parent.is_dir() and self.folder.parent.resolve()==self.folder.parent,"OUTPUT_PATH")
        need(not self.folder.exists() and not self.folder.is_symlink(),"OUTPUT_EXISTS")
        self.folder.mkdir(mode=0o700);self.width=width;self.height=height;self.receipts=[]
    def take(self,orientation,*,boundary,own_window,checkpoint,screenshot):
        """Checkpoint proves exact synthetic modal and returns its registered image bounds.
        Full synthetic own-app screenshot is retained; independent crop oracle
        validates actual EXIF-rendered picture in those exact bounds.
        """
        need(len(self.receipts)<2 and orientation==ORIENTATIONS[len(self.receipts)],"STAGE_ORDER")
        boundary();need(own_window() is True,"WINDOW_BEFORE")
        bounds=checkpoint()
        need(type(bounds) is tuple and len(bounds)==4 and all(type(x) is int for x in bounds),"CHECKPOINT_BEFORE")
        image=sanitized_png(screenshot(),self.width,self.height)
        need(own_window() is True,"WINDOW_AFTER");need(checkpoint()==bounds and own_window() is True,"CHECKPOINT_AFTER")
        need(photo_orientation_oracle(image,bounds,orientation) is True,"PHOTO_ORACLE")
        boundary()
        name=NAMES[len(self.receipts)];path=self.folder/name
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
        with os.fdopen(fd,"wb") as out:out.write(image)
        need(path.is_file() and not path.is_symlink() and path.read_bytes()==image,"IMAGE_READBACK")
        row={"orientation":orientation,"name":name,"sha256":digest(image)}
        self.receipts.append(row)
        return dict(row)
    def finish(self):
        actual=valid_photo_set(self.folder,self.width,self.height)
        need(tuple(self.receipts)==actual,"RECEIPT_INCOMPLETE")
        return tuple(dict(row) for row in actual)

def valid_photo_set(folder,width,height):
    """Host revalidation of two exact metadata-stripped images after guest teardown."""
    p=Path(folder)
    need(p.is_absolute() and p.name=="photo-visual-png" and p.resolve()==p and p.is_dir(),"OUTPUT_PATH")
    need(set(x.name for x in p.iterdir())==set(NAMES),"RECEIPT_INCOMPLETE")
    result=[]
    for orientation,name in zip(ORIENTATIONS,NAMES):
        f=p/name
        need(not f.is_symlink() and stat.S_ISREG(f.stat().st_mode) and 33<=f.stat().st_size<=MAX_PNG,"IMAGE_READBACK")
        b=f.read_bytes();need(sanitized_png(b,width,height)==b,"IMAGE_READBACK")
        result.append({"orientation":orientation,"name":name,"sha256":digest(b)})
    return tuple(result)
