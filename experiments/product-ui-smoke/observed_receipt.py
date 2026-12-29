"""Validate exact synthetic observed-history receipts; output finite stages only."""
import json,re,sys
from pathlib import Path
STAGES=('MEETINGS','OPEN','NEXT','PREVIOUS','BACK','REOPEN','MEDIA_LIST','MEDIA_OPEN','MEDIA_AUDIO','MEDIA_PLAY','MEDIA_PAUSE','MEDIA_SEEK','MEDIA_STOP','MEDIA_AUDIO_REOPEN','MEDIA_CLOSE','PHOTO6_OPEN','PHOTO6_CLOSE','PHOTO8_OPEN','PHOTO8_CLOSE','SETTINGS')
MEDIA_ONLY_STAGES=tuple(x for x in STAGES if x not in {"OPEN","NEXT","PREVIOUS","BACK","REOPEN","MEDIA_LIST"})
POST_READ_STEPS=("POST_READ_AUDIO","POST_READ_PHOTO6","POST_READ_PHOTO8","POST_READ_MANIFEST")
PHOTO_ONLY_STAGES=('MEETINGS','MEDIA_OPEN','PHOTO6_OPEN','PHOTO6_CLOSE','PHOTO8_OPEN','PHOTO8_CLOSE')
PROOFS=('PLAY_PROGRESS','PAUSED_STABLE','SEEK_POSITION','EXIF6','EXIF8')
TRANSFER_STEPS=("IMPORT","DIRECTORY","MANIFEST","MANIFEST_SCOPE","EXACT_FILES","LOCAL_BYTES","SHELL_V2","CREATE_DIR","COPY_AUDIO","READ_AUDIO","COPY_PHOTO6","READ_PHOTO6","COPY_PHOTO8","READ_PHOTO8","COPY_MANIFEST","READ_MANIFEST")
MAX=1048576

