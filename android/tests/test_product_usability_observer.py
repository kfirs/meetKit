import unittest,struct
from product_usability_observer import *
# Reconstructed from actual sanitized run52609702528: exact hierarchy,
# screen dimensions, nine source kinds, visibility and observed frames.
# Source IDs/flags/metadata are synthetic grammar examples, not raw dump.
RAW="""WINDOW MANAGER DISPLAY CONTENTS
  Display: mDisplayId=0
  WindowInsetsStateController
    InsetsState
      mDisplayFrame=Rect(0, 0 - 720, 1280)
      mDisplayCutout=synthetic
      mRoundedCorners=synthetic
      mRoundedCornerFrame=synthetic
      mPrivacyIndicatorBounds=synthetic
      mDisplayShape=DisplayShape{spec=example}
        InsetsSource id=abc type=statusBars frame=[0,0][720,48] visible=true flags= sideHint=TOP boundingRects=null
        InsetsSource id=a2 type=mandatorySystemGestures frame=[0,0][720,48] visible=true flags= sideHint=TOP boundingRects=null
        InsetsSource id=a3 type=tappableElement frame=[0,0][720,48] visible=true flags= sideHint=TOP boundingRects=null
        InsetsSource id=def type=navigationBars frame=[0,1184][720,1280] visibleFrame=[0,1184][720,1280] visible=true flags=SUPPRESS_SCRIM sideHint=BOTTOM boundingRects=[Rect(0, 0 - 720, 96)]
        InsetsSource id=a4 type=systemGestures frame=[0,0][0,0] visible=true flags= sideHint=NONE boundingRects=null
        InsetsSource id=a5 type=mandatorySystemGestures frame=[0,1184][720,1280] visible=true flags= sideHint=BOTTOM boundingRects=null
        InsetsSource id=a6 type=tappableElement frame=[0,1184][720,1280] visible=true flags= sideHint=BOTTOM boundingRects=null
        InsetsSource id=a7 type=systemGestures frame=[0,0][0,0] visible=true flags= sideHint=NONE boundingRects=null
        InsetsSource id=a8 type=ime frame=[0,0][0,0] visible=false flags= sideHint=NONE boundingRects=null
    Control map:
    InsetsSourceProviders:
      InsetsSource: {abc mType=statusBars mFrame=[0,0][720,60] mVisible=true}"""
def add_source(raw,line):
 return raw.replace("    Control map:","        "+line+"\n    Control map:")
def png(n):
 import zlib
 def chunk(kind,data):return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
 return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",720,1280,8,0,0,0,0))+chunk(b"IDAT",zlib.compress((b"\0"+bytes([n])*720)*1280))+chunk(b"IEND",b"")
