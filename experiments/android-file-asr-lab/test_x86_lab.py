import runpy,unittest,pathlib,xml.etree.ElementTree as ET
m=runpy.run_path(str(pathlib.Path(__file__).with_name('run-file-lab.py')))
class Tests(unittest.TestCase):
 def test_reference(self):
  x=m['metrics'](m['REFERENCE'])
  self.assertEqual(x['word_edits'],0);self.assertEqual(x['char_edits'],0);self.assertEqual(x['critical_literal_matches'],x['critical_terms'])
 def test_numbers(self):
  b=m['REFERENCE'].replace("ארבעים ושניים","42")
  self.assertEqual(m['metrics'](b)['word_edits'],0)
 def test_negation(self):
  b=m['REFERENCE'].replace("לא לפרסם","לפרסם")
  self.assertLess(m['metrics'](b)['critical_literal_matches'],8)
 def test_frame(self):
  with self.assertRaises(m['Hold']):m['result_text']("LAB_SYNTHETIC_FILE_RESULT\nFrames: 1\nPackMs: 1\nNativeMs: 1\n"+m['REFERENCE'])
 def test_exact_result(self):
  r=m['result_text']("LAB_SYNTHETIC_FILE_RESULT\nFrames: 254790\nPackMs: 20\nNativeMs: 1000\n"+m['REFERENCE'])
  self.assertEqual(r['reference_words'],24);self.assertEqual(r['critical_literal_matches'],8);self.assertGreater(r['rtf_native'],0)
 def test_cleanup_ambiguous_install_absent(self):
  calls=[]
  def sh(*args):calls.append(args);return ""
  def adb(*args,**kw):self.fail("Absent package must not uninstall")
  m['cleanup_install_attempt'](lambda:calls.append(("boundary",)),sh,adb)
  self.assertEqual(calls,[("boundary",),("pm","list","packages",m['PKG']),("boundary",),("pm","list","packages",m['PKG'])])
 def test_cleanup_late_install(self):
  calls=[];states=iter(("package:"+m['PKG'],"",""))
  def sh(*args):calls.append(args);return next(states) if args[0]=="pm" else ""
  def adb(*args,**kw):calls.append(args);return "Success"
  m['cleanup_install_attempt'](lambda:calls.append(("boundary",)),sh,adb)
  self.assertIn(("uninstall",m['PKG']),calls);self.assertIn(("am","force-stop",m['PKG']),calls)
 def test_cleanup_unexpected_package_scope(self):
  with self.assertRaises(m['Hold']):m['cleanup_install_attempt'](lambda:None,lambda *args:"package:another",lambda *args,**kw:self.fail("Wrong package"))
 def test_cleanup_force_stop_failure_still_uninstalls(self):
  calls=[];states=iter(("package:"+m['PKG'],""))
  def sh(*args):
   if args[0]=="am":raise RuntimeError("mock force-stop failure")
   return next(states)
  def adb(*args,**kw):calls.append(args);return "Success"
  with self.assertRaises(RuntimeError):m['cleanup_install_attempt'](lambda:None,sh,adb)
  self.assertEqual(calls,[("uninstall",m['PKG'])])
 def start_tree(self,**changes):
  a={'package':m['PKG'],'content-desc':m['START_DESC'],'text':m['START'],'class':'android.widget.Button','clickable':'true','enabled':'true','bounds':'[0,0][120,120]'};a.update(changes)
  root=ET.Element('hierarchy');ET.SubElement(root,'node',a);return root
 def test_exact_start(self):
  self.assertEqual(m['start_target'](self.start_tree(),lambda b:b),'[0,0][120,120]')
 def test_caps_wrong_label(self):
  with self.assertRaisesRegex(m['Hold'],'LAB_START_LABEL'):m['start_target'](self.start_tree(text=m['START'].upper()),lambda b:b)
 def test_foreign_wrong_desc_rejected(self):
  for a in ({'package':'foreign'},{'content-desc':'wrong'}):
   with self.assertRaisesRegex(m['Hold'],'LAB_START_MISSING'):m['start_target'](self.start_tree(**a),lambda b:b)
 def test_duplicate_start_rejected(self):
  t=self.start_tree();ET.SubElement(t,'node',dict(t[0].attrib))
  with self.assertRaisesRegex(m['Hold'],'LAB_START_AMBIGUOUS'):m['start_target'](t,lambda b:b)
 def test_readiness_wait_is_read_only_finite(self):
  t=iter((self.start_tree(enabled='false'),self.start_tree()));delays=[]
  self.assertEqual(m['wait_start'](lambda:next(t),lambda b:b,clock=lambda:0,sleep=lambda n:delays.append(n)),'[0,0][120,120]');self.assertEqual(delays,[.35])
 def test_readiness_never_action(self):
  calls=[]
  with self.assertRaisesRegex(m['Hold'],'LAB_START_NOT_READY'):m['wait_start'](lambda:(calls.append(1),self.start_tree(enabled='false'))[1],lambda b:b,clock=lambda:0,sleep=lambda _:None)
  self.assertEqual(len(calls),4)
 def test_wrong_label_is_not_retried(self):
  calls=[]
  with self.assertRaisesRegex(m['Hold'],'LAB_START_LABEL'):m['wait_start'](lambda:(calls.append(1),self.start_tree(text='other'))[1],lambda b:b,clock=lambda:0,sleep=lambda _:None)
  self.assertEqual(len(calls),1)
if __name__=='__main__':unittest.main()
