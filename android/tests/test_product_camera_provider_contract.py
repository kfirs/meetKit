import base64,copy,hashlib,io,json,re,sys,unittest,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
import product_camera_provider_contract as C
import product_camera_provider_smoke as H
import local_export_proof as E

M="00000000-0000-0000-0000-000000000001";P="00000000-0000-0000-0000-000000000002";Q="00000000-0000-0000-0000-000000000003"
A="00000000-0000-0000-0000-000000000004";B="00000000-0000-0000-0000-000000000005"
JPEG,LATE=C.fixture_bytes()
def item(pid,kind,contents):
    return {"id":pid,"kind":kind,"filename":pid+(".jpg" if kind=="photo" else ".m4a"),"mime":"image/jpeg" if kind=="photo" else "audio/mp4","size_bytes":len(contents),"sha256":hashlib.sha256(contents).hexdigest(),"captured_at":"2026-12-29T10:00:00Z"}
def manifest():
    return {"meeting_id":M,"title":C.TITLE,"consent":True,"automatic_upload":False,"camera_original_upload_opt_in":False,"recovery_required":True,"state":"recording","endpoint":"","token_key":"","started_at":"2026-12-29T10:00:00Z","items":[],"retained_camera_sources":[{"id":P,"retention":"unverified camera source; no cleanup proof"}]}
def enc(j):return json.dumps(j).encode()
def photo_pending(j,pid,request):
    j["open_photo"]={"id":pid,"request":request,"stage_version":1,"filename":pid+".jpg"}
def fixture_record(two=True):
    j=manifest();j["items"]=[item(P,"photo",JPEG)]
    if two:j["retained_camera_sources"].append({"id":Q,"retention":"unverified camera source; no cleanup proof"})
    return j
def fixture_export():
    j=fixture_record();j.update(state="finished",delivery="local (recovery)",ended_at="2026-12-29T10:03:00Z")
    j["items"] += [item(A,"audio",b"A"),item(B,"audio",b"B")]
    exported={k:j[k] for k in ("meeting_id","title","started_at","ended_at","consent","items")}
    exported.update(recovery_required=True,unverified_local_media=[],retained_unverified_camera_source_count=2)
    files={"meeting.json":enc(exported),P+".jpg":JPEG,A+".m4a":b"A",B+".m4a":b"B"}
    return j,files
