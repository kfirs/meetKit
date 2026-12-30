import io,unittest,xml.etree.ElementTree as ET
from PIL import Image,ImageDraw
from photo_modal_style_oracle import title_bounds,dark_title,VisualHold

class Oracle(unittest.TestCase):
 def title(self,text="Saved local photo",package="com.inpersonmeetkit.app",bounds="[40,40][280,80]"):
  return ET.Element('node',{'package':package,'text':text,'class':'android.widget.TextView','clickable':'false','bounds':bounds})
 def tree(self,*nodes):
  t=ET.Element('hierarchy');t.extend(nodes);return t
 def fake_png(self,bg,foreground):
  x=Image.new('RGB',(320,480),bg);ImageDraw.Draw(x).rectangle((48,48,160,64),fill=foreground);b=io.BytesIO();x.save(b,format='PNG');return b.getvalue()
 def test_owned_single_title(self):
  self.assertEqual(title_bounds(self.tree(self.title()),(30,100,300,300),(0,0,320,480)),(40,40,280,80))
 def test_duplicate_foreign_or_hidden_or_outside_title(self):
  for nodes in ((self.title(),self.title()),(self.title(package="foreign"),),(self.title(bounds="[40,290][280,350]"),),()):
   with self.assertRaises(VisualHold):title_bounds(self.tree(*nodes),(30,100,300,300),(0,0,320,480))
 def test_actual_palette_dark_and_cream(self):
  self.assertTrue(dark_title(self.fake_png((33,28,43),(255,240,231)),(40,40,280,80),320,480))
 def test_white_or_dark_no_glyphs_rejected(self):
  for bg,fg in (((255,255,255),(0,0,0)),((33,28,43),(33,28,43))):
   with self.assertRaises(VisualHold):dark_title(self.fake_png(bg,fg),(40,40,280,80),320,480)
if __name__=='__main__':unittest.main()
