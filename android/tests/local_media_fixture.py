"""Bounded synthetic local-only media fixture and independent visual/time oracles.
Never use on a real phone, real photo, microphone, or meeting. No ADB calls here.
"""
import argparse, hashlib, io, json, math, re, subprocess
from pathlib import Path
from PIL import Image, ImageDraw

MEETING_ID="9f564a10-46bc-4cde-8ce1-004ab0000001"
TITLE="Synthetic local media fixture"
AUDIO_ID="9f564a10-46bc-4cde-8ce1-004ab0000002"
PHOTO6_ID="9f564a10-46bc-4cde-8ce1-004ab0000003"
PHOTO8_ID="9f564a10-46bc-4cde-8ce1-004ab0000004"
STAMP="2026-12-29T10:00:00Z"
END="2026-12-29T10:00:24Z"
DURATION_SECONDS=24
COLORS={"R":(220,35,35),"G":(35,205,35),"B":(35,45,220),"Y":(225,210,35)}
# Independent corner permutation (TL/TR/BL/BR) for raw 320x240 image.
EXPECTED={6:("B","R","Y","G"),8:("G","Y","R","B")}

def require(condition,reason):
    if not condition:raise AssertionError(reason)

def media_item(path,kind,item_id,captured_at=STAMP):
    raw=path.read_bytes()
    require(0<len(raw)<=2*1024*1024,"FIXTURE_SIZE")
    return {"id":item_id,"kind":kind,"filename":path.name,"mime":"audio/mp4" if kind=="audio" else "image/jpeg",
            "captured_at":captured_at,"sha256":hashlib.sha256(raw).hexdigest(),"size_bytes":len(raw)}

def synthetic_photo(path,orientation):
    require(orientation in EXPECTED,"FIXTURE_ORIENTATION")
    im=Image.new("RGB",(320,240));draw=ImageDraw.Draw(im)
    for (x1,y1,x2,y2),color in zip(((0,0,159,119),(160,0,319,119),(0,120,159,239),(160,120,319,239)),("R","G","B","Y")):
        draw.rectangle((x1,y1,x2,y2),fill=COLORS[color])
    exif=Image.Exif();exif[274]=orientation
    im.save(path,"JPEG",quality=95,subsampling=0,exif=exif)
    with Image.open(path) as read:
        require(read.size==(320,240) and dict(read.getexif())=={274:orientation},"FIXTURE_JPEG")