class Tests(unittest.TestCase):
 def test_safe(self):self.assertEqual(source_safe(RAW,720,1280),(0,48,720,1184))
 def test_ime(self):self.assertEqual(source_safe(add_source(RAW,"InsetsSource id=abc1 type=ime frame=[0,800][720,1280] visible=true flags= sideHint=BOTTOM boundingRects=null"),720,1280),(0,48,720,800))
 def test_missing(self):
  with self.assertRaises(Hold):source_safe(RAW.replace("type=navigationBars","type=foo"),720,1280)
 def test_conflict(self):
  with self.assertRaises(Hold):source_safe(add_source(RAW,"InsetsSource id=abc type=statusBars frame=[0,0][720,60] visible=true flags= sideHint=TOP boundingRects=null"),720,1280)
 def test_source_scope_and_screen(self):
  for bad in (RAW.replace("Rect(0, 0 - 720, 1280)","Rect(0, 0 - 1280, 720)"),
              RAW.replace("Rect(0, 0 - 720, 1280)","[0,0][720,1280]"),
              RAW.replace("mDisplayId=0","mDisplayId=1"),
              RAW+"\n  Display: mDisplayId=1",
              RAW.replace("WindowInsetsStateController","OtherInsetsStateController"),
              RAW.replace("mDisplayFrame=Rect","xDisplayFrame=Rect"),
              RAW.replace("visible=true flags= sideHint=TOP","visible=true sideHint=TOP"),
              RAW.replace("visibleFrame=[0,1184][720,1280]","visibleFrame=[0,100][720,1280]"),
              RAW.replace("      mDisplayShape","      mDisplayFrame=Rect(0, 0 - 720, 1280)\n      mDisplayShape")):
   with self.subTest(bad=bad[:70]):
    with self.assertRaises(Hold):source_safe(bad,720,1280)
 def test_diagnostics_are_fixed_enum_without_private_dump(self):
  failures=((RAW.replace("WindowInsetsStateController","SECRET_PRIVATE_TEXT"),"INSETS_CONTROLLER"),
            (RAW.replace("    InsetsState","    SECRET_PRIVATE_TEXT"),"INSETS_STATE_HEADER"),
            (RAW.replace("    Control map:","    SECRET_PRIVATE_TEXT"),"INSETS_STATE_END"),
            (RAW.replace("Rect(0, 0 - 720, 1280)","SECRET_PRIVATE_TEXT"),"INSETS_SCREEN_FORMAT"),
            (RAW.replace("frame=[0,0][720,48]","frame=SECRET_PRIVATE_TEXT"),"INSETS_SOURCE_ROW"))
  for raw,reason in failures:
   with self.assertRaisesRegex(Hold,"^"+reason+"$"):source_safe(raw,720,1280)
 def test_observed_indent_is_strict(self):
  for bad in (RAW.replace("    InsetsState","   InsetsState"),
              RAW.replace("      mDisplayFrame","     mDisplayFrame"),
              RAW.replace("        InsetsSource id=def","       InsetsSource id=def"),
              RAW.replace("    Control map:","   Control map:"),
              RAW.replace("  WindowInsetsStateController","    WindowInsetsStateController"),
              RAW+"\n    InsetsState"):
   with self.assertRaises(Hold):source_safe(bad,720,1280)
 def test_unknown_visible_overlay(self):
  for kind in ("captionBar","systemOverlays","unknownType"):
   with self.assertRaises(Hold):source_safe(add_source(RAW,"InsetsSource id=22 type="+kind+" frame=[0,0][720,100] visible=true flags= sideHint=TOP boundingRects=null"),720,1280)
 def test_malformed_and_hidden_bar(self):
  with self.assertRaises(Hold):source_safe(RAW.replace("visible=true flags=SUPPRESS_SCRIM","visible=false flags=SUPPRESS_SCRIM"),720,1280)
  with self.assertRaises(Hold):source_safe(RAW.replace("frame=[0,0][720,48]","frame=[0,0][721,48]"),720,1280)
 def test_empty_inverted_and_hidden_geometry(self):
  for kind in ("ime","displayCutout","captionBar","systemOverlays","windowDecor","statusBars","navigationBars"):
   for geometry in ("[0,0][0,0]","[0,100][720,100]","[0,100][720,99]"):
    line="InsetsSource id=22 type="+kind+" frame="+geometry+" visible=true flags= sideHint=NONE boundingRects=null"
    with self.subTest(kind=kind,geometry=geometry):
     with self.assertRaisesRegex(Hold,"INSETS_FRAME"):source_safe(add_source(RAW,line),720,1280)
  for v in ("true","false"):
   for suffix in ("frame=[0,100][720,99]","frame=[0,0][720,48] visibleFrame=[0,40][720,30]"):
    line="InsetsSource id=22 type=ime "+suffix+" visible="+v+" flags= sideHint=NONE boundingRects=null"
    with self.assertRaisesRegex(Hold,"INSETS_FRAME"):source_safe(add_source(RAW,line),720,1280)
  with self.assertRaisesRegex(Hold,"INSETS_FRAME"):source_safe(add_source(RAW,"InsetsSource id=22 type=ime frame=[0,800][720,1280] visibleFrame=[0,0][0,0] visible=true flags= sideHint=BOTTOM boundingRects=null"),720,1280)
  for kind,v in (("ime","false"),("displayCutout","false"),("systemGestures","true")):
   line="InsetsSource id=22 type="+kind+" frame=[0,0][0,0] visible="+v+" flags= sideHint=NONE boundingRects=null"
   self.assertEqual(source_safe(add_source(RAW,line),720,1280),(0,48,720,1184))
 def test_after_tap_exception_stage_is_precise_no_second_touch(self):
  points=[];checkpoints=[]
  def tree():
   if points:raise TypeError("private")
   return 0
  with self.assertRaises(TypeError):
   observed_touch("MEDIA_PLAY",width=720,height=1280,dpi=320,read_insets=lambda:RAW,read_own_tree=tree,own_window=lambda:True,screenshot=lambda:png(1),exact_target=lambda _:((30,100,600,220),"play"),touch=lambda *x:points.append(x),postcondition=lambda _:False,check_boundary=lambda:None,checkpoint=checkpoints.append)
  self.assertEqual(points,[(315,160)]);self.assertEqual(checkpoints[-3:],["AFTER_DEADLINE","AFTER_WINDOW","AFTER_TREE"])
 def test_after_positive_play_state_requires_boundary(self):
  points=[];checks=[];checkpoints=[];pictures=iter((png(1),png(2)))
  def boundary():
   checks.append(1)
   if len(checks)>1:raise RuntimeError("private")
  with self.assertRaises(RuntimeError):
   observed_touch("MEDIA_PLAY",width=720,height=1280,dpi=320,read_insets=lambda:RAW,read_own_tree=lambda:bool(points),own_window=lambda:True,screenshot=lambda:next(pictures),exact_target=lambda _:((30,100,600,220),"play"),touch=lambda *x:points.append(x),postcondition=lambda tree:tree,check_boundary=boundary,checkpoint=checkpoints.append)
  self.assertEqual(len(points),1);self.assertEqual(checkpoints[-1],"AFTER_BOUNDARY")
 def test_touch(self):
  pts=[];p=iter((png(1),png(2))); boundaries=[]
  o=observed_touch("OPEN",width=720,height=1280,dpi=320,read_insets=lambda:RAW,read_own_tree=lambda:len(pts),own_window=lambda:True,screenshot=lambda:next(p),exact_target=lambda _:((30,100,600,220),"open"),touch=lambda *x:pts.append(x),postcondition=lambda n:n==1,check_boundary=lambda:boundaries.append(1))
  self.assertEqual(pts,[(315,160)]);self.assertEqual(len(boundaries),2);self.assertNotEqual(o.before_png,o.after_png)
 def test_exact_photo_stage_names(self):
  for stage in ("PHOTO6_OPEN","PHOTO6_CLOSE","PHOTO8_OPEN","PHOTO8_CLOSE"):
   pts=[];p=iter((png(1),png(2)))
   o=observed_touch(stage,width=720,height=1280,dpi=320,read_insets=lambda:RAW,read_own_tree=lambda:len(pts),own_window=lambda:True,screenshot=lambda:next(p),exact_target=lambda _:((30,100,600,220),"exact"),touch=lambda *x:pts.append(x),postcondition=lambda n:n==1,check_boundary=lambda:None)
   self.assertEqual(o.stage,stage);self.assertEqual(pts,[(315,160)])
  with self.assertRaisesRegex(Hold,"STAGE"):
   observed_touch("PHOTO7_OPEN",width=720,height=1280,dpi=320,read_insets=self.fail,read_own_tree=self.fail,own_window=self.fail,screenshot=self.fail,exact_target=self.fail,touch=self.fail,postcondition=self.fail,check_boundary=self.fail)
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
 def test_seek_specific_adjustable_node_no_clickable_fallback(self):
  import xml.etree.ElementTree as ET
  t=ET.Element("hierarchy")
  n=ET.SubElement(t,"node",{"package":"com.inpersonmeetkit.app","resource-id":RESOURCE_PREFIX+"playback_seek","content-desc":"Playback position","class":"android.widget.SeekBar","enabled":"true","clickable":"false","bounds":"[30,100][600,220]","visible-to-user":"true"})
  self.assertIs(playback_seek_node(t,320),n)
  self.assertIsNone(app_semantic_node(t,"playback_seek","Playback position",action=True,description=True))
  for key,value,reason in (("class","android.widget.Button","SEEK_IDENTITY"),("package","foreign","SEEK_IDENTITY"),("content-desc","wrong","SEEK_IDENTITY"),("bounds","[30,100][600,150]","TARGET_48DP"),("enabled","false","SEEK_DISABLED"),("visible-to-user","false","SEEK_NOT_VISIBLE")):
   before=n.get(key);n.set(key,value)
   with self.assertRaisesRegex(Hold,"^"+reason+"$"):playback_seek_node(t,320)
   n.set(key,before)
  ET.SubElement(t,"node",n.attrib)
  with self.assertRaisesRegex(Hold,"^TARGET_AMBIGUOUS$"):playback_seek_node(t,320)
 def test_seek_readiness_and_single_75_percent_touch(self):
  import xml.etree.ElementTree as ET
  t=ET.Element("hierarchy")
  n=ET.SubElement(t,"node",{"package":"com.inpersonmeetkit.app","resource-id":RESOURCE_PREFIX+"playback_seek","content-desc":"Playback position","class":"android.widget.SeekBar","enabled":"true","clickable":"false","bounds":"[30,100][600,220]"})
  empty=ET.Element("hierarchy");reads=iter((empty,t));sleeps=[]
  self.assertIs(wait_playback_seek(lambda:next(reads),320,sleep=sleeps.append),n);self.assertEqual(sleeps,[.3])
  points=[];pictures=iter((png(1),png(2)))
  o=observed_touch("MEDIA_SEEK",width=720,height=1280,dpi=320,read_insets=lambda:RAW,read_own_tree=lambda:t,own_window=lambda:True,screenshot=lambda:next(pictures),exact_target=lambda tree:(box(playback_seek_node(tree,320).get("bounds")),"seek"),touch=lambda *xy:points.append(xy),postcondition=lambda _:bool(points),check_boundary=lambda:None,seek=True)
  self.assertEqual(points,[(457,160)]);self.assertEqual(o.point,points[0])
if __name__=="__main__":unittest.main()
