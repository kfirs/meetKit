import pathlib,unittest,xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1]
class PhotoStyle(unittest.TestCase):
 def setUp(self):
  self.s=(ROOT/'app/src/main/java/com/inpersonmeetkit/app/MainActivity.java').read_text()
  self.photo=self.s[self.s.index('    private void viewPhoto('):self.s.index('    private void export(')]
 def test_scoped_dark_theme(self):
  style=ET.parse(ROOT/'app/src/main/res/values/photo_dialog.xml').getroot().find('style')
  self.assertEqual(style.get('name'),'MeetMeKitPhotoDialogTheme')
  self.assertEqual(style.get('parent'),'@android:style/Theme.Material.Dialog.Alert')
  items={i.get('name'):i.text for i in style}
  self.assertEqual(items['android:colorBackgroundFloating'],'#211C2B')
  self.assertEqual(items['android:textColorPrimary'],'#FFF0E7')
  self.assertEqual(items['android:colorAccent'],'#FFB36E')
  self.assertEqual(self.s.count('MeetMeKitPhotoDialogTheme'),1)
  self.assertIn('new AlertDialog.Builder(this,mediaTheme!=0?mediaTheme:android.R.style.Theme_Material_Dialog_Alert)',self.photo)
  self.assertNotIn('MeetMeKitPhotoDialogTheme',(ROOT/'app/src/main/AndroidManifest.xml').read_text())
 def test_saved_title_once_and_partial_warning(self):
  self.assertIn('.setTitle(label).setView(wrap).setPositiveButton("Close",null)',self.photo)
  self.assertIn('if(!saved)photoDialog.setMessage("Unverified partial photo. Original retained.")',self.photo)
  self.assertEqual(self.photo.count('.setMessage('),1)
  self.assertIn('image.setContentDescription(label)',self.photo)
  self.assertIn('image.setScaleType(ImageView.ScaleType.FIT_CENTER)',self.photo)
 def test_owner_decode_release_close_unchanged(self):
  for exact in ('currentSelection(mid,generation)','selected[0]=LocalMediaViewer.decodePhoto(file)','selected[0].recycle()','identify(image,"photo_image")','dialog.setOnDismissListener','identify(close,"photo_close")','close.setMinHeight(dp(48))','close.setMinimumHeight(dp(48))','close.setMinWidth(dp(64))','close.setText("Close")'):
   self.assertIn(exact,self.photo)
  self.assertNotIn('FileOutputStream',self.photo)
  self.assertNotIn('setDataSource',self.photo)
if __name__=='__main__':unittest.main()
