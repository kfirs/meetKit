"""Validate exact synthetic observed-history receipts; output finite stages only."""
import json,re,sys
from pathlib import Path
STAGES=('MEETINGS','OPEN','NEXT','PREVIOUS','BACK','REOPEN','MEDIA_LIST','MEDIA_OPEN','MEDIA_AUDIO','MEDIA_PLAY','MEDIA_PAUSE','MEDIA_SEEK','MEDIA_STOP','MEDIA_AUDIO_REOPEN','MEDIA_CLOSE','PHOTO6_OPEN','PHOTO6_CLOSE','PHOTO8_OPEN','PHOTO8_CLOSE','SETTINGS')
MEDIA_ONLY_STAGES=tuple(x for x in STAGES if x not in {"OPEN","NEXT","PREVIOUS","BACK","REOPEN","MEDIA_LIST"})
PROOFS=('PLAY_PROGRESS','PAUSED_STABLE','SEEK_POSITION','EXIF6','EXIF8')
TRANSFER_STEPS=("IMPORT","DIRECTORY","MANIFEST","MANIFEST_SCOPE","EXACT_FILES","LOCAL_BYTES","SHELL_V2","CREATE_DIR","COPY_AUDIO","READ_AUDIO","COPY_PHOTO6","READ_PHOTO6","COPY_PHOTO8","READ_PHOTO8","COPY_MANIFEST","READ_MANIFEST")
MAX=1048576

def receipts(raw,*,media_only=False):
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
        elif line.startswith(("PRODUCT_UI_OBSERVED_HOLD:","PRODUCT_UI_OBSERVED_PHASE_HOLD:","PRODUCT_UI_MEDIA_STEP_HOLD:","PRODUCT_UI_OBSERVED_COMMAND_HOLD:","PRODUCT_UI_OBSERVED_CHECKPOINT_HOLD:","PRODUCT_UI_PLAYBACK_SNAPSHOT_HOLD:","PRODUCT_UI_PLAYBACK_READY_HOLD:")):raise ValueError("HOLD")
    expected=MEDIA_ONLY_STAGES if media_only else STAGES
    if tuple(rows)!=expected or tuple(proofs)!=PROOFS:raise ValueError("STAGES")
    scope="PRODUCT_UI_SCOPE:"+("OBSERVED_MEDIA_ONLY_PASS" if media_only else "OBSERVED_HISTORY_MEDIA_PASS")
    other="PRODUCT_UI_SCOPE:"+("OBSERVED_HISTORY_MEDIA_PASS" if media_only else "OBSERVED_MEDIA_ONLY_PASS")
    if raw.splitlines().count(scope)!=1 or other in raw.splitlines() or raw.splitlines().count("PRODUCT_UI_STAGE:CLEANUP:PASS")!=1:raise ValueError("SCOPE")
    for orient in (6,8):
        stage="PHOTO"+str(orient)+"_CLOSE"
        if raw.splitlines().count("PRODUCT_UI_PHOTO_CLOSE_DIAG:"+stage+":READY")!=1:raise ValueError("PHOTO_CLOSE")
        returns=[x for x in raw.splitlines() if x.startswith("PRODUCT_UI_PHOTO_RETURN_DIAG:"+stage+":")]
        if len(returns)!=1 or returns[0].split(":")[-1] not in {"ROW_VISIBLE","HEADER_BACK_VISIBLE"}:raise ValueError("PHOTO_RETURN")
        if any(raw.splitlines().count("PRODUCT_UI_MEDIA_STEP:PHOTO"+str(orient)+"_RETURN:"+state)!=1 for state in ("BEGIN","PASS")):raise ValueError("PHOTO_READBACK")
    if media_only:
        steps=[line for line in raw.splitlines() if line.startswith("PRODUCT_UI_MEDIA_STEP:") and line.split(":")[1] in TRANSFER_STEPS]
        expected_steps=["PRODUCT_UI_MEDIA_STEP:"+step+":"+state for step in TRANSFER_STEPS for state in ("BEGIN","PASS")]
        if steps!=expected_steps:raise ValueError("TRANSFER")
        taps=[line for line in raw.splitlines() if line.startswith("PRODUCT_UI_OBSERVED_ACTION:")]
        if taps!=["PRODUCT_UI_OBSERVED_ACTION:"+stage+":TAP_SENT" for stage in expected]:raise ValueError("TAPS")
        snapshots=[line for line in raw.splitlines() if line.startswith("PRODUCT_UI_PLAYBACK_SNAPSHOT:")]
        if any(line not in {"PRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PLAY:PASS","PRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PAUSE:PASS","PRODUCT_UI_PLAYBACK_SNAPSHOT:PROGRESS:PASS"} for line in snapshots):raise ValueError("SNAPSHOT_SCOPE")
        if any(snapshots.count("PRODUCT_UI_PLAYBACK_SNAPSHOT:"+stage+":PASS")<n for stage,n in (("MEDIA_PLAY",1),("MEDIA_PAUSE",1),("PROGRESS",4))):raise ValueError("SNAPSHOTS")
        if any(raw.splitlines().count("PRODUCT_UI_STAGE:"+stage+":PASS")!=1 for stage in ("PREFLIGHT","LAUNCH","INITIAL_CAPTURE","UNCONSENTED_START","HISTORY_EMPTY","FIXTURE","HISTORY_DETAIL","FINAL")):raise ValueError("PREFLIGHT_SCOPE")
    return tuple(rows)

