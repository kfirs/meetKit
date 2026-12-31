import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[2]
APP=ROOT/"android/app/src/main/java/com/inpersonmeetkit/app"

class ParakeetAdaptiveWorkerSourceTest(unittest.TestCase):
    def test_no_normal_caller_or_authority(self):
        for symbol,allowed in (("ParakeetEnergyWindowStrategy",["ParakeetEnergyWindowStrategy.java"]),
                               ("runAdaptiveDraft",["ParakeetMeetingWindows.java"])):
            refs=[p.name for p in APP.glob("*.java") if symbol in p.read_text(encoding="utf-8")]
            self.assertEqual(allowed,refs)
        for name in ("ParakeetMeetingWindows.java","ParakeetEnergyWindowStrategy.java"):
            src=(APP/name).read_text(encoding="utf-8")
            for forbidden in ("android.","VoiceModelRegistry","MeetingStore","AgentTranscriptHandoff","ProductLocalHebrew","java.net"):
                self.assertNotIn(forbidden,src)

    def test_exact_adaptive_read_ahead_and_draft(self):
        src=(APP/"ParakeetMeetingWindows.java").read_text(encoding="utf-8")
        for guard in ("read==start+retained","pcm(original,chunk,n,tmp)","retained=available-nextOffset",
                      "System.arraycopy(buffer,nextOffset,buffer,0,retained)","prevStart+prevCount-start",
                      "zero(buffer,(int)overlap)","pin.equals(expectedPcmSha256)",
                      "proposal=buffer.clone()","Arrays.fill(proposal,0f)","MAX_ADAPTIVE_WINDOWS=45",
                      "meeting_strategy_geometry","ADAPTIVE_SCHEMA","reviewOnly=!SCHEMA.equals(version)",
                      "unresolved.isEmpty()?joined:null","fence.check();return result"):
            self.assertIn(guard,src)
