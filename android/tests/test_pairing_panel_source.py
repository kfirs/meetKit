"""Shared Settings UI source must not register provider, fixture or authority."""
from pathlib import Path
import unittest, xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2]
JAVA=ROOT/"android/app/src/main/java/com/inpersonmeetkit/app"
LAB=ROOT/"experiments/pairing-ui-lab"
class PairingPanelSource(unittest.TestCase):
    def test_normal_main_disabled_binding_and_no_selected_route(self):
        source=(JAVA/"MainActivity.java").read_text()
        self.assertIn("trustedPairingSettingsBinding(){return null;}",source)
        self.assertIn("new PairingSettingsPanel(this,normalAgentBinding!=null?normalAgentBinding:trustedPairingSettingsBinding(),RECONCILE,()->{},false)",source)
        self.assertIn('identify(send,"agent_unavailable");send.setEnabled(false)',source)
        self.assertIn('detailBack.clear();if(connectionPanel!=null)connectionPanel.detach();retireSelectedAgent();super.onPause()',source)
        self.assertNotIn("PairingFixture",source)
        self.assertNotIn("ConfiguredAgentEnrollment.Client",source)
    def test_explicit_preview_and_lifecycle(self):
        panel=(JAVA/"PairingSettingsPanel.java").read_text()
        session=(JAVA/"PairingPanelSession.java").read_text()
        self.assertIn('setPositiveButton("Share exact selected transcript",(d,w)->session.accept(p))',panel)
        self.assertIn('setNegativeButton("Cancel",(d,w)->session.cancel(p))',panel)
        self.assertIn("p!=proposal||p.used",session)
        self.assertIn("p.selection!=state.review.selection||p.recipient!=binding.recipient()",session)
        self.assertIn("binding.visible(false)",session)
        self.assertIn("binding.recipient()==attachedRecipient",session)
        self.assertIn("binding.publishCurrent(attachedRecipient",session)
        self.assertIn("Thread.currentThread()==caller&&live(e)",session)
        self.assertIn("p.used=true;proposal=null;if(binding!=null)detach();return;",session)
        self.assertIn("if(inFlight){show(waiting());return;}",session)
        self.assertIn("binding.send(permit,selected,consent)",session)
    def test_settings_only_composition_does_not_read_or_share_selected_content(self):
        session=(JAVA/"PairingPanelSession.java").read_text()
        panel=(JAVA/"PairingSettingsPanel.java").read_text()
        self.assertIn("owner::runOnUiThread,this::render,selectedReviewEnabled",panel)
        self.assertIn("if(selectedReviewEnabled&&p.connectedLastVerified)",session)
        for guard in ("Proposal preview(){\n        if(!selectedReviewEnabled)return null;",
                      "void accept(Proposal p){\n        if(!selectedReviewEnabled)return;",
                      "void pull(){if(!selectedReviewEnabled)return;",
                      "else if(selected!=null){\n                    if(!selectedReviewEnabled)throw new IOException();"):
            self.assertIn(guard,session)
        self.assertIn("this(binding,worker,publish,listener,true)",session)
        self.assertIn("this(owner,binding,worker,onPresentationChanged,true)",panel)
    def test_fixture_isolated_manifest(self):
        root=ET.parse(LAB/"AndroidManifest.xml").getroot()
        self.assertEqual(root.get("package"),"com.inpersonmeetkit.app.pairinglab")
        self.assertEqual([],root.findall("uses-permission"))
        app=root.find("application");ns="{http://schemas.android.com/apk/res/android}"
        self.assertEqual(app.get(ns+"allowBackup"),"false")
        self.assertEqual(app.get(ns+"usesCleartextTraffic"),"false")
        self.assertEqual([x.tag for x in app],["activity"])
        self.assertNotIn("PairingFixtureActivity",(ROOT/"android/app/src/main/AndroidManifest.xml").read_text())
        for f in JAVA.glob("*.java"):self.assertNotIn("class PairingFixture",f.read_text())
        binding=(LAB/"src/com/inpersonmeetkit/app/PairingFixtureBinding.java").read_text()
        self.assertIn("this::wire",binding)
        self.assertIn("new ConfiguredAgentTransport(client.pairing",binding)
        self.assertNotIn("openConnection(",binding)
        self.assertIn("Synthetic fixture reviewer (not a live agent)",binding)
    def test_fixture_actor_drain_and_worker_init(self):
        a=(LAB/"src/com/inpersonmeetkit/app/PairingFixtureActivity.java").read_text()
        g=(LAB/"src/com/inpersonmeetkit/app/FixtureActorGate.java").read_text()
        self.assertIn("new ArrayBlockingQueue<Runnable>(4)",a)
        self.assertIn("WORKER.execute(()->{\n            PairingFixtureBinding candidate",a)
        self.assertIn("actorGate.complete(ticket); // drain even if stale",a)
        self.assertIn("actorGate.ready()&&fixture!=null&&fixture.current()",a)
        self.assertIn("if(t==null||pending!=t)return Completion.UNKNOWN",g)
        self.assertIn("pending=null;return active?Completion.CURRENT:Completion.RETIRED",g)
        self.assertIn("actorGate.current(ticket)||!target.current()",a)
        self.assertIn("new PairingSettingsPanel(this,fixture,WORKER,this::refreshActorButtons)",a)
        self.assertIn("target.acceptAsFixtureAgent(admitted)",a)
        self.assertIn("onPresentationChanged.run()",(JAVA/"PairingSettingsPanel.java").read_text())
if __name__=="__main__":unittest.main()
