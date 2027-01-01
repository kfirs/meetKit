"""Guard the unregistered exact-source lab and its narrow product adapter seam."""
from pathlib import Path
import unittest,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2]
LAB=ROOT/"experiments/selected-meeting-review-lab"
SRC=LAB/"src/com/inpersonmeetkit/app"
class SelectedMeetingReviewLabSource(unittest.TestCase):
    def test_permissionless_no_registration(self):
        m=ET.parse(LAB/"AndroidManifest.xml").getroot()
        self.assertEqual(m.get("package"),"com.meetmekit.selectedmeetingreviewlab")
        self.assertEqual([n.tag for n in m],["uses-sdk","application"])
        app=m.find("application");self.assertEqual(list(app),[])
        ns="{http://schemas.android.com/apk/res/android}"
        self.assertEqual(app.get(ns+"allowBackup"),"false")
        self.assertEqual(app.get(ns+"usesCleartextTraffic"),"false")
        product=ROOT/"android/app/src/main/java/com/inpersonmeetkit/app"
        self.assertNotIn("SelectedMeetingReviewLab",(product/"MainActivity.java").read_text())
        self.assertIn("trustedSelectedAgentFactory(){return null;}",(product/"MainActivity.java").read_text())
    def test_exact_product_source_and_route_before_factory(self):
        s=(ROOT/"android/app/src/main/java/com/inpersonmeetkit/app/MeetingAgentSelectedSession.java").read_text()
        self.assertIn("ProductHebrewExecution.openSelectedAgent",s)
        self.assertIn("ProductHebrewShareSource.Choice",s)
        self.assertIn("key.version.equals(offered.selected.version)",s)
        self.assertLess(s.index("MeetingAgentRecipientRoute.preview("),s.index("return pinHost(binding.open("))
        self.assertIn("MeetingAgentReviewSessionHost.bind(prepared,exact[0])",s)
        self.assertIn("permit.matchesRoute(r.enrollment,r.revision)",s)
        self.assertIn("return pinHost(binding.open(key,ticket,current),current,ticket)",s)
        self.assertIn("if(!ok&&host!=null)",s)
        self.assertIn("else if(!handed)",s)
        self.assertIn("prepared.closeWorker()",s)
        self.assertNotIn("AgentInsightPanel",s)
    def test_panel_no_automatic_consent_and_clears_stale(self):
        s=(SRC/"SelectedMeetingReviewLabPanel.java").read_text()
        self.assertEqual(s.count("controller.confirm(true)"),1)
        self.assertIn("confirm.setOnClickListener",s)
        self.assertIn("controller.cancelPreview()",s)
        self.assertIn("perform(lab.controller.load())",s)
        self.assertIn("if(!live())return;lab.controller.complete(done);render();",s)
        self.assertIn("lab.session.gate.observeInvalidation",s)
        self.assertIn("lab.session.retire();",s)
        self.assertIn("destination.setText(\"\");preview.setText(\"\");result.setText(\"\");",s)
        self.assertIn("if(attached&&v!=View.VISIBLE)retire()",s)
        self.assertIn("Close local review",s)
    def test_test_only_full_route_source_is_not_fake_adapter(self):
        s=(LAB/"tests/SelectedMeetingReviewLabTest.java").read_text()
        self.assertIn("lab.session.source instanceof ProductHebrewShareSource",s)
        self.assertIn("stale.opened==0",s)
        self.assertIn("pending.opened==0",s)
        self.assertIn("revoked.opened==0",s)
        self.assertIn("wrong.host.storeCloses==0&&wrong.host.transportBuilds==0",s)
        self.assertIn("cold.host.calls==0&&cold.host.returns==0",s)
        self.assertIn("c.cancelPreview()",s)
        self.assertIn("VERIFIED_AGENT_INITIATED",s)
if __name__=="__main__":unittest.main()
