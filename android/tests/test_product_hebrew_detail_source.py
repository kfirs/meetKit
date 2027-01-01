from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
JAVA=ROOT/'app/src/main/java/com/inpersonmeetkit/app'
def read(n):return (JAVA/(n+'.java')).read_text()

class ProductHebrewDetailSource(unittest.TestCase):
    def test_default_keeps_legacy_gate_and_agent_disabled(self):
        a=read('MainActivity')
        self.assertIn('trustedProductHebrewDetailBinding(){return ProductHebrewTrustRegistry.detail();}',a)
        self.assertIn('if(LegacyTranscriptProductCoordinator.available(this)){\n            transcriptStatus=',a)
        self.assertIn('new ProductHebrewDetailPanel(this,trustedProductHebrewDetailBinding(),normalAgentBinding)',a)
        self.assertIn('identify(send,"agent_unavailable");send.setEnabled(false)',a)
        self.assertNotIn('offerAgentSource',read('ProductHebrewDetailPanel'))
        self.assertNotIn('ProductHebrewDetail', (ROOT/'app/src/main/AndroidManifest.xml').read_text())
    def test_lifecycle_exact_scope_and_playback(self):
        a=read('MainActivity'); p=read('ProductHebrewDetailPanel'); s=read('ProductHebrewDetailSession')
        self.assertIn('captureForeground&&currentSelection(m.id,generation)&&selectedDetail==m&&selectedPanel.isShown()&&!operation.get()&&!playbackActive.get()',a)
        self.assertIn('m.recovery||m.retainedCameraSources>0',a)
        self.assertIn('retireProductHebrewDetail();if(startGesture',a)
        self.assertIn('retireSelectedAgent();retireProductHebrewDetail();',a)
        self.assertIn('retireForMedia()',a)
        self.assertIn('scope=null;offer=null;',s)
        self.assertIn('request.cancel()',s)
        self.assertIn('scope!=s){settleRetired();return;',s)
        self.assertIn('session.withCurrentDisplay',p)
    def test_explicit_worker_and_display_only(self):
        s=read('ProductHebrewDetailSession');p=read('ProductHebrewDetailPanel')
        self.assertIn('ProductHebrewExecution.run(lease.host(),r)',s)
        self.assertIn('s.generation!=r.generation',s)
        self.assertIn('exact.witness.equals(r.witnessSha)',s)
        self.assertIn('exact.pack.equals(r.packReceipt)',s)
        self.assertIn('r.canceled()||!success',s)
        self.assertIn('r.shareable||r.wholeMeetingComplete',s)
        self.assertIn('binding.publishCurrent(exact,r,result',s)
        self.assertIn('Thread.currentThread()!=caller',s)
        self.assertNotIn('java.net',s)
        self.assertNotIn('ProductHebrewExecution.run',p)
        self.assertIn('new SynchronousQueue<>()',p)
        self.assertIn('setMinHeight(dp(48))',p)
        self.assertIn('setSaveEnabled(false)',p)
        self.assertIn('setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE)',p)
    def test_localized_resource_parity_and_honest_scope(self):
        res=ROOT/'app/src/main/res'
        en={x.attrib['name']:x.text for x in ET.parse(res/'values/hebrew_detail_strings.xml').getroot()}
        he={x.attrib['name']:x.text for x in ET.parse(res/'values-b+he/hebrew_detail_strings.xml').getroot()}
        self.assertEqual(en.keys(),he.keys())
        self.assertIn('verified original saved recordings up to 15 minutes',en['he_detail_intro'])
        self.assertIn('Older, longer or recovery',en['he_detail_intro'])
        self.assertIn('Nothing is sent',en['he_detail_intro'])
        self.assertEqual(en['he_detail_section'].count('%'),2)
        self.assertEqual(he['he_detail_section'].count('%'),2)
if __name__=='__main__':unittest.main()
