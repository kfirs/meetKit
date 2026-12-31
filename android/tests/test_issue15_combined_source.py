"""Cross-lane invariants that a textual merge could silently drop.
Actual Android qualification is separate; these are source-order checks."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]/"app/src/main"
SRC=ROOT/"java/com/inpersonmeetkit/app"
def java(name): return (SRC/(name+".java")).read_text()
def ordered(test,text,*parts):
    pos=[text.index(s) for s in parts];test.assertEqual(pos,sorted(set(pos)))
class CombinedSafety(unittest.TestCase):
    def test_physical_stop_before_wake_before_writer_seal(self):
        s=java("CaptureService")
        worker=s.split("private void handle(",1)[1].split("private void pauseCapture(",1)[0]
        ordered(self,worker,"stopPhysical(current)","acquireVerificationWake()",
                'end("Microphone stopped; saving meeting")',"audioCompletion.prepare(",
                "UploadJob.scheduleMeeting(this,id)","MeetingStore.finish(this,id,audioSeal,sealGuard,productAudioProof)",
                "audioCompletion=null;meeting=null","verificationWake.release()")
        self.assertIn("microphoneMeeting.isEmpty()&&(current==null||current.released())",worker)
        self.assertIn("audioCompletion=null;audioSealInode=null;setFailure(interruptionMessage(diagnostic.first()))",s)
        self.assertIn("failure=interruptionMessage(g.failureCode())",s)
    def test_back_retires_before_transcript_or_media_and_fresh_selection(self):
        a=java("MainActivity")
        close=a.split("private void closeSelectedMeeting()",1)[1].split("private void syncDetailBack()",1)[0]
        ordered(self,close,"detailBack.clear()","cancelTranscript()","selectedMediaFence.invalidate()","stopSelectedMedia()")
        load=a.split("private void loadSelectedMeeting(",1)[1].split("private boolean currentSelection(",1)[0]
        ordered(self,load,"cancelTranscript()","selectedMediaFence.open(mid)","selectionGeneration=generation",
                "selectedPanel.setVisibility(View.VISIBLE)","syncDetailBack()")
        self.assertIn("if(!FinishUiOutcome.SAVING.equals(outcome))finishAwaiting=false;",a)
        self.assertIn("send.setEnabled(false)",a);self.assertNotIn("ConfiguredAgentTransport",a)
    def test_camera_cleanup_does_not_replace_audio_proof(self):
        s=java("MeetingStore")
        # The closePhoto method contains multiple synchronized(canonical) blocks;
        # distinguish app-owned snapshot cleanup from exposed staging.
        self.assertIn("moved=true;",s);self.assertIn("if(!moved&&CanonicalPhotoStaging.safe(temp)&&temp.isFile())",s)
        self.assertIn("appendUnique(j,item);j.remove(\"open_photo\");save(c,j);",s)
        self.assertIn("LegacyAudioProvenance.publishFromNormalFinish(c,j,completion)",s)
        self.assertIn("j.remove(LegacyAudioCompletionWriter.FIELD);j.put(\"state\",\"interrupted\")",s)
        self.assertIn("LocalAudioProcessingGate.requireCaptureAdmission()",s)
    def test_manifest_union_no_new_capture_or_network_authority(self):
        m=ET.parse(ROOT/"AndroidManifest.xml").getroot();a="{http://schemas.android.com/apk/res/android}"
        permissions={n.get(a+"name") for n in m.findall("uses-permission")}
        self.assertEqual(permissions,{"android.permission.RECORD_AUDIO","android.permission.FOREGROUND_SERVICE",
            "android.permission.FOREGROUND_SERVICE_MICROPHONE","android.permission.POST_NOTIFICATIONS","android.permission.INTERNET",
            "android.permission.ACCESS_NETWORK_STATE","android.permission.RECEIVE_BOOT_COMPLETED","android.permission.WAKE_LOCK"})
        app=m.find("application")
        self.assertEqual(app.get(a+"allowBackup"),"false");self.assertEqual(app.get(a+"usesCleartextTraffic"),"false")
        self.assertEqual(app.get(a+"fullBackupContent"),"@xml/backup_rules")
        self.assertEqual(app.get(a+"dataExtractionRules"),"@xml/data_extraction_rules")
        for node in app.findall("service")+app.findall("provider"):self.assertEqual(node.get(a+"exported"),"false")
if __name__=="__main__":unittest.main()
