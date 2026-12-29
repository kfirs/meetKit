import pathlib
import unittest
import xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1]
A="{http://schemas.android.com/apk/res/android}"
class SourceBoundaries(unittest.TestCase):
    def test_manifest(self):
        manifest=ET.parse(ROOT/"AndroidManifest.xml").getroot()
        self.assertEqual(manifest.attrib["package"],"com.inpersonmeetkit.capturetest.recordercheck")
        self.assertEqual({p.attrib[A+"name"] for p in manifest.findall("uses-permission")},{
            "android.permission.RECORD_AUDIO","android.permission.FOREGROUND_SERVICE",
            "android.permission.FOREGROUND_SERVICE_MICROPHONE","android.permission.POST_NOTIFICATIONS"})
        app=manifest.find("application")
        self.assertEqual(app.attrib[A+"allowBackup"],"false")
        self.assertEqual(app.attrib[A+"usesCleartextTraffic"],"false")
        self.assertEqual([x.tag for x in app],["activity","service"])
        self.assertEqual(app.find("service").attrib[A+"exported"],"false")
        self.assertEqual(app.find("service").attrib[A+"foregroundServiceType"],"microphone")
        self.assertEqual([x.attrib[A+"name"] for x in app.find("activity/intent-filter").findall("action")],["android.intent.action.MAIN"])
    def test_static_routing(self):
        src=ROOT/"src/com/inpersonmeetkit/app"
        service=(src/"CaptureLabService.java").read_text()
        recorder=(src/"CaptureLabRecorder.java").read_text()
        activity=(src/"CaptureLabActivity.java").read_text()
        self.assertIn("return START_NOT_STICKY",service)
        self.assertIn("g.valid.get()",service)
        self.assertIn("startForeground",service)
        self.assertIn("notificationPosted()",service)
        self.assertIn("lane.requestStop(r.id)",service)
        self.assertIn("getActiveRecordingConfiguration()",recorder)
        self.assertIn("isClientSilenced()",recorder)
        self.assertIn("configs.get(0)",recorder)
        self.assertIn("unregisterAudioRecordingCallback(savedCallback)",recorder)
        self.assertIn("drainStoppedSignals()",service)
        self.assertIn("claimSeal(clean&&!r.recorder.currentFault())",service)
        self.assertNotIn("getActiveRecordingConfigurations(",recorder)
        self.assertIn("consent.isChecked()",activity)
        self.assertIn("g.cancel()",activity)
        for file in src.glob("*.java"):
            for banned in ("java.net.","android.webkit.","android.intent.action.BOOT_COMPLETED","android.provider.MediaStore"):
                self.assertNotIn(banned,file.read_text())
    def test_build_scope(self):
        build=(ROOT/"build.sh").read_text()
        self.assertIn('CanonicalCaptureLifecycle,CanonicalMeetingStore,CaptureOwnership,NativeTimeline,MeetingStore,FoundationPolicy',build)
        self.assertIn("CanonicalPhotoStaging,CanonicalStageReview,SelectedMeetingCompanion",build)
        self.assertNotIn("CanonicalPhotoProvider",build)
        self.assertNotIn("AndroidCanonicalCompanion",build)
        self.assertNotIn("MainActivity",build)
        self.assertNotIn("UploadJob",build)
        self.assertNotIn("PhotoProvider",build)
        self.assertNotIn(" -A ",build)
if __name__=="__main__":unittest.main()
