import unittest,xml.etree.ElementTree as E
from narrow_visual_geometry import foreign_guard,nav_region,reachable,scroll_points
from product_usability_observer import Hold
P="com.inpersonmeetkit.app"
def node(rid,label,bounds,**kw):
    return E.Element("node",{"package":P,"resource-id":P+":id/"+rid,"text":label,"bounds":bounds,"enabled":"true","clickable":"true","visible-to-user":"true",**kw})
def tree():
    root=E.Element("hierarchy")
    for i,(rid,label) in enumerate((("nav_capture","Capture"),("nav_meetings","Meetings"),("nav_settings","Settings"))):
        root.append(node(rid,label,f"[{i*200},1100][{i*200+200},1200]"))
    root.append(node("capture_start","Start meeting","[20,900][620,1000]"))
    root.append(node("capture_consent","Everyone agrees to recording and photos","[20,700][620,800]",checked="false"))
    root.append(node("scroll","", "[0,40][640,1200]",**{"class":"android.widget.ScrollView","scrollable":"true"}))
    return root
class Geo(unittest.TestCase):
    def test_safe_reach(self):
        t=tree();safe=(0,40,640,1200);c=nav_region(t,safe,320)
        self.assertEqual(c,(0,40,640,1100))
        self.assertEqual(reachable(t,c,320,"capture_start","Start meeting"),(20,900,620,1000))
        self.assertEqual(reachable(t,c,320,"capture_consent","Everyone agrees to recording and photos",expected_checked="false"),(20,700,620,800))
        self.assertEqual(scroll_points(t,c,320,"up"),(320,835,320,305))
    def test_clipped_occluded_duplicate_and_foreign(self):
        t=tree();safe=(0,40,640,1200);c=nav_region(t,safe,320)
        t[3].set('bounds','[20,1040][620,1140]');self.assertIsNone(reachable(t,c,320,"capture_start","Start meeting"))
        t[0].set('bounds','[0,1100][200,1190]')
        with self.assertRaises(Hold):nav_region(t,safe,320)
        t=tree();t.append(node("nav_capture","Capture","[0,1100][200,1200]"))
        with self.assertRaises(Hold):nav_region(t,safe,320)
        t=tree();t[5].set("package","foreign.app");self.assertIsNone(scroll_points(t,c,320,"up"))
    def test_foreign_in_safe_rect_holds_even_nonclickable(self):
        safe=(0,40,640,1200)
        for r in ("[0,40][640,1100]","[0,1100][640,1200]","[639,1199][640,1200]","",None):
            t=tree();overlay=E.Element("node",{"package":"foreign.overlay","visible-to-user":"true","clickable":"false"})
            if r is not None:overlay.set("bounds",r)
            t.append(overlay)
            with self.assertRaises(Hold):foreign_guard(t,safe)
            with self.assertRaises(Hold):nav_region(t,safe,320)
        t=tree()
        for bounds in ("[0,0][640,40]","[0,1200][640,1280]"):
            t.append(E.Element("node",{"package":"com.android.systemui","visible-to-user":"true","bounds":bounds}))
        self.assertTrue(foreign_guard(t,safe));self.assertEqual(nav_region(t,safe,320),(0,40,640,1100))
        t.append(E.Element("node",{"package":"foreign.overlay","visible-to-user":"false"}))
        self.assertTrue(foreign_guard(t,safe))
    def test_checked_or_wrong_label_holds(self):
        t=tree();c=nav_region(t,(0,40,640,1200),320)
        t[4].set("checked","true")
        with self.assertRaises(Hold):reachable(t,c,320,"capture_consent","Everyone agrees to recording and photos",expected_checked="false")
        self.assertIsNone(reachable(t,c,320,"capture_start","Start other"))
if __name__=="__main__":unittest.main()
