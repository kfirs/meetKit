"""Localized upload disclosure source checks; not a device or network claim."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

R=Path(__file__).resolve().parents[1]
P=R/'app/src/main/java/com/inpersonmeetkit/app'
S=(P/'MainActivity.java').read_text()
B=S.split('setupPanel=section()',1)[1].split('layout=capturePanel;captureActions=',1)[0]
SUMMARY=S.split('private void showUploadChoice()',1)[1].split('private void invalidateUploadConsent()',1)[0]
START=S.split('private void startMeeting(View confirmedStart)',1)[1].split('private void saveConfig()',1)[0]


def strings(folder):
    return {n.attrib['name']:n.text for n in ET.parse(R/'app/src/main/res'/folder/'upload_disclosure_strings.xml').getroot()}

class UploadDisclosure(unittest.TestCase):
    def test_visible_before_start_before_opt_in_and_wraps(self):
        self.assertLess(B.index('uploadDisclosure=compactLabel('),B.index('share=new Switch'))
        self.assertLess(B.index('share=new Switch'),B.index('uploadChoiceSummary=compactLabel('))
        self.assertLess(B.index('uploadChoiceSummary=compactLabel('),B.index('consentNotice=compactLabel('))
        self.assertLess(B.index('consentNotice=compactLabel('),B.index('start.setText('))
        self.assertIn('uploadDisclosure=compactLabel(getString(R.string.upload_disclosure)+"\\n"+getString(R.string.upload_destination_unverified))',B)
        self.assertIn('String disclosure=getString(R.string.upload_disclosure)+"\\n"+(uploadVerified?getString(R.string.upload_destination,uploadOriginLabel(verifiedOrigin)):getString(R.string.upload_destination_unverified));',SUMMARY)
        self.assertIn('uploadChoiceSummary.setSingleLine(false)',B)
        self.assertIn('uploadDisclosure.setSingleLine(false)',B)
        self.assertIn('identify(uploadDisclosure,"capture_upload_disclosure")',B)
        self.assertNotIn('uploadDisclosure.setVisibility',S)
        self.assertNotIn('uploadDisclosure.setMaxLines',S)
        refresh=S.split('private void refreshUploadConsent(',1)[1].split('private void identify(',1)[0]
        self.assertLess(refresh.index('showUploadChoice()'),refresh.index('share.setEnabled(current'))
        self.assertIn('uploadChoiceSummary.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE)',B)
        self.assertIn('share.setMinimumHeight(dp(48))',B)
        self.assertNotIn('uploadChoiceSummary.setVisibility',S)
        self.assertNotIn('uploadChoiceSummary.setMaxLines',S)

    def test_current_destination_display_only_and_local_settings(self):
        self.assertIn('uploadVerified?getString(R.string.upload_destination,uploadOriginLabel(verifiedOrigin)):getString(R.string.upload_destination_unverified)',SUMMARY)
        self.assertIn('unicodeWrap(origin,android.text.TextDirectionHeuristics.LTR)',SUMMARY)
        self.assertIn('getString(R.string.upload_settings_help)',S)
        self.assertIn('getString(R.string.upload_save_message,uploadOriginLabel(origin))',S)
        for forbidden in ('setChecked(', 'verifiedKey', 'consentedKey', 'Secrets.', 'MeetingStore.', 'UploadJob.', 'endpoint.getText', 'token.getText'):
            self.assertNotIn(forbidden,SUMMARY)

    def test_default_reset_and_original_authority_fences(self):
        self.assertIn('share.setSaveEnabled(false);share.setChecked(false);share.setEnabled(false)',B)
        self.assertIn('checked&&uploadVerified?verifiedOrigin:""',B)
        self.assertIn('checked&&uploadVerified?verifiedKey:""',B)
        self.assertIn('if(auto&&(!uploadVerified||!approvedOrigin.equals(verifiedOrigin)||!approvedKey.equals(verifiedKey)))',START)
        self.assertIn('if(!LivingProductState.uploadMatches(approvedOrigin,approvedKey,origin,key,enteredOrigin,tokenEntered))',START)
        self.assertIn('MeetingStore.create(this,meetingTitle,origin,key,auto)',START)
        self.assertIn('share.setChecked(false);command("start"',START)

    def test_localized_content_and_placeholder_parity(self):
        en,he=strings('values'),strings('values-b+he')
        self.assertEqual(en.keys(),he.keys())
        for name in en:
            self.assertEqual(re.findall(r'%\d+\$s',en[name]),re.findall(r'%\d+\$s',he[name]))
        for part in ('Off by default','meeting ID','consent record','item details','eligible audio','photos','notes','marked moments','title','timestamps','configured HTTPS server','after the meeting finishes','retry in the background'):
            self.assertIn(part,en['upload_disclosure'])
        for part in ('כבוי כברירת מחדל','מזהה הפגישה','אישור ההסכמה','פרטי הפריטים','ההקלטה','התמונות','ההערות','הרגעים המסומנים','שם הפגישה','זמני התיעוד','HTTPS','סיום הפגישה','ברקע'):
            self.assertIn(part,he['upload_disclosure'])
        self.assertIn('privacy and deletion rules',en['upload_settings_help'])
        self.assertNotIn('end-to-end', '\n'.join(en.values()).lower())
        self.assertNotIn('https://','\n'.join(en.values()))

if __name__=='__main__':unittest.main()
