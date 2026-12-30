"""Source-only geometry/privacy guards, not a rendered usability claim."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
S=(R/"MainActivity.java").read_text()
class AdaptiveCapture(unittest.TestCase):
 def test_measured_safe_ring_and_no_control_shrink(self):
  self.assertIn('base=dp(160),large=dp(192)',S)
  self.assertIn('measured!=requested||capturePanel.getHeight()<=0||scroll.getHeight()<=0',S)
  self.assertIn('hero.getWidth(),scroll.getHeight(),measured,capturePanel.getBottom()+root.getPaddingBottom(),canExpand',S)
  self.assertIn('getResources().getConfiguration().fontScale<=1.15f',S)
  self.assertIn('normalFont&&noteEntry.getVisibility()!=View.VISIBLE',S)
  self.assertIn('!activeHero||!visible||!captureForeground||isDestroyed()||tab!=0',S)
  self.assertIn('pause.setMinimumHeight(dp(60));pause.setMinHeight(dp(60))',S)
  self.assertIn('uploadGap.bottomMargin=dp(8)',S)
 def test_markers_source_and_no_extra_reads(self):
  self.assertIn('if(evidence.length()<=1000)',S)
  self.assertIn('if(MeetingStore.validId(item.optString("id")))orbit.add(kind,item.optString("captured_at"))',S)
  self.assertIn('showOrbitMarkers(!uncertain&&(exactLive||exactPause)?rmarkers:Collections.emptyList(),!MeetingElapsedDisplay.UNKNOWN.equals(elapsed))',S)
  helper=S.split('private void renderOrbitBadges()',1)[1].split('private void showEvidenceChips(',1)[0]
  self.assertIn('orbFrame.getLayoutParams().width==dp(192)&&hero.getWidth()>=dp(328)',helper)
  self.assertIn('activeHero&&visible&&captureForeground&&tab==0',helper)
  self.assertIn('badge.setContentDescription(desc)',helper)
  self.assertIn('badge.setVisibility(View.GONE)',helper)
  for forbidden in ('MeetingStore','File','Bitmap','MediaPlayer','setOnClickListener'):self.assertNotIn(forbidden,helper)
if __name__=='__main__':unittest.main()
