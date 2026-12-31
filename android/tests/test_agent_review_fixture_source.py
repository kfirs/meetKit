"""Source boundaries only for the unused permissionless fixture overlay."""
import pathlib
import unittest
import xml.etree.ElementTree as ET

ROOT=pathlib.Path(__file__).resolve().parent
LAB=ROOT/"fixtures"/"agentreviewlab"
JAVA=LAB/"src"/"com"/"inpersonmeetkit"/"app"
A="{http://schemas.android.com/apk/res/android}"

class AgentReviewFixtureSource(unittest.TestCase):
    def test_permissionless_single_activity(self):
        m=ET.parse(LAB/"AndroidManifest.xml").getroot()
        self.assertEqual(m.get("package"),"com.meetmekit.agentreviewlab")
        self.assertEqual([x.tag for x in m],["uses-sdk","application"])
        app=m.find("application")
        self.assertEqual(app.get(A+"allowBackup"),"false")
        self.assertEqual(app.get(A+"usesCleartextTraffic"),"false")
        self.assertEqual([x.tag for x in app],["activity"])
        self.assertEqual(app.find("activity").get(A+"name"),"com.inpersonmeetkit.app.AgentReviewFixtureActivity")
    def test_actual_handoff_preview_and_confirmation(self):
        s=(JAVA/"AgentReviewFixtureActivity.java").read_text()
        self.assertIn("controller.confirm(true)",s)
        self.assertIn("controller.cancelPreview()",s)
        self.assertIn("proof.consume(route)",s)
        self.assertIn("AgentTranscriptHandoff.send(s,c,Consent.explicit(s,c,true)",s)
        self.assertIn("AgentTranscriptHandoff.pull",s)
        self.assertIn("store.read(s,c,receipt,authority)",s)
    def test_cold_revoke_owner_scope_and_no_media(self):
        s=(JAVA/"AgentReviewFixtureActivity.java").read_text()
        for term in ("requestPermissions(","MediaRecorder","CameraManager","HttpURLConnection","Socket(","MainActivity","ProductHebrewTrustRegistry"):
            self.assertNotIn(term,s)
        self.assertIn("getIntent().getExtras()!=null",s)
        self.assertIn("epoch==expected",s)
        self.assertIn("controller.retire()",s)
        self.assertIn("store.revokeFixture()",s)
        self.assertIn("Synthetic recipient revoked · no result visible",s)
    def test_private_sqlite_actual_canonical_validation(self):
        s=(JAVA/"AgentReviewFixtureStore.java").read_text()
        for term in ("getNoBackupFilesDir()","PRAGMA synchronous=FULL","PRAGMA journal_mode=DELETE","validateReceipt(","validateResult(","canonicalBytes(","revokeFixture()"):
            self.assertIn(term,s)
        self.assertIn("id=1 AND envelope_digest IS NULL",s)
        self.assertIn("id=1 AND receipt IS NULL",s)
        self.assertIn("id=1 AND result IS NULL",s)
        self.assertIn("v.putNull(\"receipt\");v.putNull(\"result\");",s)
        self.assertIn("PACKAGE.equals(context.getPackageName())",s)
if __name__=="__main__":unittest.main()
