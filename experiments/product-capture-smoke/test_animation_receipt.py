import sys, tempfile, unittest
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root/'android/tests'),str(root/'experiments/product-capture-smoke')]
from test_product_capture_animation import frame,png
from product_capture_animation import Evidence
from animation_receipt import stage
from receipt_filter import STAGES,SCOPE,FINISH_UI,VIEWPORT_MARKERS,verified_viewport,ADAPTIVE_MARKERS,verified_adaptive
class TestReceipt(unittest.TestCase):
 def test_stage_and_reject_missing_cleanup_or_extra_image(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);e=Evidence(p/'animation-png');a,b=png(frame()),png(frame(140));bounds=(184,176,536,528)
   for phase,pair in [('recording',(a,b)),('paused',(a,a)),('finished',(a,a))]:
    it=iter(pair);e.take(phase,boundary=lambda:True,checkpoint=lambda:bounds if phase!='finished' else 'FINISHED',own_window=lambda:True,screenshot=lambda:next(it),sleep=lambda _:None)
   rows=[SCOPE]
   for st in STAGES:
    if st=="NOTE":continue
    rows.append('PRODUCT_CAPTURE:'+st+':BEGIN')
    if st in ("ACTIVE","PAUSE","RESUME"):rows.append(VIEWPORT_MARKERS[("ACTIVE","PAUSE","RESUME").index(st)])
    if st=='FINISH':rows.extend(FINISH_UI)
    if st=='MEDIA':rows.extend(['PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:1000']*2)
    if st=='COMPLETE':rows.append('PRODUCT_CAPTURE_CLEANUP:INACTIVE')
    rows.append('PRODUCT_CAPTURE:'+st+':PASS')
   rows.extend(('PRODUCT_CAPTURE_ANIMATION:RECORDING:PASS','PRODUCT_CAPTURE_ANIMATION:PAUSED:PASS','PRODUCT_CAPTURE_ANIMATION:FINISHED:TERMINAL_SCREENSHOTS'))
   rows.extend('PRODUCT_CAPTURE_ANIMATION_IMAGE:'+n+':'+digest for n,digest in e.finish())
   log=p/'child.log';dest=p/'meetmekit-synthetic-animation';log.write_text('\n'.join(rows)+'\n')
   with self.assertRaises(ValueError):stage(log,e.path,dest,'full')
   self.assertFalse(dest.exists())
   with self.assertRaises(ValueError):stage(log,e.path,dest,'core',require_adaptive=True)
   self.assertFalse(dest.exists())
   stage(log,e.path,dest,'core');self.assertEqual(len(list(dest.iterdir())),6)
   import shutil
   shutil.rmtree(dest)
   log.write_text('\n'.join(x for x in rows if x!='PRODUCT_CAPTURE_CLEANUP:INACTIVE'))
   with self.assertRaises(ValueError):stage(log,e.path,dest,'core')
   self.assertFalse(dest.exists())
   log.write_text('\n'.join(rows+['PRODUCT_CAPTURE_ANIMATION_IMAGE:unexpected.png:'+'a'*64]))
   with self.assertRaises(ValueError):stage(log,e.path,dest,'core')
   self.assertFalse(dest.exists())
 def test_viewport_receipt_rejects_absent_wrong_or_duplicate(self):
  good=[]
  for marker,st in zip(VIEWPORT_MARKERS,("ACTIVE","PAUSE","RESUME")):good.extend(("PRODUCT_CAPTURE:"+st+":BEGIN",marker,"PRODUCT_CAPTURE:"+st+":PASS"))
  self.assertTrue(verified_viewport("\n".join(good)))
  for rows in (good[:-2]+good[-1:],list(reversed(good)),good+[VIEWPORT_MARKERS[0]],good+["PRODUCT_CAPTURE_VIEWPORT:PAUSED:HOLD"],list(VIEWPORT_MARKERS)):
   self.assertFalse(verified_viewport("\n".join(rows)))
 def test_adaptive_receipt_is_exact_and_stage_bound(self):
  good=[]
  for st in ("ACTIVE","NOTE","PAUSE","RESUME"):
   good.append("PRODUCT_CAPTURE:"+st+":BEGIN")
   good.extend(ADAPTIVE_MARKERS[0:2] if st=="ACTIVE" else (ADAPTIVE_MARKERS[("NOTE","PAUSE","RESUME").index(st)+2],))
   good.append("PRODUCT_CAPTURE:"+st+":PASS")
  self.assertTrue(verified_adaptive("\n".join(good)))
  for rows in (good[:-2]+good[-1:],list(reversed(good)),good+[ADAPTIVE_MARKERS[0]],good+["PRODUCT_CAPTURE_ADAPTIVE:UNKNOWN"],list(ADAPTIVE_MARKERS)):
   self.assertFalse(verified_adaptive("\n".join(rows)))
if __name__=='__main__':unittest.main(verbosity=2)
