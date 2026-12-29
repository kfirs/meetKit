import unittest
import xml.etree.ElementTree as ET
from product_settings_smoke import PACKAGE,photo_return_evidence
class ReturnEvidence(unittest.TestCase):
    def test_scope_and_scroll(self):
        title="Synthetic local media fixture";row="View local photo, Saved local photo, 2026-12-29T10:00:08Z"
        t=ET.Element("root")
        def node(rid,text="",desc="",**extra):
            return ET.SubElement(t,"node",dict({"package":PACKAGE,"resource-id":PACKAGE+":id/"+rid,"text":text,"content-desc":desc,"visible-to-user":"true","enabled":"true","clickable":"true","bounds":"[100,800][500,920]"},**extra))
        proof=lambda:photo_return_evidence(t,row,title,720,1280)
        self.assertEqual(proof(),"DETAIL_NOT_VISIBLE")
        b=node("history_back","Back to previous meetings");self.assertEqual(proof(),"DETAIL_NOT_VISIBLE")
        h=node("history_selected_heading",title);self.assertEqual(proof(),"HEADER_BACK_VISIBLE")
        m=node("photo_image",desc="Saved local photo");self.assertEqual(proof(),"MODAL_PRESENT");t.remove(m)
        t.remove(h);t.remove(b);r=node("photo_view",desc=row);self.assertEqual(proof(),"ROW_VISIBLE")
        m=node("photo_close","Close");self.assertEqual(proof(),"MODAL_PRESENT");t.remove(m)
        n=node("photo_view",desc=row);self.assertEqual(proof(),"AMBIGUOUS");t.remove(n)
        h=node("history_selected_heading","Wrong record");self.assertEqual(proof(),"WRONG_HEADING");t.remove(h)
        r.set("content-desc","View local photo, Saved local photo, 2026-12-29T10:00:16Z");self.assertEqual(proof(),"DETAIL_NOT_VISIBLE")
        t.remove(r);node("photo_view",desc=row,**{"visible-to-user":"false"});self.assertEqual(proof(),"DETAIL_NOT_VISIBLE")
if __name__=="__main__":unittest.main()