LOCAL_PREFERENCE_STAGES=("OPEN","NAME_ADD","AGENT_CANCEL_OPEN","AGENT_CANCEL","AGENT_CANCEL_READBACK","AGENT_OPEN","AGENT_SELECT","AGENT_DRAFT_READBACK","LANGUAGE_OPEN","LANGUAGE_SELECT","LANGUAGE_DRAFT_READBACK","DRAFT_NOT_SAVED","DRAFT_REOPEN","SAVE_OPEN","SAVE_CONFIRM","SAVED_READBACK","COLD_REOPEN")
def preference_only_receipts(raw):
    if not isinstance(raw,str) or len(raw.encode())>MAX:raise ValueError("BOUNDED")
    lines=raw.splitlines();actual=[x for x in lines if x.startswith("PRODUCT_UI_LOCAL_PREFERENCES:")]
    if actual!=["PRODUCT_UI_LOCAL_PREFERENCES:"+stage+":"+state for stage in LOCAL_PREFERENCE_STAGES for state in ("BEGIN","PASS")]:raise ValueError("PREFERENCE_STAGES")
    if [x for x in lines if x.startswith("PRODUCT_UI_SCOPE:")]!=["PRODUCT_UI_SCOPE:LOCAL_PREFERENCES_ONLY_PASS"]:raise ValueError("SCOPE")
    if any(x.endswith(":HOLD") or ":HOLD_" in x for x in lines if x.startswith("PRODUCT_UI_")):raise ValueError("HOLD")
    for stage in ("PREFLIGHT","LAUNCH","INITIAL_CAPTURE","UNCONSENTED_START","SETTINGS_AGENT","SETTINGS_LANGUAGE","PREFERENCE_SAVE","REOPEN","FINAL","CLEANUP"):
        if lines.count("PRODUCT_UI_STAGE:"+stage+":PASS")!=1:raise ValueError("PRECONDITION")
    if any(x.startswith(("PRODUCT_UI_STAGE:HISTORY_EMPTY:","PRODUCT_UI_STAGE:FIXTURE:","PRODUCT_UI_STAGE:HISTORY_DETAIL:","PRODUCT_UI_STAGE:SERVER_ORIGIN:","PRODUCT_UI_STAGE:SERVER_TOKEN:","PRODUCT_UI_STAGE:SERVER_SAVE:","PRODUCT_UI_SETTINGS:","PRODUCT_UI_POPUP_HOLD:","PRODUCT_UI_MEDIA_","PRODUCT_UI_LOCAL_EXPORT:","PRODUCT_UI_SETTINGS_EXPORT:")) for x in lines):raise ValueError("WRONG_SCOPE")
    fields=[x for x in lines if x.startswith("PRODUCT_UI_FIELD:")]
    if fields!=["PRODUCT_UI_FIELD:AGENT_NAME:"+step+":"+state for step in ("TAP","FOCUS","INPUT","READBACK","IME_DISMISS") for state in ("BEGIN","PASS")]:raise ValueError("FIELD_SCOPE")
    return LOCAL_PREFERENCE_STAGES

SETTINGS_EXPORT_STAGES=("SETTINGS_OPEN","AGENT_NAME_FOCUS","AGENT_NAME_READBACK","AGENT_ADD","AGENT_SELECT","LANGUAGE_SELECT","PREF_CONFIRM","PREF_READBACK","PREF_COLD_REOPEN","EXPORT_OPEN","EXPORT_CONFIRM_CANCEL","EXPORT_OPEN_AGAIN","PICKER_CANCEL","EXPORT_OPEN_FINAL","PICKER_LOCAL_SAVE","ZIP_VERIFIED","HISTORY_UNCHANGED")
DIALOG_PHASES=(("CANCEL","TOUCH"),("CANCEL","RETURN"),("CANCEL","ABSENCE"),("CHOOSE_CANCEL","RESOLVER"),("CHOOSE_CANCEL","TOUCH"),("CHOOSE_CANCEL","PICKER"),("CHOOSE_CANCEL","BACK"),("CHOOSE_CANCEL","RETURN"),("CHOOSE_CANCEL","ABSENCE"),("CHOOSE_SAVE","RESOLVER"),("CHOOSE_SAVE","TOUCH"),("CHOOSE_SAVE","PICKER"),("CHOOSE_SAVE","TARGET"),("CHOOSE_SAVE","SAVE_TOUCH"),("CHOOSE_SAVE","RETURN"))
def verify_export_dialog_phases(lines):
    details=[x for x in lines if x.startswith("PRODUCT_UI_EXPORT_DIALOG:")]
    expected=["PRODUCT_UI_EXPORT_DIALOG:"+a+":"+p+":"+state for a,p in DIALOG_PHASES for state in ("BEGIN","PASS")]
    if details!=expected:raise ValueError("EXPORT_DIALOG_SCOPE")

