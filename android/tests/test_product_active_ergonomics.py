"""Pure synthetic layout receipt tests, no Android/hardware or UI claims."""
import unittest
import xml.etree.ElementTree as ET
from product_active_ergonomics import *
DPI=320;RING=160;SAFE=(0,48,720,1190)
def fixture(phase="recording"):
    tree=ET.Element("hierarchy")
    def node(resource,cls,label,bounds,enabled="true",description=None,clickable="true"):
        kw={"resource-id":PREFIX+resource,"package":PACKAGE,"class":cls,"text":label,"visible-to-user":"true","enabled":enabled,"clickable":clickable,"bounds":"[%d,%d][%d,%d]"%bounds}
        if description:kw["content-desc"]=description
        return ET.SubElement(tree,"node",kw)
    node("capture_elapsed","android.widget.TextView","00:08",(200,160,520,480),description="Meeting elapsed (includes breaks): 00:08",clickable="false")
    for i,(res,label) in enumerate(zip(CONTROL_IDS,LABELS)):
        if phase=="paused" and i==3:label="Resume recording"
        b=((20+228*i,720,220+228*i,840) if i<3 else (20+352*(i-3),1050,340+352*(i-3),1170))
        node(res,"android.widget.Button",label,b,"true" if phase=="recording" or i>=3 else "false")
    node("capture_status","android.widget.TextView",("Microphone recording" if phase=="recording" else "Paused · microphone off")+"\nSynthetic product capture A",(20,520,700,610),clickable="false")
    return tree
class Tests(unittest.TestCase):
 def check(self,tree=None,phase="recording",safe=SAFE,dp=RING):
    return verify_active_view(tree if tree is not None else fixture(phase),safe,DPI,phase,dp)
 def test_recording(self):
    x=self.check();self.assertEqual(stable_action(x,x,"capture_pause"),(180,1110));self.assertEqual(stable_action(x,x,"capture_finish"),(532,1110))
 def test_paused(self):
    self.assertEqual(self.check(phase="paused").phase,"paused")
 def test_offscreen_or_clipped_note(self):
    for b in ["[250,1115][450,1190]","[250,1230][450,1340]"]:
      t=fixture();t[2].set("bounds",b)
      with self.assertRaises(Hold):self.check(t)
 def test_no_duplicate_or_foreign(self):
    t=fixture();t.append(ET.fromstring(ET.tostring(t[2])))
    with self.assertRaises(Hold):self.check(t)
    t=fixture();t[2].set("package","other.app")
    with self.assertRaises(Hold):self.check(t)
 def test_wrong_label_or_class(self):
    for key,val in [("text","Mock note"),("class","android.widget.TextView"),("visible-to-user","false"),("clickable","false"),("enabled","false")]:
      t=fixture();t[2].set(key,val)
      with self.assertRaises(Hold):self.check(t)
 def test_pause_controls_must_not_allow_moments(self):
    t=fixture("paused");t[2].set("enabled","true")
    with self.assertRaises(Hold):self.check(t,"paused")
 def test_footer_overlap(self):
    t=fixture();t[3].set("bounds","[470,1070][670,1190]")
    with self.assertRaises(Hold):self.check(t)
 def test_ring_overlap(self):
    t=fixture();t[2].set("bounds","[260,320][460,440]")
    with self.assertRaises(Hold):self.check(t)
 def test_exact_adaptive_expansion_and_reserve(self):
    t=fixture()
    t[0].set("bounds","[168,128][552,512]")
    ET.SubElement(t,"node",{"package":PACKAGE,"class":"android.widget.TextView","visible-to-user":"true","text":"Meeting elapsed (includes breaks)","bounds":"[20,516][700,550]"})
    t[-2].set("bounds","[20,554][700,644]")
    self.assertEqual(self.check(t,dp=192).ring,(168,128,552,512))
    with self.assertRaises(Hold):self.check(t,dp=160)
    t[1].set("bounds","[20,900][220,1030]") # only 20px gap, less than 16dp reserve
    with self.assertRaises(Hold):self.check(t,dp=192)
    t[1].set("bounds","[20,720][220,840]")
    t[-1].set("bounds","[20,494][700,550]")
    with self.assertRaises(Hold):self.check(t,dp=192)
 def test_ring_geometry_and_time(self):
    with self.assertRaises(Hold):self.check(dp=152)
    for key,val in [("text","—"),("content-desc","Active recording time: 00:08"),("bounds","[200,160][520,470]")]:
      t=fixture();t[0].set(key,val)
      with self.assertRaises(Hold):self.check(t)
 def test_wrong_scope_or_overlay(self):
    t=fixture();ET.SubElement(t,"node",{"package":"com.android.permissioncontroller"})
    with self.assertRaises(Hold):self.check(t)
    with self.assertRaises(Hold):self.check(phase="finished")
 def test_moved_target_or_no_unrelated_action(self):
    x=self.check();t=fixture();t[4].set("bounds","[20,1040][340,1160]")
    with self.assertRaises(Hold):stable_action(x,self.check(t),"capture_pause")
    with self.assertRaises(Hold):stable_action(x,x,"capture_photo")
    with self.assertRaises(Hold):stable_action(x,x,"capture_add_note")
 def test_wrong_status_or_title(self):
    for label in ("Microphone recording","Microphone recording\nother meeting","Microphone status unconfirmed · Pause available\nSynthetic product capture A"):
      t=fixture();t[-1].set("text",label)
      with self.assertRaises(Hold):self.check(t)
if __name__=="__main__":unittest.main(verbosity=2)
