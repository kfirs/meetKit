import runpy,unittest,pathlib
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
if __name__=='__main__':unittest.main()
