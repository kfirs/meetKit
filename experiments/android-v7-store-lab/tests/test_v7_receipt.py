import pathlib,runpy,tempfile,unittest,json
R=pathlib.Path(__file__).resolve().parents[1]
C=runpy.run_path(str(R/'run-selected-aac-lab.py'))
P=runpy.run_path(str(R/'runtime-receipt.py'))
class Contract(unittest.TestCase):
 def lines(self):
  out=[]
  for mode in ('short','long','silence'):
   refs=C['REFERENCE'];exp=C['EXPECTED_FRAMES'][mode]
   words=[refs] if mode=='short' else [' '.join([refs]*4)]*2 if mode=='long' else ['']
   text='\n'.join(['LAB_SELECTED_RESULT','Frames: '+str(sum(exp)),'Segments: '+str(len(exp)),'Version: '+C['expected_version'](mode)]+[v for f,t in zip(exp,words) for v in ('Segment frames: '+str(f),t)])
   record,_=C['parse_selected'](text,mode);out.append(P['RESULT']+json.dumps(dict(mode=mode,observed_ms=1,**record)))
  return [out[0],P['CHECK']+'COLD_REOPEN_PASS',P['CHECK']+'CANCEL_NO_READY_PASS',out[1],out[2],P['CHECK']+'MALFORMED_NO_READY_PASS',P['CHECK']+'MUTATION_NO_READY_PASS',P['CHECK']+'SIMULATED_UNKNOWN_CLEANUP_NO_READY_PASS',P['CLEANUP'],P['SCOPE']]
 def parse(self,rows):
  with tempfile.TemporaryDirectory() as td:
   p=pathlib.Path(td)/'r';p.write_text('\n'.join(rows)+'\n');P['parse'](p)
 def test_full(self):self.parse(self.lines())
 def test_missing_mutation(self):
  with self.assertRaises(ValueError):self.parse(self.lines()[:6]+self.lines()[7:])
 def test_wrong_order(self):
  rows=self.lines();rows[6],rows[7]=rows[7],rows[6]
  with self.assertRaises(ValueError):self.parse(rows)
 def test_exact_frames(self):
  rows=self.lines();d=json.loads(rows[0][len(P['RESULT']):]);d['frames']+=1;d['segment_frames'][0]+=1;rows[0]=P['RESULT']+json.dumps(d)
  with self.assertRaises(ValueError):self.parse(rows)
 def test_wrong_key(self):
  rows=self.lines();d=json.loads(rows[0][len(P['RESULT']):]);d['version']='0'*64;rows[0]=P['RESULT']+json.dumps(d)
  with self.assertRaises(ValueError):self.parse(rows)
 def test_unknown_cannot_substitute(self):
  rows=self.lines();rows[7]=P['CHECK']+'GENERIC_CLEANUP_PASS'
  with self.assertRaises(ValueError):self.parse(rows)
 def test_key_parity(self):
  self.assertEqual([C['expected_version'](m) for m in ('short','long','silence')],['552c88f0b79eb5197385efc751d8e3dda378168398c13c00206d2caeaa9a525e','04b7208d685be46a9a7e6eb3f958c8bef0fc9fe41cc63bf5e3bced85361b9bee','65c703b7c8c4551765ca718c71c24bb0a82aca5f49d06b989e04903d27688ffc'])
 def test_no_generic_cancel_receipt(self):
  s=C['exact_status'];self.assertFalse(s("LAB_SELECTED_CANCELED","LAB_SELECTED_CANCELED_VERIFIED"))
if __name__=='__main__':unittest.main()
