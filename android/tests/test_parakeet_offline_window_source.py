from pathlib import Path
import unittest
P=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
class ParakeetScope(unittest.TestCase):
 def test_descriptor_inert(self):
  s=(P/"ParakeetModelCandidate.java").read_text()
  self.assertIn("Mode.BOUNDED_OFFLINE",s)
  self.assertIn("Output.TOKEN_STARTS_ONLY_V1",s)
  self.assertIn("Qualification.CANDIDATE",s)
  self.assertIn("ParakeetOfflineWindow.MAX_SAMPLES,1",s)
  self.assertIn('Collections.singleton("en")',s)
  for n in ("MainActivity","CaptureService","VoiceModelCatalog","ProductHebrewTrustRegistry","AndroidPinnedHebrewAsr","EnglishModelCandidate"):
   self.assertNotIn("ParakeetModelCandidate",(P/(n+".java")).read_text())
 def test_one_window_fences_and_no_native_claim(self):
  s=(P/"ParakeetOfflineWindow.java").read_text()
  self.assertIn("MAX_SECONDS=30",s)
  self.assertIn("Raw raw=engine.decode(exact,SAMPLE_RATE);fence.check();",s)
  self.assertIn("fence.check();return result;",s)
  self.assertIn("previous&&start<=w.duration()",s)
  for denied in ("java.net","System.load","Class.forName","new File"):
   self.assertNotIn(denied,s)
if __name__=="__main__":unittest.main()
