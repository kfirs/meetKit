import contextlib,io,json,pathlib,runpy,tempfile,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('runtime-receipt.py')));parse=M['parse'];r={'repeat':1,'frames':254790,'pack_ms':1,'native_ms':1000,'rtf_native':1000/1000/(254790/16000),'reference_words':24,'word_edits':0,'reference_chars':96,'char_edits':0,'critical_literal_matches':8,'critical_terms':8}
def rows(a=r,b=None):return [M['RESULT']+json.dumps(a),M['RESULT']+json.dumps(dict(a,repeat=2) if b is None else b),M['CLEANUP'],M['SCOPE']]
class Tests(unittest.TestCase):
 def run_rows(self,data,diagnostic=False):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'receipt';p.write_text('\n'.join(data)+'\n',encoding='utf8');parse(p,diagnostic)
 def test_valid(self):self.run_rows(rows())
 def test_no_cleanup(self):
  with self.assertRaises(ValueError):self.run_rows(rows()[:2]+rows()[3:])
 def test_duplicate(self):
  with self.assertRaises(ValueError):self.run_rows(rows(b=r))
 def test_unknown_key(self):
  with self.assertRaises(ValueError):self.run_rows(rows(dict(r,raw_transcript='synthetic prohibited')))
 def test_bad_geometry(self):
  with self.assertRaises(ValueError):self.run_rows(rows(dict(r,frames=0)))
 def test_bad_rtf(self):
  with self.assertRaises(ValueError):self.run_rows(rows(dict(r,rtf_native=99)))
 def test_wrong_reference(self):
  with self.assertRaises(ValueError):self.run_rows(rows(dict(r,reference_chars=95)))
 def test_type_bool(self):
  with self.assertRaises(ValueError):self.run_rows(rows(dict(r,repeat=True)))
 def test_diagnostic_no_raw(self):
  out=io.StringIO()
  with contextlib.redirect_stdout(out):self.run_rows(['private raw diagnostic omitted']+rows(),True)
  self.assertNotIn('private raw',out.getvalue());self.assertIn(M['SCOPE'],out.getvalue())
 def test_hold_cannot_pass(self):
  with self.assertRaises(ValueError):self.run_rows(rows()+['HE_FILE_LAB:HOLD:INSTALL'])
if __name__=='__main__':unittest.main()
