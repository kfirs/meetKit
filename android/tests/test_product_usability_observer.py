import unittest,struct
from product_usability_observer import *
RAW="""Display: mDisplayId=0
mDisplayFrame=[0,0][720,1280]
InsetsSource: {abc type=statusBars frame=[0,0][720,48] visible=true}
InsetsSource: {def type=navigationBars frame=[0,1184][720,1280] visible=true}"""
def png(n):
 import zlib
 def chunk(kind,data):return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
 return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",720,1280,8,0,0,0,0))+chunk(b"IDAT",zlib.compress((b"\0"+bytes([n])*720)*1280))+chunk(b"IEND",b"")
class Tests(unittest.TestCase):
 def test_safe(self):self.assertEqual(source_safe(RAW,720,1280),(0,48,720,1184))
 def test_ime(self):self.assertEqual(source_safe(RAW+"\nInsetsSource: {abc1 type=ime frame=[0,800][720,1280] visible=true}",720,1280),(0,48,720,800))
 def test_missing(self):
  with self.assertRaises(Hold):source_safe(RAW.replace("type=navigationBars","type=foo"),720,1280)
 def test_conflict(self):
  with self.assertRaises(Hold):source_safe(RAW+"\nInsetsSource: {abc type=statusBars frame=[0,0][720,60] visible=true}",720,1280)
 def test_touch(self):
  pts=[];p=iter((png(1),png(2))); boundaries=[]
  o=observed_touch("OPEN",width=720,height=1280,dpi=320,read_insets=lambda:RAW,read_own_tree=lambda:len(pts),own_window=lambda:True,screenshot=lambda:next(p),exact_target=lambda _:((30,100,600,220),"open"),touch=lambda *x:pts.append(x),postcondition=lambda n:n==1,check_boundary=lambda:boundaries.append(1))
  self.assertEqual(pts,[(315,160)]);self.assertEqual(len(boundaries),2);self.assertNotEqual(o.before_png,o.after_png)
 def test_overlap(self):
  with self.assertRaisesRegex(Hold,"TARGET_OCCLUDED"):observed_touch("OPEN",width=720,height=1280,dpi=320,read_insets=lambda:RAW,read_own_tree=lambda:0,own_window=lambda:True,screenshot=lambda:self.fail(),exact_target=lambda _:((30,1100,600,1220),"open"),touch=lambda *x:self.fail(),postcondition=lambda _:False,check_boundary=lambda:None)
 def test_crc(self):
  good=png(1);self.assertEqual(len(screenshot_hash(good,720,1280)),64)
  with self.assertRaisesRegex(Hold,"SCREENSHOT_CRC"):screenshot_hash(good[:-1]+bytes([good[-1]^1]),720,1280)
 def test_exact_semantic(self):
  import xml.etree.ElementTree as ET
  t=ET.Element('hierarchy');n=ET.SubElement(t,'node',{'package':'com.inpersonmeetkit.app','resource-id':RESOURCE_PREFIX+'history_row','content-desc':'Open meeting: Synthetic prior meeting','enabled':'true','clickable':'true','bounds':'[30,100][600,220]'})
  self.assertIs(app_semantic_node(t,'history_row','Open meeting: Synthetic prior meeting',action=True,description=True),n)
  self.assertIsNone(app_semantic_node(t,'history_row','Other title',action=True,description=True))
  ET.SubElement(t,'node',n.attrib)
  with self.assertRaisesRegex(Hold,'TARGET_AMBIGUOUS'):app_semantic_node(t,'history_row','Open meeting: Synthetic prior meeting',action=True,description=True)
if __name__=="__main__":unittest.main()
