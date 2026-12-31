import importlib.util,pathlib,unittest,subprocess,xml.etree.ElementTree as ET
from unittest.mock import patch
R=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('fixture_runner',R/'run-fixture.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
OWN=m.P+'/'+m.ACT
def text(w=OWN,a=OWN):
 return f"WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n  mCurrentFocus=Window{{abc123 u0 {w}}}\n  mFocusedApp=ActivityRecord{{deadbeef u0 {a} t18}}\n"
class Checks(unittest.TestCase):
 def test_full_focus_exact(self):
  self.assertEqual(m.window_evidence(text()),'OWN')
  self.assertEqual(m.window_evidence('WINDOW MANAGER WINDOWS (dumpsys window windows)\n  Window #0: '+OWN),'WINDOW_MISSING')
  self.assertEqual(m.window_evidence(text(w='com.android.launcher3/.Launcher')),'WINDOW_FOREIGN')
  self.assertEqual(m.window_evidence(text(a='com.android.launcher3/.Launcher')),'APP_FOREIGN')
  self.assertEqual(m.window_evidence(text(w=OWN+'Extra')),'WINDOW_FOREIGN')
  self.assertEqual(m.window_evidence(text().replace('u0','u10',1)),'WINDOW_MALFORMED')
  self.assertEqual(m.window_evidence(text()+"mCurrentFocus=null\n"),'WINDOW_DUPLICATE')
  self.assertEqual(m.window_evidence(text()+"mFocusedApp=null\n"),'APP_DUPLICATE')
  self.assertEqual(m.window_evidence(text()+"mCurrentFocus=\n"),'WINDOW_DUPLICATE')
  self.assertEqual(m.window_evidence(text()+"mFocusedApp=\n"),'APP_DUPLICATE')
  self.assertEqual(m.window_evidence("mCurrentFocus=\nmFocusedApp=null"),'WINDOW_MALFORMED')
  self.assertEqual(m.window_evidence(text().split('  mFocusedApp=')[0]+"mFocusedApp="),'APP_MALFORMED')
  self.assertEqual(m.window_evidence(text().split('  mFocusedApp=')[0]),'APP_MISSING')
  self.assertEqual(m.window_evidence('mCurrentFocus=null\nmFocusedApp=null'),'WINDOW_NONE')
  self.assertEqual(m.window_evidence(text().split('  mFocusedApp=')[0]+'mFocusedApp=null'),'APP_NONE')
 def test_foreground_queries_full_not_windows(self):
  with patch.object(m,'own'),patch.object(m,'sh',return_value=text()) as sh:
   m.foreground();sh.assert_called_once_with('dumpsys','window',code='WINDOW_READ')
 def test_fresh_tree_and_recheck(self):
  with patch.object(m,'foreground') as own,patch.object(m,'sh',return_value=''),patch.object(m,'adb',return_value=b'<hierarchy/>'):
   self.assertEqual(m.xml().tag,'hierarchy');self.assertEqual(own.call_count,2)
  with patch.object(m,'foreground'),patch.object(m,'sh',return_value=''),patch.object(m,'adb',return_value=b'bad'):
   with self.assertRaises(m.GateHold) as e:m.xml()
   self.assertEqual(e.exception.code,'UI_TREE')
 def test_read_failure_does_not_admit(self):
  with patch.object(m.subprocess,'run',side_effect=subprocess.TimeoutExpired('adb',12)):
   with self.assertRaises(m.GateHold) as e:m.run(['adb'],code='DEVICE_INVENTORY')
   self.assertEqual(e.exception.code,'DEVICE_INVENTORY')
 def test_launch_only_once_readonly_transient_wait(self):
  with patch.object(m,'boundary'),patch.object(m,'sh',return_value=''),patch.object(m,'foreground',side_effect=[m.GateHold('WINDOW_FOREIGN'),None]),patch.object(m,'wait_status'),patch.object(m.time,'sleep'):
   m.launch(None)
  with patch.object(m,'boundary'),patch.object(m,'sh',return_value=''),patch.object(m,'foreground',side_effect=m.GateHold('WINDOW_MISSING')),patch.object(m,'wait_status') as wait:
   with self.assertRaises(m.GateHold) as e:m.launch(None)
   self.assertEqual(e.exception.code,'WINDOW_MISSING');wait.assert_not_called()
 def test_finite_marker_filter(self):
  s=(R/'ci-once.sh').read_text();pat=next(l.split("'")[1] for l in s.splitlines() if l.startswith('grep -E') and 'FIXTURE_ADMISSION:' in l)
  good=['FIXTURE_ADMISSION:BOUNDARY:PASS','FIXTURE_ADMISSION:START_COMMAND:PASS','FIXTURE_ADMISSION:OWN_WINDOW:PASS','FIXTURE_ADMISSION:READY_UI:PASS']+['FIXTURE_ADMISSION:HOLD_'+k for k in sorted(m.CODES)]
  bad=['FIXTURE_ADMISSION:HOLD_FOO','FIXTURE_ADMISSION:HOLD_WINDOW_READ /private','raw content','FIXTURE_ADMISSION:HOLD_TOKEN=secret']
  r=subprocess.run(['grep','-E',pat],input='\n'.join(good+bad)+'\n',capture_output=True,text=True,check=True)
  self.assertEqual(r.stdout.splitlines(),good)
if __name__=='__main__':unittest.main()
