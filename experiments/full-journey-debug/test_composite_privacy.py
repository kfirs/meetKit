import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from verify_composite_privacy import *
BASE=Path(__file__).resolve().parents[2]/"android/app/src/main/res/xml"
def dump(root,child=None,domains=sorted(DOMAINS)):
    def entries(depth):
        return "".join(" "*depth+"E: exclude (line=4)\n"+" "*(depth+2)+f'A: domain="{d}" (Raw: "{d}")\n'+" "*(depth+2)+'A: path="." (Raw: ".")\n' for d in domains)
    t=f"E: {root} (line=2)\n"
    if child is None:return t+entries(2)
    for c in child:t+=f"  E: {c} (line=3)\n"+entries(4)
    return t
class Test(unittest.TestCase):
    def test_exact_xml_pair(self):check_xml(ET.parse(BASE/"backup_rules.xml").getroot(),ET.parse(BASE/"data_extraction_rules.xml").getroot())
    def test_compiled_pair(self):
        check_xml(compiled_xml(dump("full-backup-content")),compiled_xml(dump("data-extraction-rules",["cloud-backup","device-transfer"])))
    def test_bad_domains_and_duplicate(self):
        for ds in [sorted(DOMAINS)[:-1], sorted(DOMAINS)+["file"],sorted(DOMAINS)[:-1]+["bogus"]]:
            with self.assertRaises(ValueError):check_xml(compiled_xml(dump("full-backup-content",domains=ds)),compiled_xml(dump("data-extraction-rules",["cloud-backup","device-transfer"])))
    def test_resource_bindings(self):
        m=" A: android:fullBackupContent(0x010104eb)=@0x7f040000\n A: android:dataExtractionRules(0x0101063e)=@0x7f040001\n"
        r=f" spec resource 0x7f040000 {PACKAGE}:xml/backup_rules: flags=0x00000000\n spec resource 0x7f040001 {PACKAGE}:xml/data_extraction_rules: flags=0x00000000\n"
        check_refs(m,r)
        for bad in [m.replace("0x7f040000","0x7f040002"),m+m,m.splitlines()[0]]:
            with self.assertRaises(ValueError):check_refs(bad,r)
if __name__=="__main__":unittest.main()
