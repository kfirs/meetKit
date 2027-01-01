import unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
def read(n):return (P/(n+".java")).read_text()
class ProductShareSource(unittest.TestCase):
    def test_default_disabled_and_exact_product_cold_read(self):
        p=read("ProductHebrewExecution");self.assertIn("openSelectedRead",p);self.assertIn("choice.bind(r)",p)
        self.assertIn("LegacyTranscriptWorkerSpike.reopen(exact,permit,pinned,source,sidecar)",p)
        self.assertIn("Arrays.equals(packet.bytes(),exactWitness(h,r,c).bytes())",p)
        self.assertIn("handoff==null||handoff.source==null",p)
        self.assertIn("trustedProductHebrewDetailBinding(){return ProductHebrewTrustRegistry.detail();}",read("MainActivity"))
        # Trust R2 default-null registry replaces the direct-null detail hook.
        # All shipped entry paths must refuse a missing approved release pin.
        registry=read("ProductHebrewTrustRegistry")
        self.assertEqual(registry.count("private static ProductHebrewTrustIssuance.Pins qualifiedBuildPins(){return null;}"),1)
        self.assertIn("static void restoreExisting(Context c){\n        ProductHebrewTrustIssuance.Pins pins=qualifiedBuildPins();if(pins==null)return;",registry)
        self.assertIn("static ProductHebrewSetupPanel.Factory setup(Context c){\n        ProductHebrewTrustIssuance.Pins pins=qualifiedBuildPins();if(pins==null)return null;",registry)
        self.assertIn("static ProductLocalCaptureProof.Provider capture(){\n        if(qualifiedBuildPins()==null)return null;",registry)
        self.assertIn("static ProductHebrewDetailSession.Binding detail(){\n        if(qualifiedBuildPins()==null)return null;",registry)
        self.assertNotIn("new ProductHebrewTrustIssuance.Pins",registry)
        self.assertIn("productLocalProofProvider(){return ProductHebrewTrustRegistry.capture();}",read("CaptureService"))
        self.assertIn("new ProductHebrewDetailPanel(this,trustedProductHebrewDetailBinding(),normalAgentBinding)",read("MainActivity"))
        self.assertIn("trustedSelectedAgentFactory(){return null;}",read("MainActivity"))
        self.assertIn("this(owner,binding,null)",read("ProductHebrewDetailPanel"))
    def test_exact_product_only_scope_and_selected_owner(self):
        p=read("SelectedTranscriptProjection")
        for literal in ("meetmekit.product.selected-transcript-source.v1","state.identity.authorityEpoch","state.pack.receiptSha","witness.witnessSha","resultDigest(r)","Collections.singletonList(segment)","MAX_UTF8"):self.assertIn(literal,p)
        self.assertIn("state.identity.owner.equals(recipient.owner)",read("ProductHebrewShareSource"))
        self.assertIn("same(c,permit.slot().connection)&&source.recipientCurrent(c)",read("SelectedAgentDetailSession"))
    def test_explicit_section_and_same_consent_panel(self):
        p=read("ProductHebrewDetailPanel");self.assertIn("session.beginShare(page,agentBinding)",p)
        self.assertIn("display.wholeShareHeld?R.string.he_detail_share_full_held",p)
        self.assertIn("session.agentAvailable(agentBinding)",p)
        i=read("AgentInsightPanel");self.assertIn("forSelectedSession",i)
        self.assertIn('setPositiveButton("Share transcript"',i);self.assertIn("AgentTranscriptHandoff.Consent.explicit",i)
    def test_no_new_network_or_agent_scope(self):
        for name in ("ProductHebrewShareSource","ProductHebrewExecution","SelectedTranscriptProjection"):
            self.assertNotIn("java.net",read(name))
        self.assertIn("source.projection()",read("SelectedAgentDetailSession"))
        self.assertIn("choice.retire();request.cancel()",read("ProductHebrewShareSource"))
if __name__=="__main__": unittest.main()
