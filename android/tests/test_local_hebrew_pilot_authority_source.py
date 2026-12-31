from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]/"app/src/main"
P=ROOT/"java/com/inpersonmeetkit/app"
class Scope(unittest.TestCase):
    def test_pure_no_product_registration(self):
        s=(P/"LocalHebrewPilotAuthorization.java").read_text()
        for word in ("import android.","java.net.","java.nio.file.","FileInputStream","ConfiguredAgentTransport","AgentTranscriptHandoff","HttpURLConnection"):
            self.assertNotIn(word,s)
        for name in ("MainActivity","CaptureService","LegacyAudioSealPlatform","LegacyTranscriptProductCoordinator","LocalFlowQualification"):
            self.assertNotIn("LocalHebrewPilotAuthorization",(P/(name+".java")).read_text())
        self.assertNotIn("LocalHebrewPilotAuthorization",(ROOT/"AndroidManifest.xml").read_text())
    def test_exact_test_gate_not_broadened(self):
        s=(P/"LocalFlowQualification.java").read_text()
        self.assertIn('debuggable&&"com.inpersonmeetkit.app.journeytest".equals(packageName)',s)
        p=(P/"LocalHebrewPilotAuthorization.java").read_text()
        self.assertIn('!packageName.endsWith(".journeytest")',p)
        self.assertIn('g.source==Source.LOCAL_OWNER_UI',p)
        self.assertLess(p.index("authority.retire(previous)"),p.index("next(Phase.REVOKED,null,null);",p.index("authority.retire(previous)")))
if __name__=="__main__":unittest.main()
