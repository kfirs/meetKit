from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]/'app/src/main/java/com/inpersonmeetkit/app'
def source(name): return (ROOT/name).read_text()
class EventRefreshSourceTests(unittest.TestCase):
    def test_confirmed_idle_only_stops_periodic_metadata(self):
        s=source('MainActivity.java')
        self.assertIn('if(visible&&pollForSafety)handler.postDelayed(tick,800)',s)
        self.assertIn('pollForSafety=changes==null||changes.retired()||!friendlyIdle||!ready||(!finishRequestId.isEmpty()&&!finishTerminal)',s)
        self.assertIn('if(!refreshGate.reading())refreshGate.invalidate()',s)
        self.assertIn('shownEpoch!=LocalChanges.BUS.epoch()',s)
        self.assertIn('LocalAudioProcessingGate.cancelBeforeCapture()',s)
        start=s.split('private void startMeeting(View confirmedStart)',1)[1].split('private void saveConfig()',1)[0]
        self.assertIn('confirmedStart!=start||!visible||!captureForeground||tab!=0||!start.isEnabled()||!start.isShown()',start)
        order=[start.index(x) for x in ('confirmedStart!=start','LocalAudioProcessingGate.cancelBeforeCapture()','shownEpoch!=LocalChanges.BUS.epoch()','cancelHistoryRead()','MeetingStartSetup.normalizedTitle','requestPermissions(','new LegacyStartGesture.Tap','MeetingStore.create')]
        self.assertEqual(order,sorted(set(order)))
        self.assertIn('Agree & start meeting',s)
        self.assertIn('Tap only if everyone agrees to recording and photos.',s)
        self.assertIn('put("consent",true)',source('MeetingStore.java'))
        self.assertIn('m.optBoolean("consent")',source('CaptureService.java'))
        self.assertNotIn('consent.setChecked',s)
        self.assertNotIn('meetingTitleDraft',s)
        self.assertIn('shownEpoch=-1;pollForSafety=true;setupStartEligible=false;start.setEnabled(false)',s)
        self.assertIn('start.setEnabled(setupStartEligible&&valid&&visible&&captureForeground&&shownEpoch==LocalChanges.BUS.epoch())',s)
        self.assertIn('checkSelfPermission(Manifest.permission.RECORD_AUDIO)',s)
    def test_ticket_lifecycle_and_authoritative_owner(self):
        s=source('MainActivity.java')
        self.assertIn('refreshGate.start()',s);self.assertIn('refreshGate.stop()',s)
        self.assertIn('changes.close();changes=null',s)
        self.assertIn('requestedEpoch!=LocalChanges.BUS.epoch()',s)
        self.assertLess(s.index('refreshGate.complete(ticket,true)'),s.index('activeId=rid'))
        self.assertIn('operation.set(false);LocalChanges.capture()',s)
        self.assertIn('registerOnSharedPreferenceChangeListener(authPrefs)',s)
        self.assertIn('unregisterOnSharedPreferenceChangeListener(authPrefs)',s)
        self.assertIn('MeetingStore.active(this)',s)
    def test_durable_publishers_and_safety_watch(self):
        m=source('MeetingStore.java');o=source('CaptureOwnership.java');c=source('CaptureService.java')
        self.assertIn('finally{LocalChanges.journal();}',m)
        self.assertIn('setLegacyPreference(Context c,String id)',m)
        self.assertIn('finally{LocalChanges.capture();}',o)
        for fn in ['recordFailure(', 'resetDiagnostic(', 'preDispatchFailure(', 'setFailure(', 'onStartCommand(', 'handle(', 'begin(', 'stopPhysical(', 'interrupt(', 'onDestroy()']:
            self.assertIn(fn,c)
        self.assertGreaterEqual(c.count('finally{LocalChanges.capture();}'),11)
        self.assertIn('main.postDelayed(this,500)',c)
        self.assertIn('safety.post(()->stopPhysical(current))',c)
    def test_history_projection_bounded_cancelled_and_not_used_for_upload(self):
        s=source('MainActivity.java');m=source('MeetingStore.java');u=source('UploadJob.java')
        self.assertIn('new ArrayBlockingQueue<Runnable>(1)',s)
        self.assertIn('MeetingStore.finishedHistory(app,LivingProductState.HISTORY_CAP,()->!canceled.get())',s)
        self.assertIn('historyWork!=canceled',s);self.assertIn('historyEpoch!=LocalChanges.BUS.epoch()',s)
        self.assertIn('if(!current.getAsBoolean())throw new InterruptedIOException',m)
        self.assertIn('MeetingStore.list(c)',u)
if __name__=='__main__':unittest.main()
