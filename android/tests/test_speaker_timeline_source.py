from pathlib import Path
import unittest
P=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
N={"SpeakerTimestampAdapter","SpeakerAlignmentPolicy","SpeakerTimelineSidecar","SpeakerAliasModel"}
class SpeakerSource(unittest.TestCase):
    def test_inert_no_new_runtime_or_transport(self):
        for f in P.glob("*.java"):
            text=f.read_text()
            if f.stem not in N:
                for name in N:self.assertNotIn(name,text,f.name)
            else:
                for forbidden in ("android.", "java.net.", "AudioRecord", "MediaRecorder", "FileOutputStream", "Files.create", "VoiceEmbedding", "AgentTranscriptHandoff"):
                    self.assertNotIn(forbidden,text,f.name)
    def test_stable_unknown_and_exact_source_binding(self):
        adapter=(P/"SpeakerTimestampAdapter.java").read_text()
        policy=(P/"SpeakerAlignmentPolicy.java").read_text()
        payload=(P/"SpeakerTimelineSidecar.java").read_text()
        alias=(P/"SpeakerAliasModel.java").read_text()
        self.assertIn("ESTIMATED_NEXT_START",adapter)
        self.assertIn("text.equals(reconstructed.toString())",adapter)
        self.assertIn("if(w.from!=0)need(text.charAt(w.from)==' ')",adapter)
        self.assertIn("Float.isNaN(seconds)||Float.isInfinite(seconds)",adapter)
        self.assertIn("if(overlap)r=Reason.OVERLAP",policy)
        self.assertIn("highest*10L<(w.hi-w.lo)*7L",policy)
        self.assertIn("asr.sourceSha.equals(diarizer.sourceSha)",payload)
        self.assertIn("exactModel(in,expected.asr);exactModel(in,expected.diarizer)",payload)
        self.assertIn("shareable=false,wholeMeetingComplete=false",payload)
        self.assertIn("Arrays.equals(raw,encode(expected,rows,gate))",payload)
        self.assertIn("MessageDigest.isEqual(proposed,stored)",payload)
        self.assertNotIn("AliasModel",payload)
        self.assertIn("timeline.identity.equals(exact)",alias)
        self.assertIn("if(!explicit||!issued(speaker))",alias)
        self.assertIn("speaker.issuer==issuer",alias)
        self.assertIn("timeline.identity.equals(speaker.timelineIdentity)",alias)
        self.assertIn("if(i+1==words.size())need(w.timing==SpeakerTimestampAdapter.Timing.UNAVAILABLE)",payload)
        self.assertIn("validateTokenStartContract(exp.text,exp.frames,s.supports)",payload)
        self.assertIn("validateTokenStartContract(e.text,e.frames,words)",payload)
        self.assertIn("aliases.clear();known.clear()",alias)
