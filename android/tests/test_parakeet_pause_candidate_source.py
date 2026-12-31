import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[2]
APP=ROOT/"android/app/src/main/java/com/inpersonmeetkit/app"

class ParakeetPauseCandidateSourceTest(unittest.TestCase):
    def test_inert_cut_proposal(self):
        refs=[p.name for p in APP.glob("*.java") if "ParakeetPauseCandidate" in p.read_text(encoding="utf-8")]
        self.assertEqual(["ParakeetEnergyWindowStrategy.java","ParakeetPauseCandidate.java"],sorted(refs))
        src=(APP/"ParakeetPauseCandidate.java").read_text(encoding="utf-8")
        for missing in ("android.","VoiceModelRegistry","MeetingStore","AgentTranscriptHandoff","ProductLocalHebrew","java.net"):
            self.assertNotIn(missing,src)
        self.assertIn("WINDOW-FIXED_OVERLAP,WINDOW,false",src)
        self.assertIn("OVERLAP_FRAMES+2*GUARD_FRAMES",src)
        self.assertIn("fence.check()",src)
