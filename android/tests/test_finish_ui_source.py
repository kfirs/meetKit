import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
S=(ROOT/'android/app/src/main/java/com/inpersonmeetkit/app/MainActivity.java').read_text()
class FinishUiBoundary(unittest.TestCase):
 def test_persistent_control(self):
  self.assertLess(S.index('finish=pagingButton("Finish meeting",this::finishMeeting)'),S.index('shell.addView(scroll,'))
  self.assertEqual(S.count('finish=pagingButton("Finish meeting"'),1)
  self.assertIn('shell.addView(captureFooter,new LinearLayout.LayoutParams(-1,-2))',S)
  self.assertIn('finish.setVisibility(active?View.VISIBLE:View.GONE)',S)
 def test_safe_insets(self):
  self.assertIn('if(Build.VERSION.SDK_INT>=35)',S)
  self.assertIn('WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime()',S)
  self.assertIn('view.setPadding(safe.left,safe.top,safe.right,safe.bottom)',S)
 def test_exact_result_and_safety_gates(self):
  self.assertIn('MeetingStore.load(this,requestedFinish).optString("state")',S)
  self.assertIn('requestedFinish.equals(finishRequestId)&&requestedFinishAt==finishRequestAt',S)
  self.assertIn('pendingPhoto==null&&activePhotoId.isEmpty()&&(state.equals("recording")||state.equals("paused"))',S)
  self.assertIn('microphoneActive||',S)
  self.assertIn('putExtra("generation",CaptureService.commandGeneration)',S)
  self.assertIn('finishTerminal=FinishUiOutcome.terminal(rf',S)
  self.assertIn('final String requestedFinish=finishTerminal?"":finishRequestId',S)
  self.assertIn('rid.equals(CaptureService.microphoneMeeting)',S)
  self.assertIn('finishRequestId="";finishRequestAt=0;finishAwaiting=false;finishTerminal=false;finishFeedbackHiddenForStart=false;showFinishFeedback("")',S)
 def test_feedback_separate_and_no_early_reset(self):
  self.assertIn('finishFeedbackView.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE)',S)
  self.assertNotIn('finishRequestId="";toast(outcome)',S)
  status_line=next(line for line in S.splitlines() if 'String captureStatus=' in line)
  self.assertNotIn('finishFeedback',status_line)
  self.assertIn('showFinishFeedback(outcome)',S)
  self.assertIn('message.isEmpty()||finishFeedbackHiddenForStart?View.GONE:View.VISIBLE',S)
  self.assertIn('if(action.equals("start")){startForegroundService(i);finishFeedbackHiddenForStart=true;showFinishFeedback(finishFeedback);}else startService(i)',S)
  self.assertIn('if(!requestedFinish.isEmpty()&&requestedFinish.equals(finishRequestId)&&requestedFinishAt==finishRequestAt&&!finishTerminal)',S)
if __name__=='__main__':unittest.main()
