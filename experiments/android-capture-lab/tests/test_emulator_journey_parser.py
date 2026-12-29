import unittest
import xml.etree.ElementTree as ET
from emulator_journey import exact_status, receipt_facts, appops_running, verify_manifest_permissions, PACKAGE
class ParserTests(unittest.TestCase):
    def test_exact(self):
        self.assertFalse(exact_status(ET.fromstring('<root><node class="android.widget.TextView" text="NOT RECORDING"/></root>'),"RECORDING"))
        self.assertFalse(exact_status(ET.fromstring('<root><node class="android.widget.Button" text="RECORDING"/></root>'),"RECORDING"))
        self.assertTrue(exact_status(ET.fromstring('<root><node class="android.widget.TextView" text="RECORDING"/></root>'),"RECORDING"))
    def test_receipt(self):
        text="Last stopped UI result: SEALED\nObserved journal state: SEALED\nVERIFIED_SEGMENTS: 2\nVERIFIED_TOTAL_MS: 10000\nVERIFIED_TOTAL_BYTES: 2000\nSEAL_METHOD_RETURNED: 1"
        self.assertEqual(receipt_facts(text)["VERIFIED_SEGMENTS"],2)
        for wrong in [text.replace("VERIFIED_SEGMENTS: 2","VERIFIED_SEGMENTS: 0"),text.replace("VERIFIED_TOTAL_MS: 10000","VERIFIED_TOTAL_MS: 0"),text.replace("VERIFIED_TOTAL_BYTES: 2000","VERIFIED_TOTAL_BYTES: 0"),text.replace("journal state: SEALED","journal state: UNKNOWN"),text+"\nVERIFIED_SEGMENTS: 2"]:
            self.assertIsNone(receipt_facts(wrong))
    def test_appops(self):
        self.assertIs(appops_running(b"RECORD_AUDIO: allow; time=+1s ago; running"),True)
        self.assertIs(appops_running(b"RECORD_AUDIO: allow; time=+1s ago; duration=+5s"),False)
        self.assertIsNone(appops_running(b"No operations."))
        self.assertIsNone(appops_running(b"RECORD_AUDIO: deny"))
    def test_fresh_manifest(self):
        p="package: "+PACKAGE+"\n"+"\n".join("uses-permission: name='"+x+"'" for x in ["android.permission.RECORD_AUDIO","android.permission.FOREGROUND_SERVICE","android.permission.FOREGROUND_SERVICE_MICROPHONE","android.permission.POST_NOTIFICATIONS"])
        verify_manifest_permissions(p)
        for changed in [p.replace(PACKAGE,"other.app"),p+"\nuses-permission: name='android.permission.INTERNET'",p.replace("android.permission.POST_NOTIFICATIONS","android.permission.CAMERA")]:
            with self.assertRaises(SystemExit):verify_manifest_permissions(changed)
if __name__=="__main__":unittest.main()
