"""Source regression: identical capture poll text does not re-announce."""
import unittest
from pathlib import Path

SOURCE=(Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app/MainActivity.java").read_text()

class ProductPolishTest(unittest.TestCase):
    def test_exact_status_expression_still_live_and_diagnostic(self):
        self.assertIn('status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE)',SOURCE)
        self.assertIn('String captureStatus=(CaptureService.inputUnconfirmed?"Microphone status unconfirmed · Pause available":LivingProductState.captureStatus(rs,MeetingStore.validId(CaptureService.microphoneMeeting),good))+"\\n"+rd+(CaptureService.failure.isEmpty()?"":"\\n"+CaptureService.failure)+CaptureDiagnostic.line(CaptureService.failureReason);',SOURCE)
        self.assertIn('String shownStatus=friendlyIdle?"Ready · no meeting recording":captureStatus;boolean cleanActiveCopy=!uncertain&&(exactLive||exactPause)',SOURCE)
        self.assertIn('if(!shownStatus.contentEquals(status.getText()))status.setText(shownStatus);',SOURCE)
        self.assertIn('friendlyIdle=good&&rid.isEmpty()&&rd.equals("Ready")',SOURCE)
        self.assertIn('CaptureService.notificationMeeting.isEmpty()&&!operation.get()&&CaptureService.failure.isEmpty()',SOURCE)
        self.assertEqual(SOURCE.count('status.setText('),1)
    def test_exact_pause_label_and_safety_guard_remain(self):
        self.assertIn('String pauseLabel=microphoneActive?"Pause microphone":state.equals("paused")?"Resume recording":"Pause microphone";',SOURCE)
        self.assertIn('if(!pauseLabel.contentEquals(pause.getText()))pause.setText(pauseLabel);',SOURCE)
        self.assertIn('pause.setEnabled(microphoneActive||',SOURCE)
        self.assertEqual(SOURCE.count('pause.setText('),1)
