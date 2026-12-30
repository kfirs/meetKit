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
 def test_camera_retention_count_only_exact_positive(self):
  self.f.update(retained_camera_sources=[{"id":"00000000-0000-0000-0000-000000000009","legacy_output":True}],recovery_required=True)
  positive={"retained_unverified_camera_source_count":1,"recovery_required":True}
  self.assertRegex(exact_zip(self.zipped(manifest=positive),self.f,self.media),r"^[0-9a-f]{64}$")
  for v in ({"recovery_required":True},dict(positive,retained_unverified_camera_source_count=2),dict(positive,retained_unverified_camera_source_count=True),dict(positive,retained_camera_sources=self.f["retained_camera_sources"]),dict(positive,open_photo={"id":"leak"})):
   with self.assertRaisesRegex(Hold,"ZIP_MANIFEST"):exact_zip(self.zipped(manifest=v),self.f,self.media)
  self.f["open_photo"]={"stage_version":0};self.assertRegex(exact_zip(self.zipped(manifest=dict(positive,retained_unverified_camera_source_count=2)),self.f,self.media),r"^[0-9a-f]{64}$")
  self.f["open_photo"]={"stage_version":1};self.assertRegex(exact_zip(self.zipped(manifest=positive),self.f,self.media),r"^[0-9a-f]{64}$")
 def test_zero_retention_count_not_serialized(self):
  with self.assertRaisesRegex(Hold,"ZIP_MANIFEST"):exact_zip(self.zipped(manifest={"retained_unverified_camera_source_count":0}),self.f,self.media)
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


class PickerCanonicalTests(unittest.TestCase):
 def raw(self,window,activity):return 'mCurrentFocus=Window{abc u0 '+window+'}\nmFocusedApp=ActivityRecord{def u0 '+activity+' t12}'
 def test_canonical_short_long_same_exact_component(self):
  short='com.android.documentsui/.picker.PickActivity';long='com.android.documentsui/com.android.documentsui.picker.PickActivity';identity=('com.android.documentsui','com.android.documentsui.picker.PickActivity')
  self.assertEqual(picker_identity(short),identity);self.assertEqual(picker_identity(long),identity)
  self.assertEqual(picker_window_evidence(self.raw(short,long)),('READY',identity));self.assertEqual(picker_window_evidence(self.raw(long,short)),('READY',identity))
  self.assertEqual(picker_window(self.raw(short,long)),'com.android.documentsui')
 def test_google_package_distinct_java_class_not_conflated(self):
  short='com.google.android.documentsui/.picker.PickActivity';long='com.google.android.documentsui/com.google.android.documentsui.picker.PickActivity';aosp='com.google.android.documentsui/com.android.documentsui.picker.PickActivity'
  self.assertEqual(picker_window_evidence(self.raw(short,long))[0],'READY');self.assertEqual(picker_window_evidence(self.raw(aosp,aosp))[0],'READY')
  self.assertEqual(picker_window_evidence(self.raw(short,aosp))[0],'PICKER_COMPONENT_MISMATCH');self.assertIsNone(picker_window(self.raw(short,aosp)))
 def test_no_foreign_or_alias_and_finite_transition(self):
  pick='com.android.documentsui/.picker.PickActivity';product='com.inpersonmeetkit.app/.MainActivity';files='com.android.documentsui/.files.FilesActivity'
  self.assertEqual(picker_window_evidence(self.raw(product,product))[0],'PICKER_STILL_PRODUCT');self.assertEqual(picker_window_evidence(self.raw(product,pick))[0],'PICKER_TRANSITION')
  self.assertEqual(picker_window_evidence(self.raw(files,pick))[0],'PICKER_COMPONENT_REJECTED');self.assertEqual(picker_window_evidence(self.raw('foreign.app/.picker.PickActivity',pick))[0],'PICKER_FOREIGN_COMPONENT')
  self.assertEqual(picker_window_evidence(self.raw(pick,pick)+'\nmCurrentFocus=null')[0],'PICKER_WINDOW_FORMAT')
  self.assertEqual(picker_window_evidence(self.raw(pick,pick).replace('mFocusedApp=ActivityRecord','mFocusedApp=Unknown'))[0],'PICKER_ACTIVITY_FORMAT')
 def test_cancel_exact_native_filename_and_foreign_overlay(self):
  import xml.etree.ElementTree as ET
  pkg='com.android.documentsui';name='meetkit-00000000-0000-0000-0000-000000000001.zip';safe=(0,48,720,1184);r=ET.Element('hierarchy')
  field=ET.SubElement(r,'node',{'package':pkg,'class':'android.widget.EditText','resource-id':'android:id/title','text':name,'bounds':'[40,600][680,710]'})
  self.assertEqual(picker_cancel_ready(r,pkg,name,safe),(40,600,680,710))
  field.set('text','wrong.zip')
  with self.assertRaisesRegex(Hold,'PICKER_FILENAME'):picker_cancel_ready(r,pkg,name,safe)
  field.set('text',name);overlay=ET.SubElement(r,'node',{'package':'foreign','bounds':'[50,600][680,710]','clickable':'false'})
  with self.assertRaisesRegex(Hold,'PICKER_FOREIGN_OVERLAY'):picker_cancel_ready(r,pkg,name,safe)
  r.remove(overlay);ET.SubElement(r,'node',{'package':'com.android.systemui','bounds':'[0,0][720,48]'})
  self.assertEqual(picker_cancel_ready(r,pkg,name,safe),(40,600,680,710))

