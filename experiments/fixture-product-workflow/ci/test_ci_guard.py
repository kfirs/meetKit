import unittest, pathlib, subprocess,sys,tempfile,ast,re
R=pathlib.Path(__file__).resolve().parent
class Guard(unittest.TestCase):
 def test_source(self):
  s=(R/'ci-once.sh').read_text();c=(R/'child.sh').read_text();p=(R/'run-fixture.py').read_text();w=(R/'workflow.template.yml').read_text()
  for x in ('refs/heads/codex/meetkit-fixture-product-workflow-once','MEETKIT_APPROVED_PARENT','git show -s --format=%P','not e.get("forced")','sudo ip netns add','runuser -u','env -i','download_pinned_sdk.py','aapt" dump permissions','bounded_log.py'):
   self.assertIn(x,s)
  for x in ('-no-audio','-camera-back none -camera-front none','-port 5554','verify_ui_host_boundary','sport = :8554','verify_fixed_listener','--streaming --no-incremental','RECORD_AUDIO CAMERA INTERNET'):
   self.assertIn(x,c)
  self.assertIn('contents: read',w);self.assertIn('persist-credentials: false',w);self.assertIn('timeout-minutes: 30',w)
  self.assertNotIn('workflow_dispatch',w);self.assertNotIn('upload-artifact',w);self.assertNotIn('injectAudio',p)
  for f in R.glob('*.py'):ast.parse(f.read_text())
 def test_grpc_failed_read_blocks_install(self):
  s=(R/'child.sh').read_text()
  self.assertIn("grpc_rows=$(timeout -k 1 5 ss -H -ltnp 'sport = :8554') || { echo FIXTURE_CHILD:HOLD_GRPC_READ;exit 1; }",s)
  self.assertLess(s.index('HOLD_GRPC_READ'),s.index('install --streaming'))
  snippet=s[s.index('grpc_rows=$('):s.index('# Runtime console/ADB')]
  for mocked,expected in [('return 1','HOLD_GRPC_READ'),('printf "row"; return 0','HOLD_GRPC_PRESENT'),('return 0','PASS')]:
   cmd='timeout(){ '+mocked+'; }; '+snippet+'\necho PASS'
   r=subprocess.run(['bash','-c',cmd],capture_output=True,text=True)
   self.assertIn(expected,r.stdout)
   self.assertEqual(r.returncode==0,expected=='PASS')
 def test_modal_scope_source(self):
  s=(R/'run-fixture.py').read_text()
  self.assertIn("owned.count('Share synthetic transcript only?')==1 and owned.count(expected)==1",s)
  self.assertIn('modal_check(recheck)',s)
  self.assertIn('Only this recognized fixed synthetic AAC text, no audio/photos/notes:',s)
 def test_modal_wrong_recipient_or_preview_rejected(self):
  import importlib.util,xml.etree.ElementTree as ET
  spec=importlib.util.spec_from_file_location('runner',R/'run-fixture.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  r=ET.Element('hierarchy')
  ET.SubElement(r,'node',{'package':m.P,'text':'Share synthetic transcript only?'})
  recipient='Scripted local fixture (not an AI or connected agent)';text='fixed selected text'
  n=ET.SubElement(r,'node',{'package':m.P,'text':recipient+'\n\nOnly this recognized fixed synthetic AAC text, no audio/photos/notes: \n'+text})
  m.modal_oracle(r,recipient,text)
  with self.assertRaises(RuntimeError):m.modal_oracle(r,'wrong recipient',text)
  with self.assertRaises(RuntimeError):m.modal_oracle(r,recipient,'changed text')
  n.set('package','foreign')
  with self.assertRaises(RuntimeError):m.modal_oracle(r,recipient,text)
 def test_receipt_exact(self):
  expected=['LAUNCH','JOURNAL_FINISHED','MODEL_VERIFIED','ASR_24_WORDS_8_TERMS','SCRIPTED_RESULT_STORED','SCRIPTED_RESULT_COLD','SIGNED_FIXTURE_RESPONSE','SIGNED_RESULT_STORED','SIGNED_RESULT_COLD','FINAL_STOP']
  rows=['FIXTURE_CHILD:BOOT','FIXTURE_CHILD:INSTALL']+['FIXTURE_JOURNEY:'+x+':PASS' for x in expected]
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'receipt'
   for values,ok in [(rows,True),(rows[:-1],False),(rows+[rows[-1]],False),(rows[:4]+['FIXTURE_JOURNEY:HOLD_ASR']+rows[4:],False)]:
    p.write_text('\n'.join(values)+'\n')
    r=subprocess.run([sys.executable,str(R/'receipt.py'),str(p)],capture_output=True)
    self.assertEqual(r.returncode==0,ok)
 def test_package_oracle(self):
  xml='E: manifest (line=1)\n A: package=com.inpersonmeetkit.fixtureproductjourneylab\n E: uses-sdk (line=2)\n E: application (line=3)\n A: android:allowBackup(x)=(type 0x12)0x0\n A: android:usesCleartextTraffic(x)=(type 0x12)0x0\n E: activity (line=4)\n A: android:name="com.inpersonmeetkit.app.SyntheticJourneyActivity"\n E: intent-filter (line=5)\n E: action (line=6)\n E: category (line=7)\n'
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'manifest'
   for x,ok in [(xml,True),(xml+'E: uses-permission (line=8)\n',False),(xml.replace('0x0','0xffffffff'),False),(xml.replace('fixtureproductjourneylab','app'),False)]:
    p.write_text(x)
    r=subprocess.run([sys.executable,str(R/'verify-package.py'),str(p)],capture_output=True)
    self.assertEqual(r.returncode==0,ok)
if __name__=='__main__':unittest.main()
