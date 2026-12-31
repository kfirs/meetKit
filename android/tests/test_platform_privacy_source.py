"""Exact platform rule scope, no Android runtime/OEM claim."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]/'app/src/main'
JAVA=ROOT/'java/com/inpersonmeetkit/app/MainActivity.java'
ANDROID='{http://schemas.android.com/apk/res/android}'
DOMAINS={'root','file','database','sharedpref','external','device_root','device_file','device_database','device_sharedpref'}
class PlatformPrivacy(unittest.TestCase):
    def test_manifest_explicit_opt_out_and_back(self):
        app=ET.parse(ROOT/'AndroidManifest.xml').getroot().find('application')
        self.assertEqual(app.get(ANDROID+'allowBackup'),'false')
        self.assertEqual(app.get(ANDROID+'fullBackupContent'),'@xml/backup_rules')
        self.assertEqual(app.get(ANDROID+'dataExtractionRules'),'@xml/data_extraction_rules')
        main=[a for a in app.findall('activity') if a.get(ANDROID+'name') in ('.MainActivity','com.inpersonmeetkit.app.MainActivity')]
        self.assertEqual(len(main),1);self.assertEqual(main[0].get(ANDROID+'enableOnBackInvokedCallback'),'true')
    def check_exclusions(self,node):
        self.assertEqual(len(node),len(DOMAINS));self.assertTrue(all(c.tag=='exclude' and c.attrib=={'domain':c.get('domain'),'path':'.'} for c in node))
        self.assertEqual({c.get('domain') for c in node},DOMAINS)
    def test_all_backup_modes_all_domains(self):
        legacy=ET.parse(ROOT/'res/xml/backup_rules.xml').getroot();self.assertEqual(legacy.tag,'full-backup-content');self.check_exclusions(legacy)
        modern=ET.parse(ROOT/'res/xml/data_extraction_rules.xml').getroot();self.assertEqual(modern.tag,'data-extraction-rules')
        self.assertEqual([x.tag for x in modern],['cloud-backup','device-transfer'])
        for mode in modern:self.check_exclusions(mode)
    def test_back_registration_scope_and_retirement(self):
        s=JAVA.read_text();self.assertIn('if(Build.VERSION.SDK_INT<33)return;',s)
        self.assertIn('visible&&captureForeground&&!isDestroyed()&&tab==1&&!meeting.isEmpty()',s)
        self.assertIn('meeting.equals(selectedMeeting)&&generation==selectionGeneration',s)
        self.assertIn('PRIORITY_DEFAULT,callback',s);self.assertIn('dispatcher.unregisterOnBackInvokedCallback(callback)',s)
        self.assertIn('captureForeground=false;cameraForegroundEpoch++;captureOrb.stop()',s);self.assertIn('startGesture.revoke();detailBack.clear();if(connectionPanel!=null)connectionPanel.detach();retireSelectedAgent();super.onPause()',s)
        self.assertIn('closeSelectedMeeting(){\n        detailBack.clear()',s)
        self.assertIn('onDestroy(){detailBack.clear()',s)
        self.assertIn('selectedPanel.setVisibility(View.VISIBLE);selectedRows.removeAllViews();syncDetailBack()',s)
        self.assertIn('super.onBackPressed();',s)
    def test_private_fields_keep_no_state_save_and_ime_hint(self):
        s=JAVA.read_text();field=s.split('private EditText field(',1)[1].split('private Button button',1)[0]
        self.assertIn('TYPE_TEXT_VARIATION_PASSWORD',field);self.assertIn('v.setSaveEnabled(false)',field)
        self.assertIn('IME_FLAG_NO_PERSONALIZED_LEARNING',field);self.assertIn('if(secret)v.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO)',field)
        saved=s.split('void onSaveInstanceState(',1)[1].split('private final Runnable tick',1)[0]
        for forbidden in ('token.getText','note.getText','title.getText','endpoint.getText','agentName.getText'):
            self.assertNotIn(forbidden,saved)
if __name__=='__main__':unittest.main()
