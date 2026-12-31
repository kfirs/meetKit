"""Ordinary source boundary checks. Actual Android recreation remains a runtime gate."""
import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
S=(ROOT/"MainActivity.java").read_text()
D=(ROOT/"QuickNoteDraft.java").read_text()

class QuickNoteRotationSourceTest(unittest.TestCase):
    def test_configuration_only_no_process_or_disk_restore(self):
        self.assertIn("QuickNoteDraft.restore(getLastNonConfigurationInstance())",S)
        self.assertIn("onRetainNonConfigurationInstance(){return isChangingConfigurations()&&!finishAwaiting?quickNote.retain(liveNoteScope()):null;}",S)
        bundle=S.split("onSaveInstanceState(Bundle b)",1)[1].split("private final Runnable",1)[0]
        for forbidden in ("quickNote","note.getText","noteDraft","Retained"):
            self.assertNotIn(forbidden,bundle)
        self.assertIn('field("Quick note",false);note.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO)',S)
        self.assertIn("v.setSaveEnabled(false)",S)
        for forbidden in ("android.", "java.io", "SharedPreferences", "Serializable", "Parcelable", "Bundle", "static String text"):
            self.assertNotIn(forbidden,D)

    def test_fresh_exact_generation_before_restore_or_save(self):
        self.assertIn('JSONObject openAudio=m.optJSONObject("open_segment");audioGeneration=openAudio==null?"":openAudio.optString("id")',S)
        self.assertIn("activeAudioGeneration=rgen",S)
        self.assertIn("scope.generation.equals(activeAudioGeneration)",S)
        self.assertIn("shownEpoch>=0&&shownEpoch==LocalChanges.BUS.epoch()",S)
        self.assertIn("boolean noteReady=capture&&freshNoteScope()!=null",S)
        self.assertIn("addNote.setEnabled(false);saveNote.setEnabled(false);discardNote.setEnabled(false);note.setEnabled(false)",S)
        observe=S.split("private void observeQuickNote",1)[1].split("private void openNoteDraft",1)[0]
        self.assertIn("if(!good||shownEpoch!=LocalChanges.BUS.epoch())",observe)
        self.assertIn("quickNote.observe(exact,true)",observe)
        self.assertIn("!canOpenNote(current)||!quickNote.shown(current)",observe)
        self.assertIn("quickNote.takeRestoredReveal(current)",observe)
        self.assertNotIn("requestFocus",observe)
        self.assertNotIn("MeetingStore.add",observe)
        self.assertIn("onPause(){captureForeground=false;cameraForegroundEpoch++;captureOrb.stop();if(pendingStartTap!=null)pendingStartTap.revoke();quickNote.suspend();hideNoteDraftView()",S)
        self.assertIn("onDestroy(){detailBack.clear();quickNote.clear();hideNoteDraftView()",S)

    def test_explicit_save_and_unknown_commit_no_replay(self):
        save=S.split("private void submitQuickNote()",1)[1].split("private void showFinishFeedback",1)[0]
        self.assertIn("operation.compareAndSet(false,true)",save)
        self.assertIn("quickNote.beginSave(owner,submitted)",save)
        self.assertIn("ticket.settle(saved)",save)
        self.assertIn("synchronized(MeetingStore.class)",save)
        self.assertIn("owner.meeting.equals(MeetingStore.active(app))",save)
        self.assertIn('!"recording".equals(m.optString("state"))',save)
        self.assertIn('!owner.generation.equals(segment.optString("id"))',save)
        self.assertIn("!owner.same(liveNoteScope())||CaptureService.busy||CaptureService.launchPending",save)
        self.assertEqual(save.count('MeetingStore.addText(app,owner.meeting,"note",value)'),1)
        ticket=D.split("static final class SaveTicket",1)[1].split("static final class Retained",1)[0]
        self.assertNotIn("String text",ticket)
        self.assertIn('new Retained(scope,save==null?text:"",save==null&&open,save)',D)
        self.assertIn('text="";open=false;noticeShown=false;return save;',D)
        self.assertIn('setPositiveButton("Start blank note"',S)
        self.assertIn("quickNote.acknowledgeUnknownAndOpenBlank(owner)",S)
        self.assertIn("discardQuickNote();\n        if(!CaptureService.running)",S)

if __name__=="__main__":unittest.main()
