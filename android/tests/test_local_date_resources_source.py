import re,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]/'app/src/main'
RES=ROOT/'res'
JAVA=ROOT/'java/com/inpersonmeetkit/app'
class LocalDateResourcesTests(unittest.TestCase):
    def test_hebrew_playback_keys_complete_and_placeholders(self):
        for name in ('playback_strings.xml','local_date_strings.xml'):
            default=ET.parse(RES/'values'/name).getroot();he=ET.parse(RES/'values-b+he'/name).getroot()
            d={n.attrib['name']:n for n in default};h={n.attrib['name']:n for n in he}
            self.assertEqual(set(d),set(h))
            for key in d:
                self.assertEqual(d[key].tag,h[key].tag)
                if h[key].tag=='string':
                    self.assertEqual(set(re.findall(r'%\d+\$[sd]',d[key].text)),set(re.findall(r'%\d+\$[sd]',h[key].text)))
                    self.assertRegex(h[key].text,r'[\u0590-\u05ff]' if key!='local_evidence_date' and key not in ('playback_seek_legacy','playback_duration_join') else r'%1\$s')
                else:
                    items={n.attrib['quantity']:n.text for n in h[key]};self.assertEqual(set(items),{'one','two','other'});self.assertIn('%d',items['other'])
    def test_unwired_display_adapter_uses_os_clock_locale_and_zone(self):
        src=(JAVA/'AndroidLocalDateLabel.java').read_text();pure=(JAVA/'LocalDateLabel.java').read_text()
        self.assertIn('DateFormat.is24HourFormat(context)',src)
        self.assertIn('getLocales().get(0)',src);self.assertIn('ZoneId.systemDefault()',src)
        self.assertIn('DateFormat::getBestDateTimePattern',src)
        self.assertIn('use24Hour?"yMMMdHm":"yMMMdhm"',pure)
        self.assertIn('Instant.parse(value)',pure);self.assertIn('actual.getOffset(date.getTime())!=zone.getRules()',pure)
        # Exactly two approved presentation-only Activity callsites; never use the formatted date for state.
        activity=(JAVA/'MainActivity.java').read_text()
        self.assertEqual(activity.count('AndroidLocalDateLabel.'),2)
        self.assertIn('compactLabel(AndroidLocalDateLabel.started(this,m.optString("started_at")))',activity)
        self.assertIn('String meta=AndroidLocalDateLabel.evidence(this,r.label,r.time);',activity)
        self.assertNotIn('FinishUiOutcome.localWhen(',activity)
        self.assertNotIn('AndroidLocalDateLabel',(JAVA/'MeetingStore.java').read_text())
if __name__=='__main__':unittest.main()
