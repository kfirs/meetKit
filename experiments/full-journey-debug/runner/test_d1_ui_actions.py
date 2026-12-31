"""Host-only D1 navigation oracle checks."""
import unittest,xml.etree.ElementTree as ET
from d1_ui_actions import *
SAFE=(0,48,720,1220)
def tree():return ET.Element("hierarchy")
def node(t,**kw):
    a={"package":P,"class":"android.widget.Button","bounds":"[20,300][700,420]","enabled":"true","clickable":"true","visible-to-user":"true"}
    a.update({k.replace("_","-"):v for k,v in kw.items()});return ET.SubElement(t,"node",a)
def nav(t,tab,selected):
    label,desc={"settings":("Settings","Settings, Agents"),"capture":("Capture","Capture")}[tab]
    return node(t,resource_id=RID+"nav_"+tab,text=label,content_desc=desc+(", selected" if selected else ""),selected=str(selected).lower(),bounds="[20,1080][220,1200]")
def body(t):return node(t,**{"class":"android.widget.ScrollView","scrollable":"true","bounds":"[0,80][720,1050]"})
def dialog(t,button="Install",message=MESSAGE):
    node(t,text=TITLE,**{"class":"android.widget.TextView"})
    node(t,text=message,**{"class":"android.widget.TextView"})
    return node(t,text=button,resource_id="android:id/button1")
class Test(unittest.TestCase):
    def test_nav_outside_body(self):
        t=tree();body(t);n=nav(t,"settings",False)
        self.assertIs(nav_node(t,"settings",False),n)
        self.assertEqual(target_rect(n,SAFE)[0],(20,1080,220,1200))
        self.assertIsNone(target_rect(n,body_rect(t,SAFE))[0])
    def test_nav_state_and_ambiguity(self):
        t=tree();n=nav(t,"settings",False)
        with self.assertRaisesRegex(Hold,"NAV_IDENTITY"):nav_node(t,"settings",True)
        nav(t,"settings",False)
        with self.assertRaisesRegex(Hold,"NAV_AMBIGUOUS"):nav_node(t,"settings",False)
    def test_model_clipped_and_visible(self):
        t=tree();b=body(t);nav(t,"settings",True);n=node(b,text=MODEL_BUTTON,bounds="[20,1010][700,1050]")
        self.assertEqual(target_rect(model_node(t),body_rect(t,SAFE),allow_scroll=True),(None,"down"))
        n.set("bounds","[20,300][700,340]")
        with self.assertRaisesRegex(Hold,"TARGET_UNDERSIZED"):target_rect(n,body_rect(t,SAFE),allow_scroll=True)
        n.set("visible-to-user","false");self.assertIsNone(model_node(t))
    def test_overlay_rejected(self):
        t=tree();nav(t,"settings",False);node(t,package="com.android.permissioncontroller")
        with self.assertRaisesRegex(Hold,"FOREIGN_PERMISSION_OVERLAY"):nav_node(t,"settings",False)
    def test_modal_exact_role_and_disclosure(self):
        for label in ["Install","INSTALL"]:
            t=tree();n=dialog(t,label);self.assertIs(modal_node(t),n)
        t=tree();dialog(t,message="wrong")
        with self.assertRaisesRegex(Hold,"MODAL_DISCLOSURE"):modal_node(t)
        t=tree();n=dialog(t,"Cancel")
        with self.assertRaisesRegex(Hold,"MODAL_ACTION_IDENTITY"):modal_node(t)
        t=tree();n=dialog(t);n.set("resource-id","android:id/button2");self.assertIsNone(modal_node(t))
    def test_modal_duplicate_rejected(self):
        t=tree();dialog(t);node(t,text=MESSAGE)
        with self.assertRaisesRegex(Hold,"MODAL_DISCLOSURE"):modal_node(t)
    def test_never_taps_changed_rect_even_same_center(self):
        a,b=tree(),tree();dialog(a).set("bounds","[20,300][700,420]");dialog(b).set("bounds","[40,280][680,440]")
        reads=iter([a,b]);touches=[];scrolls=[]
        u=ModelUi(boundary=lambda:True,own_window=lambda:True,read_tree=lambda:next(reads),safe_rect=lambda:SAFE,touch=lambda *args:touches.append(args),scroll=lambda *args:scrolls.append(args),sleep=lambda _:None)
        with self.assertRaisesRegex(Hold,"D1_MODEL_CONSENT_TARGET_CHANGED"):u.confirm_install()
        self.assertEqual(touches,[]);self.assertEqual(scrolls,[])
    def test_exact_modal_touch_no_scroll(self):
        t=tree();dialog(t,"INSTALL");touches=[]
        u=ModelUi(boundary=lambda:True,own_window=lambda:True,read_tree=lambda:t,safe_rect=lambda:SAFE,touch=lambda *args:touches.append(args),scroll=lambda *args:self.fail("modal scroll"),sleep=lambda _:None)
        u.confirm_install();self.assertEqual(touches,[(360,360)])
    def test_action_id_class_visibility(self):
        t=tree();n=node(t,text="Start meeting",resource_id=RID+"capture_start");self.assertIs(action_node(t,"Start meeting"),n)
        n.set("resource-id",RID+"capture_finish");self.assertIsNone(action_node(t,"Start meeting"))
        n.set("resource-id",RID+"capture_start");n.set("class","android.widget.TextView")
        with self.assertRaisesRegex(Hold,"TARGET_CLASS"):action_node(t,"Start meeting")
        n.set("class","android.widget.Button");n.set("visible-to-user","false");self.assertIsNone(action_node(t,"Start meeting"))
        with self.assertRaisesRegex(Hold,"TARGET_SCOPE"):action_node(t,"send arbitrary")
    def test_body_requires_descendant_not_unrelated_overlay(self):
        t=tree();b=body(t);foreign=node(t,text=MODEL_BUTTON);real=node(b,text=MODEL_BUTTON)
        with self.assertRaisesRegex(Hold,"TARGET_NOT_IN_BODY"):owned_body_target(t,foreign)
        self.assertIs(owned_body_target(t,real),real)
    def test_scroll_reject_hidden_and_duplicate(self):
        t=tree();a=body(t);self.assertEqual(scroll_rect(t,SAFE),(0,80,720,1050))
        b=body(t)
        with self.assertRaisesRegex(Hold,"SCROLL_AMBIGUOUS"):scroll_rect(t,SAFE)
        b.set("visible-to-user","false");self.assertEqual(scroll_rect(t,SAFE),(0,80,720,1050))
        a.set("scrollable","false");self.assertIsNone(scroll_rect(t,SAFE))
if __name__=="__main__":unittest.main()
