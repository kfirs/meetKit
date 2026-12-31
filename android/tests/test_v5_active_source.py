"""Source guard for V5 actual active layout; observed native geometry remains an emulator gate."""
import unittest,xml.etree.ElementTree as ET
from pathlib import Path
R=Path(__file__).resolve().parents[1];P=R/'app/src/main/java/com/inpersonmeetkit/app';S=(P/'MainActivity.java').read_text()
class ActiveV5(unittest.TestCase):
 def test_real_actions_above_footer_and_ring(self):
  self.assertIn('int size=dp(active?160:88)',S)
  self.assertIn('heroHeading.setVisibility(active?View.GONE:View.VISIBLE)',S)
  for label,glyph,click in [('Take photo','photo','this::camera'),('Add note','note','this::openNoteDraft'),('Mark important moment','highlight','()->add("highlight","Important moment")')]:
   self.assertIn('momentAction("'+label+'","'+glyph+'",'+click+')',S)
  self.assertIn('b.setMinimumHeight(dp(64))',S)
  self.assertIn('photo.setEnabled(capture);mark.setEnabled(capture);boolean noteReady=capture',S)
  self.assertIn('shell.addView(captureFooter,new LinearLayout.LayoutParams(-1,-2))',S)
  self.assertIn('pause.setMinimumHeight(dp(60))',S)
  self.assertIn('captureOrb.stop();command("pause",actualMic)',S)
  ids={n.attrib['name'] for n in ET.parse(R/'app/src/main/res/values/product_ui_ids.xml').getroot()};self.assertIn('capture_add_note',ids)
 def test_draft_open_explicit_no_automatic_write_and_exact_owner(self):
  self.assertIn('noteEntry.setVisibility(View.GONE)',S);self.assertIn('noteEntry.setVisibility(View.VISIBLE)',S)
  draft=S.split('private static QuickNoteDraft.Scope liveNoteScope()',1)[1].split('private void subtle(',1)[0]
  self.assertIn('owner.equals(CaptureService.microphoneMeeting)',draft)
  self.assertIn('scope.meeting.equals(activeId)&&scope.generation.equals(activeAudioGeneration)',draft)
  self.assertIn('shownEpoch==LocalChanges.BUS.epoch()',draft)
  self.assertIn('owner.same(current)&&addNote.isEnabled()&&!operation.get()',draft)
  self.assertNotIn('MeetingStore.add',draft);self.assertNotIn('submitQuickNote()',draft)
  self.assertIn('button("Discard draft",this::discardQuickNote)',S)
  self.assertIn('button("Save note",this::submitQuickNote)',S)
  self.assertIn('quickNote.canSubmit(owner,submitted)||!operation.compareAndSet(false,true)',S)
  self.assertIn('final QuickNoteDraft.SaveTicket ticket=quickNote.beginSave(owner,submitted)',S)
  self.assertIn('synchronized(MeetingStore.class)',S)
  self.assertIn('owner.generation.equals(segment.optString("id"))',S)
  self.assertIn('MeetingStore.addText(app,owner.meeting,"note",value)',S)
  self.assertIn('getCurrentFocus()==note&&note.getWindowToken()!=null',S)
  self.assertIn('quickNote.scope()==null&&noteEntry.getVisibility()==View.GONE)scroll.scrollTo(0,0)',S)
  # Actual layout/rotation and save interruption remain device qualification gates.
 def test_no_hidden_warning_in_compact_active_copy(self):
  self.assertIn('boolean cleanActiveCopy=!uncertain&&(exactLive||exactPause)&&captureStatus.startsWith',S)
  self.assertIn('captureStatus.split("\\n",-1).length==2',S)
  self.assertIn('String shownStatus=friendlyIdle?"Ready · no meeting recording":captureStatus',S)
  self.assertIn('CaptureService.failureReason!=CaptureDiagnostic.Code.NONE',S)
if __name__=='__main__':unittest.main()
