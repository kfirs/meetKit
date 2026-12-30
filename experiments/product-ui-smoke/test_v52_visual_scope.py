import hashlib,re,subprocess,unittest
from product_settings_smoke import FIXTURE_ID,visual_fixture_read,visual_fixture_write,MediaTransferHold
from product_visual_evidence import VisualHold
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
class Scope(unittest.TestCase):
 def test_exact_branch_parent_paths_and_image_scope(self):
  outer=(ROOT/'experiments/product-ui-smoke/ci-product-ui-once.sh').read_text()
  workflow=(ROOT/'.github/workflows/meetmekit-product-ui-once.yml').read_text()
  base='736b553cc1fc9541cb0b98c775b44a0c24b7d956'
  self.assertIn(base,outer);self.assertIn("github.event.before == '"+base+"'",workflow)
  self.assertIn('refs/heads/codex/meetkit-v52-photo-modal-qualification',workflow)
  self.assertIn('[[ $# == 1 && "$mode" == visual-only ]]',outer)
  paths=re.search(r"expected_paths=\$\(cat <<'PATHS'\n(.*?)\nPATHS\n\)",outer,re.S).group(1).splitlines()
  self.assertEqual(paths,sorted(set(paths)));self.assertEqual(len(paths),13)
  self.assertTrue(all(x.startswith(('experiments/product-ui-smoke/','android/tests/','.github/workflows/','android/app/src/main/java/com/inpersonmeetkit/app/','android/app/src/main/res/values/')) for x in paths))
  self.assertIn('experiments/product-ui-smoke/ci-product-ui-once.sh',paths)
  self.assertIn('android/app/src/main/java/com/inpersonmeetkit/app/MainActivity.java',paths)
  self.assertIn('android/app/src/main/res/values/photo_dialog.xml',paths)
  self.assertIn('experiments/product-ui-smoke/test_v52_visual_scope.py',paths)
  self.assertLess(outer.index('HOLD_PATH_SCOPE'),outer.index('-c /dev/kvm'))
  self.assertEqual(re.findall(r'meetmekit-synthetic-visual/([a-z-]+\.png)',workflow),['idle-capture.png','history-list.png','history-detail.png','saved-photo.png','settings.png'])
  self.assertLess(outer.index('sudo ip netns del'),outer.index('--destination "$RUNNER_TEMP/meetmekit-synthetic-visual"'))
  self.assertIn('retention-days: 1',workflow)
 def test_exact_photo_and_separate_geometry(self):
  s=(ROOT/'android/tests/product_settings_smoke.py').read_text()
  t=s[s.index('    def observe_visual_only():'):s.index('    def observe_local_history(')]
  self.assertIn('synthetic_photo(p,6)',t);self.assertIn('photo_orientation_oracle(png,box(n.get("bounds","")),6)',t)
  self.assertIn('photo_return_evidence(t,row_desc,"Synthetic prior meeting",width,height)',t)
  self.assertIn('exact_original(photo_name,photo_bytes);exact_original("meeting.json",payload)',t)
  self.assertIn('permissions()==initial',t);self.assertIn('CaptureService',t)
  self.assertLess(t.index('comfort("DETAIL_PHOTO_FIRST_VIEW"'),t.index('with visual_phase("DETAIL_REVEAL")'))
  self.assertLess(t.index('comfort("DETAIL_PHOTO_FIRST_VIEW"'),t.index('capture("history-detail"'))
  self.assertIn("shell_v2_required(args.serial)",t);self.assertNotIn("\"exec-in\"",t);self.assertNotIn("\"exec-out\",\"run-as\"",t)
  self.assertNotIn('allow automatic upload',t.lower())
class Transfer(unittest.TestCase):
 def setUp(self):
  self.folder="files/meetings/"+FIXTURE_ID;self.name="meeting.json";self.data=b'{"synthetic":true}';self.target=self.folder+"/"+self.name;self.calls=[]
 def runner(self,reads=(None,),stderr=b"",fail=False):
  reads=iter(reads)
  def run(cmd,**kw):
   self.calls.append((cmd,kw));self.assertEqual(cmd[:5],["adb","-s","emulator-5554","shell","-T"]);self.assertIs(kw["check"],True)
   if "stat" in cmd:out=str(len(self.data)).encode()+b"\n"
   elif "sha256sum" in cmd:out=hashlib.sha256(self.data).hexdigest().encode()+b"  "+self.target.encode()+b"\n"
   elif "head" in cmd:
    if fail:raise subprocess.CalledProcessError(1,cmd)
    out=next(reads);out=self.data if out is None else out
    return subprocess.CompletedProcess(cmd,0,out,stderr)
   else:out=b""
   return subprocess.CompletedProcess(cmd,0,out,b"")
  return run
 def test_checked_exact_prefix_and_noclobber(self):
  visual_fixture_write("emulator-5554",self.folder,self.name,self.data,lambda:None,runner=self.runner())
  writes=[(c,k) for c,k in self.calls if "set -C;" in c[-1]];self.assertEqual(len(writes),1);self.assertEqual(writes[0][1]["input"],self.data)
  self.calls=[];waits=[]
  self.assertEqual(visual_fixture_read("emulator-5554",self.folder,self.name,self.data,lambda:None,runner=self.runner((self.data[:5],None)),sleep=waits.append),"EXACT_AFTER_PREFIX")
  self.assertEqual(waits,[.25]);self.assertEqual(sum("sha256sum" in c for c,k in self.calls),4)
 def test_foreign_failed_or_stderr_never_retries(self):
  for run,exc in ((self.runner((b'foreign',)),VisualHold),(self.runner((b'',),stderr=b'failure'),MediaTransferHold),(self.runner(fail=True),VisualHold)):
   self.calls=[]
   with self.assertRaises(exc):visual_fixture_read("emulator-5554",self.folder,self.name,self.data,lambda:None,runner=run,sleep=lambda _:self.fail("Unexpected retry"))
   self.assertEqual(sum("head" in c for c,k in self.calls),1)
 def test_wrong_scope_no_action(self):
  with self.assertRaises(MediaTransferHold):visual_fixture_write("emulator-5554",self.folder,"other.jpg",self.data,lambda:self.fail(),runner=self.runner())
  self.assertEqual(self.calls,[])
if __name__=='__main__':unittest.main()
