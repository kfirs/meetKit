from pathlib import Path
import unittest
P=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
class EnglishScope(unittest.TestCase):
 def test_unqualified_and_manual(self):
  c=(P/"EnglishModelCandidate.java").read_text()
  self.assertIn('static boolean productAvailable(){return false;}',c)
  self.assertIn('LANGUAGE.equals(selected)',c)
  self.assertIn('local-model-pack-en-v1',c)
  self.assertIn('gate.check();int n=input.read(buffer);gate.check()',c)
  self.assertNotIn('java.net',c);self.assertNotIn('FileOutputStream',c)
  d=(P/"OfflineProcessingOptions.java").read_text()
  self.assertIn('put("state","unqualified_model").put("start_available",false)',d)
  self.assertIn('candidate_model_revision',d)
  self.assertIn('require("he".equals(selected),"language_unqualified")',d)
 def test_no_normal_binding(self):
  for n in ('MainActivity','CaptureService','ProductHebrewTrustRegistry','AndroidPinnedHebrewAsr','ProductLocalHebrewBindings','LocalHebrewModelPack','LocalTranscriptLab','ProductHebrewExecution'):
   self.assertNotIn('EnglishModelCandidate',(P/(n+".java")).read_text())
if __name__=='__main__':unittest.main()
