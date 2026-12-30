import tempfile,unittest,struct,zlib, pathlib
from product_visual_evidence import *
def chunk(kind,payload):return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload)&0xffffffff)
def png(extra=b''):
 return PNG+chunk(b'IHDR',struct.pack('>IIBBBBB',2,2,8,2,0,0,0))+extra+chunk(b'IDAT',zlib.compress(b'\x00'+b'\x12\x34\x56'*2+b'\x00'+b'\x65\x43\x21'*2))+chunk(b'IEND',b'')
class Tests(unittest.TestCase):
 def test_fixture_read_exact_and_only_prefix_retry(self):
  payload=b'{"synthetic":true}';checks=[];waits=[];reads=iter((b'',payload[:5],payload))
  self.assertEqual(exact_fixture_read(payload,lambda:next(reads),lambda:checks.append(True),sleep=waits.append),'EXACT_AFTER_PREFIX')
  self.assertEqual(len(checks),6);self.assertEqual(waits,[.25,.25])
  self.assertEqual(exact_fixture_read(payload,lambda:payload,lambda:None,sleep=lambda _:self.fail()),'EXACT_FIRST')
 def test_fixture_mismatch_and_unknown_scope_no_retry(self):
  payload=b'fixture';attempt=[]
  for data in (b'foreign',b'fo',payload+b'x'):
   with self.assertRaisesRegex(VisualHold,'FIXTURE_BYTES_MISMATCH'):exact_fixture_read(payload,lambda:(attempt.append(1),data)[1],lambda:None,sleep=lambda _:self.fail())
  self.assertEqual(len(attempt),3)
  with self.assertRaisesRegex(VisualHold,'FIXTURE_SCOPE'):exact_fixture_read(payload,lambda:self.fail(),lambda:need(False,'FIXTURE_SCOPE'),sleep=lambda _:self.fail())
  with self.assertRaisesRegex(VisualHold,'FIXTURE_READ_COMMAND'):exact_fixture_read(payload,lambda:(_ for _ in ()).throw(OSError()),lambda:None,sleep=lambda _:self.fail())
 def test_fixture_persistent_prefix_and_bound_hold(self):
  reads=[];waits=[]
  with self.assertRaisesRegex(VisualHold,'FIXTURE_PREFIX_SHORT'):exact_fixture_read(b'fixture',lambda:(reads.append(1),b'fi')[1],lambda:None,sleep=waits.append)
  self.assertEqual(len(reads),5);self.assertEqual(len(waits),4)
  with self.assertRaisesRegex(VisualHold,'FIXTURE_PAYLOAD_BOUND'):exact_fixture_read(b'',lambda:self.fail(),lambda:self.fail())
  with self.assertRaisesRegex(VisualHold,'FIXTURE_READ_BOUND'):exact_fixture_read(b'a',lambda:b'x'*16386,lambda:None,sleep=lambda _:self.fail())
 def test_preserves_pixels_strips_text(self):self.assertEqual(sanitized_png(png(chunk(b'tEXt',b'private\x00synthetic note')),2,2),png())
 def test_malformed(self):
  for b in (png()+b'extra',png()[:-1],png(chunk(b'BADX',b'')),png(chunk(b'IHDR',b'fake')),png(chunk(b'tEXt',b'x'))[:-8]+b'badbytes'):
   with self.subTest(b=b[:20]),self.assertRaises(VisualHold):sanitized_png(b,2,2)
  with self.assertRaises(VisualHold):sanitized_png(png(),3,2)
 def test_complete_own_and_boundary(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'visual-png';r=VisualEvidence(d,2,2);checks=[]
   for stage in STAGES:r.take(stage,boundary=lambda:checks.append('boundary'),own_window=lambda:True,checkpoint=lambda:True,screenshot=png)
   self.assertEqual(len(checks),10);self.assertEqual(tuple(x['stage'] for x in r.finish()),STAGES);self.assertEqual(tuple(x['stage'] for x in valid_set(d,2,2)),STAGES)
 def test_reject_wrong_window_or_checkpoint_and_incomplete(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'visual-png';r=VisualEvidence(d,2,2)
   for own,check in ((False,True),(True,False)):
    with self.assertRaises(VisualHold):r.take('idle-capture',boundary=lambda:None,own_window=lambda:own,checkpoint=lambda:check,screenshot=png)
   self.assertEqual(list(d.iterdir()),[])
   with self.assertRaises(VisualHold):r.finish()
 def test_reject_out_of_order_and_extra_files(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'visual-png';r=VisualEvidence(d,2,2)
   with self.assertRaises(VisualHold):r.take('settings',boundary=lambda:None,own_window=lambda:True,checkpoint=lambda:True,screenshot=png)
   for stage in STAGES:r.take(stage,boundary=lambda:None,own_window=lambda:True,checkpoint=lambda:True,screenshot=png)
   (d/'raw.xml').write_text('not permitted')
   with self.assertRaises(VisualHold):r.finish()
   with self.assertRaises(VisualHold):valid_set(d,2,2)
if __name__=='__main__':unittest.main()
