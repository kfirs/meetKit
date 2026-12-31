import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[2]
APP=ROOT/"android/app/src/main/java/com/inpersonmeetkit/app"

class ParakeetMeetingWindowsSourceTest(unittest.TestCase):
    def test_only_inert_consumer(self):
        references=[p.name for p in APP.glob("*.java") if "ParakeetMeetingWindows" in p.read_text(encoding="utf-8")]
        self.assertEqual(["ParakeetEnergyWindowStrategy.java","ParakeetMeetingWindows.java"],sorted(references))
        source=(APP/"ParakeetMeetingWindows.java").read_text(encoding="utf-8")
        for prohibited in ("android.","VoiceModelRegistry","ProductLocalHebrew","MeetingStore","AgentTranscriptHandoff","HttpURLConnection","java.net","getFilesDir"):
            self.assertNotIn(prohibited,source)

    def test_no_flattened_unresolved_result(self):
        source=(APP/"ParakeetMeetingWindows.java").read_text(encoding="utf-8")
        self.assertIn("unresolved.isEmpty()?joined:null",source)
        self.assertIn("UNRESOLVED_OVERLAP",source)
        self.assertIn("leftAlternative=tokenText(u.left);rightAlternative=tokenText(u.right)",source)
        self.assertIn("need(draft,reason)",source)
        self.assertIn("bestCount==1?",source)
        self.assertIn("if(++work>65536)return null",source)
        self.assertIn("pin.equals(expectedPcmSha256)",source)
        self.assertIn("fence.check();return result",source)
