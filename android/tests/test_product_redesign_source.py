"""Source-only visual contract: real activity, no permission or recorder simulation."""
import unittest,re,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCE=(ROOT/'app/src/main/java/com/inpersonmeetkit/app/MainActivity.java').read_text()
IDS={n.attrib['name'] for n in ET.parse(ROOT/'app/src/main/res/values/product_ui_ids.xml').getroot()}
class Redesign(unittest.TestCase):
 def test_semantic_ids(self):
  for name in ('capture_status','capture_start','capture_pause','capture_finish','finish_saved_receipt','history_row','history_prev','history_next','audio_play','photo_view','agent_unavailable','settings_agent_name','settings_save_preferences'):
   self.assertIn(name,IDS);self.assertIn('"'+name+'"',SOURCE)
  self.assertIn('getResources().getIdentifier(name,"id",getPackageName())',SOURCE)
 def test_fixed_controls_and_real_capture_state(self):
  self.assertLess(SOURCE.index('layout=captureFooter;pause=pagingButton('),SOURCE.index('shell.addView(scroll'))
  self.assertLess(SOURCE.index('finish=pagingButton('),SOURCE.index('shell.addView(scroll'))
  self.assertLess(SOURCE.index('shell.addView(scroll'),SOURCE.index('shell.addView(captureFooter'))
  self.assertLess(SOURCE.index('shell.addView(captureFooter'),SOURCE.index('shell.addView(navigation'))
  self.assertIn('captureFooter.setVisibility(mustCapture?View.VISIBLE:View.GONE)',SOURCE)
  self.assertIn('navigation.setVisibility(mustCapture?View.GONE:View.VISIBLE)',SOURCE)
  self.assertIn('captureIndicator.setVisibility(mustCapture?View.VISIBLE:View.GONE)',SOURCE)
  self.assertIn('ProductCaptureIndicator.fromObserved(captureStatus,!good||!CaptureService.failure.isEmpty()||CaptureService.failureReason!=CaptureDiagnostic.Code.NONE)',SOURCE)
  self.assertIn('captureActions.setVisibility(mustCapture?View.VISIBLE:View.GONE)',SOURCE)
  self.assertIn('setupPanel.setVisibility(mustCapture?View.GONE:View.VISIBLE)',SOURCE)
  self.assertIn('pause.setEnabled(microphoneActive||',SOURCE)
  self.assertIn('WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime()',SOURCE)
 def test_style_and_unavailable(self):
  self.assertIn('b.setMinimumHeight(dp(48))',SOURCE);self.assertIn('v.setMinimumHeight(dp(48))',SOURCE)
  self.assertIn('-android.R.attr.state_enabled',SOURCE);self.assertIn('android.R.attr.state_selected',SOURCE)
  self.assertIn('identify(send,"agent_unavailable");send.setEnabled(false)',SOURCE)
  self.assertIn('setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO)',SOURCE)
if __name__=='__main__':unittest.main()