class ExportDialogTests(unittest.TestCase):
 def setUp(self):
  import xml.etree.ElementTree as ET
  self.ET=ET;self.pkg="com.inpersonmeetkit.app";self.safe=(0,48,720,1184);self.root=ET.Element('hierarchy')
  self.title=ET.SubElement(self.root,'node',{'package':self.pkg,'resource-id':'android:id/alertTitle','class':'android.widget.TextView','text':DIALOG_TITLE,'bounds':'[50,150][670,210]'})
  self.cancel=ET.SubElement(self.root,'node',{'package':self.pkg,'resource-id':'android:id/button2','class':'android.widget.Button','text':'CANCEL','enabled':'true','clickable':'true','bounds':'[150,800][340,900]'})
  self.choose=ET.SubElement(self.root,'node',{'package':self.pkg,'resource-id':'android:id/button1','class':'android.widget.Button','text':'CHOOSE DESTINATION','enabled':'true','clickable':'true','bounds':'[350,800][670,900]'})
 def proof(self,role='CANCEL'):return export_dialog_target(self.root,self.pkg,role,self.safe,320)
 def test_exact_native(self):
  self.assertEqual(self.proof(),((245,850),(150,800,340,900)));self.assertEqual(self.proof('CHOOSE_SAVE'),((510,850),(350,800,670,900)))
 def test_exact_label_id_title_no_fallback(self):
  for n,k,bad,why in ((self.cancel,'text','Cancel','DIALOG_BUTTON_LABEL'),(self.choose,'text','Choose destination','DIALOG_BUTTON_LABEL'),(self.cancel,'resource-id','other:id/button2','DIALOG_BUTTON_ID'),(self.title,'text','Another export?','DIALOG_TITLE'),(self.title,'resource-id','android:id/title','DIALOG_TITLE'),(self.cancel,'class','android.widget.TextView','DIALOG_BUTTON_ID'),(self.cancel,'enabled','false','DIALOG_BUTTON_STATE'),(self.cancel,'clickable','false','DIALOG_BUTTON_STATE'),(self.cancel,'bounds','[150,800][245,900]','DIALOG_TARGET'),(self.cancel,'bounds','[150,1100][340,1200]','DIALOG_TARGET')):
   old=n.get(k);n.set(k,bad)
   with self.subTest(k=k,bad=bad),self.assertRaisesRegex(Hold,why):self.proof()
   n.set(k,old)
 def test_duplicate_and_foreign_overlay(self):
  x=self.ET.SubElement(self.root,'node',dict(self.cancel.attrib))
  with self.assertRaisesRegex(Hold,'DIALOG_BUTTON_ID'):self.proof()
  self.root.remove(x)
  for b in ('[100,800][300,950]','[0,0][720,1280]',None):
   attrs={'package':'foreign','clickable':'false'}
   if b is not None:attrs['bounds']=b
   x=self.ET.SubElement(self.root,'node',attrs)
   with self.assertRaisesRegex(Hold,'DIALOG_FOREIGN_OVERLAY'):self.proof()
   self.root.remove(x)
  self.ET.SubElement(self.root,'node',{'package':'com.android.systemui','bounds':'[0,0][720,48]'})
  self.assertEqual(self.proof()[0],(245,850))

 def test_cancel_return_exact_selected_no_other_heading(self):
  t=self.ET.Element('hierarchy');header=self.ET.SubElement(t,'node',{'package':self.pkg,'resource-id':self.pkg+':id/history_selected_heading','text':'Synthetic local','bounds':'[30,100][680,160]'})
  self.assertEqual(selected_cancel_snapshot(t,self.pkg,'Synthetic local',self.safe)[0],'MATCH')
  header.set('text','Other meeting')
  with self.assertRaisesRegex(Hold,'DIALOG_RETURN'):selected_cancel_snapshot(t,self.pkg,'Synthetic local',self.safe)
  t.remove(header);self.assertEqual(selected_cancel_snapshot(t,self.pkg,'Synthetic local',self.safe)[0],'WAIT')
  self.ET.SubElement(t,'node',{'package':self.pkg,'resource-id':self.pkg+':id/history_export','text':'Export local ZIP','bounds':'[30,800][680,900]'})
  self.assertEqual(selected_cancel_snapshot(t,self.pkg,'Synthetic local',self.safe)[0],'DETAIL')
  self.ET.SubElement(t,'node',{'package':'foreign','bounds':'[30,800][680,900]'})
  with self.assertRaisesRegex(Hold,'DIALOG_FOREIGN_OVERLAY'):selected_cancel_snapshot(t,self.pkg,'Synthetic local',self.safe)


class ExportStageShadowRegression(unittest.TestCase):
 def test_actual_step_closure_continues_after_picker_identity(self):
  import ast,contextlib,pathlib
  source=pathlib.Path(__file__).with_name('product_settings_smoke.py').read_text();tree=ast.parse(source)
  journey=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='local_export_only')
  step=next(n for n in journey.body if isinstance(n,ast.FunctionDef) and n.name=='step')
  # Use the exact production test closure source under pure synthetic globals.
  # A picker identity must never replace the expected phase tuple.
  assigned=[n.id for n in ast.walk(journey) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)]
  self.assertEqual(assigned.count('expected_stages'),1);self.assertEqual(assigned.count('expected_picker'),2)
  stages=[];expected_stages=STAGES[9:];env={'contextmanager':contextlib.contextmanager,'stages':stages,'expected_stages':expected_stages,'marker':'TEST:'}
  def require(value,message):
   if not value:raise AssertionError(message)
  env['require']=require;exec(compile(ast.Module(body=[step],type_ignores=[]),'exact_stage_closure','exec'),env)
  with contextlib.redirect_stdout(io.StringIO()):
   for name in expected_stages:
    if name=='EXPORT_OPEN_FINAL':env['expected_picker']=('com.android.documentsui','com.android.documentsui.picker.PickActivity')
    with env['step'](name):pass
  self.assertEqual(tuple(stages),expected_stages)
