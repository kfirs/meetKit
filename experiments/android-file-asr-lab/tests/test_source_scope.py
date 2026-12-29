import pathlib,unittest,xml.etree.ElementTree as ET
R=pathlib.Path(__file__).resolve().parents[1];S=R/'src/com/inpersonmeetkit/app'
class Scope(unittest.TestCase):
 def test_separate_permissionless(self):
  m=ET.parse(R/'AndroidManifest.xml').getroot();self.assertEqual(m.get('package'),'com.inpersonmeetkit.asrfiletest');self.assertEqual(list(m.findall('uses-permission')),[])
  a=m.find('application');self.assertEqual(len(a.findall('activity')),1);self.assertFalse(any(a.findall(t) for t in ('service','receiver','provider')))
 def test_exact_file_constructor_and_pack_lease(self):
  r=(S/'PinnedFileRecognizer.java').read_text();a=(S/'FileHebrewLabActivity.java').read_text()
  self.assertIn('new OnlineRecognizer((AssetManager)null,config)',r);self.assertNotIn('new OnlineRecognizer(getAssets()',r);self.assertEqual(r.count('lease.exactFile('),4)
  self.assertIn('getNoBackupFilesDir().getCanonicalFile()',a);self.assertIn('LocalHebrewModelPack.Pack.pinned',a);self.assertIn('pack.importPack("he",true',a);self.assertIn('pack.lease(',a);self.assertIn('lease.close()',a)
  self.assertIn('config.setEnableEndpoint(false)',r);self.assertIn('features.setSampleRate(RATE)',r)
 def test_no_user_media_or_runtime_activation(self):
  a=(S/'FileHebrewLabActivity.java').read_text();p=(S/'FileHebrewProbe.java').read_text();self.assertIn('getAssets().open("fixtures/hebrew.wav")',a);self.assertIn('productRuntimeAvailable=false',p);self.assertIn('transcript=host?null:text',p)
  self.assertNotIn('MediaRecorder',a);self.assertNotIn('getIntent()',a);self.assertIn('onPause(){visible=false',a)
  self.assertIn('POISONED.set(true)',(S/'PinnedFileRecognizer.java').read_text())
if __name__=='__main__':unittest.main()