def receipts(raw,*,media_only=False,photo_only=False):
    if media_only and photo_only:raise ValueError("MODE")
    if not isinstance(raw,str) or len(raw.encode())>MAX:raise ValueError('BOUNDED')
    rows=[];proofs=[]
    for line in raw.splitlines():
        if line.startswith('PRODUCT_UI_OBSERVATION:'):
            value=json.loads(line.removeprefix('PRODUCT_UI_OBSERVATION:'))
            if set(value)!={'stage','safe','target','point','before_png','after_png'}:raise ValueError('SCHEMA')
            safe,target,point=value['safe'],value['target'],value['point']
            if not all(type(x) is list and len(x)==n and all(type(y) is int and 0<=y<=10000 for y in x) for x,n in ((safe,4),(target,4),(point,2))):raise ValueError('GEOMETRY')
            a,b,c,d=safe;x,y,z,w=target
            if not (a<=x<z<=c and b<=y<w<=d and point==[(x+3*z)//4 if value["stage"]=="MEDIA_SEEK" else (x+z)//2,(y+w)//2]):raise ValueError('GEOMETRY')
            if not all(type(value[k]) is str and re.fullmatch(r'[0-9a-f]{64}',value[k]) for k in ('before_png','after_png')) or value['before_png']==value['after_png']:raise ValueError('HASH')
            rows.append(value['stage'])
        elif line.startswith('PRODUCT_UI_MEDIA_PROOF:'):proofs.append(line.removeprefix('PRODUCT_UI_MEDIA_PROOF:'))
        elif line.startswith(("PRODUCT_UI_OBSERVED_HOLD:","PRODUCT_UI_OBSERVED_PHASE_HOLD:","PRODUCT_UI_MEDIA_STEP_HOLD:","PRODUCT_UI_OBSERVED_COMMAND_HOLD:","PRODUCT_UI_PLAYBACK_SNAPSHOT_HOLD:")):raise ValueError("HOLD")
    expected=PHOTO_ONLY_STAGES if photo_only else MEDIA_ONLY_STAGES if media_only else STAGES
    if tuple(rows)!=expected or tuple(proofs)!=(("EXIF6","EXIF8") if photo_only else PROOFS):raise ValueError("STAGES")
    scope="PRODUCT_UI_SCOPE:"+("OBSERVED_PHOTO_ONLY_PASS" if photo_only else "OBSERVED_MEDIA_ONLY_PASS" if media_only else "OBSERVED_HISTORY_MEDIA_PASS")
    if [x for x in raw.splitlines() if x.startswith("PRODUCT_UI_SCOPE:")]!=[scope] or raw.splitlines().count("PRODUCT_UI_STAGE:CLEANUP:PASS")!=1:raise ValueError("SCOPE")
    if media_only or photo_only:
        steps=[line for line in raw.splitlines() if line.startswith("PRODUCT_UI_MEDIA_STEP:") and line.split(":")[1] in TRANSFER_STEPS]
        expected_steps=["PRODUCT_UI_MEDIA_STEP:"+step+":"+state for step in TRANSFER_STEPS for state in ("BEGIN","PASS")]
        if steps!=expected_steps:raise ValueError("TRANSFER")
        taps=[line for line in raw.splitlines() if line.startswith("PRODUCT_UI_OBSERVED_ACTION:")]
        if taps!=["PRODUCT_UI_OBSERVED_ACTION:"+stage+":TAP_SENT" for stage in expected]:raise ValueError("TAPS")
        snapshots=[line for line in raw.splitlines() if line.startswith("PRODUCT_UI_PLAYBACK_SNAPSHOT:")]
        if photo_only:
            visual=[x for x in raw.splitlines() if x.startswith("PRODUCT_UI_PHOTO_VISUAL:")]
            if len(visual)!=2 or any(re.fullmatch("PRODUCT_UI_PHOTO_VISUAL:"+str(o)+":[0-9a-f]{64}",line) is None for o,line in zip((6,8),visual)):raise ValueError("PHOTO_VISUAL")
            for o,line in zip((6,8),visual):
                if not raw.index("PRODUCT_UI_MEDIA_STEP:PHOTO"+str(o)+"_PROOF:BEGIN")<raw.index(line)<raw.index("PRODUCT_UI_MEDIA_STEP:PHOTO"+str(o)+"_PROOF:PASS"):raise ValueError("PHOTO_VISUAL_ORDER")
            stage_pass=[x for x in raw.splitlines() if x.startswith("PRODUCT_UI_OBSERVED:")]
            if stage_pass!=["PRODUCT_UI_OBSERVED:"+stage+":PASS" for stage in expected]:raise ValueError("PHOTO_STAGES")
            actual=[x for x in raw.splitlines() if x.startswith(("PRODUCT_UI_OBSERVED:","PRODUCT_UI_MEDIA_PROOF:","PRODUCT_UI_MEDIA_STEP:PHOTO6_PROOF:","PRODUCT_UI_MEDIA_STEP:PHOTO8_PROOF:"))]
            wanted=["PRODUCT_UI_OBSERVED:MEETINGS:PASS","PRODUCT_UI_OBSERVED:MEDIA_OPEN:PASS"]
            for orientation in (6,8):
                prefix="PHOTO"+str(orientation)
                wanted.extend(["PRODUCT_UI_OBSERVED:"+prefix+"_OPEN:PASS","PRODUCT_UI_MEDIA_STEP:"+prefix+"_PROOF:BEGIN","PRODUCT_UI_MEDIA_STEP:"+prefix+"_PROOF:PASS","PRODUCT_UI_MEDIA_PROOF:EXIF"+str(orientation),"PRODUCT_UI_OBSERVED:"+prefix+"_CLOSE:PASS"])
            if actual!=wanted:raise ValueError("PHOTO_PROOF_ORDER")
            returns=[x for x in raw.splitlines() if x.startswith("PRODUCT_UI_PHOTO_RETURN_DIAG:")]
            if len(returns)!=2 or any(re.fullmatch("PRODUCT_UI_PHOTO_RETURN_DIAG:PHOTO"+str(o)+"_CLOSE:(ROW_VISIBLE|HEADER_BACK_VISIBLE)",x) is None for o,x in zip((6,8),returns)):raise ValueError("PHOTO_RETURN")
            for o,x in zip((6,8),returns):
                close="PRODUCT_UI_OBSERVED:PHOTO"+str(o)+"_CLOSE:PASS";start="PRODUCT_UI_MEDIA_STEP:PHOTO"+str(o)+"_RETURN:BEGIN";end="PRODUCT_UI_MEDIA_STEP:PHOTO"+str(o)+"_RETURN:PASS"
                if raw.splitlines().count(start)!=1 or raw.splitlines().count(end)!=1 or not raw.index(close)<raw.index(x)<raw.index(start)<raw.index(end):raise ValueError("PHOTO_RETURN_ORDER")
            reads=[x for x in raw.splitlines() if x.startswith("PRODUCT_UI_MEDIA_STEP:POST_READ_")]
            if reads!=["PRODUCT_UI_MEDIA_STEP:"+step+":"+state for step in POST_READ_STEPS for state in ("BEGIN","PASS")]:raise ValueError("PHOTO_SOURCE_RECHECK")
            if raw.index(reads[0])<raw.index("PRODUCT_UI_OBSERVED:PHOTO8_CLOSE:PASS"):raise ValueError("PHOTO_SOURCE_RECHECK_ORDER")
        if photo_only and (snapshots or any(x.startswith("PRODUCT_UI_PLAYBACK_") for x in raw.splitlines()) or any(x.startswith(("PRODUCT_UI_MEDIA_STEP:PLAY_PROGRESS:","PRODUCT_UI_MEDIA_STEP:PAUSED_STABLE:")) for x in raw.splitlines())):raise ValueError("PHOTO_SCOPE")
        if any(line not in {"PRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PLAY:PASS","PRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PAUSE:PASS","PRODUCT_UI_PLAYBACK_SNAPSHOT:PROGRESS:PASS"} for line in snapshots):raise ValueError("SNAPSHOT_SCOPE")
        if not photo_only and any(snapshots.count("PRODUCT_UI_PLAYBACK_SNAPSHOT:"+stage+":PASS")<n for stage,n in (("MEDIA_PLAY",1),("MEDIA_PAUSE",1),("PROGRESS",4))):raise ValueError("SNAPSHOTS")
        if any(raw.splitlines().count("PRODUCT_UI_STAGE:"+stage+":PASS")!=1 for stage in ("PREFLIGHT","LAUNCH","INITIAL_CAPTURE","UNCONSENTED_START","HISTORY_EMPTY","FIXTURE","HISTORY_DETAIL","FINAL")):raise ValueError("PREFLIGHT_SCOPE")
    return tuple(rows)

if __name__=='__main__':
    try:
        with Path(sys.argv[1]).open('rb') as f:data=f.read(MAX+1)
        if len(sys.argv) not in (2,3) or len(sys.argv)==3 and sys.argv[2] not in {'--media-only','--photo-only'}:raise ValueError('MODE')
        receipts(data.decode('utf-8'),media_only=len(sys.argv)==3 and sys.argv[2]=='--media-only',photo_only=len(sys.argv)==3 and sys.argv[2]=='--photo-only')
        print('PRODUCT_UI_OBSERVED_RECEIPT:'+('PHOTO_ONLY_PASS' if '--photo-only' in sys.argv else 'MEDIA_ONLY_PASS' if '--media-only' in sys.argv else 'PASS'))
    except (ValueError,OSError,UnicodeError,TypeError,KeyError):raise SystemExit(1)
