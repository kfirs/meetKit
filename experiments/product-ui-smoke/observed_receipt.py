"""Validate exact synthetic observed-history receipts; output finite stages only."""
import json,re,sys
from pathlib import Path
STAGES=('MEETINGS','OPEN','NEXT','PREVIOUS','BACK','REOPEN','MEDIA_LIST','MEDIA_OPEN','MEDIA_AUDIO','MEDIA_PLAY','MEDIA_PAUSE','MEDIA_SEEK','MEDIA_STOP','MEDIA_AUDIO_REOPEN','MEDIA_CLOSE','PHOTO6_OPEN','PHOTO6_CLOSE','PHOTO8_OPEN','PHOTO8_CLOSE','SETTINGS')
PROOFS=('PLAY_PROGRESS','PAUSED_STABLE','SEEK_POSITION','EXIF6','EXIF8')
MAX=1048576

def receipts(raw):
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
        elif line.startswith('PRODUCT_UI_OBSERVED_HOLD:'):raise ValueError('HOLD')
    if tuple(rows)!=STAGES or tuple(proofs)!=PROOFS:raise ValueError('STAGES')
    if raw.splitlines().count('PRODUCT_UI_SCOPE:OBSERVED_HISTORY_MEDIA_PASS')!=1 or raw.splitlines().count('PRODUCT_UI_STAGE:CLEANUP:PASS')!=1:raise ValueError('SCOPE')
    return tuple(rows)

if __name__=='__main__':
    try:
        with Path(sys.argv[1]).open('rb') as f:data=f.read(MAX+1)
        receipts(data.decode('utf-8'))
        print('PRODUCT_UI_OBSERVED_RECEIPT:PASS')
    except (ValueError,OSError,UnicodeError,TypeError,KeyError):raise SystemExit(1)
