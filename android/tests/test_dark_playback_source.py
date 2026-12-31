import re
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]/'app/src/main'
PANEL=ROOT/'java/com/inpersonmeetkit/app/LocalPlaybackPanel.java'
RES=ROOT/'res/values'

class DarkPlaybackSourceTest(unittest.TestCase):
    def test_theme_default_dark_and_dialog(self):
        style=ET.parse(RES/'styles.xml').find('style')
        self.assertEqual(style.attrib['parent'],'android:style/Theme.Material.NoActionBar')
        items={i.attrib['name']:i.text for i in style.findall('item')}
        self.assertEqual(items['android:windowBackground'],'#0F0E15')
        self.assertEqual(items['android:colorBackground'],'#0F0E15')
        self.assertEqual(items['android:alertDialogTheme'],'@style/MeetMeKitPreferenceDialogTheme')
        self.assertEqual(items['android:windowLightStatusBar'],'false')
        self.assertNotIn('android:windowLightNavigationBar',items)
        v27=ET.parse(RES.parent/'values-v27/navigation_themes.xml').getroot()
        app=v27.find("style[@name='AppTheme']")
        self.assertEqual(app.attrib['parent'],'@style/MeetMeKitDarkBaseTheme')
        self.assertEqual(app.find("item[@name='android:windowLightNavigationBar']").text,'false')
        dialog=ET.parse(RES/'preference_dialog.xml').find('style')
        self.assertEqual(dialog.attrib['parent'],'@android:style/Theme.Material.Dialog.Alert')
        colors={i.attrib['name']:i.text for i in dialog.findall('item')}
        def luminance(color):
            rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
            return sum(v*w for v,w in zip((x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in rgb),(.2126,.7152,.0722)))
        for foreground in (colors['android:textColorPrimary'],colors['android:textColorSecondary'],colors['android:colorAccent']):
            self.assertGreaterEqual((luminance(foreground)+.05)/(luminance(colors['android:colorBackground'])+.05),4.5)
    def test_panel_resources_and_existing_english(self):
        tree=ET.parse(RES/'playback_strings.xml');strings={n.attrib['name']:n.text for n in tree.findall('string')}
        plurals={n.attrib['name'] for n in tree.findall('plurals')}
        source=PANEL.read_text();names=set(re.findall(r'"(playback_[a-z_]+)"',source))
        ids={'playback_status','playback_time','playback_seek','playback_play','playback_pause','playback_stop'}
        self.assertEqual(names-ids,set(strings)|plurals)
        self.assertEqual(strings['playback_position_label'],'Playback position')
        self.assertEqual(strings['playback_time_label'],'Position %1$s · Duration %2$s')
        self.assertEqual([strings[f'playback_{x}_label'] for x in ('play','pause','stop')],['Play','Pause','Stop'])
    def test_native_accessibility_preserves_action_and_unknown(self):
        source=PANEL.read_text()
        self.assertIn('super.onInitializeAccessibilityNodeInfo(host,info)',source)
        self.assertIn('if(Build.VERSION.SDK_INT>=30)info.setStateDescription(description)',source)
        self.assertIn('else info.setContentDescription',source)
        self.assertIn('if(ms<0)return str("playback_unknown")',source)
        self.assertIn('getLocales().get(0)',source)
        self.assertIn('available&&state.canSeek(progress.getProgress())',source)
        self.assertIn('state.canSeek(value))onSeek.accept(value)',source)
        self.assertIn('if(requested&&!closed&&state.canSeek(bar.getProgress()))',source)
        self.assertNotIn('announceForAccessibility',source)
        self.assertNotIn('performAccessibilityAction',source)
        self.assertNotIn('setRangeInfo',source)

if __name__=='__main__': unittest.main()
