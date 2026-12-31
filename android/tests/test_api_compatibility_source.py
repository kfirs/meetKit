from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]/'app/src/main'
P=ROOT/'java/com/inpersonmeetkit/app'
A='{http://schemas.android.com/apk/res/android}'
def source(name):return (P/name).read_text()
class ApiCompatibilitySource(unittest.TestCase):
    def test_seekbar_api29_only_and_full_compat_targets(self):
        panel=source('LocalPlaybackPanel.java');demo=source('LivingMeetingDemoActivity.java')
        self.assertEqual(panel.count('progress.setMinHeight('),1)
        self.assertIn('progress.setMinimumHeight(dp(activity,48));if(Build.VERSION.SDK_INT>=29)progress.setMinHeight(dp(activity,48))',panel)
        self.assertIn('root.addView(progress,new LinearLayout.LayoutParams(-1,dp(activity,48)))',panel)
        self.assertEqual(demo.count('seek.setMinHeight('),1)
        self.assertIn('seek.setMinimumHeight(dp(48));if(Build.VERSION.SDK_INT>=29)seek.setMinHeight(dp(48))',demo)
        self.assertIn('if(Build.VERSION.SDK_INT>=30)info.setStateDescription(description)',panel)
    def test_exact_packet_checks_never_weaken_on_old_api(self):
        for name in ('LegacyAacValidator.java','AndroidSealedAacDecoder.java','LegacyAndroidAacDecoderSpike.java'):
            s=source(name);guard='if(android.os.Build.VERSION.SDK_INT<28)throw new '
            self.assertIn(guard,s);self.assertLess(s.index(guard),s.index('new MediaExtractor()'))
            self.assertLess(s.index(guard),s.index('getSampleSize()'))
            self.assertIn('decoder_requires_api28',s);self.assertIn('SAMPLE_FLAG_PARTIAL_FRAME',s)
            self.assertNotIn('SuppressLint("NewApi")',s)
    def test_nanosecond_identity_and_close_on_exec_not_relaxed(self):
        p=source('LegacyAudioSealPlatform.java');s=source('AndroidSelectedTranscriptDirectorySync.java')
        self.assertIn('SDK_INT>=28&&ENABLED&&LocalFlowQualification.admitted',p)
        self.assertLess(p.index('SDK_INT<27)throw new IOException("descriptor_stamp_requires_api27")'),p.index('s.st_mtim.tv_sec'))
        self.assertIn('s.st_mtim.tv_nsec',p);self.assertIn('s.st_ctim.tv_nsec',p)
        self.assertLess(s.index('SDK_INT<27)throw new Held(Stage.DIRECTORY_OPEN)'),s.index('Os.open('))
        self.assertIn('OsConstants.O_CLOEXEC|OsConstants.O_NONBLOCK',s)
        self.assertIn('Os.fsync(fd)',s);self.assertIn('requireSame(opened,Os.lstat(file.getPath()))',s)
    def test_back_is_legacy_only_and_api33_is_guarded(self):
        m=source('MainActivity.java');d=source('LivingMeetingDemoActivity.java')
        self.assertLess(m.index('if(Build.VERSION.SDK_INT<33)return;'),m.index('Api33DetailBack.register(this,commit)'))
        self.assertIn('@android.annotation.TargetApi(33)',m)
        for s in (m,d):
            self.assertEqual(s.count('@android.annotation.SuppressLint("GestureBackNavigation")'),1)
            self.assertIn('@Override public void onBackPressed()',s)
        app=ET.parse(ROOT/'AndroidManifest.xml').find('application')
        activities={v.attrib[A+'name'].split('.')[-1]:v for v in app.findall('activity')}
        self.assertEqual(activities['MainActivity'].attrib[A+'enableOnBackInvokedCallback'],'true')
        self.assertEqual(activities['LivingMeetingDemoActivity'].attrib[A+'enableOnBackInvokedCallback'],'false')
        self.assertEqual(activities['LivingMeetingDemoActivity'].attrib[A+'exported'],'false')
    def test_navigation_attribute_only_api27_and_above(self):
        r=ROOT/'res';base=ET.parse(r/'values/styles.xml').getroot();demo=ET.parse(r/'values/living_meeting.xml').getroot();v27=ET.parse(r/'values-v27/navigation_themes.xml').getroot()
        for tree,n,b in ((base,'AppTheme','MeetMeKitDarkBaseTheme'),(demo,'LivingMeetingDemoTheme','LivingMeetingDemoBaseTheme')):
            self.assertIsNone(tree.find('.//item[@name="android:windowLightNavigationBar"]'))
            self.assertEqual(tree.find(f'style[@name="{n}"]').attrib['parent'],'@style/'+b)
            style=v27.find(f'style[@name="{n}"]');self.assertEqual(style.attrib['parent'],'@style/'+b)
            self.assertEqual(style.find('item[@name="android:windowLightNavigationBar"]').text,'false')
if __name__=='__main__': unittest.main()
