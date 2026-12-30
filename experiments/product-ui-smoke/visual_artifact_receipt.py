"""Validate three narrow synthetic screens, and stage only after isolated teardown."""
import argparse,hashlib,os,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'android/tests'))
from product_visual_evidence import NARROW_STAGES as STAGES,VisualHold,need,valid_set

NARROW_PHASES=('CAPTURE_NAV','LOCAL_BADGE','CONSENT_UNCHECKED','UPLOAD_COLLAPSED','START_REACHABLE','MEETINGS_TOUCH','HISTORY_NAV','SETTINGS_TOUCH','SETTINGS_NAV','NAME_REACHABLE','ADD_REACHABLE','SAVE_REACHABLE')
def ergonomics(lines):
 rows=[x for x in lines if x.startswith('PRODUCT_UI_NARROW:')]
 expected=['PRODUCT_UI_NARROW:PROFILE:PASS']+[f'PRODUCT_UI_NARROW:{phase}:{status}' for phase in NARROW_PHASES for status in ('BEGIN','PASS')]
 need(rows==expected);return 'PASS'
def check(log,folder):
 raw=Path(log);need(raw.is_file() and not raw.is_symlink() and 0<raw.stat().st_size<=1048576)
 lines=raw.read_text(encoding='utf-8').splitlines();ergonomics(lines)
 need(lines.count('PRODUCT_UI_SCOPE:NARROW_LARGE_VISUAL_PASS')==1 and lines.count('PRODUCT_UI_STAGE:CLEANUP:PASS')==1)
 need(tuple(x for x in lines if x.startswith('PRODUCT_UI_VISUAL:'))==tuple('PRODUCT_UI_VISUAL:'+s+':PASS' for s in STAGES))
 rows=[re.fullmatch(r'PRODUCT_UI_VISUAL_IMAGE:([a-z-]+):([1-9][0-9]{0,3}):([1-9][0-9]{0,3}):([0-9a-f]{64})',x) for x in lines if x.startswith('PRODUCT_UI_VISUAL_IMAGE:')]
 need(len(rows)==3 and all(rows));need(tuple(r[1] for r in rows)==STAGES);dims={(int(r[2]),int(r[3])) for r in rows};need(dims=={(640,1280)})
 width,height=dims.pop();verified=valid_set(Path(folder),width,height,stages=STAGES)
 need(tuple((r['stage'],r['sha256']) for r in verified)==tuple((r[1],r[4]) for r in rows))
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
  print('PRODUCT_UI_VISUAL_RECEIPT:PASS');print('PRODUCT_UI_NARROW_REACH_RECEIPT:'+ergonomics(Path(a.log).read_text(encoding='utf-8').splitlines()))
 except Exception:print('PRODUCT_UI_VISUAL_RECEIPT:HOLD');raise SystemExit(1)