def zipped(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        for n,v in files.items():z.writestr(n,v)
    return b.getvalue()
def node(**a):
    return ET.Element("node",{k.replace("_","-"):str(v) for k,v in a.items()})
class Contract(unittest.TestCase):
    def test_pending_and_stale(self):
        j=manifest();photo_pending(j,P,0x4000)
        self.assertEqual(C.pending(enc(j),M,[]),(P,0x4000))
        j=fixture_record();photo_pending(j,Q,0x4001)
        self.assertEqual(C.pending(enc(j),M,[(P,0x4000)]),(Q,0x4001))
        j["open_photo"]["request"]=0x4000
        with self.assertRaises(C.CameraHold):C.pending(enc(j),M,[(P,0x4000)])
        j["open_photo"]["request"]=0x4001;j["open_photo"]["filename"]=P+".jpg"
        with self.assertRaises(C.CameraHold):C.pending(enc(j),M,[(P,0x4000)])
    def test_local_only_and_exact_snapshot(self):
        j=fixture_record()
        self.assertEqual(C.snapshot(enc(j),M,[(P,0x4000),(Q,0x4001)],"recording")["sha256"],hashlib.sha256(JPEG).hexdigest())
        bad=copy.deepcopy(j);bad["automatic_upload"]=True
        with self.assertRaises(C.CameraHold):C.snapshot(enc(bad),M,[(P,0x4000),(Q,0x4001)])
        bad=copy.deepcopy(j);bad["items"].append(item(Q,"photo",JPEG))
        with self.assertRaises(C.CameraHold):C.snapshot(enc(bad),M,[(P,0x4000),(Q,0x4001)])
        bad=copy.deepcopy(j);bad["items"][0]["sha256"]=hashlib.sha256(JPEG+LATE).hexdigest()
        with self.assertRaises(C.CameraHold):C.snapshot(enc(bad),M,[(P,0x4000),(Q,0x4001)])
    def test_resolver_focus_and_button(self):
        raw="mCurrentFocus=Window{a1 u0 android/com.android.internal.app.ResolverActivity}\nmFocusedApp=ActivityRecord{a2 u0 android/com.android.internal.app.ResolverActivity t7}"
        self.assertEqual(C.exact_component(raw),C.RESOLVER_COMPONENT)
        self.assertIsNone(C.exact_component(raw+"\n"+raw))
        self.assertIsNone(C.exact_component(raw.splitlines()[0]))
        self.assertIsNone(C.exact_component(raw.replace("mFocusedApp=ActivityRecord{a2 u0 android/com.android.internal.app.ResolverActivity","mFocusedApp=ActivityRecord{a2 u0 com.inpersonmeetkit.app/.MainActivity")))
        root=node(package="android",clickable="true",enabled="true",bounds="[0,0][320,128]",selected="true")
        root.append(node(package="android",text=C.FIXTURE_LABEL,bounds="[10,10][310,118]"))
        self.assertEqual(C.resolver_row(root),(0,0,320,128));self.assertTrue(C.resolver_selected(root))
        root.set("selected","false");self.assertFalse(C.resolver_selected(root))
        root.append(node(package="android",text=C.FIXTURE_LABEL,bounds="[10,10][310,118]"))
        with self.assertRaises(C.CameraHold):C.resolver_row(root)
        button=node(package="android",text="JUST ONCE",class_="android.widget.Button",resource_id="android:id/button_once",bounds="[100,100][300,200]",clickable="true",enabled="true")
        button.set("class",button.attrib.pop("class-"))
        self.assertEqual(C.button(button,"android","Just once","android:id/button_once"),(100,100,300,200))
        self.assertIsNone(C.button(button,"android","Just once","android:id/button_always"))
    def test_native_bounds_and_overlay(self):
        safe=(0,48,720,1220);one=(100,100,300,200)
        self.assertEqual(C.stable_bounds(one,one,safe,safe,48,320),(200,150))
        with self.assertRaises(C.CameraHold):C.stable_bounds(one,(110,110,290,190),safe,safe,32,320) # same center, changed bounds
        with self.assertRaises(C.CameraHold):C.stable_bounds(one,one,safe,(0,50,720,1220),32,320)
        with self.assertRaises(C.CameraHold):C.stable_bounds((100,20,300,120),(100,20,300,120),safe,safe,32,320)
        with self.assertRaises(C.CameraHold):C.stable_bounds((100,100,180,180),(100,100,180,180),safe,safe,48,320)
        root=node(package=C.FIXTURE,bounds="[0,48][720,1220]")
        root.append(node(package="com.android.systemui",bounds="[0,0][720,48]"))
        self.assertIs(C.safe_tree(root,C.FIXTURE,safe),root)
        root.append(node(package="com.android.systemui",bounds="[0,20][720,200]"))
        with self.assertRaises(C.CameraHold):C.safe_tree(root,C.FIXTURE,safe)
        root.remove(root[-1]);root.append(node(package="com.android.permissioncontroller",bounds="[0,0][720,30]"))
        with self.assertRaises(C.CameraHold):C.safe_tree(root,C.FIXTURE,safe)
    def test_exact_duplicate_caption_photo_modal_and_return(self):
        safe=(0,48,720,1220);p=C.PACKAGE;root=node(package=p)
        def add(rid,cls,geometry,text="",desc="",enabled="true",clickable="false"):
            n=node(package=p,resource_id=rid,bounds=geometry,text=text,content_desc=desc,enabled=enabled,clickable=clickable)
            n.set("class",cls);root.append(n);return n
        title=add("android:id/alertTitle","android.widget.TextView","[100,100][620,160]","Saved local photo")
        caption=add("android:id/message","android.widget.TextView","[100,170][620,230]","Saved local photo")
        image=add(p+":id/photo_image","android.widget.ImageView","[100,240][620,800]",desc="Saved local photo")
        close=add(p+":id/photo_close","android.widget.Button","[500,820][680,940]","Close","Close",clickable="true")
        one=C.photo_modal(root,safe,320);self.assertEqual(one,((100,100,620,160),(100,170,620,230),(100,240,620,800),(500,820,680,940)))
        self.assertFalse(C.exact_visible(root,p,"Saved local photo")) # legacy false-negative
        title.set("resource-id","android:id/title");self.assertIsNone(C.photo_modal(root,safe,320));title.set("resource-id","android:id/alertTitle")
        image.set("content-desc","Unverified partial photo");self.assertIsNone(C.photo_modal(root,safe,320));image.set("content-desc","Saved local photo")
        close.set("bounds","[500,1160][680,1280]");self.assertIsNone(C.photo_modal(root,safe,320));close.set("bounds","[500,820][680,940]")
        root.append(ET.fromstring(ET.tostring(title)))
        with self.assertRaises(C.CameraHold):C.photo_modal(root,safe,320)
        root.remove(root[-1])
        desc="View local photo, Saved local photo, 2026-12-29T10:00:00Z"
        self.assertEqual(C.photo_return_evidence(root,safe,desc),"MODAL")
        for n in list(root):root.remove(n)
        self.assertEqual(C.photo_return_evidence(root,safe,desc),"NOT_READY")
        head=add(p+":id/history_selected_heading","android.widget.TextView","[50,80][660,150]",C.TITLE)
        back=add(p+":id/history_back","android.widget.Button","[50,160][660,260]","Back to previous meetings",clickable="true")
        self.assertEqual(C.photo_return_evidence(root,safe,desc),"HEADER_BACK_VISIBLE")
        head.set("text","Wrong meeting")
        with self.assertRaises(C.CameraHold):C.photo_return_evidence(root,safe,desc)
        head.set("text",C.TITLE)
        row=add(p+":id/photo_view","android.widget.Button","[50,300][660,420]","View local photo",desc,clickable="true")
        self.assertEqual(C.photo_return_evidence(root,safe,desc),"ROW_VISIBLE")
        self.assertEqual(C.button(root,p,"View local photo",p+":id/photo_view",description=desc),(50,300,660,420))
        self.assertIsNone(C.button(root,p,"View local photo",p+":id/photo_view",description="wrong"))
    def test_document_destination(self):
        p="com.android.documentsui";root=node(package=p)
        title=node(package=p,text="meetkit-"+M+".zip",resource_id="android:id/title",bounds="[10,100][500,200]")
        title.set("class","android.widget.EditText");root.append(title)
        toolbar=node(package=p,resource_id=p+":id/toolbar",bounds="[0,48][720,150]")
        toolbar.append(node(package=p,text="Downloads",bounds="[10,50][500,100]"));root.append(toolbar)
        save=node(package=p,text="Save",resource_id="android:id/button1",bounds="[500,800][700,920]",enabled="true",clickable="true")
        save.set("class","android.widget.Button");root.append(save)
        safe=(0,48,720,1220);filename=title.get("text")
        self.assertEqual(E.picker_save_target(root,p,filename,safe,320),((600,860),(500,800,700,920)))
        toolbar[0].set("text","Pictures")
        with self.assertRaises(E.Hold):E.picker_save_target(root,p,filename,safe,320)
        toolbar[0].set("text","Downloads");title.set("text","other.zip")
        with self.assertRaises(E.Hold):E.picker_save_target(root,p,filename,safe,320)
        raw="mCurrentFocus=Window{a1 u0 com.android.documentsui/.picker.PickActivity}\nmFocusedApp=ActivityRecord{a2 u0 com.android.documentsui/.picker.PickActivity t7}"
        self.assertEqual(E.picker_window(raw),p)
        self.assertIsNone(E.picker_window(raw.splitlines()[0]))
    def test_zip_exact_and_no_stage(self):
        j,files=fixture_export();req=[(P,0x4000),(Q,0x4001)]
        C.validate_zip(zipped(files),enc(j),M,req)
        bad=dict(files);bad[Q+".camera.tmp"]=LATE
        with self.assertRaises(C.CameraHold):C.validate_zip(zipped(bad),enc(j),M,req)
        bad=dict(files);bad[P+".jpg"]=JPEG+LATE
        with self.assertRaises(C.CameraHold):C.validate_zip(zipped(bad),enc(j),M,req)
        bad=dict(files);meta=json.loads(bad["meeting.json"]);meta["retained_unverified_camera_source_count"]=0;bad["meeting.json"]=enc(meta)
        with self.assertRaises(C.CameraHold):C.validate_zip(zipped(bad),enc(j),M,req)
    def test_synthetic_source_and_hardware_guards(self):
        lane=Path(__file__).resolve().parents[2]/"experiments/product-camera-provider-smoke"
        tree=ET.parse(lane/"fixture/AndroidManifest.xml").getroot();self.assertFalse(tree.findall("uses-permission"));self.assertEqual(len(tree.findall("./application/activity/intent-filter")),1)
        src=(lane/"fixture/SyntheticCameraActivity.java").read_text()
        self.assertIn("PRODUCT.equals(getCallingPackage())",src);self.assertIn('openFileDescriptor(exact,"rw")',src);self.assertIn('openFileDescriptor(exact,"r")',src)
        self.assertNotIn("android.hardware.camera",src);self.assertNotIn("android.media.AudioRecord",src)
        self.assertEqual(base64.b64decode(re.search(r'FIXTURE_B64="([A-Za-z0-9+/=]+)"',src).group(1),validate=True),JPEG)
        child=(lane/"run-in-namespace.sh").read_text()
        self.assertIn("-camera-back none -camera-front none",child)
        self.assertNotIn("am start",child)
        self.assertIn("camera-provider",(lane/"ci-product-capture-once.sh").read_text())
    def test_late_finite_status_and_independent_bytes(self):
        for accepted in (True,False):
            phase="SAVE" if accepted else "CANCEL"
            for append in ("OK","FAILED"):
                for closed in ("OK","FAILED"):
                    for reopen in ("DENIED","OPEN","UNKNOWN"):
                        status=phase+"_APPEND_"+append+"_CLOSE_"+closed+"_REOPEN_"+reopen
                        self.assertEqual(C.late_receipt(status.encode(),accepted),status)
            self.assertEqual(C.late_receipt(("CANCEL" if accepted else "SAVE").encode()+b"_APPEND_OK_CLOSE_OK_REOPEN_DENIED",accepted),"WRONG_PHASE")
            for bad in (b"HOLD",b"SAVE_APPEND_OK",b"private data",b"x"*65,b"\xff"):
                self.assertEqual(C.late_receipt(bad,accepted),"INVALID")
            for absent in (None,b""):self.assertEqual(C.late_receipt(absent,accepted),"UNAVAILABLE")
        self.assertEqual(C.late_bytes(JPEG+LATE,JPEG+LATE,JPEG),"EXACT")
        self.assertEqual(C.late_bytes(JPEG,JPEG+LATE,JPEG),"INITIAL")
        self.assertEqual(C.late_bytes(LATE,JPEG+LATE,JPEG),"OTHER")
        self.assertEqual(C.late_bytes(JPEG,JPEG),"EXACT")
        self.assertEqual(C.late_bytes(JPEG+LATE,JPEG),"OTHER")
    def test_receipt_probe_missing_vs_existing(self):
        self.assertEqual(C.late_receipt_probe(b"ABSENT",True),"ABSENT")
        positive=b"SAVE_APPEND_OK_CLOSE_OK_REOPEN_DENIED"
        self.assertEqual(C.late_receipt_probe(b"PRESENT\n"+positive,True),positive.decode())
        for raw in (b"",b"INVALID",b"head: no such file",b"PRESENT\n",b"PRESENT\n"+positive+b"\n",b"PRESENT\n"+b"X"*65):
            self.assertEqual(C.late_receipt_probe(raw,True),"INVALID")
        self.assertEqual(C.late_receipt_probe(b"PRESENT\n"+positive,False),"WRONG_PHASE")
        source=(Path(__file__).resolve().parent/"product_camera_provider_smoke.py").read_text()
        helper=source.split("def wait_late(",1)[1].split("def stage_begin(",1)[0]
        self.assertIn('"shell","-T"',helper);self.assertIn('stderr=subprocess.PIPE',helper);self.assertIn('check=True',helper)
        self.assertIn('if observed!="ABSENT":status=observed;break',helper)
        self.assertNotIn('adb("exec-out"',helper)
        self.assertIn('"shell_v2" in adb("features")',source)

    def test_real_shell_receipt_publication(self):
        import subprocess,tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/"files";folder.mkdir();target=folder/("receipt-"+P)
            cmd=C.receipt_probe_command(P)
            def observe():
                p=subprocess.run(["sh","-c",cmd],cwd=tmp,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
                self.assertEqual(p.stderr,b"");return C.late_receipt_probe(p.stdout,True)
            self.assertEqual(observe(),"ABSENT")
            pending=target.with_suffix(".new");pending.write_bytes(b"SAVE_APPEND_OK_CLOSE_OK_REOPEN_DENIED")
            self.assertEqual(observe(),"ABSENT")
            pending.replace(target);self.assertEqual(observe(),"SAVE_APPEND_OK_CLOSE_OK_REOPEN_DENIED")
            target.write_bytes(b"");self.assertEqual(observe(),"INVALID")
            target.unlink();target.symlink_to(folder/"unknown");self.assertEqual(observe(),"INVALID")
            target.unlink();target.mkdir();self.assertEqual(observe(),"INVALID")
            with self.assertRaises(C.CameraHold):C.receipt_probe_command("../unsafe")

    def test_atomic_fixture_and_exact_diagnostic_allowlist(self):
        import importlib.util
        lane=Path(__file__).resolve().parents[2]/"experiments/product-camera-provider-smoke"
        source=(lane/"fixture/SyntheticCameraActivity.java").read_text()
        self.assertIn("AtomicFile receipt=new AtomicFile(target)",source)
        self.assertIn("published=receipt.startWrite();published.write(bounded);receipt.finishWrite(published);FixtureLiveness.complete(live);",source)
        self.assertIn("if(published!=null)receipt.failWrite(published);",source)
        self.assertIn('if(probe!=null)reopen="OPEN"',source)
        self.assertIn('if(!"OPEN".equals(reopen))reopen="DENIED"',source)
        self.assertIn("bounded.length>64",source)
        harness=(lane.parents[1]/"android/tests/product_camera_provider_smoke.py").read_text()
        helper=harness.split("def wait_late(",1)[1].split("def stage_begin(",1)[0]
        self.assertLess(helper.index("stage=probe("),helper.index('require(status==phase+"_APPEND_OK_CLOSE_OK_REOPEN_DENIED"'))
        self.assertLess(helper.index("canonical=probe("),helper.index('require(status==phase+"_APPEND_OK_CLOSE_OK_REOPEN_DENIED"'))
        self.assertIn('require(stage=="EXACT","CAMERA_LATE_BYTES")',helper)
        self.assertIn('require(canonical=="EXACT","CAMERA_SNAPSHOT_CHANGED")',helper)
        spec=importlib.util.spec_from_file_location("camera_diag",lane/"receipt_filter.py");r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
        allowed=["PRODUCT_CAMERA_LATE_DIAG:SAVE:RECEIPT:SAVE_APPEND_FAILED_CLOSE_OK_REOPEN_DENIED","PRODUCT_CAMERA_LATE_DIAG:SAVE:STAGE:INITIAL","PRODUCT_CAMERA_LATE_DIAG:SAVE:CANONICAL:EXACT","PRODUCT_CAMERA_LATE_DIAG:SAVE:CANCELED:NOT_APPLICABLE","PRODUCT_CAMERA_LATE_DIAG:SAVE:LIVENESS:ACTIVE:ACTIVE_AFTER_STOP"]
        self.assertEqual(r.late_diagnostics("\n".join(allowed)),tuple(allowed))
        for bad in ("PRODUCT_CAMERA_LATE_DIAG:SAVE:RECEIPT:arbitrary string","PRODUCT_CAMERA_LATE_DIAG:SAVE:STAGE:private-byte-data","PRODUCT_CAMERA_LATE_DIAG:OTHER:CANONICAL:EXACT","PRODUCT_CAMERA_LATE_DIAG:SAVE:LIVENESS:ACTIVE:PRIVATE"):
            with self.assertRaises(ValueError):r.late_diagnostics(bad)
        with self.assertRaises(ValueError):r.late_diagnostics("\n".join(allowed*3))
    def test_instrumented_liveness_has_no_grants(self):
        lane=Path(__file__).resolve().parents[2]/"experiments/product-camera-provider-smoke"
        manifest=ET.parse(lane/"fixture/AndroidManifest.xml").getroot();ns="{http://schemas.android.com/apk/res/android}"
        self.assertEqual(len(manifest.findall("instrumentation")),1)
        node=manifest.find("instrumentation");self.assertEqual(node.attrib,{ns+"name":".FixtureLiveness",ns+"targetPackage":C.FIXTURE})
        self.assertFalse(manifest.findall("uses-permission"));self.assertFalse(manifest.findall("./application/service"))
        runner=(lane/"fixture/FixtureLiveness.java").read_text()
        for bad in ("getUiAutomation(","adoptShellPermissionIdentity(","getContentResolver(","startActivity(","startService(","openFileDescriptor("):
            self.assertNotIn(bad,runner)
        for required in ("g.finished.await(450,TimeUnit.SECONDS)","finish(completed?Activity.RESULT_OK:Activity.RESULT_CANCELED", "current!=t.generation", "!t.callbackAdmitted", "!t.evidenced"):
            self.assertIn(required,runner)
        fixture=(lane/"fixture/SyntheticCameraActivity.java").read_text()
        self.assertIn("FixtureLiveness.afterStop(live,stopped)",fixture)
        self.assertLess(fixture.index("FixtureLiveness.afterStop(live,stopped)"),fixture.index("retained.write(LATE)"))
        child=(lane/"run-in-namespace.sh").read_text()
        self.assertIn('am instrument -w "$camera_fixture/.FixtureLiveness"',child)
        self.assertIn('CAMERA_FIXTURE_LIVENESS_READY',child);self.assertIn('CAMERA_FIXTURE_LIVENESS_COMPLETE',child)
        self.assertNotIn('am start ',child)

    def test_camera_history_requires_exact_recovery_presentation(self):
        j,_=fixture_export()
        text="Finished local record\nStarted: Dec 29, 2026, 10:00 AM\nFinished: Dec 29, 2026, 10:03 AM\nElapsed: 3m 0s (includes breaks)\nLocal only · recovery required"
        self.assertTrue(H.verify_history_timing(enc(j),text))
        for bad in (text.replace("Local only · recovery required","Stored locally"),text+"\nStored locally",text.replace("Finished local record","Other meeting"),text.replace("Elapsed: 3m","Elapsed: 4m")):
            with self.assertRaises(H.Hold):H.verify_history_timing(enc(j),bad)
        for key,value in (("recovery_required",False),("delivery","local"),("automatic_upload",True),("retained_camera_sources",[]),("state","paused")):
            wrong=dict(j);wrong[key]=value
            with self.assertRaises(H.Hold):H.verify_history_timing(enc(wrong),text)
        source=(Path(__file__).resolve().parent/"product_camera_provider_smoke.py").read_text()
        self.assertIn('find("Camera source retained privately · local only. Safe cleanup not yet available.",first_line=True)',source)
        self.assertIn('find("Send to agent",enabled="false")',source)

    def test_history_oracle_exact_one_shot_guard_paths(self):
        # Exact five-path component manifest; the guard itself is changed too.
        lane=Path(__file__).resolve().parents[2]/"experiments/product-camera-provider-smoke"
        outer=(lane/"ci-product-capture-once.sh").read_text()
        paths=outer.split("expected_paths=$(cat <<'MEETKIT_CAMERA_PATHS'\n",1)[1].split("\nMEETKIT_CAMERA_PATHS\n)",1)[0].splitlines()
        expected=[".github/workflows/meetmekit-camera-fixture-explicit-once.yml","android/tests/product_camera_provider_smoke.py","android/tests/test_product_camera_provider_contract.py","experiments/product-camera-provider-smoke/README-explicit-variant.md","experiments/product-camera-provider-smoke/ci-product-capture-once.sh"]
        self.assertEqual(paths,sorted(set(expected)))

    def test_exact_receipt(self):
        import importlib.util
        p=Path(__file__).resolve().parents[2]/"experiments/product-camera-provider-smoke/receipt_filter.py"
        spec=importlib.util.spec_from_file_location("camera_receipt",p);R=importlib.util.module_from_spec(spec);spec.loader.exec_module(R)
        expected=[R.SCOPE]
        for stage in R.STAGES:
            expected.append("PRODUCT_CAPTURE:"+stage+":BEGIN")
            if stage=="PHOTO_SUCCESS":expected.append(R.LIVENESS[0])
            if stage=="PHOTO_LATE":expected.append(R.LIVENESS[1])
            if stage=="FINISH":expected.extend(R.FINISH_UI)
            if stage=="MEDIA":expected.extend(["PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:1234","PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:2345"])
            if stage=="COMPLETE":expected.append("PRODUCT_CAPTURE_CLEANUP:INACTIVE")
            expected.append("PRODUCT_CAPTURE:"+stage+":PASS")
        safe,invalid=R.collect("\n".join(expected));self.assertTrue(R.verified(safe,invalid))
        self.assertFalse(R.verified([x for x in safe if x!="PRODUCT_CAPTURE:PHOTO_LATE:PASS"],False))
        for proof in R.LIVENESS:self.assertFalse(R.verified([x for x in safe if x!=proof],False))
        self.assertFalse(R.verified(safe,True))
if __name__=="__main__":unittest.main()
