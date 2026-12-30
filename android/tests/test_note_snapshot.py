import base64,subprocess,types,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from note_snapshot import parse,read,read_fresh,NoteSnapshotHold,PACKAGE,HELPER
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
    def test_disclosure_exact_allowlist_and_non_scrollable_region(self):
        t=tree();t[0].set("scrollable","false")
        add=ET.fromstring(ET.tostring(t[0][1]));add.set("resource-id",PACKAGE+":id/capture_add_note");add.set("text","Add note");add.set("bounds","[250,150][470,278]");t[0].append(add)
        self.assertEqual(exact_action(parse(receipt(t)),"Add note"),(360,214))
        add.set("text","Other note")
        with self.assertRaises(NoteSnapshotHold):parse(receipt(t))
    def test_finite_errors_no_payload(self):
        with self.assertRaisesRegex(NoteSnapshotHold,"HELPER_ROOT_NOT_READY"):parse(b"INSTRUMENTATION_RESULT: status=ROOT_NOT_READY\nINSTRUMENTATION_CODE: 0\n")
        with self.assertRaisesRegex(NoteSnapshotHold,"HELPER_UNKNOWN"):parse(b"INSTRUMENTATION_RESULT: status=PRIVATE\nINSTRUMENTATION_CODE: 0\n")
    def test_bounded_fresh_retry_only_confirmed_null(self):
        calls=[];retries=[];checks=[]
        def reader(serial,own):
            calls.append(serial)
            if len(calls)<3:raise NoteSnapshotHold("HELPER_ROOT_NOT_READY")
            return tree()
        read_fresh("emulator-5554",lambda:checks.append(1) or True,reader=reader,sleep=lambda _:None,on_retry=retries.append)
        self.assertEqual(len(calls),3);self.assertEqual(len(checks),6);self.assertEqual(retries,["HELPER_ROOT_NOT_READY"]*2)
        for bad in ("HELPER_ROOT_SCOPE","HELPER_ROOT_QUERY","HELPER_CONNECT","SCOPE","TIMEOUT","WINDOW"):
            seen=[]
            def fail(*a):seen.append(1);raise NoteSnapshotHold(bad)
            with self.assertRaisesRegex(NoteSnapshotHold,"^"+bad+"$"):read_fresh("emulator-5554",lambda:True,reader=fail,sleep=lambda _:self.fail())
            self.assertEqual(seen,[1])
        values=iter([True,False])
        def null(*a):raise NoteSnapshotHold("HELPER_ROOT_NOT_READY")
        with self.assertRaisesRegex(NoteSnapshotHold,"WINDOW"):read_fresh("emulator-5554",lambda:next(values),reader=null,sleep=lambda _:self.fail())
    def test_active_exact_geometry_and_read_scope(self):
        from test_product_active_ergonomics import fixture,SAFE,DPI,RING
        from product_active_ergonomics import verify_active_view,stable_action
        from product_capture_smoke import capture_ui_evidence,accepted_capture_ui
        def active(phase):
            t=fixture(phase)
            for n in t:
                for k,v in {"content-desc":"","focused":"false","focusable":"false","scrollable":"false"}.items():n.attrib.setdefault(k,v)
            return t
        for phase,label in (("recording","Microphone recording"),("paused","Paused · microphone off")):
            t=active(phase);parsed=parse(receipt(t),active=True)
            self.assertTrue(accepted_capture_ui(capture_ui_evidence(parsed),label))
            view=verify_active_view(parsed,SAFE,DPI,phase,RING)
            self.assertEqual(stable_action(view,view,"capture_pause"),(180,1110))
            calls=[]
            def runner(args,**kwargs):
                calls.append(args);return types.SimpleNamespace(stdout=receipt(t),stderr=b"")
            read("emulator-5554",lambda:True,runner,active=True)
            self.assertEqual(calls,[["adb","-s","emulator-5554","shell","-T","am","instrument","-w","-r","-e","mode","active",HELPER+"/.NoteSnapshot"]])
            for key,value in (("package","foreign"),("text","unapproved"),("resource-id",PACKAGE+":id/unknown"),("bounds","[0,0][9999,9999]")):
                bad=active(phase);bad[1].set(key,value)
                with self.assertRaises(NoteSnapshotHold):parse(receipt(bad),active=True)
            bad=active(phase);bad[-1].set("text",label+"\nPrivate other meeting")
            with self.assertRaises(NoteSnapshotHold):parse(receipt(bad),active=True)
            bad=active(phase);bad[1].set("resource-id",bad[2].get("resource-id"))
            with self.assertRaises(NoteSnapshotHold):parse(receipt(bad),active=True)
            with self.assertRaises(NoteSnapshotHold):parse(receipt(t))
        with self.assertRaises(NoteSnapshotHold):parse(receipt(tree()),active=True)
    def test_adaptive_mode_only_caption_two_exact_synthetic_badges(self):
        from test_product_active_ergonomics import fixture
        t=fixture()
        for n in t:
            for k,v in {"content-desc":"","focused":"false","focusable":"false","scrollable":"false"}.items():n.attrib.setdefault(k,v)
        def add(text,desc,bounds):
            return ET.SubElement(t,"node",{"package":PACKAGE,"resource-id":"","class":"android.widget.TextView","text":text,"content-desc":desc,"visible-to-user":"true","clickable":"false","enabled":"true","focused":"false","focusable":"false","scrollable":"false","bounds":bounds})
        cap=add("Meeting elapsed (includes breaks)","","[20,520][700,550]")
        a=add("Note\n+00:12","Persisted note entry, meeting elapsed 12 seconds including breaks","[20,180][140,270]")
        b=add("Mark\nTime ?","Persisted highlight entry, meeting elapsed unavailable","[580,180][700,270]")
        self.assertEqual(len(parse(receipt(t),active=True,adaptive=True)),10)
        calls=[]
        def run(args,**kwargs):
            calls.append(args);return types.SimpleNamespace(stdout=receipt(t),stderr=b"")
        read("emulator-5554",lambda:True,run,active=True,adaptive=True)
        self.assertIn("adaptive",calls[0])
        with self.assertRaises(NoteSnapshotHold):parse(receipt(t),active=True)
        for n,key,value in ((cap,"text","Private caption"),(a,"text","Note\n+99:99"),(b,"content-desc","Persisted photo entry, meeting elapsed unavailable"),(a,"package","foreign"),(a,"clickable","true")):
            old=n.get(key);n.set(key,value)
            with self.assertRaises(NoteSnapshotHold):parse(receipt(t),active=True,adaptive=True)
            n.set(key,old)
        t.append(ET.fromstring(ET.tostring(a)))
        with self.assertRaises(NoteSnapshotHold):parse(receipt(t),active=True,adaptive=True)
    def test_active_finite_retry_only_after_exact_owned_settling(self):
        from note_snapshot import ACTIVE_FAILURES
        for code in ACTIVE_FAILURES:
            raw=("INSTRUMENTATION_RESULT: status="+code+"\nINSTRUMENTATION_CODE: 0\n").encode("ascii")
            with self.assertRaisesRegex(NoteSnapshotHold,"^HELPER_"+code+"$"):parse(raw,active=True)
            with self.assertRaisesRegex(NoteSnapshotHold,"HELPER_UNKNOWN"):parse(raw)
            calls=[];checks=[]
            def once(serial,own):
                calls.append(serial)
                if len(calls)==1:raise NoteSnapshotHold("HELPER_"+code)
                return tree()
            if code in {"ACTIVE_MISSING","ACTIVE_SETTLING"}:
                self.assertIsNotNone(read_fresh("emulator-5554",lambda:checks.append(1) or True,reader=once,active=True,sleep=lambda _:None))
                self.assertEqual(len(calls),2);self.assertEqual(len(checks),4)
            else:
                with self.assertRaisesRegex(NoteSnapshotHold,"^HELPER_"+code+"$"):read_fresh("emulator-5554",lambda:True,reader=once,active=True,sleep=lambda _:self.fail())
                self.assertEqual(len(calls),1)
        for code in ("ACTIVE_SETTLING","ACTIVE_MISSING"):
            calls=[]
            def fail(*a):calls.append(1);raise NoteSnapshotHold("HELPER_"+code)
            with self.assertRaises(NoteSnapshotHold):read_fresh("emulator-5554",lambda:True,reader=fail,active=True,sleep=lambda _:None)
            self.assertEqual(len(calls),3)
            owner=iter((True,False))
            with self.assertRaisesRegex(NoteSnapshotHold,"WINDOW"):read_fresh("emulator-5554",lambda:next(owner),reader=fail,active=True,sleep=lambda _:self.fail())
    def test_source_scope(self):
        base=Path(__file__).resolve().parents[2];s=(base/"experiments/product-capture-smoke/note-observer/NoteSnapshot.java").read_text()
        self.assertIn("getRootInActiveWindow()",s)
        self.assertIn("for(int attempt=0;attempt<5;attempt++)",s);self.assertIn("if(root!=null)break;",s);self.assertIn("if(attempt<4)SystemClock.sleep(150);",s);self.assertIn('if(root==null){failure="ROOT_NOT_READY";throw new IllegalStateException();}',s)
        self.assertIn('failure="ROOT_SCOPE";',s)
        for bad in (".waitForIdle(","performAction(","injectInputEvent(","getWindows(","executeShellCommand("):self.assertNotIn(bad,s)
        source=(base/"experiments/product-capture-smoke/run-in-namespace.sh").read_text()
        self.assertIn('if [[ "$capture_scope" == full ]];then',source);self.assertIn('pm list instrumentation "$note_observer"',source)
if __name__=="__main__":unittest.main()