def generate(folder):
    """Create one novel directory and exact files. Existing path is a hard hold."""
    folder=Path(folder);folder.mkdir(mode=0o700,parents=False,exist_ok=False)
    a=folder/(AUDIO_ID+".m4a")
    # Mathematical digital silence, no microphone, input device or real audio.
    run=subprocess.run(["ffmpeg","-hide_banner","-nostdin","-v","error","-xerror","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t",str(DURATION_SECONDS),"-c:a","aac","-b:a","64000","-movflags","+faststart","-map_metadata","-1","-n",str(a)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
    require(run.returncode==0 and not run.stderr,"FIXTURE_ENCODER")
    probe=subprocess.run(["ffprobe","-v","error","-show_entries","stream=codec_name,channels,sample_rate,duration","-of","json",str(a)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
    require(probe.returncode==0 and not probe.stderr and len(probe.stdout)<4096,"FIXTURE_PROBE")
    streams=json.loads(probe.stdout)["streams"]
    require(len(streams)==1 and streams[0]["codec_name"]=="aac" and streams[0]["channels"]==1 and streams[0]["sample_rate"]=="44100" and abs(float(streams[0]["duration"])-DURATION_SECONDS)<.2,"FIXTURE_AUDIO")
    p6=folder/(PHOTO6_ID+".jpg");p8=folder/(PHOTO8_ID+".jpg")
    synthetic_photo(p6,6);synthetic_photo(p8,8)
    out={"meeting_id":MEETING_ID,"title":TITLE,"state":"finished","started_at":STAMP,"ended_at":END,
         "consent":True,"automatic_upload":False,"delivery":"local","endpoint":"","token_key":"",
         "items":[media_item(a,"audio",AUDIO_ID),media_item(p6,"photo",PHOTO6_ID,"2026-12-29T10:00:08Z"),media_item(p8,"photo",PHOTO8_ID,"2026-12-29T10:00:16Z")]}
    (folder/"meeting.json").write_text(json.dumps(out,separators=(",",":")),encoding="utf-8")
    return out

def photo_orientation_oracle(png,bounds,orientation):
    """Only synthetic screenshot in fresh offline emulator; no screenshot retention.
    The verified ImageView uses FIT_CENTER, expected rotated image 240x320.
    bounds must be exact visible ImageView bounds, not a guessed screen crop.
    """
    require(orientation in EXPECTED,"PHOTO_ORIENTATION_SCOPE")
    require(isinstance(png,bytes) and 0<len(png)<=8*1024*1024,"PHOTO_SCREENSHOT_LIMIT")
    with Image.open(io.BytesIO(png)) as im:
        require(im.format=="PNG" and 0<im.width*im.height<=8_000_000,"PHOTO_SCREENSHOT_FORMAT")
        x1,y1,x2,y2=bounds
        require(all(type(v) is int for v in bounds) and 0<=x1<x2<=im.width and 0<=y1<y2<=im.height,"PHOTO_BOUNDS")
        scale=min((x2-x1)/240,(y2-y1)/320)
        require(scale*240>=80 and scale*320>=80,"PHOTO_VIEW_TOO_SMALL")
        w,h=240*scale,320*scale;left=(x1+x2-w)/2;top=(y1+y2-h)/2
        rgb=im.convert("RGB")
        # 3x3 patches away from edges; all nine pixels must match each expected quadrant.
        for (u,v),expected in zip(((.25,.25),(.75,.25),(.25,.75),(.75,.75)),EXPECTED[orientation]):
            x,y=round(left+w*u),round(top+h*v)
            require(all(max(abs(c-e) for c,e in zip(rgb.getpixel((x+dx,y+dy)),COLORS[expected]))<=45 for dx in (-2,0,2) for dy in (-2,0,2)),"PHOTO_QUADRANT_MISMATCH")
    return True

def player_time(label):
    match=re.fullmatch(r"Position (\d{1,2}):([0-5]\d) · Duration (\d{1,2}):([0-5]\d)",label)
    require(match is not None,"PLAYER_TIME_UNKNOWN")
    position=int(match[1])*60+int(match[2]);duration=int(match[3])*60+int(match[4])
    require(duration in {DURATION_SECONDS-1,DURATION_SECONDS,DURATION_SECONDS+1} and 0<=position<=duration,"PLAYER_TIME_RANGE")
    return position,duration

def progress_proof(first,second,elapsed_seconds):
    p0,d0=player_time(first);p1,d1=player_time(second)
    require(2<=elapsed_seconds<=10 and d0==d1 and 1<=p1-p0<=math.ceil(elapsed_seconds)+1 and p1-p0>=elapsed_seconds-2,"PLAYER_PROGRESS")
    return True

def paused_proof(first,second,elapsed_seconds):
    p0,d0=player_time(first);p1,d1=player_time(second)
    require(2<=elapsed_seconds<=10 and d0==d1 and p0==p1,"PLAYER_PAUSED")
    return True

def seek_proof(before,after,target_seconds):
    p0,d0=player_time(before);p1,d1=player_time(after)
    require(d0==d1 and 4<=target_seconds<=d0-4 and abs(p0-target_seconds)>=4 and abs(p1-target_seconds)<=2 and abs(p1-p0)>=2,"PLAYER_SEEK")
    return True

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("folder",type=Path);a=p.parse_args();generate(a.folder);print("LOCAL_MEDIA_SYNTHETIC_FIXTURE:PASS")
