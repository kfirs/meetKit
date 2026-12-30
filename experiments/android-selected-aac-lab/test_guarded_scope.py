import hashlib,json,pathlib,re,runpy,unittest,xml.etree.ElementTree as ET
LAB=pathlib.Path(__file__).resolve().parent;REPO=LAB.parent.parent
class Tests(unittest.TestCase):
 def test_exact_dedicated_guard(self):
  p='.github/workflows/meetmekit-selected-aac-x86-once.yml';branch='codex/meetkit-selected-aac-x86-qualification';base='7f7ebf03ab52b85793911acd12ece3414c829c9c'
  yaml=(REPO/p).read_text();outer=(LAB/'ci-selected-aac-once.sh').read_text()
  self.assertEqual(yaml.count(base),2);self.assertIn('branches: ['+branch+']',yaml);self.assertIn("paths: ['"+p+"']",yaml)
  self.assertIn("github.repository == 'kfirs/meetKit' && github.ref == 'refs/heads/"+branch+"' && github.event.before == '"+base+"'",yaml)
  for x in ('contents: read','timeout-minutes: 25','cancel-in-progress: false','persist-credentials: false','fetch-depth: 2','actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1','ci-selected-aac-once.sh'):
   self.assertIn(x,yaml)
  for x in ('workflow_dispatch','schedule:','upload-artifact','secrets.'):
   self.assertNotIn(x,yaml)
  for x in (base,'refs/heads/'+branch,'git show -s --format=%P HEAD',"e.get('forced') is False","e.get('deleted') is False"):
   self.assertIn(x,outer)
 def test_permissionless_exact_package(self):
  root=ET.parse(LAB/'AndroidManifest.xml').getroot();self.assertEqual(root.attrib['package'],'com.inpersonmeetkit.asrselectedtest')
  self.assertEqual([x.tag for x in root],['application']);app=root.find('application');self.assertEqual([x.tag for x in app],['activity'])
  a='{http://schemas.android.com/apk/res/android}';self.assertEqual(app.get(a+'allowBackup'),'false');self.assertEqual(app.get(a+'usesCleartextTraffic'),'false')
  self.assertNotIn('uses-permission',(LAB/'AndroidManifest.xml').read_text())
 def test_synthetic_inventory(self):
  manifest=json.loads((LAB/'model-manifest.json').read_text());actual={str(p.relative_to(LAB/'assets')) for p in (LAB/'assets').rglob('*') if p.is_file()};self.assertEqual(actual,set(manifest['source_assets']))
  for name,m in manifest['source_assets'].items():
   p=LAB/'assets'/name;self.assertFalse(p.is_symlink());self.assertEqual(p.stat().st_size,m['bytes']);self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),m['sha256'])
  f=LAB/'fixtures/generated/manifest.json';self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(),'59dd6c1d36ce02ec14824d075ed9d1de2a738c66d4047af1da77f806f1805a50')
  self.assertEqual(set(json.loads(f.read_text())['fixtures']),{'short.m4a','long-a.m4a','long-b.m4a','silence.m4a','malformed.m4a'})
 def test_fixed_official_setup_downloads_only(self):
  m=runpy.run_path(str(LAB/'acquire.py'));self.assertEqual(set(m['SIZES']),{r[0] for r in m['files']});self.assertTrue(all(r[1].startswith('https://') and m['SIZES'][r[0]]>0 and re.fullmatch(r'[0-9a-f]+',r[3]) for r in m['files']))
  outer=(LAB/'ci-selected-aac-once.sh').read_text();self.assertLess(outer.index('--fetch-pinned-public-model'),outer.index('sudo ip netns add'));self.assertLess(outer.index('build-x86.sh'),outer.index('sudo ip netns add'))
 def test_strict_host_and_guest_runtime_boundary(self):
  outer=(LAB/'ci-selected-aac-once.sh').read_text();inner=(LAB/'run-x86-in-namespace.sh').read_text()
  for x in ('verify_isolated_network','sudo ip netns add','runuser -u','env -i','QEMU_AUDIO_DRV=none','PULSE_SERVER=unix:/nonexistent-meetmekit-ui-audio','HOLD_TEARDOWN','qualified=1','runtime-receipt.py'):
   self.assertIn(x,outer)
  for x in ('hw.audioInput=no','hw.audioOutput=no','hw.camera.back=none','hw.camera.front=none','-no-audio','-camera-back none','-camera-front none','guest_rootless_setup','verify_ui_host_boundary','verify_ui_external_boundary','emulator-5554','run-selected-aac-lab.py','--fresh-disposable-emulator','RUNTIME_COMPLETE','trap cleanup EXIT'):
   self.assertIn(x,inner)
  for x in ('adb root','adb unroot','-allow-host-audio','run-file-lab.py','upload-artifact'):
   self.assertNotIn(x,outer+inner)
 def test_install_attempt_precedes_receipt_and_unconditional_teardown(self):
  s=(LAB/'run-selected-aac-lab.py').read_text();outer=(LAB/'ci-selected-aac-once.sh').read_text()
  self.assertLess(s.index('install_attempted=True'),s.index('receipt=adb("install"'));self.assertIn('if install_attempted:cleanup_install_attempt(boundary,sh,adb)',s)
  self.assertIn('need(sh("pm","list","packages",PKG)=="","UNINSTALL_PROOF")',s);self.assertIn('trap cleanup EXIT',outer)
 def test_positive_actual_selected_scenarios_and_local_only_receipt(self):
  s=(LAB/'run-selected-aac-lab.py').read_text();r=(LAB/'runtime-receipt.py').read_text()
  for title in ('Short synthetic meeting','Long synthetic meeting','Silence synthetic meeting','Malformed synthetic meeting','Cancel synthetic transcription','Reopen selected synthetic transcript','Install verified synthetic model pack'):
   self.assertIn(title,s)
  for code in ('COLD_REOPEN_PASS','CANCEL_NO_READY_PASS','MALFORMED_NO_READY_PASS','speech_chars','observed_ms','RESULT_VERSION'):
   self.assertIn(code,s+r)
  self.assertIn('tuple(markers)==EXPECTED_MARKERS',r)
if __name__=='__main__':unittest.main()
