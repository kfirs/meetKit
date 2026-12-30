import unittest,xml.etree.ElementTree as ET
from cold_preferences_proof import *
class Contract(unittest.TestCase):
 def test_exact_persisted(self):
  self.assertTrue(persisted_xml(b'<?xml version="1.0" encoding="utf-8" standalone="yes" ?>\n<map>\n<string name="v1">he&#10;FixtureAgent&#10;FixtureAgent</string>\n</map>'))
 def test_mismatch_and_extra_hold(self):
  for raw in (b'<map/>',b'<map><string name="v1">he&#10;Other&#10;FixtureAgent</string></map>',b'<map><string name="v1">he&#10;FixtureAgent&#10;FixtureAgent</string><string name="token">unexpected</string></map>',b'<!DOCTYPE map><map/>',b'x'*4097,b'<map><string name="v1">he&#10;FixtureAgent&#10;FixtureAgent</string></map>extra',b'<map><string name="v2">he&#10;FixtureAgent&#10;FixtureAgent</string></map>'):
   with self.assertRaises(Hold):persisted_xml(raw)
 def test_stat_hash_and_scope(self):
  import hashlib
  raw=b'<map><string name="v1">he&#10;FixtureAgent&#10;FixtureAgent</string></map>'
  h=hashlib.sha256(raw).hexdigest()
  row=f"1:42:{len(raw)}:1700000000:1700000000:8180\n{h}  {STORE}\n".encode()
  exact=stat_receipt(0,row,b'');self.assertTrue(stable_persisted(exact,0,raw,b'',exact))
  for rc,data,err in ((1,row,b''),(0,row,b'warning'),(0,row.replace(b':8180',b':a180'),b''),(0,row.replace(STORE.encode(),b'shared_prefs/other.xml'),b''),(0,row.replace(str(len(raw)).encode(),b'4097',1),b'')):
   with self.assertRaises(Hold):stat_receipt(rc,data,err)
  for changed,actual,rc,err in ((exact[:-1]+('0'*64,),raw,0,b''),(exact,raw+b' ',0,b''),(exact,raw[:-1]+b'x',0,b''),(exact,raw,1,b''),(exact,raw,0,b'warning')):
   with self.assertRaises(Hold):stable_persisted(exact,rc,actual,err,changed)
 def test_fixed_nonlink_predicates(self):
  for command in (STORE_STAT,STORE_READ):
   self.assertTrue(command.startswith(STORE_BOUNDED+" && "))
   self.assertIn("test -f "+STORE,command);self.assertIn("test ! -L "+STORE+" &&",command)
   self.assertIn("test ! -e "+STORE+".bak",command);self.assertIn("test ! -L "+STORE+".bak",command)
  self.assertTrue(STORE_READ.endswith("head -c 4097 "+STORE))
  self.assertIn('test "$n" -le 4096',STORE_BOUNDED)
 def test_real_shell_regular_and_dangling_link_guards(self):
  import tempfile,pathlib,subprocess
  raw=b'<map><string name="v1">he&#10;FixtureAgent&#10;FixtureAgent</string></map>'
  with tempfile.TemporaryDirectory() as td:
   path=pathlib.Path(td)/STORE;path.parent.mkdir();path.write_bytes(raw)
   def call(cmd):return subprocess.run(["sh","-c",cmd],cwd=td,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
   a=call(STORE_STAT);b=call(STORE_READ);c=call(STORE_STAT)
   self.assertTrue(stable_persisted(stat_receipt(a.returncode,a.stdout,a.stderr),b.returncode,b.stdout,b.stderr,stat_receipt(c.returncode,c.stdout,c.stderr)))
   backup=pathlib.Path(str(path)+".bak");backup.symlink_to("nonexistent")
   for cmd in (STORE_STAT,STORE_READ):self.assertNotEqual(call(cmd).returncode,0)
   backup.unlink();path.unlink();path.symlink_to("nonexistent")
   for cmd in (STORE_STAT,STORE_READ):self.assertNotEqual(call(cmd).returncode,0)
   path.unlink();path.write_bytes(b'x'*4097)
   for cmd in (STORE_STAT,STORE_READ):self.assertNotEqual(call(cmd).returncode,0)
   path.unlink();path.mkdir()
   for cmd in (STORE_STAT,STORE_READ):self.assertNotEqual(call(cmd).returncode,0)

 def test_process_exact(self):
  self.assertEqual(process_id(0,b'12345\n',b''),12345);self.assertIsNone(process_id(1,b'',b'',allow_absent=True));new_process(12345,12456)
  for rc,data,err in ((0,b'1234 2345\n',b''),(1,b'1234\n',b''),(2,b'',b''),(0,b'1234\n',b'warn'),(0,b'',b'')):
   with self.assertRaises(Hold):process_id(rc,data,err,allow_absent=True)
  with self.assertRaises(Hold):new_process(12345,12345)
 def fixture(self):
  t=ET.Element("hierarchy");n=ET.SubElement(t,"node",{"package":PACKAGE,"resource-id":PACKAGE+":id/nav_capture","class":"android.widget.Button","text":"Capture","content-desc":"Capture, selected","selected":"true","bounds":"[0,600][120,660]"})
  s=ET.SubElement(t,"node",{"package":PACKAGE,"resource-id":PACKAGE+":id/capture_status","class":"android.widget.TextView","text":"Ready · no meeting recording","bounds":"[0,80][250,120]"})
  b=ET.SubElement(t,"node",{"package":PACKAGE,"resource-id":PACKAGE+":id/capture_upload_options","class":"android.widget.Button","text":"Upload options","content-desc":"Upload options, collapsed","enabled":"true","clickable":"true","bounds":"[0,300][300,360]"})
  return t,n,s,b
 def test_cold_ready(self):
  t,n,s,b=self.fixture();safe=(0,0,360,700)
  self.assertEqual(readiness(t,safe,160),((150,330),(0,300,300,360)));self.assertIsNone(readiness(t,safe,160,True));b.set('content-desc','Upload options, expanded');self.assertIsNotNone(readiness(t,safe,160,True))
  with self.assertRaises(Hold):readiness(t,safe,160)
 def test_foreign_wrong_or_under_target(self):
  safe=(0,0,360,700)
  for v in ('foreign','dialog','wrongtab','status','undersize','duplicate'):
   t,n,s,b=self.fixture()
   if v=='foreign':ET.SubElement(t,'node',{'package':'other','bounds':'[2,2][60,60]'})
   if v=='dialog':ET.SubElement(t,'node',{'package':PACKAGE,'resource-id':'android:id/buttonPanel','bounds':'[2,2][60,60]'})
   if v=='wrongtab':n.set('selected','false')
   if v=='status':s.set('text','Microphone recording')
   if v=='undersize':b.set('bounds','[0,300][300,320]')
   if v=='duplicate':t.append(ET.fromstring(ET.tostring(b)))
   with self.assertRaises(Hold):readiness(t,safe,160)
 def test_transient_checking(self):
  t,n,s,b=self.fixture();s.set('text','Checking local capture…');self.assertIsNone(readiness(t,(0,0,360,700),160))
if __name__=='__main__':unittest.main()
