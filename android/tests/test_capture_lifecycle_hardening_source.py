"""Source ordering checks only; Android lifecycle runtime still required."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]/"app/src/main"
SRC=ROOT/"java/com/inpersonmeetkit/app"
class CaptureLifecycle(unittest.TestCase):
 def test_visible_ordinary_entry_and_typed_promotion(self):
  a=(SRC/"MainActivity.java").read_text();s=(SRC/"CaptureService.java").read_text()
  self.assertNotIn("startForegroundService(",a)
  cmd=a.split("private void command(String action,String id,LegacyStartGesture.Tap originalTap)",1)[1].split("private void toggle",1)[0]
  self.assertLess(cmd.index("if(!captureForeground)"),cmd.index("startService(i)"))
  self.assertLess(cmd.index("CaptureService.stageGesture"),cmd.index("startService(i)"))
  entry=s.split("public int onStartCommand",1)[1].split("private void handle",1)[0]
  self.assertLess(entry.index("if(recoveryOnly)"),entry.index("startForeground(50"))
  self.assertLess(entry.index("gesture==null||PROCESS.poisoned()"),entry.index("startForeground(50"))
  self.assertIn("if(shuttingDown||startDispatchInFlight",entry)
  self.assertLess(entry.index("pendingDifferentGesture(id,action,requestedGeneration)"),entry.index("gesture=takeGesture"))
  self.assertIn("!pendingDifferentGesture(null,null,null)",entry)
  self.assertIn("return !g.matches(meeting,action,generation);",s)
  self.assertIn("CaptureService.discardGesture(startGesture)",cmd)
  self.assertIn("ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE",entry)
  self.assertLess(entry.index("startForeground(50"),entry.index("worker.post(()->handle"))
  self.assertIn("catch(Exception e)",entry)
 def test_release_before_wake_and_durable_validation(self):
  s=(SRC/"CaptureService.java").read_text()
  worker=s.split("private void handle",1)[1].split("private void pauseCapture",1)[0]
  self.assertLess(worker.index("stopPhysical(current)"),worker.index("acquireVerificationWake()"))
  self.assertIn("microphoneMeeting.isEmpty()&&(current==null||current.released())",worker)
  self.assertIn("lock.acquire(330000L)",worker)
  self.assertIn("finally{\n            if(verificationWake!=null)",worker)
  self.assertIn("verificationWake.release()",worker)
  self.assertIn('android.permission.WAKE_LOCK',(ROOT/"AndroidManifest.xml").read_text())
 def test_no_stale_resume_or_notification_visibility_relaxation(self):
  s=(SRC/"CaptureService.java").read_text()
  self.assertIn("current.visibilityLost()",s)
  self.assertIn("if(!notificationsVisible()||!notificationPosted())",s)
  self.assertIn("Code.NOTICE_LOST",s)
  self.assertIn("Code.OWN_INPUT_SILENCED||code==Code.OWN_INPUT_ABSENT",s)
  self.assertNotIn("requestAudioFocus",s)
 def test_nonterminal_saving_keeps_finish_ticket(self):
  a=(SRC/"MainActivity.java").read_text()
  self.assertIn("if(!FinishUiOutcome.SAVING.equals(outcome))finishAwaiting=false;",a)
if __name__=="__main__":unittest.main()