LOCAL_EXPORT_ISOLATION_STAGES=("before launch","after launch","after unconsented Start","before synthetic fixture","after local export","final cleanup")
LOCAL_EXPORT_TOPOLOGY=frozenset({"GUEST_LOOPBACK_ONLY_HOST_BOUNDARY","GUEST_VIRTUAL_ROUTES_RETAINED","GUEST_TOPOLOGY_UNAVAILABLE"})
LOCAL_EXPORT_RADIO=frozenset({"RADIO_OFF_VERIFIED","RADIO_UNAVAILABLE","RADIO_OTHER"})

def local_export_isolation_receipts(lines):
    rows=[x for x in lines if x.startswith("OFFLINE verified:")]
    if len(rows)!=len(LOCAL_EXPORT_ISOLATION_STAGES):raise ValueError("ISOLATION_COUNT")
    for row,stage in zip(rows,LOCAL_EXPORT_ISOLATION_STAGES):
        prefix="OFFLINE verified: "+stage+" "
        if not row.startswith(prefix):raise ValueError("ISOLATION_STAGE")
        evidence=row[len(prefix):].split(" ")
        if len(evidence)!=2 or evidence[0] not in LOCAL_EXPORT_TOPOLOGY or evidence[1] not in LOCAL_EXPORT_RADIO:raise ValueError("ISOLATION_EVIDENCE")
    return LOCAL_EXPORT_ISOLATION_STAGES

def local_export_only_receipts(raw):
    if not isinstance(raw,str) or len(raw.encode())>MAX:raise ValueError("BOUNDED")
    lines=raw.splitlines();stages=SETTINGS_EXPORT_STAGES[9:]
    local_export_isolation_receipts(lines)
    steps=[x for x in lines if x.startswith("PRODUCT_UI_LOCAL_EXPORT:")]
    if steps!=["PRODUCT_UI_LOCAL_EXPORT:"+stage+":"+state for stage in stages for state in ("BEGIN","PASS")]:raise ValueError("EXPORT_ONLY_STAGES")
    if [x for x in lines if x.startswith("PRODUCT_UI_SCOPE:")]!=["PRODUCT_UI_SCOPE:LOCAL_EXPORT_ONLY_PASS"]:raise ValueError("SCOPE")
    if any(x.startswith(("PRODUCT_UI_FIELD:","PRODUCT_UI_SETTINGS:","PRODUCT_UI_SETTINGS_EXPORT:","PRODUCT_UI_POPUP_HOLD:")) for x in lines):raise ValueError("NO_SETTINGS_SCOPE")
    if any(x.endswith(":HOLD") for x in lines if x.startswith("PRODUCT_UI_")):raise ValueError("HOLD")
    for stage in ("PREFLIGHT","LAUNCH","INITIAL_CAPTURE","UNCONSENTED_START","HISTORY_EMPTY","FIXTURE","HISTORY_DETAIL","FINAL","CLEANUP"):
        if lines.count("PRODUCT_UI_STAGE:"+stage+":PASS")!=1:raise ValueError("PREFLIGHT")
    if any(x.startswith("PRODUCT_UI_STAGE:"+stage+":") for x in lines for stage in ("SETTINGS_AGENT","SETTINGS_LANGUAGE","PREFERENCE_SAVE","REOPEN")):raise ValueError("NO_SETTINGS_SCOPE")
    verify_export_dialog_phases(lines)
    return stages

if __name__=='__main__':
    try:
        with Path(sys.argv[1]).open('rb') as f:data=f.read(MAX+1)
        if len(sys.argv) not in (2,3) or len(sys.argv)==3 and sys.argv[2] not in ('--media-only','--local-preferences-only','--local-export-only'):raise ValueError('MODE')
        if len(sys.argv)==3 and sys.argv[2]=='--local-export-only':
            local_export_only_receipts(data.decode('utf-8'));print('PRODUCT_UI_OBSERVED_RECEIPT:LOCAL_EXPORT_ONLY_PASS')
        elif len(sys.argv)==3 and sys.argv[2]=='--local-preferences-only':
            preference_only_receipts(data.decode('utf-8'));print('PRODUCT_UI_OBSERVED_RECEIPT:LOCAL_PREFERENCES_ONLY_PASS')
        else:
            receipts(data.decode('utf-8'),media_only=len(sys.argv)==3)
            print('PRODUCT_UI_OBSERVED_RECEIPT:'+('MEDIA_ONLY_PASS' if len(sys.argv)==3 else 'PASS'))
    except (ValueError,OSError,UnicodeError,TypeError,KeyError):raise SystemExit(1)
