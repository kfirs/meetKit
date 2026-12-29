import unittest
import xml.etree.ElementTree as ET
from product_settings_smoke import PACKAGE,photo_close_evidence,PHOTO_CLOSE_CODES

class CloseEvidence(unittest.TestCase):
    def test_exact_modal_target(self):
        attrs={"package":PACKAGE,"resource-id":PACKAGE+":id/photo_close","class":"android.widget.Button","text":"Close",
               "visible-to-user":"true","enabled":"true","clickable":"true","bounds":"[100,900][260,1000]"}
        safe=(0,80,720,1160)
        def tree(**changes):
            t=ET.Element("root");ET.SubElement(t,"node",dict(attrs,**changes));return t
        def check(t,result):
            self.assertEqual(photo_close_evidence(t,720,1280,320,safe),result);self.assertIn(result,PHOTO_CLOSE_CODES)
        check(tree(),"READY")
        for k,v,e in (("resource-id","android:id/button1","ID_MISSING"),("text","CLOSE","LABEL_CASE"),("text","Private unknown","LABEL_OTHER"),
                      ("class","android.widget.TextView","CLASS"),("visible-to-user","false","HIDDEN"),("enabled","false","DISABLED"),("clickable","false","NOT_CLICKABLE"),
                      ("bounds","[100,900][260,980]","UNDERSIZED"),("bounds","[100,1130][260,1230]","OCCLUDED"),("bounds","[100,900][260,1300]","BOUNDS")):
            check(tree(**{k:v}),e)
        t=tree();ET.SubElement(t,"node",attrs);check(t,"ID_AMBIGUOUS")
        t=tree();ET.SubElement(t,"node",{"package":"com.android.permissioncontroller"});check(t,"OVERLAY")
if __name__=="__main__":unittest.main()
