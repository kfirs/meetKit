from pathlib import Path
import hashlib
import unittest
A=Path(__file__).resolve().parents[1]
P=A/"app/src/main/java/com/inpersonmeetkit/app"
class Scope(unittest.TestCase):
    def test_no_discovery_or_activation_and_notice_pin(self):
        d=(P/"SpeakerDiarizationCandidate.java").read_text()
        self.assertIn("Qualification.CANDIDATE",d)
        self.assertIn("productAvailable(){return false;}",d)
        self.assertIn("Output.SPEAKER_SPANS_ANONYMOUS_V1",d)
        self.assertNotIn("Qualification.QUALIFIED",d)
        for f in P.glob("*.java"):
            if f.stem!="SpeakerDiarizationCandidate":
                self.assertNotIn("SpeakerDiarizationCandidate",f.read_text(),f.name)
        for forbidden in ("android.", "java.net", "System.load", "FileOutputStream", "VoiceEmbedding", "AgentTranscriptHandoff"):
            self.assertNotIn(forbidden,d)
        notice=(A/"tools/diarization-candidate-NOTICES.txt").read_bytes()
        self.assertEqual(len(notice),1351)
        self.assertIn(hashlib.sha256(notice).hexdigest(),d)
