"""Host-only strict parser and command contract tests for non-idle observer."""
import base64,subprocess,types,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from playback_snapshot import parse_snapshot,snapshot,snapshot_fresh,wait_playback_ready,SnapshotHold,PRODUCT,COMPONENT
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
    def test_finite_receipt_reasons(self):
        base=receipt(example())
        cases=[(b"","SNAPSHOT_OUTPUT_BOUND"),(b"\xff","SNAPSHOT_OUTPUT_ENCODING"),
               (b"PRIVATE","SNAPSHOT_CODE_COUNT"),(base+base,"SNAPSHOT_CODE_COUNT"),
               (base.replace(b"snapshot=",b"private="),"SNAPSHOT_RESULT_COUNT"),
               (b"INSTRUMENTATION_RESULT: snapshot=!!!\nINSTRUMENTATION_CODE: -1\n","SNAPSHOT_BASE64"),
               (base.replace(b"CODE: -1",b"CODE: 3"),"SNAPSHOT_EXIT_CODE"),
               (b"INSTRUMENTATION_RESULT: status=PRIVATE\nINSTRUMENTATION_CODE: 0\n","SNAPSHOT_HELPER_UNKNOWN")]
        for raw,code in cases:
            with self.subTest(code=code),self.assertRaisesRegex(SnapshotHold,"^"+code+"$"):parse_snapshot(raw)
        for reason in ("ROOT_NOT_READY","ROOT_SCOPE","NODES_MISSING","TRAVERSAL","CONNECT","HELPER_FAILURE"):
            raw=("INSTRUMENTATION_RESULT: status="+reason+"\nINSTRUMENTATION_CODE: 0\n").encode()
            with self.assertRaisesRegex(SnapshotHold,"^SNAPSHOT_HELPER_"+reason+"$"):parse_snapshot(raw)
        def stderr(*a,**kw):return types.SimpleNamespace(stdout=base,stderr=b"PRIVATE")
        with self.assertRaisesRegex(SnapshotHold,"^SNAPSHOT_STDERR$"):snapshot("emulator-5554",stderr)
    def test_bounded_non_action_retry(self):
        calls=[];checks=[];sleeps=[];retries=[]
        def reader(serial):
            calls.append(serial)
            if len(calls)<3:raise SnapshotHold("SNAPSHOT_HELPER_ROOT_NOT_READY")
            return example()
        self.assertEqual(snapshot_fresh("emulator-5554",lambda:checks.append(1) or True,reader=reader,sleep=sleeps.append,on_retry=retries.append)[0].get("text"),"Playing")
        self.assertEqual(len(calls),3);self.assertEqual(len(checks),6);self.assertEqual(sleeps,[.35,.35]);self.assertEqual(retries,["SNAPSHOT_HELPER_ROOT_NOT_READY"]*2)
        def missing(serial):
            calls.append(serial);raise SnapshotHold("SNAPSHOT_HELPER_NODES_MISSING")
        with self.assertRaisesRegex(SnapshotHold,"^SNAPSHOT_HELPER_NODES_MISSING$"):
            snapshot_fresh("emulator-5554",lambda:True,reader=missing,sleep=sleeps.append)
        self.assertEqual(len(calls),6)
    def test_no_retry_for_unknown_foreign_or_malformed(self):
        for reason in ("SNAPSHOT_HELPER_ROOT_SCOPE","SNAPSHOT_HELPER_CONNECT","SNAPSHOT_HELPER_TRAVERSAL","SNAPSHOT_STDERR","SNAPSHOT_CODE_COUNT","SNAPSHOT_TIMEOUT","SNAPSHOT_VALUE"):
            calls=[]
            def fail(serial):
                calls.append(serial);raise SnapshotHold(reason)
            with self.assertRaisesRegex(SnapshotHold,"^"+reason+"$"):
                snapshot_fresh("emulator-5554",lambda:True,reader=fail,sleep=lambda _:self.fail())
            self.assertEqual(len(calls),1)
        checks=iter([True,False])
        def transient(serial):raise SnapshotHold("SNAPSHOT_HELPER_ROOT_NOT_READY")
        with self.assertRaisesRegex(SnapshotHold,"^SNAPSHOT_WINDOW$"):
            snapshot_fresh("emulator-5554",lambda:next(checks),reader=transient,sleep=lambda _:self.fail())
    def test_unexpected_reader_error_has_exact_checkpoint(self):
        steps=[]
        def fail(serial):raise TypeError("private")
        with self.assertRaises(TypeError):
            snapshot_fresh("emulator-5554",lambda:True,reader=fail,on_step=steps.append,sleep=lambda _:self.fail())
        self.assertEqual(steps,["OWN_BEFORE","INSTRUMENT"])
    def test_readonly_modal_readiness(self):
        missing=example();missing.remove(missing[-1])
        disabled=example();disabled[-1].set("enabled","false");disabled[-1].set("clickable","false")
        reads=iter((missing,disabled,example()));sleeps=[]
        result=wait_playback_ready(lambda:next(reads),"playback_play","Play",dpi=320,sleep=sleeps.append)
        self.assertEqual(result[-1].get("enabled"),"true");self.assertEqual(sleeps,[.3,.3])
        for tree,reason in ((missing,"PLAYBACK_TARGET_MISSING"),(disabled,"PLAYBACK_TARGET_DISABLED")):
            with self.assertRaisesRegex(SnapshotHold,"^"+reason+"$"):
                wait_playback_ready(lambda:tree,"playback_play","Play",dpi=320,sleep=lambda _:None)
        for field,value,reason in (("bounds","[0,0][20,20]","PLAYBACK_TARGET_GEOMETRY"),("package","foreign","PLAYBACK_TARGET_IDENTITY"),("clickable","false","PLAYBACK_TARGET_IDENTITY")):
            tree=example();tree[-1].set(field,value)
            with self.assertRaisesRegex(SnapshotHold,"^"+reason+"$"):
                wait_playback_ready(lambda:tree,"playback_play","Play",dpi=320,sleep=lambda _:self.fail())
    def test_same_connection_only_null_root_is_retried(self):
        java=(ROOT/"experiments/product-ui-smoke/observer/PlaybackSnapshot.java").read_text()
        start=java.index("for(int attempt=0;attempt<5;attempt++)")
        finish=java.index('failureCode="ROOT_SCOPE";',start)
        poll=java[start:finish]
        self.assertEqual(poll.count("getRootInActiveWindow()"),1)
        self.assertIn("if(root!=null)break;",poll)
        self.assertIn("if(attempt<4)SystemClock.sleep(150);",poll)
        self.assertIn('if(root==null){failureCode="ROOT_NOT_READY";throw new IllegalStateException();}',poll)
        self.assertIn('if(!PRODUCT.contentEquals(root.getPackageName())) { root.recycle();throw new IllegalStateException(); }',java[finish:])
        self.assertEqual(java.count("getUiAutomation("),1)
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
        self.assertIn('first=sample_player("Playing")',host);self.assertIn('second=sample_player("Ready or paused")',host)
        wrapper=(ROOT/"experiments/product-ui-smoke/run-in-namespace.sh").read_text()
        self.assertIn('observer=com.meetmekit.syntheticobserver',wrapper)
        self.assertIn('pm list instrumentation "$observer"',wrapper)
        self.assertIn('adb_local uninstall "$observer"',wrapper)
        self.assertIn('[[ "${observer_remote%% *}" == "$observer_sha" ]]',wrapper)

if __name__=="__main__":unittest.main()
