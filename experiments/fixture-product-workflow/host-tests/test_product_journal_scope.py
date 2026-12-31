import pathlib, hashlib, json, unittest, xml.etree.ElementTree as ET
R=pathlib.Path(__file__).resolve().parents[1]
D=R/'src/com/inpersonmeetkit/app'
class Scope(unittest.TestCase):
 def test_permissionless_distinct_package(self):
  r=ET.parse(R/'AndroidManifest.xml').getroot()
  self.assertEqual(r.get('package'),'com.inpersonmeetkit.fixtureproductjourneylab')
  self.assertEqual(len(r.findall('uses-permission')),0)
  a=r.find('application')
  self.assertEqual(len(a.findall('activity')),1)
  self.assertFalse(a.findall('service') or a.findall('provider') or a.findall('receiver'))
 def test_real_journal_no_provenance_bypass(self):
  s=(D/'FixtureProductJournal.java').read_text()
  for name in ('CaptureOwnership.provision','MeetingStore.create','MeetingStore.openSegment','MeetingStore.closeSegment','MeetingStore.beginFinishing','MeetingStore.finish(c,meeting)','MeetingStore.load','V7SyntheticFixture.exactFile'):
   self.assertIn(name,s)
  for forbidden in ('LegacyAudioProvenance.publish','atNormalFinish(','audio_completion_v1",','new LegacyRecorder(','MediaRecorder('):
   self.assertNotIn(forbidden,s)
  self.assertIn('!m.has("audio_completion_v1")',s)
 def test_bound_result_and_cold_recheck(self):
  s=(D/'FixtureJourneySelection.java').read_text()
  self.assertIn('journal.binding',s);self.assertIn('new AgentTranscriptHandoff.Selection(journal.meeting,',s)
  self.assertIn('journal.same(other.journal)',s)
  a=(D/'SyntheticJourneyActivity.java').read_text()
  self.assertIn('FixtureProductJournal.createAndFinish(this)',a)
  self.assertIn('before.same(FixtureProductJournal.current(this))',a)
  self.assertIn('LegacyTranscriptWorkerSpike.run(',a)
  self.assertIn('LegacyTranscriptWorkerSpike.reopen(',a)
  self.assertIn('AgentTranscriptHandoff.Consent.explicit(',a)
  self.assertIn('AndroidFixtureSqliteStore',a)
 def test_exact_aac_fixture(self):
  self.assertEqual(hashlib.sha256((R/'assets/aac/short.m4a').read_bytes()).hexdigest(),'97243abbb19ea7ea29a044575aecde12347133a47c66e1f21bc61c86151177f7')
 def test_build_exact_product_source_no_overlay_mutation(self):
  pins=json.loads((R/'product-java-pins.json').read_text())
  self.assertEqual(len(pins),88)
  self.assertIn('MeetingStore.java',pins)
  s=(R/'build-x86.sh').read_text()
  self.assertIn('assert hashlib' if False else 'hashlib.sha256(p.read_bytes()).hexdigest()==hash',s)
  self.assertIn('shutil.copyfile(p,out/name)',s)
if __name__=='__main__':unittest.main()
