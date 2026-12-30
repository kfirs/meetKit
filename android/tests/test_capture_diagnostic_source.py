import pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]/'app/src/main/java/com/inpersonmeetkit/app'
def src(s):return (ROOT/s).read_text()
class DiagnosticScope(unittest.TestCase):
 def test_immediate_private_without_bypassing_own_notice(self):
  s=src('CaptureService.java');self.assertIn('if(Build.VERSION.SDK_INT>=31)builder.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)',s);self.assertIn('Notification.VISIBILITY_PRIVATE',s);self.assertIn('Notification.CATEGORY_SERVICE',s)
  self.assertIn('SystemClock.elapsedRealtime()+1500',s);self.assertIn('if(!notificationPosted())throw new Hold(Code.NOTIFICATION_NOT_POSTED)',s);self.assertIn('if(!visiblePermit())return Code.NOTICE_UNAVAILABLE_AT_NATIVE_ADMISSION',s);self.assertIn('gesture.admit(SystemClock.elapsedRealtime())?',s)
 def test_exact_before_start_order(self):
  s=src('LegacyRecorder.java');self.assertLess(s.index('r.prepare()'),s.index('visiblePermit.check()'));self.assertLess(s.index('visiblePermit.check()'),s.index('r.start()'));self.assertLess(s.index('stopRequested||signals.faulted()',s.index('visiblePermit.check()')),s.index('r.start()'));self.assertIn('signals.awaitOwnInput',s);self.assertIn('r.getActiveRecordingConfiguration()',s)
 def test_first_reason_and_no_raw_payload(self):
  s=src('CaptureService.java');self.assertIn('failureReason=diagnostic.record(reason)',s);self.assertIn('recordFailure(classify(e,stage));interrupt',s);self.assertIn('recordFailure(g.failureCode())',s);self.assertIn('recordFailure(Code.UNKNOWN)',s);self.assertIn('CaptureDiagnostic.line(CaptureService.failureReason)',src('MainActivity.java'));self.assertNotIn('error.getMessage()',src('CaptureDiagnostic.java'));self.assertNotIn('getMessage()',src('LegacyRecorder.java'))
if __name__=='__main__':unittest.main()
