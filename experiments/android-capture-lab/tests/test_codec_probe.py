import base64,hashlib,pathlib,sys,unittest,xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"codec"))
from verify import observation,PACKAGE
A="{http://schemas.android.com/apk/res/android}"
class CodecProbeTests(unittest.TestCase):
    def test_isolated_manifest(self):
        m=ET.parse(ROOT/"codec/AndroidManifest.xml").getroot()
        self.assertEqual(m.attrib["package"],PACKAGE)
        self.assertEqual([e.tag for e in m],["application"])
        self.assertEqual([e.tag for e in m.find("application")],["activity"])
        self.assertEqual(m.find("application").attrib[A+"allowBackup"],"false")
        self.assertFalse(m.findall(".//uses-permission"))
        source=(ROOT/"codec/src/com/inpersonmeetkit/app/CodecProbeActivity.java").read_text()
        self.assertIn("new CaptureLabValidator(diag).validate",source)
        for forbidden in ("MediaRecorder","AudioRecord","android.permission","java.net.","CaptureLabService","CaptureLabRecorder","startService"):
            self.assertNotIn(forbidden,source)
    def test_fixture_pin(self):
        codec=ROOT/"codec";raw=base64.b64decode("".join((codec/"synthetic-silence.m4a.b64").read_text().splitlines()),validate=True)
        pin=(codec/"fixture.sha256").read_text().split()[0]
        self.assertEqual(hashlib.sha256(raw).hexdigest(),pin)
        self.assertIn(pin,(codec/"build.sh").read_text())
        self.assertIn(pin,(codec/"src/com/inpersonmeetkit/app/CodecProbeActivity.java").read_text())
        self.assertEqual(len(raw),2335)
        self.assertEqual(raw[4:8],b"ftyp")
    def test_exact_probe_observation(self):
        root=ET.Element("root")
        for text in ("CODEC_PASS","Probe phase: COMPLETE\nraw /private/path"):
            ET.SubElement(root,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":text})
        self.assertEqual(observation(root),("CODEC_PASS","COMPLETE","UNKNOWN","UNKNOWN"))
        ET.SubElement(root,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":"CODEC_HOLD"})
        self.assertEqual(observation(root),("UNKNOWN","COMPLETE","UNKNOWN","UNKNOWN"))
        other=ET.Element("root");ET.SubElement(other,"node",{"package":"other","class":"android.widget.TextView","text":"CODEC_PASS"})
        self.assertEqual(observation(other),("UNKNOWN","UNKNOWN","UNKNOWN","UNKNOWN"))
if __name__=="__main__":unittest.main()
