"""Static structure checks complement host doubles, not Android runtime proof."""
import pathlib,re,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
def source(name):return (ROOT/name).read_text()
class ProductSafetySource(unittest.TestCase):
    def test_own_config_and_stop_before_release(self):
        r=source("LegacyRecorder.java")
        self.assertLess(r.index("registerAudioRecordingCallback(signals.executor(),callback)"),r.index("r.start()"))
        self.assertIn("r.getActiveRecordingConfiguration()",r)
        self.assertIn("configs.get(0)",r)
        self.assertIn("own.isClientSilenced()",r)
        self.assertLess(r.index("visiblePermit.check()"),r.index("r.start()"))
        s=source("CaptureService.java");self.assertIn("getActiveNotifications()",s);self.assertIn("current.visibilityLost()",s)
        self.assertNotIn("getActiveRecordingConfigurations()",r)
        f=source("LegacyStopFence.java")
        self.assertLess(f.index("port.stop()"),f.index("port.detach()"));self.assertLess(f.index("port.detach()"),f.index("port.release()"))
    def test_safety_generation_before_store(self):
        s=source("CaptureService.java")
        self.assertIn("current.generation.equals(requestedGeneration)){current.requestStop();safety.post",s)
        block=s.split("private void handle(",1)[1].split("private void pauseCapture",1)[0]
        self.assertLess(block.index("stopPhysical(current)"),block.index("MeetingStore.active(this)"))
        self.assertIn("current.generation.equals(requestedGeneration)",block)
        pause=s.split("private void pauseCapture(",1)[1].split("private void begin(",1)[0]
        self.assertLess(pause.index("stopPhysical(current)"),pause.index("MeetingStore.state"))
    def test_notification_no_start_or_resume_and_exact_finish(self):
        s=source("CaptureService.java");notification=s.split("private Notification notification(",1)[1].split("private void notice(",1)[0]
        self.assertIn('control(owner,generation,"pause"',notification)
        self.assertIn('control(owner,generation,"finish"',notification)
        self.assertNotIn('control(owner,generation,"start"',notification)
        self.assertNotIn('control(owner,generation,"resume"',notification)
        self.assertIn('.putExtra("generation",generation)',notification)
        self.assertIn('START_NOT_STICKY',s)
    def test_release_and_actual_media_validation_before_commit(self):
        s=source("CaptureService.java");end=s.split("private void end(",1)[1].split("private boolean release(",1)[0]
        self.assertLess(end.index("stopPhysical(current)"),end.index("drainedClean()"))
        self.assertLess(end.index("drainedClean()"),end.index("LegacyAacValidator.validate(file)"))
        self.assertLess(end.index("LegacyAacValidator.validate(file)"),end.index("MeetingStore.closeSegment"))
        self.assertNotIn("AudioManager.requestAudioFocus",s)
    def test_process_retains_unknown_and_recreated_service_only_stops(self):
        s=source("CaptureService.java")
        self.assertIn("static final LegacyProcessFence<LegacyRecorder> PROCESS",s)
        self.assertIn("if(retained!=null){if(!PROCESS.adopt(retained,this))",s)
        recovery=s.split("if(recoveryOnly){",1)[1].split("LegacyStartGesture gesture=null;",1)[0]
        self.assertIn("stopPhysical(retained)",recovery);self.assertNotIn("begin(",recovery)
        destroy=s.split("@Override public void onDestroy()",1)[1]
        self.assertIn("if(retained!=null){PROCESS.poison(retained,this);running=true;inputUnconfirmed=true",destroy)
        self.assertIn("if(!current.released()){PROCESS.poison(current,this);return false;}",s)
    def test_exact_fresh_gesture_before_native_start_and_fault_publication(self):
        s=source("CaptureService.java");a=source("MainActivity.java");r=source("LegacyRecorder.java")
        self.assertIn("gesture=takeGesture(id,action,requestedGeneration)",s)
        self.assertIn("gesture.fresh(SystemClock.elapsedRealtime())",s)
        self.assertIn("segment=gesture.generation",s)
        self.assertIn("gesture.admit(SystemClock.elapsedRealtime())",s)
        self.assertIn("!current.inputConfirmed()",s)
        self.assertLess(a.index("new LegacyStartGesture.Tap(SystemClock.elapsedRealtime())"),a.index("MeetingStore.create(this,meetingTitle"))
        self.assertIn("!originalTap.fresh(SystemClock.elapsedRealtime())",a)
        self.assertIn("PROCESS.ownedBy(current,this)",s)
        self.assertIn("if(recoveryOnly){LegacyRecorder retained=recorder;retained.requestStop()",s)
        self.assertIn("onPause(){captureForeground=false;cameraForegroundEpoch++;captureOrb.stop();if(pendingStartTap!=null)pendingStartTap.revoke()",a)
        self.assertIn("if(admission!=Code.NONE)throw new Hold(admission)",r)
        self.assertIn("if(stopRequested||signals.faulted())throw new Hold",r)
    def test_no_permission_or_capture_surface_expansion(self):
        s=source("MainActivity.java");r=source("LegacyRecorder.java")
        self.assertIn('start.setText("Agree & start meeting")',s);self.assertIn('start.setOnClickListener(this::startMeeting)',s)
        self.assertIn('if(confirmedStart!=start||!visible||!captureForeground||tab!=0||!start.isEnabled()||!start.isShown())return;',s);self.assertIn('Build.VERSION.SDK_INT<29',s)
        self.assertIn('m.optBoolean("consent")',source("CaptureService.java"))
        self.assertIn('put("consent",true)',source("MeetingStore.java"))
        self.assertIn('setAudioChannels(1)',r);self.assertIn('setAudioSamplingRate(44100)',r)
        self.assertNotIn('TelephonyManager',r);self.assertNotIn('READ_PHONE_STATE',r)
if __name__=='__main__':unittest.main()
