import contextlib,io,json,pathlib,runpy,tempfile,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('runtime-receipt.py')))
C=M['C']
def receipt(mode):
 segments=list(M['EXPECTED_FRAMES'][mode]);voice=mode!='silence';r={'mode':mode,'frames':sum(segments),'segment_frames':segments,'version':C['expected_version'](mode),'speech_chars':120 if voice else 0,'observed_ms':1000}
 if voice:
  count=1 if mode=='short' else 8;r.update(reference_words=24*count,reference_chars=96*count,word_edits=2,char_edits=3,critical_terms=8*len(segments),critical_literal_matches=5)
 return r
def result(mode,**updates):return M['RESULT']+json.dumps(dict(receipt(mode),**updates))
def rows():return [result('short'),M['CHECK']+'COLD_REOPEN_PASS',M['CHECK']+'CANCEL_NO_READY_PASS',result('long'),result('silence'),M['CHECK']+'MALFORMED_NO_READY_PASS',M['CLEANUP'],M['SCOPE']]
class Tests(unittest.TestCase):
 def run_rows(self,data,diagnostic=False):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'receipt';p.write_text('\n'.join(data)+'\n',encoding='utf8');M['parse'](p,diagnostic)
 def test_valid(self):self.run_rows(rows())
 def test_exact_order(self):
  base=rows()
  for data in (base[1:],base[:-1],base+[base[0]],base[:1]+base[2:],base[:2]+base[3:],base[:5]+base[6:],base[:-2]+base[-1:],base[:3]+[base[4],base[3]]+base[5:]):
   with self.assertRaises(ValueError):self.run_rows(data)
 def test_reject_false_result(self):
  for updates in ({'version':'a'*64},{'version':C['expected_version']('silence')},{'frames':0},{'segment_frames':[999]},{'speech_chars':0},{'speech_chars':True},{'observed_ms':0},{'reference_words':23},{'critical_literal_matches':9},{'word_edits':-1},{'raw_transcript':'not allowed'}):
   with self.assertRaises(ValueError):self.run_rows([result('short',**updates)]+rows()[1:])
 def test_silence(self):
  base=rows();base[4]=result('silence',speech_chars=1)
  with self.assertRaises(ValueError):self.run_rows(base)
 def test_typed_finite(self):
  for v in (False,1.0,float('nan'),float('inf')):
   with self.assertRaises(ValueError):self.run_rows([result('short',observed_ms=v)]+rows()[1:])
 def test_duplicate_key(self):
  line=result('short').replace('{','{"frames":254976,',1)
  with self.assertRaises(ValueError):self.run_rows([line]+rows()[1:])
 def test_diagnostic_no_raw(self):
  out=io.StringIO()
  with contextlib.redirect_stdout(out):self.run_rows(['raw synthetic text omitted']+rows(),True)
  self.assertNotIn('raw synthetic',out.getvalue());self.assertIn(M['SCOPE'],out.getvalue())
 def test_hold_cannot_pass(self):
  for marker in (M['HOLD']+'RESULT_TIMEOUT',M['CHILD']+'HOLD_DEVICE',M['HOLD']+'UNKNOWN',M['CHECK']+'UNKNOWN'):
   with self.assertRaises(ValueError):self.run_rows(rows()+[marker])
if __name__=='__main__':unittest.main()
