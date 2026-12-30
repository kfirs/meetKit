import base64,hashlib,pathlib,sys,struct,unittest,xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"codec"))
from verify import observation,packet_failure_facts,PACKAGE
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
    def test_pure_transitive_core_build_parity(self):
        # Both APKs compile the same validator-facing canonical layer; a new
        # transitive helper must not be omitted from the independent codec build.
        import re
        recorder=(ROOT/"build.sh").read_text()
        codec=(ROOT/"codec/build.sh").read_text()
        def core_sources(script):
            found=re.findall(r'"\$core"/\{([^}]+)\}\.java',script)
            self.assertEqual(len(found),1)
            return found[0].split(",")
        shared=core_sources(recorder)
        self.assertEqual(shared,core_sources(codec))
        self.assertTrue({"CanonicalPhotoStaging","CanonicalStageReview","SelectedMeetingCompanion"}<=set(shared))
        for forbidden in ("MainActivity","CaptureLabActivity","CaptureLabService","CaptureLabRecorder","PhotoProvider","AndroidCanonicalCompanion","UploadJob"):
            self.assertNotIn(forbidden,codec)
    def test_fixture_pin(self):
        codec=ROOT/"codec";raw=base64.b64decode("".join((codec/"synthetic-silence.m4a.b64").read_text().splitlines()),validate=True)
        pin=(codec/"fixture.sha256").read_text().split()[0]
        self.assertEqual(hashlib.sha256(raw).hexdigest(),pin)
        self.assertIn(pin,(codec/"build.sh").read_text())
        self.assertIn(pin,(codec/"src/com/inpersonmeetkit/app/CodecProbeActivity.java").read_text())
        self.assertEqual(len(raw),2335)
        self.assertEqual(raw[4:8],b"ftyp")
    def test_fixture_edit_list(self):
        data=base64.b64decode("".join((ROOT/"codec/synthetic-silence.m4a.b64").read_text().splitlines()),validate=True)
        found={}
        def walk(lo,hi):
            while lo+8<=hi:
                size,kind=struct.unpack_from(">I4s",data,lo)
                self.assertGreaterEqual(size,8);self.assertLessEqual(lo+size,hi)
                if kind in (b"moov",b"trak",b"edts",b"mdia",b"minf",b"stbl"):walk(lo+8,lo+size)
                if kind in (b"elst",b"mdhd",b"stsz"):
                    self.assertNotIn(kind,found);found[kind]=lo
                lo+=size
            self.assertEqual(lo,hi)
        walk(0,len(data))
        elst,mdhd,stsz=[found[x] for x in (b"elst",b"mdhd",b"stsz")]
        self.assertEqual(struct.unpack_from(">B3sIIihh",data,elst+8),(0,b"\0\0\0",1,12000,1024,1,0))
        self.assertEqual(struct.unpack_from(">II",data,mdhd+20),(16000,193024))
        self.assertEqual(struct.unpack_from(">II",data,stsz+12),(0,189))
        self.assertEqual(struct.unpack_from(">189I",data,stsz+20),(21,)+(4,)*188)
        self.assertEqual(-(1024*1000000)//16000,-64000)
    def test_exact_probe_observation(self):
        root=ET.Element("root")
        for text in ("CODEC_PASS","Probe phase: COMPLETE\nraw /private/path"):
            ET.SubElement(root,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":text})
        self.assertEqual(observation(root),("CODEC_PASS","COMPLETE","UNKNOWN","UNKNOWN"))
        ET.SubElement(root,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":"CODEC_HOLD"})
        self.assertEqual(observation(root),("UNKNOWN","COMPLETE","UNKNOWN","UNKNOWN"))
        other=ET.Element("root");ET.SubElement(other,"node",{"package":"other","class":"android.widget.TextView","text":"CODEC_PASS"})
        self.assertEqual(observation(other),("UNKNOWN","UNKNOWN","UNKNOWN","UNKNOWN"))
    def test_packet_facts_only_synthetic_failure(self):
        tree=ET.Element("root")
        for text in ("CODEC_HOLD","Probe phase: VALID_FIXTURE\nFirst hold: AAC_PACKET / AAC_PACKET_INVALID\nFIRST_PACKET_PTS_US: -64000\nLAST_PACKET_PTS_US: -64000\nLAST_PACKET_BYTES: 21\nsecret /raw/path"):
            ET.SubElement(tree,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":text})
        self.assertEqual(packet_failure_facts(tree),{"FIRST_PACKET_PTS_US":-64000,"LAST_PACKET_PTS_US":-64000,"LAST_PACKET_BYTES":21})
        ET.SubElement(tree,"node",{"package":"other","class":"android.widget.TextView","text":"LAST_PACKET_BYTES: 999"})
        self.assertEqual(packet_failure_facts(tree)["LAST_PACKET_BYTES"],21)
        ET.SubElement(tree,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":"LAST_PACKET_BYTES: 22"})
        self.assertEqual(packet_failure_facts(tree),{})
if __name__=="__main__":unittest.main()
