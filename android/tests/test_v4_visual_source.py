"""Visual source-boundary checks; actual native screenshots and touch remain mandatory."""
import unittest,xml.etree.ElementTree as ET
from pathlib import Path
R=Path(__file__).resolve().parents[1];P=R/'app/src/main/java/com/inpersonmeetkit/app';S=(P/'MainActivity.java').read_text();O=(P/'LivingCaptureOrb.java').read_text()
class VisualV4(unittest.TestCase):
 def test_only_affirmative_idle_simplifies_status(self):
  line=next(l for l in S.splitlines() if 'boolean friendlyIdle=' in l)
  for part in ('good&&rid.isEmpty()&&rd.equals("Ready")','!CaptureService.running','!CaptureService.launchPending','!CaptureService.busy','!CaptureService.inputUnconfirmed','!MeetingStore.validId(CaptureService.microphoneMeeting)','CaptureService.notificationMeeting.isEmpty()','!operation.get()','CaptureService.failure.isEmpty()','CaptureService.failureReason==CaptureDiagnostic.Code.NONE'):self.assertIn(part,line)
  self.assertIn('shownStatus=friendlyIdle?"Ready · no meeting recording":captureStatus',S)
 def test_local_badge_exact_and_disclosure_only(self):
  self.assertIn('rid.equals(observedOwner)&&!rprivacy.isEmpty()?rprivacy:"Status unknown"',S)
  self.assertIn('upload instanceof Boolean?((Boolean)upload?"Upload approved":"Local only"):"Status unknown"',S)
  self.assertIn('share.isChecked()&&uploadVerified?"Upload selected · "+verifiedOrigin',S)
  helper=S.split('private void toggleMeetingInfo()',1)[1].split('private void showUploadChoice()',1)[0]
  self.assertIn('meetingInfoDetails.setVisibility(open?View.VISIBLE:View.GONE)',helper)
  self.assertNotIn('setChecked',helper);self.assertNotIn('uploadVerified=',helper)
  self.assertIn('share.setSaveEnabled(false)',S);self.assertIn('startMeeting(View confirmedStart)',S);self.assertIn('visible=true;setupStartEligible=false;start.setEnabled(false);idlePrivacyVerified=false;headerPrivacy.setText("Checking")',S);self.assertIn('if(!active){noteEntry.setVisibility(View.GONE);if(meetingInfoDetails.getVisibility()==View.VISIBLE)toggleMeetingInfo()',S)
  ids={n.attrib['name'] for n in ET.parse(R/'app/src/main/res/values/product_ui_ids.xml').getroot()}
  self.assertTrue({'capture_upload_options','capture_privacy_badge','capture_meeting_info'}<=ids)
 def test_icons_timeline_no_media_reads(self):
  glyph=(P/'MeetingGlyph.java').read_text();self.assertNotIn('MediaRecorder',glyph);self.assertNotIn('MeetingStore',glyph)
  self.assertIn('setMinimumHeight(dp(52))',S);self.assertIn('navGlyph(captureNav,"capture",tab==0)',S)
  render=S.split('private void renderEvidence()',1)[1].split('private void openSelectedMedia(',1)[0];self.assertIn('new MeetingGlyph(r.kind',render);self.assertIn('typeGlyph.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO)',render)
  for forbidden in ('decodePhoto','MediaPlayer','FileInputStream'):self.assertNotIn(forbidden,render)
  self.assertIn('Fixed decorative starburst lobes, never audio amplitude',O)
if __name__=='__main__':unittest.main()
