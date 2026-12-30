"""Validate five synthetic screens, and stage only after isolated teardown."""
import argparse,hashlib,os,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'android/tests'))
from product_visual_evidence import STAGES,VisualHold,need,valid_set

ERGONOMIC_STAGES=('NAV_IDLE','IDLE_PRIMARY','HISTORY_SINGLE_PAGE','DETAIL_FIRST_EVIDENCE','DETAIL_ACTIONS','DETAIL_PHOTO_FIRST_VIEW','SETTINGS_ADD','SETTINGS_SAVE')
def ergonomics(lines):
 rows=[re.fullmatch(r'PRODUCT_UI_ERGONOMICS:([A-Z_]+):(PASS|HOLD)',x) for x in lines if x.startswith('PRODUCT_UI_ERGONOMICS:')]
 need(len(rows)==len(ERGONOMIC_STAGES)==8 and all(rows) and tuple(r[1] for r in rows)==ERGONOMIC_STAGES)
 return 'PASS' if all(r[2]=='PASS' for r in rows) else 'HOLD'
def check(log,folder):
 raw=Path(log);need(raw.is_file() and not raw.is_symlink() and 0<raw.stat().st_size<=1048576)
 lines=raw.read_text(encoding='utf-8').splitlines(); ergonomics(lines)
 need(sum(x in ('PRODUCT_UI_FIXTURE_READ:EXACT_FIRST','PRODUCT_UI_FIXTURE_READ:EXACT_AFTER_PREFIX') for x in lines)==2)
 need(lines.count('PRODUCT_UI_VISUAL_PHASE:ORIGINALS_READ:PASS')==1)
 need(lines.count('PRODUCT_UI_PHOTO_MODAL_STYLE:PASS')==1)
 need(lines.count('PRODUCT_UI_SCOPE:VISUAL_ONLY_PASS')==1 and lines.count('PRODUCT_UI_STAGE:CLEANUP:PASS')==1)
 need(tuple(x for x in lines if x.startswith('PRODUCT_UI_VISUAL:'))==tuple('PRODUCT_UI_VISUAL:'+s+':PASS' for s in STAGES))
 need(tuple(x for x in lines if x.startswith('PRODUCT_UI_VISUAL_TOUCH:'))==tuple('PRODUCT_UI_VISUAL_TOUCH:'+s+':PASS' for s in ('MEETINGS','OPEN','PHOTO6_OPEN','PHOTO6_CLOSE','SETTINGS')))
 rows=[re.fullmatch(r'PRODUCT_UI_VISUAL_IMAGE:([a-z-]+):([1-9][0-9]{0,3}):([1-9][0-9]{0,3}):([0-9a-f]{64})',x) for x in lines if x.startswith('PRODUCT_UI_VISUAL_IMAGE:')]
 need(len(rows)==5 and all(rows));need(tuple(r[1] for r in rows)==STAGES);dims={(int(r[2]),int(r[3])) for r in rows};need(len(dims)==1);width,height=dims.pop();need((width,height)==(720,1280))
 verified=valid_set(Path(folder),width,height);need(tuple((r['stage'],r['sha256']) for r in verified)==tuple((r[1],r[4]) for r in rows))
 return width,height,verified

def stage(log,folder,destination):
 width,height,receipt=check(log,folder);src=Path(folder);dest=Path(destination)
 need(dest.name=='meetmekit-synthetic-visual' and dest.is_absolute() and dest.parent.resolve()==dest.parent and dest.parent.is_dir() and not dest.exists() and not dest.is_symlink())
 dest.mkdir(mode=0o700)
 for r in receipt:
  name=r['stage']+'.png';b=(src/name).read_bytes();need(hashlib.sha256(b).hexdigest()==r['sha256'])
  fd=os.open(dest/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
  with os.fdopen(fd,'wb') as f:f.write(b)
 need(set(p.name for p in dest.iterdir())=={s+'.png' for s in STAGES})
 for r in receipt:need(hashlib.sha256((dest/(r['stage']+'.png')).read_bytes()).hexdigest()==r['sha256'])
 return receipt
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('log');p.add_argument('folder');p.add_argument('--destination');a=p.parse_args()
 try:
  if a.destination:stage(a.log,a.folder,a.destination)
  else:check(a.log,a.folder)
  print('PRODUCT_UI_VISUAL_RECEIPT:PASS');print('PRODUCT_UI_ERGONOMICS_RECEIPT:'+ergonomics(Path(a.log).read_text(encoding='utf-8').splitlines()))
 except Exception:print('PRODUCT_UI_VISUAL_RECEIPT:HOLD');raise SystemExit(1)
