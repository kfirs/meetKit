import hashlib,struct,zlib,tempfile,unittest
from pathlib import Path
from visual_artifact_receipt import check,stage,VisualHold,STAGES,ergonomics,ERGONOMIC_STAGES

def chunk(k,b):return struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b)&0xffffffff)
def image():
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',720,1280,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\0'*2160)*1280))+chunk(b'IEND',b'')
class Receipt(unittest.TestCase):
 def setup_bundle(self,root):
  folder=root/'visual-png';folder.mkdir();b=image();digest=hashlib.sha256(b).hexdigest()
  for s in STAGES:(folder/(s+'.png')).write_bytes(b)
  log=root/'visual-smoke.log';text='\n'.join(['PRODUCT_UI_VISUAL:'+s+':PASS' for s in STAGES]+['PRODUCT_UI_VISUAL_TOUCH:'+s+':PASS' for s in ('MEETINGS','OPEN','PHOTO6_OPEN','PHOTO6_CLOSE','SETTINGS')]+['PRODUCT_UI_VISUAL_IMAGE:'+s+':720:1280:'+digest for s in STAGES]+['PRODUCT_UI_ERGONOMICS:'+s+':PASS' for s in ERGONOMIC_STAGES]+['PRODUCT_UI_FIXTURE_READ:EXACT_FIRST','PRODUCT_UI_FIXTURE_READ:EXACT_AFTER_PREFIX','PRODUCT_UI_VISUAL_PHASE:ORIGINALS_READ:PASS','PRODUCT_UI_PHOTO_MODAL_STYLE:PASS','PRODUCT_UI_SCOPE:VISUAL_ONLY_PASS','PRODUCT_UI_STAGE:CLEANUP:PASS'])+'\n';log.write_text(text);return log,folder,text
 def test_exact_copy(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp).resolve();log,folder,_=self.setup_bundle(root);dest=root/'meetmekit-synthetic-visual'
   self.assertEqual(len(check(log,folder)[2]),5);self.assertEqual(len(stage(log,folder,dest)),5)
   self.assertEqual({p.name for p in dest.iterdir()},{s+'.png' for s in STAGES});self.assertTrue(all((dest/p.name).read_bytes()==p.read_bytes() for p in folder.iterdir()))
   with self.assertRaises(VisualHold):stage(log,folder,dest)
 def test_partial_bad_or_duplicate_receipts(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp).resolve();log,folder,text=self.setup_bundle(root)
   for bad in (text.replace('PRODUCT_UI_PHOTO_MODAL_STYLE:PASS',''),text.replace('PRODUCT_UI_FIXTURE_READ:EXACT_FIRST',''),text.replace('PRODUCT_UI_VISUAL_PHASE:ORIGINALS_READ:PASS',''),text.replace('PRODUCT_UI_STAGE:CLEANUP:PASS',''),text.replace('PRODUCT_UI_VISUAL_TOUCH:OPEN:PASS',''),text.replace('PRODUCT_UI_SCOPE:VISUAL_ONLY_PASS','PRODUCT_UI_SCOPE:OBSERVED_MEDIA_ONLY_PASS'),text+'PRODUCT_UI_SCOPE:VISUAL_ONLY_PASS\n',text.replace(':720:1280:',':640:1280:'),text+'PRODUCT_UI_VISUAL:other:PASS\n'):
    log.write_text(bad)
    with self.assertRaises(VisualHold):check(log,folder)
 def test_ergonomics_exact_independent_receipt(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp).resolve();log,folder,text=self.setup_bundle(root);self.assertEqual(ergonomics(text.splitlines()),'PASS')
   held=text.replace('PRODUCT_UI_ERGONOMICS:SETTINGS_SAVE:PASS','PRODUCT_UI_ERGONOMICS:SETTINGS_SAVE:HOLD');log.write_text(held)
   self.assertEqual(ergonomics(held.splitlines()),'HOLD');self.assertEqual(len(check(log,folder)[2]),5)
   for bad in (text.replace('PRODUCT_UI_ERGONOMICS:SETTINGS_SAVE:PASS',''),text.replace('PRODUCT_UI_ERGONOMICS:IDLE_PRIMARY:PASS',''),text+'PRODUCT_UI_ERGONOMICS:IDLE_PRIMARY:PASS\n',text.replace('IDLE_PRIMARY:PASS','UNKNOWN:PASS'),text.replace('IDLE_PRIMARY:PASS','SETTINGS_ADD:PASS')):
    log.write_text(bad)
    with self.assertRaises(VisualHold):check(log,folder)
 def test_tamper_extra_symlink_denied(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp).resolve();log,folder,_=self.setup_bundle(root);first=folder/'idle-capture.png';original=first.read_bytes();first.write_bytes(original+b'extra')
   with self.assertRaises(VisualHold):check(log,folder)
   first.write_bytes(original);(folder/'raw.xml').write_text('never uploaded')
   with self.assertRaises(VisualHold):check(log,folder)
   (folder/'raw.xml').unlink();first.unlink();first.symlink_to(folder/'settings.png')
   with self.assertRaises(VisualHold):check(log,folder)
if __name__=='__main__':unittest.main()
