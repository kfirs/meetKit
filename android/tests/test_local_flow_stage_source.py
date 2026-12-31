"""No production activation, test-only bridge or manifest mutation."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'app/src/main/java/com/inpersonmeetkit/app'
class Scope(unittest.TestCase):
 def test_disabled_normal_and_exact_package(self):
  s=(SRC/'LocalFlowQualification.java').read_text()
  self.assertIn('debuggable&&"com.inpersonmeetkit.app.journeytest".equals(packageName)',s)
  self.assertIn('LegacyAudioSealPlatform.qualified(context)',(SRC/'LegacyTranscriptProductCoordinator.java').read_text())
  self.assertNotIn('com.inpersonmeetkit.app.journeytest',(ROOT/'app/src/main/AndroidManifest.xml').read_text())
 def test_no_fixture_or_production_registration(self):
  self.assertFalse((SRC/'DebugJourneyAgentBinding.java').exists())
  self.assertFalse((SRC/'AndroidSelectedTranscriptExclusiveWrite.java').exists())
  m=(SRC/'MainActivity.java').read_text()
  self.assertIn('content://com.inpersonmeetkit.app.photos/',m)
  self.assertIn('Button send=button("Send to agent",()->{});identify(send,"agent_unavailable");send.setEnabled(false);',m)
  self.assertNotIn('ConfiguredAgentTransport',m)
  self.assertNotIn('journeytest.photos',m)
 def test_caller_deadline_and_no_redirect(self):
  s=(SRC/'ConfiguredAgentTransport.java').read_text();b=(SRC/'BoundedAgentCall.java').read_text()
  self.assertIn('TOTAL_EXCHANGE_MILLIS=30000',s);self.assertIn('BoundedAgentCall.execute(dispatch',s)
  self.assertIn('connection.setInstanceFollowRedirects(false)',s)
  self.assertIn('cancellation.register(connection::disconnect)',s)
  self.assertIn('new SynchronousQueue<>(),',b);self.assertIn('fence.revoke();cancellation.cancel();future.cancel(true)',b)
 def test_only_witness_finish(self):
  s=(SRC/'MeetingStore.java').read_text()
  self.assertIn('LegacyAudioProvenance.publishFromNormalFinish(c,j,completion)',s)
  self.assertIn('j.remove(LegacyAudioCompletionWriter.FIELD);j.put("state","interrupted")',s)
  self.assertNotIn('publishFromNormalFinish',(SRC/'LegacyTranscriptProductCoordinator.java').read_text())
if __name__=='__main__':unittest.main()
