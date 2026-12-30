"""Independent synthetic receipt parser tests; no Android interaction."""
import unittest,json,xml.etree.ElementTree as ET
from datetime import datetime,timezone
from product_active_ergonomics import ActiveViewport,PACKAGE
from product_adaptive_orbit_proof import expected_markers,verify_orbit
from product_usability_observer import Hold
MEETING="00000000-0000-0000-0000-000000000001"
NOW=datetime(2026,12,29,10,2,0,tzinfo=timezone.utc)
def payload():
    return {"meeting_id":MEETING,"started_at":"2026-12-29T10:00:00Z","items":[
      {"id":"00000000-0000-0000-0000-000000000002","kind":"note","captured_at":"2026-12-29T10:00:15Z"},
      {"id":"00000000-0000-0000-0000-000000000003","kind":"highlight","captured_at":"2026-12-29T10:01:12Z"}]}
def raw(j):return json.dumps(j).encode()
VIEW=ActiveViewport("recording",(0,48,720,1190),(168,180,552,564),(("capture_photo",(20,735,220,850)),("capture_add_note",(240,735,440,850)),("capture_mark",(460,735,660,850)),("capture_pause",(20,1050,340,1170)),("capture_finish",(372,1050,692,1170))))
def fixture(j):
    t=ET.Element("hierarchy")
    for i,(text,desc) in enumerate(expected_markers(raw(j),MEETING,2,NOW)):
        ET.SubElement(t,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":text,"content-desc":desc,"clickable":"false","visible-to-user":"true","bounds":("[22,190][146,270]" if i==0 else "[574,190][698,270]")})
    return t
class Tests(unittest.TestCase):
    def check(self,t,j):verify_orbit(t,VIEW,raw(j),MEETING,2,NOW)
    def test_real_wall_time_and_unknown(self):
        j=payload();expected=expected_markers(raw(j),MEETING,2,NOW)
        self.assertEqual(expected[0],("Note\n+00:15","Persisted note entry, meeting elapsed 15 seconds including breaks"))
        self.assertEqual(expected[1],("Mark\n+01:12","Persisted highlight entry, meeting elapsed 72 seconds including breaks"))
        self.check(fixture(j),j)
        for bad in ("junk","2026-12-29T09:59:59Z","2026-12-29T10:03:00Z"):
            j["items"][1]["captured_at"]=bad;self.assertEqual(expected_markers(raw(j),MEETING,2,NOW)[1],("Mark\nTime ?","Persisted highlight entry, meeting elapsed unavailable"));self.check(fixture(j),j)
    def test_no_invented_or_overlap_or_foreign(self):
        j=payload();t=fixture(j)
        for key,value in (("bounds","[300,190][430,270]"),("content-desc","Persisted note entry, meeting elapsed 99 seconds including breaks"),("package","other.app"),("clickable","true")):
            t=fixture(j);t[0].set(key,value)
            with self.assertRaises(Hold):self.check(t,j)
        t=fixture(j);t.append(ET.fromstring(ET.tostring(t[0])))
        with self.assertRaises(Hold):self.check(t,j)
        t=fixture(j);t.remove(t[0])
        with self.assertRaisesRegex(Hold,"ORBIT_MARKERS_MISSING"):self.check(t,j)
    def test_owner_and_type_scope(self):
        j=payload();j["meeting_id"]="other"
        with self.assertRaises(Hold):expected_markers(raw(j),MEETING,2,NOW)
        j=payload();j["items"][0]["kind"]="photo"
        with self.assertRaises(Hold):expected_markers(raw(j),MEETING,2,NOW)
        j=payload();j["items"][0]["id"]="invalid"
        with self.assertRaises(Hold):expected_markers(raw(j),MEETING,2,NOW)
if __name__=="__main__":unittest.main()
