from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
MAIN=ROOT/'app/src/main/java/com/inpersonmeetkit/app'
HOST=ROOT/'tests/host/LocalHebrewPilotFileAuthority.java'
class DurableFixtureScope(unittest.TestCase):
    def test_host_only_and_additive_decoder(self):
        self.assertFalse((MAIN/'LocalHebrewPilotFileAuthority.java').exists())
        for name in ('MainActivity.java','CaptureService.java','LegacyAudioSealPlatform.java','LegacyTranscriptProductCoordinator.java','LocalFlowQualification.java'):
            self.assertNotIn('LocalHebrewPilotFileAuthority',(MAIN/name).read_text())
        self.assertIn('decodeJournalMetadata(long revision,Phase phase,Identity identity,Pack pack)',(MAIN/'LocalHebrewPilotAuthorization.java').read_text())
        self.assertIn('valid(s);return s;', (MAIN/'LocalHebrewPilotAuthorization.java').read_text())
        self.assertNotIn('java.lang.reflect',HOST.read_text())
        self.assertNotIn('java.net',HOST.read_text())
    def test_atomic_consume_and_durable_marker(self):
        s=HOST.read_text()
        consume=s.split('boolean consume(Gesture',1)[1].split('public void retire(',1)[0]
        self.assertIn('new Event(gesture.nonce,gesture.action,gesture.meeting,expected.authorityEpoch,revision)',consume)
        self.assertIn('gesture.action==Action.DISCONNECT_LOCAL?Math.max(d.retired,expected.authorityEpoch)',consume)
        self.assertIn('closed,false,d.state,events)',consume)
        self.assertLess(s.index('create(marker);write(marker'),s.index('Files.move(temporary,metadata,StandardCopyOption.ATOMIC_MOVE'))
        self.assertIn('syncDir(root);fault.at(Point.MARKER_CLEARED)',s)
        self.assertIn('begin.capture(w.original)',s)
if __name__=='__main__':unittest.main()
