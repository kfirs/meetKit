import unittest
import xml.etree.ElementTree as ET
from emulator_journey import exact_status, receipt_facts, appops_running, verify_manifest_permissions, PACKAGE, exact_control, scroll_bounds, status_visible, safe_progress, screen_off, screen_evidence, foreground_window, control_hit, notification_control, notification_target, notification_gesture, pause_snapshot, diagnostic_codes, HOLD_STEPS, HOLD_CAUSES, DURABLE_STATES
class ParserTests(unittest.TestCase):
    def test_exact(self):
        self.assertFalse(exact_status(ET.fromstring('<root><node package="com.inpersonmeetkit.capturetest.recordercheck" class="android.widget.TextView" text="NOT RECORDING"/></root>'),"RECORDING"))
        self.assertFalse(exact_status(ET.fromstring('<root><node package="com.inpersonmeetkit.capturetest.recordercheck" class="android.widget.Button" text="RECORDING"/></root>'),"RECORDING"))
        self.assertTrue(exact_status(ET.fromstring('<root><node package="com.inpersonmeetkit.capturetest.recordercheck" class="android.widget.TextView" text="RECORDING"/></root>'),"RECORDING"))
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
    def test_exact_scroll_controls(self):
        node=ET.fromstring(f'<root><node package="{PACKAGE}" class="android.widget.TextView" text="Resume with fresh consent" clickable="true" enabled="true"/><node package="{PACKAGE}" class="android.widget.Button" text="Resume with fresh consent" clickable="true" enabled="true" bounds="[10,100][500,180]"/><node package="{PACKAGE}" class="android.widget.ScrollView" scrollable="true" bounds="[0,50][720,1200]"/></root>')
        self.assertEqual(exact_control(node,"Resume with fresh consent").attrib["class"],"android.widget.Button")
        self.assertEqual(scroll_bounds(node),(0,50,720,1200))
        self.assertFalse(status_visible(node))
        wrong=ET.fromstring(f'<root><node package="other.app" class="android.widget.Button" text="Resume with fresh consent" clickable="true" enabled="true"/></root>')
        self.assertIsNone(exact_control(wrong,"Resume with fresh consent"))
        self.assertIsNone(scroll_bounds(wrong))
    def test_safe_stage_and_screen(self):
        self.assertEqual(safe_progress(["secret /some/raw/path","LAB_STAGE:PAUSED:TIMEOUT","LAB_STAGE:UNKNOWN:PASS","LAB_STAGE:SEALED:PASS plus raw","LAB_STAGE:STORAGE_PASS:BEGIN"]),["LAB_STAGE:PAUSED:TIMEOUT","LAB_STAGE:STORAGE_PASS:BEGIN"])
        def display(state="OFF",commit="OFF",typ="INTERNAL",size="1",ready="true",change="false"):
            return (f"Display States: size=1\n  Display Id=0\n  Display State={state}\nDisplay Devices: size={size}\n  DisplayDeviceInfo{{private id, type {typ}, state {state}, committedState {commit}, other}}\n"
                    f"Display Power State:\n  mScreenState={state}\n  mScreenReady={ready}\n"
                    f"Photonic Modulator State:\n  mActualState={commit}\n  mPendingState={state}\n  mStateChangeInProgress={change}\n").encode()
        self.assertEqual(screen_evidence(b"Display Power: callback@secret\n",display()),"OFF")
        self.assertEqual(screen_evidence(b"",display("ON","ON")),"ON")
        self.assertEqual(screen_evidence(b"",display("DOZE","DOZE")),"DOZE")
        self.assertEqual(screen_evidence(b"",display("OFF","ON")),"TRANSITION")
        self.assertEqual(screen_evidence(b"",display(ready="false")),"TRANSITION")
        self.assertEqual(screen_evidence(b"",display(change="true")),"TRANSITION")
        self.assertEqual(screen_evidence(b"",display(typ="EXTERNAL")),"UNKNOWN")
        self.assertEqual(screen_evidence(b"",display(size="2")),"MULTIPLE_DISPLAYS")
        self.assertEqual(screen_evidence(b"",display().replace(b"Display Id=0",b"Display Id=1")),"UNKNOWN")
        self.assertEqual(screen_evidence(b"",display()+b"DisplayDeviceInfo{cached other state}\n"),"OFF")
        self.assertEqual(screen_evidence(b"mInteractive=true\n",display()),"CONFLICT")
        self.assertEqual(screen_evidence(b"Display Power: state=ON\n",display()),"CONFLICT")
        self.assertEqual(screen_evidence(b"",display()+b"mActualState=ON\n"),"CONFLICT")
        self.assertFalse(screen_off(b"mInteractive=false\n"))
        self.assertFalse(screen_off(b"Display Power: state=OFF\n"))
        self.assertEqual(safe_progress(["LAB_SCREEN:OFF","LAB_SCREEN:private-id","LAB_SCREEN:TRANSITION raw"]),["LAB_SCREEN:OFF"])
    def test_hold_diagnostic_privacy(self):
        def tree(text,package=PACKAGE,cls="android.widget.TextView"):
            root=ET.Element("root")
            ET.SubElement(root,"node",{"package":package,"class":cls,"text":text})
            return root
        live="private /raw/path\nFirst hold: INPUT_CONFIRM / OWN_INPUT_NULL"
        self.assertEqual(diagnostic_codes(tree(live)),(("INPUT_CONFIRM","OWN_INPUT_NULL"),None))
        self.assertEqual(diagnostic_codes(tree(live,"other.app")),(None,None))
        self.assertEqual(diagnostic_codes(tree(live,cls="android.widget.Button")),(None,None))
        self.assertEqual(diagnostic_codes(tree(live+" secret")),(None,None))
        self.assertEqual(diagnostic_codes(tree("First hold: INPUT_CONFIRM / PRIVATE_ID")),(None,None))
        self.assertEqual(diagnostic_codes(tree(live+"\nFirst hold: RECORDER_START / IO_OTHER")),(None,None))
        receipt="Last stopped UI result: INTERRUPTED\nObserved journal state: INTERRUPTED\n"+live
        self.assertEqual(diagnostic_codes(tree(receipt),receipt_only=True),(("INPUT_CONFIRM","OWN_INPUT_NULL"),"INTERRUPTED"))
        self.assertEqual(diagnostic_codes(tree(receipt)),(None,None))
        self.assertEqual(diagnostic_codes(tree(receipt.replace("result: INTERRUPTED","result: PAUSED")),receipt_only=True),(None,None))
        self.assertEqual(diagnostic_codes(tree("Observed journal state: INTERRUPTED"),receipt_only=True),(None,None))
        self.assertEqual(safe_progress(["private /raw/path","LAB_HOLD:INPUT_CONFIRM:OWN_INPUT_NULL","LAB_HOLD:INPUT_CONFIRM:PRIVATE_ID","LAB_JOURNAL:INTERRUPTED","LAB_JOURNAL:INTERRUPTED raw"]),["LAB_HOLD:INPUT_CONFIRM:OWN_INPUT_NULL","LAB_JOURNAL:INTERRUPTED"])
    def test_window_hit_and_notification(self):
        self.assertEqual(foreground_window(f"mCurrentFocus=Window{{abc u0 {PACKAGE}/.Activity}}".encode()),"APP")
        self.assertEqual(foreground_window(b"mCurrentFocus=Window{abc u0 com.android.systemui/.Shade}"),"SYSTEM_UI")
        self.assertEqual(foreground_window(b"mCurrentFocus=Window{abc u0 com.android.permissioncontroller/.Dialog}"),"PERMISSION_DIALOG")
        self.assertEqual(foreground_window(b"mCurrentFocus=null"),"UNKNOWN")
        self.assertEqual(foreground_window(b"mCurrentFocus=Window{1ab u0 NotificationShade}"),"SYSTEM_UI")
        self.assertEqual(foreground_window(b"mCurrentFocus=Window{1ab u0 NotificationShadeFake}"),"UNKNOWN")
        self.assertEqual(foreground_window(b"mCurrentFocus=Window{1ab u0 NotificationShade}\nmCurrentFocus=null"),"UNKNOWN")
        self.assertEqual(foreground_window(b"mCurrentFocus=Window{1ab u0 NotificationShade}\nmCurrentFocus=Window{2ab u0 com.android.systemui/.Shade}"),"UNKNOWN")
        self.assertEqual(foreground_window(b"mCurrentFocus=Window{1ab u0 com.android.systemui.fake/.Shade}"),"OTHER")

        root=ET.Element("root")
        n=ET.SubElement(root,"node",{"bounds":"[0,100][720,250]"})
        self.assertEqual(control_hit(root,n,viewport=(0,120,720,250)),("VISIBLE",(360,185)))
        self.assertEqual(control_hit(root,n,viewport=(0,200,720,250)),("CLIPPED",None))
        row=ET.SubElement(root,"node",{"package":"com.android.systemui","resource-id":"com.android.systemui:id/expandableNotificationRow"})
        ET.SubElement(row,"node",{"package":"com.android.systemui","text":"MeetKit Capture Lab · RECORDING"})
        action=ET.SubElement(row,"node",{"package":"com.android.systemui","text":"Pause / release mic","clickable":"true","enabled":"true"})
        self.assertIs(notification_control(root,"Pause / release mic"),action)
        self.assertIsNone(notification_control(root,"Finish / release mic"))
        duplicate=ET.fromstring(ET.tostring(row));root.append(duplicate)
        self.assertIsNone(notification_control(root,"Pause / release mic"));root.remove(duplicate)

        self.assertEqual(safe_progress(["LAB_WINDOW:APP","LAB_HIT:VISIBLE","LAB_WINDOW:private.name","LAB_HIT:VISIBLE raw"]),["LAB_WINDOW:APP","LAB_HIT:VISIBLE"])
    def test_notification_exact_row_expand_and_action(self):
        def tree(*,expanded=False,duplicate=False,moved=False,wrong=False):
            root=ET.Element("root")
            row=ET.SubElement(root,"node",{"package":"com.android.systemui","resource-id":"com.android.systemui:id/expandableNotificationRow","bounds":"[20,180][700,650]"})
            ET.SubElement(row,"node",{"package":"com.android.systemui","text":"MeetKit Capture Lab · RECORDING" if not wrong else "Other notification"})
            if expanded:
                ET.SubElement(row,"node",{"package":"com.android.systemui","text":"Pause / release mic","clickable":"true","enabled":"true","bounds":"[100,400][400,520]" if not moved else "[110,400][410,520]"})
            else:
                ET.SubElement(row,"node",{"package":"com.android.systemui","resource-id":"android:id/expand_button","content-desc":"Expand","clickable":"true","enabled":"true","bounds":"[620,200][680,260]"})
            if duplicate:root.append(ET.fromstring(ET.tostring(row)))
            return root
        label="Pause / release mic"
        collapsed=tree();expanded=tree(expanded=True)
        self.assertEqual(notification_target(collapsed,label),("PRESENT_COLLAPSED","expand",(650,230)))
        self.assertEqual(notification_target(expanded,label),("ACTION_VISIBLE","action",(250,460)))
        self.assertEqual(notification_target(tree(wrong=True),label),("ROW_MISSING",None,None))
        self.assertEqual(notification_target(tree(duplicate=True),label),("ROW_AMBIGUOUS",None,None))
        mixed=tree(expanded=True);mixed.append(next(tree().iter("node")))
        self.assertEqual(notification_target(mixed,label),("ROW_AMBIGUOUS",None,None))
        duplicate_action=tree(expanded=True)
        row=next(duplicate_action.iter("node"))
        action=next(n for n in row.iter("node") if n.attrib.get("text")==label)
        row.append(ET.fromstring(ET.tostring(action)))
        self.assertEqual(notification_target(duplicate_action,label),("ACTION_AMBIGUOUS",None,None))
        outside_action=tree()
        ET.SubElement(outside_action,"node",{"package":"com.android.systemui","text":label,"clickable":"true","enabled":"true","bounds":"[100,400][400,520]"})
        self.assertEqual(notification_target(outside_action,label),("PRESENT_COLLAPSED","expand",(650,230)))

        noexpand=tree();next(n for n in noexpand.iter("node") if n.attrib.get("content-desc")=="Expand").set("content-desc","Collapse")
        self.assertEqual(notification_target(noexpand,label),("ACTION_MISSING",None,None))
        outside=tree();next(n for n in outside.iter("node") if n.attrib.get("content-desc")=="Expand").set("bounds","[680,200][740,260]")
        self.assertEqual(notification_target(outside,label),("EXPAND_CLIPPED",None,None))
        def run(pages):
            touches=[];markers=[];it=iter(pages)
            done=notification_gesture(label,lambda:next(it,None),touches.append,markers.append,lambda _:None)
            return done,touches,markers
        ok,taps,markers=run([(collapsed,"SYSTEM_UI"),(collapsed,"SYSTEM_UI"),(expanded,"SYSTEM_UI"),(expanded,"SYSTEM_UI")])
        self.assertTrue(ok);self.assertEqual(taps,[(650,230),(250,460)])
        self.assertIn("LAB_NOTIFICATION:PRESENT_COLLAPSED",markers)
        self.assertEqual(run([(collapsed,"SYSTEM_UI"),(collapsed,"SYSTEM_UI")]*4)[:2],(False,[(650,230)]))
        self.assertEqual(run([(collapsed,"SYSTEM_UI"),(collapsed,"APP")])[:2],(False,[]))
        self.assertEqual(run([(expanded,"SYSTEM_UI"),(tree(expanded=True,moved=True),"SYSTEM_UI")])[:2],(False,[]))
        self.assertEqual(run([(tree(duplicate=True),"SYSTEM_UI")]*6)[:2],(False,[]))
        self.assertEqual(safe_progress(["LAB_NOTIFICATION:PRESENT_COLLAPSED","LAB_NOTIFICATION:private","LAB_NOTIFICATION:ACTION_VISIBLE raw"]),["LAB_NOTIFICATION:PRESENT_COLLAPSED"])
    def test_pause_snapshot(self):
        tree=ET.Element("root")
        for text in ["FINALIZING","Microphone released. Verifying local audio.\nPhase: AAC_PCM","private /raw/path"]:
            ET.SubElement(tree,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":text})
        self.assertEqual(pause_snapshot(tree,b"RECORD_AUDIO: allow; duration=+4s"),("FINALIZING","AAC_PCM","INACTIVE"))
        self.assertEqual(pause_snapshot(None,None),("UI_UNKNOWN","UNKNOWN","UNKNOWN"))
        ET.SubElement(tree,"node",{"package":"external.app","class":"android.widget.TextView","text":"Phase: JOURNAL_SEAL"})
        self.assertEqual(pause_snapshot(tree,b"RECORD_AUDIO: allow; running"),("FINALIZING","AAC_PCM","ACTIVE"))
        ET.SubElement(tree,"node",{"package":PACKAGE,"class":"android.widget.TextView","text":"Last stopped UI result: PAUSED\nPhase: COMPLETE"})
        self.assertEqual(pause_snapshot(tree,None),("FINALIZING","AAC_PCM","UNKNOWN"))
        self.assertEqual(safe_progress(["LAB_PAUSE:WAIT:FINALIZING:AAC_PCM:INACTIVE","LAB_PAUSE:WAIT:FINALIZING:AAC_PCM:INACTIVE raw","LAB_PAUSE:WAIT:FINALIZING:SECRET:INACTIVE"]),["LAB_PAUSE:WAIT:FINALIZING:AAC_PCM:INACTIVE"])
    def test_diagnostic_enum_parity(self):
        import pathlib,re
        source=pathlib.Path(__file__).resolve().parents[1]/"src/com/inpersonmeetkit/app/CaptureLabDiagnostics.java"
        java=source.read_text()
        for name,expected in [("Step",HOLD_STEPS),("Cause",HOLD_CAUSES),("Durable",DURABLE_STATES)]:
            values=re.search(r"enum "+name+r" \{([^}]+)\}",java)[1]
            self.assertEqual(frozenset(v.strip() for v in values.split(",")),expected)
if __name__=="__main__":unittest.main()
