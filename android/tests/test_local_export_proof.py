import unittest
from local_export_proof import *
class Tests(unittest.TestCase):
 def setUp(self):
  self.name="00000000-0000-0000-0000-000000000001.jpg"
  self.media={self.name:b"synthetic"}
  self.f={"meeting_id":"fixture","title":"Synthetic","started_at":"time","ended_at":"time","consent":True,"items":[],"state":"finished","automatic_upload":False,"delivery":"local","endpoint":"","token_key":""}
 def zipped(self,**change):
  m={k:self.f[k] for k in FIELDS};m.update(unverified_local_media=[],recovery_required=False);m.update(change.pop("manifest",{}))
  b=io.BytesIO()
  with zipfile.ZipFile(b,"w",compression=zipfile.ZIP_DEFLATED) as z:
   z.writestr("meeting.json",json.dumps(m))
   z.writestr(change.pop("name",self.name),change.pop("media",self.media[self.name]))
   if change:z.writestr("extra",b"extra")
  return b.getvalue()
 def test_good(self):self.assertRegex(exact_zip(self.zipped(),self.f,self.media),r"^[0-9a-f]{64}$")
 def test_leak(self):
  with self.assertRaisesRegex(Hold,"ZIP_MANIFEST"):exact_zip(self.zipped(manifest={"token_key":"synthetic"}),self.f,self.media)
 def test_wrong_bytes(self):
  with self.assertRaisesRegex(Hold,"ZIP_MEDIA"):exact_zip(self.zipped(media=b"wrong"),self.f,self.media)
 def test_extra(self):
  with self.assertRaisesRegex(Hold,"ZIP_MEMBERS"):exact_zip(self.zipped(extra=True),self.f,self.media)
 def test_traversal(self):
  with self.assertRaisesRegex(Hold,"ZIP_MEMBERS"):exact_zip(self.zipped(name="../"+self.name),self.f,self.media)
 def test_stage(self):
  self.assertTrue(verify_stages(STAGES))
  with self.assertRaises(Hold):verify_stages(STAGES[:-1])
if __name__=="__main__":unittest.main()


class PickerTests(unittest.TestCase):
 def setUp(self):
  import xml.etree.ElementTree as ET
  self.pkg="com.android.documentsui"
  self.name="meetkit-00000000-0000-0000-0000-000000000001.zip"
  self.root=ET.Element("root")
  bar=ET.SubElement(self.root,"node",{"package":self.pkg,"resource-id":self.pkg+":id/toolbar"})
  self.title=ET.SubElement(bar,"node",{"package":self.pkg,"text":"Downloads"})
  self.field=ET.SubElement(self.root,"node",{"package":self.pkg,"resource-id":"android:id/title","class":"android.widget.EditText","text":self.name})
  self.save=ET.SubElement(self.root,"node",{"package":self.pkg,"resource-id":"android:id/button1","text":"Save","enabled":"true","clickable":"true","bounds":"[180,600][540,710]"})
 def target(self):return picker_save_target(self.root,self.pkg,self.name,(0,48,720,1184),320)
 def test_positive(self):self.assertEqual(self.target(),((360,655),(180,600,540,710)))
 def test_foreign_root(self):
  self.title.set("text","Drive")
  with self.assertRaisesRegex(Hold,"PICKER_LOCAL_ROOT"):self.target()
 def test_filename(self):
  self.field.set("text","other.zip")
  with self.assertRaisesRegex(Hold,"PICKER_FILENAME"):self.target()
 def test_occluded(self):
  self.save.set("bounds","[180,1130][540,1250]")
  with self.assertRaisesRegex(Hold,"PICKER_TARGET"):self.target()
 def test_owner(self):
  own="mCurrentFocus=Window{abc u0 com.android.documentsui/.picker.PickActivity}\nmFocusedApp=ActivityRecord{def u0 com.android.documentsui/.picker.PickActivity t1}"
  self.assertEqual(picker_window(own),self.pkg)
  self.assertIsNone(picker_window(own.replace(".picker.PickActivity",".files.FilesActivity")))
  self.assertEqual(picker_window(own.replace("com.android.documentsui/.picker.PickActivity","com.google.android.documentsui/com.android.documentsui.picker.PickActivity")),"com.google.android.documentsui")
  self.assertIsNone(picker_window(own.replace("mFocusedApp=ActivityRecord{def u0 com.android.documentsui","mFocusedApp=ActivityRecord{def u0 foreign.app")))
