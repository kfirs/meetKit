import base64,subprocess,types,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from note_snapshot import parse,read,NoteSnapshotHold,PACKAGE,HELPER
from product_capture_smoke import note_action_geometry,verify_editable_focus,exact_action
def tree():
    root=ET.Element("hierarchy")
    defaults=dict(package=PACKAGE,**{"visible-to-user":"true","clickable":"false","enabled":"true","focused":"false","focusable":"false","scrollable":"false"})
    scroll=ET.SubElement(root,"node",dict(defaults,**{"resource-id":"","class":"android.widget.ScrollView","text":"","content-desc":"","bounds":"[20,100][700,1100]","scrollable":"true"}))
    ET.SubElement(scroll,"node",dict(defaults,**{"resource-id":PACKAGE+":id/capture_note","class":"android.widget.EditText","text":"Synthetic fixture note A","content-desc":"Quick note","bounds":"[40,300][680,420]","clickable":"true","focusable":"true","focused":"true"}))
    for id,label,y in (("capture_save_note","Save note",450),("capture_mark","Mark important moment",600)):
        ET.SubElement(scroll,"node",dict(defaults,**{"resource-id":PACKAGE+":id/"+id,"class":"android.widget.Button","text":label,"content-desc":"","bounds":f"[30,{y}][690,{y+120}]","clickable":"true"}))
    return root
def receipt(t):return b"INSTRUMENTATION_RESULT: snapshot="+base64.b64encode(ET.tostring(t))+b"\nINSTRUMENTATION_CODE: -1\n"
class Tests(unittest.TestCase):
    def test_existing_exact_touch_and_focus_contract(self):
        t=parse(receipt(tree()))
        self.assertEqual(note_action_geometry(t),((40,300,680,420),(20,100,700,1100)))
        self.assertTrue(verify_editable_focus(t,"Quick note","Synthetic fixture note A"))
        self.assertEqual(exact_action(t,"Save note"),(360,510));self.assertEqual(exact_action(t,"Mark important moment"),(360,660))
    def test_foreign_unknown_text_duplicate_geometry_hold(self):
        for k,v in (("package","foreign"),("text","private"),("resource-id",PACKAGE+":id/secret"),("bounds","[0,0][9999,9999]")):
            t=tree();t[0][0].set(k,v)
            with self.assertRaises(NoteSnapshotHold):parse(receipt(t))
        t=tree();t[0].append(t[0][0])
        with self.assertRaises(NoteSnapshotHold):parse(receipt(t))
    def test_exact_owned_command_no_foreign_retry(self):
        calls=[]
        def runner(args,**kwargs):
            calls.append(args);self.assertEqual(args,["adb","-s","emulator-5554","shell","-T","am","instrument","-w","-r",HELPER+"/.NoteSnapshot"]);self.assertEqual(kwargs["timeout"],8)
            return types.SimpleNamespace(stdout=receipt(tree()),stderr=b"")
        read("emulator-5554",lambda:True,runner)
        with self.assertRaisesRegex(NoteSnapshotHold,"WINDOW"):read("emulator-5554",lambda:False,runner)
        self.assertEqual(len(calls),1)
        values=iter([True,False])
        with self.assertRaisesRegex(NoteSnapshotHold,"WINDOW"):read("emulator-5554",lambda:next(values),runner)
        self.assertEqual(len(calls),2)
    def test_finite_errors_no_payload(self):
        with self.assertRaisesRegex(NoteSnapshotHold,"HELPER_ROOT"):parse(b"INSTRUMENTATION_RESULT: status=ROOT\nINSTRUMENTATION_CODE: 0\n")
        with self.assertRaisesRegex(NoteSnapshotHold,"HELPER_UNKNOWN"):parse(b"INSTRUMENTATION_RESULT: status=PRIVATE\nINSTRUMENTATION_CODE: 0\n")
    def test_source_scope(self):
        base=Path(__file__).resolve().parents[2];s=(base/"experiments/product-capture-smoke/note-observer/NoteSnapshot.java").read_text()
        self.assertIn("getRootInActiveWindow()",s)
        for bad in (".waitForIdle(","performAction(","injectInputEvent(","getWindows(","executeShellCommand("):self.assertNotIn(bad,s)
        source=(base/"experiments/product-capture-smoke/run-in-namespace.sh").read_text()
        self.assertIn('if [[ "$capture_scope" == full ]];then',source);self.assertIn('pm list instrumentation "$note_observer"',source)
if __name__=="__main__":unittest.main()
