"""Presentation-only regression guards; actual rendering/ergonomics requires emulator."""
import unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
S=(R/"MainActivity.java").read_text();O=(R/"LivingCaptureOrb.java").read_text();D=(R/"LivingRingDecoration.java").read_text()
class RingDecorativeSource(unittest.TestCase):
    def test_bounds_and_motion_authority(self):
        self.assertIn('setOrbSize(dp(active?160:88))',S)
        self.assertIn('base=dp(160),large=dp(192)',S)
        self.assertIn('LivingCaptureOrbState.willPulse(observed,active,uncertain,foreground,enabled)',O)
        self.assertIn('&&hasWindowFocus()',O)
        self.assertIn('pulse.cancel();motion=0f;invalidate()',O)
        self.assertIn('if(real){',O)
        self.assertIn('LivingRingDecoration.outerFraction(i,motion)',O)
        self.assertIn('Math.min(.452f',D)
        self.assertIn('float inner=size*.31f,outer=size*.39f',O)
        self.assertNotIn("MediaRecorder",O+D)
        self.assertNotIn("AudioRecord",O+D)
        self.assertNotIn("MeetingStore",O+D)
    def test_confirmed_count_only_and_finish_safe(self):
        self.assertIn('String chips=!uncertain&&(exactLive||exactPause)?revidence:"";showEvidenceChips(chips);',S)
        helper=S.split('private void showEvidenceChips(',1)[1].split('private void controls(',1)[0]
        self.assertIn('EvidenceChipPresentation.labels(confirmed)',helper)
        self.assertNotIn('MeetingStore',helper)
        self.assertIn('if(!active){elapsedValue.setText(MeetingElapsedDisplay.UNKNOWN);showEvidenceChips("");showOrbitMarkers(Collections.emptyList(),false);}',S)
        self.assertIn('pauseGap.setMarginEnd(dp(8))',S)
        self.assertIn('pause.setMinimumHeight(dp(60));pause.setMinHeight(dp(60))',S)
        self.assertIn('receiptInsets.setMargins(dp(12),dp(3),dp(12),dp(3))',S)
        self.assertIn('finishFeedbackView.setVisibility(message.isEmpty()||finishFeedbackHiddenForStart?View.GONE:View.VISIBLE)',S)
        self.assertIn('The decorative recording ring is not an audio-level display.',S)
if __name__=='__main__':unittest.main()
