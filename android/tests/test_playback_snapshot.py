"""Host-only strict parser and command contract tests for non-idle observer."""
import base64,subprocess,types,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from playback_snapshot import parse_snapshot,snapshot,SnapshotHold,PRODUCT,COMPONENT
ROOT=Path(__file__).resolve().parents[2]

def example():
    root=ET.Element("hierarchy")
    for key,label,klass,click in (("playback_status","Playing","TextView","false"),("playback_time","Position 0:03 · Duration 0:24","TextView","false"),("playback_pause","Pause","Button","true"),("playback_play","Play","Button","true")):
        ET.SubElement(root,"node",{"package":PRODUCT,"resource-id":PRODUCT+":id/"+key,"class":"android.widget."+klass,"text":label,"content-desc":"","visible-to-user":"true","enabled":"true","clickable":click,"bounds":"[20,100][500,220]"})
    return root
def receipt(root,code=-1):
    return b"INSTRUMENTATION_RESULT: snapshot="+base64.b64encode(ET.tostring(root))+b"\nINSTRUMENTATION_CODE: "+str(code).encode()+b"\n"

class SnapshotTests(unittest.TestCase):
    def test_actual_state_and_time_bound(self):
        r=parse_snapshot(receipt(example()))
        self.assertEqual(r[0].get("text"),"Playing");self.assertEqual(r[1].get("text"),"Position 0:03 · Duration 0:24")
    def test_scope_and_values_fail_closed(self):
        for key,value in (("package","other.private"),("resource-id",PRODUCT+":id/secret"),("text","PRIVATE"),("bounds","[0,0][0,0]"),("class","android.widget.EditText")):
            root=example();root[0].set(key,value)
            with self.assertRaises(SnapshotHold):parse_snapshot(receipt(root))
        for invalid in (receipt(example(),0),b"PRIVATE",receipt(example())+receipt(example()),receipt(example()).replace(b"snapshot=",b"private=")):
            with self.assertRaises(SnapshotHold):parse_snapshot(invalid)
        root=example();root.append(ET.fromstring(ET.tostring(root[0])))
        with self.assertRaises(SnapshotHold):parse_snapshot(receipt(root))
    def test_exact_readonly_self_instrumentation(self):
        calls=[]
        def runner(args,**kwargs):
            calls.append(args)
            self.assertEqual(args,["adb","-s","emulator-5554","shell","-T","am","instrument","-w","-r",COMPONENT])
            self.assertTrue(kwargs["check"]);self.assertEqual(kwargs["timeout"],8)
            return types.SimpleNamespace(stdout=receipt(example()),stderr=b"")
        self.assertEqual(snapshot("emulator-5554",runner)[0].get("text"),"Playing")
        with self.assertRaisesRegex(SnapshotHold,"SNAPSHOT_SCOPE"):snapshot("foreign",runner)
        self.assertEqual(len(calls),1)
        def failed(*a,**kw):raise subprocess.TimeoutExpired("PRIVATE",8)
        with self.assertRaisesRegex(SnapshotHold,"^SNAPSHOT_TIMEOUT$"):snapshot("emulator-5554",failed)
    def test_source_is_test_only_and_no_idle_wait_or_controls(self):
        java=(ROOT/"experiments/product-ui-smoke/observer/PlaybackSnapshot.java").read_text()
        self.assertIn("getRootInActiveWindow()",java)
        self.assertNotIn(".waitForIdle(",java);self.assertNotIn("performAction(",java);self.assertNotIn("injectInputEvent(",java)
        self.assertNotIn("getWindows(",java);self.assertNotIn("executeShellCommand(",java)
        self.assertIn("root.getPackageName()",java)
        host=(ROOT/"android/tests/product_settings_smoke.py").read_text()
        self.assertIn('non_idle=stage in {"MEDIA_PLAY","MEDIA_PAUSE"}',host)
        self.assertIn('read_own_tree=playback_tree if non_idle else tree',host)
        self.assertIn('phase="TAP";read("input","tap",str(x),str(y));phase="AFTER"',host)
        self.assertIn("first=player_label(playback_tree())",host)
        wrapper=(ROOT/"experiments/product-ui-smoke/run-in-namespace.sh").read_text()
        self.assertIn('observer=com.meetmekit.syntheticobserver',wrapper)
        self.assertIn('pm list instrumentation "$observer"',wrapper)
        self.assertIn('adb_local uninstall "$observer"',wrapper)
        self.assertIn('[[ "${observer_remote%% *}" == "$observer_sha" ]]',wrapper)

if __name__=="__main__":unittest.main()
