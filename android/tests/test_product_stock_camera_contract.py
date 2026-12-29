import copy,hashlib,io,json,unittest,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
import product_stock_camera_contract as S
import product_stock_camera_smoke as H
import product_camera_provider_contract as C
from test_product_usability_observer import RAW
M="00000000-0000-0000-0000-000000000001";P="00000000-0000-0000-0000-000000000002";Q="00000000-0000-0000-0000-000000000003"
A="00000000-0000-0000-0000-000000000004";B="00000000-0000-0000-0000-000000000005"
JPEG,_=C.fixture_bytes()
def item(pid,kind,data):
    return {"id":pid,"kind":kind,"filename":pid+(".jpg" if kind=="photo" else ".m4a"),"mime":"image/jpeg" if kind=="photo" else "audio/mp4","size_bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"captured_at":"2026-12-29T10:00:00Z"}
def record():
    return {"meeting_id":M,"title":C.TITLE,"consent":True,"automatic_upload":False,"camera_original_upload_opt_in":False,"recovery_required":True,"state":"finished","endpoint":"","token_key":"","delivery":"local (recovery)","started_at":"2026-12-29T10:00:00Z","ended_at":"2026-12-29T10:03:00Z","items":[item(P,"photo",JPEG),item(A,"audio",b"A"),item(B,"audio",b"B")],"retained_camera_sources":[{"id":x,"retention":"unverified camera source; no cleanup proof"} for x in (P,Q)]}
def enc(j):return json.dumps(j).encode()
def node(pkg,rid,cls,desc="",text="",b="[100,100][300,220]",visible="true"):
    return ET.Element("node",{"package":pkg,"resource-id":rid,"class":cls,"content-desc":desc,"text":text,"bounds":b,"visible-to-user":visible,"enabled":"true","clickable":"true"})
def zip_bytes(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        for n,v in files.items():z.writestr(n,v)
    return b.getvalue()
class StockContract(unittest.TestCase):
    def test_exact_software_launch(self):
        argv=["/sdk/emulator/qemu","-avd","MeetMeKitVirtualCapture","-no-metrics","-no-window","-accel","on","-gpu","swiftshader_indirect","-no-snapshot","-no-boot-anim","-camera-back","virtualscene","-camera-front","none","-port","5554"]
        self.assertTrue(S.launch_args(argv,"MeetMeKitVirtualCapture"))
        for bad in (argv+["-webcam-list"],argv+["-camera-back","webcam0"],[a if a!="virtualscene" else "webcam0" for a in argv],[a if a!="virtualscene" else "imagefile:/host/photo.jpg" for a in argv],argv+["-qemu","-device","usb-host"]):
            self.assertFalse(S.launch_args(bad,"MeetMeKitVirtualCapture"))
        H.verify_avd_media_config("hw.audioInput=yes\nhw.audioOutput=no\nhw.camera.back=virtualscene\nhw.camera.front=none\n")
        with self.assertRaises(H.Hold):H.verify_avd_media_config("hw.audioInput=yes\nhw.audioOutput=no\nhw.camera.back=webcam0\nhw.camera.front=none\n")
    def test_preinstalled_exact_resolver(self):
        args=("priority=0\n"+S.STOCK_COMPONENT,"package:"+S.STOCK,"package:/system/app/Camera2/Camera2.apk")
        self.assertEqual(S.stock_resolver(*args),S.STOCK_COMPONENT)
        for invalid in ((args[0],"package:com.other",args[2]),(args[0],args[1],"package:/data/app/Camera2/Camera2.apk"),("com.meetmekit.syntheticcamera/.SyntheticCameraActivity",args[1],args[2]),(args[0],args[1],args[2]+"\npackage:/data/app/other.apk")):
            with self.assertRaises(S.Hold):S.stock_resolver(*invalid)
    def test_exact_stock_controls(self):
        safe=(0,48,720,1184);root=ET.Element("hierarchy")
        shutter=node(S.STOCK,S.STOCK+":id/shutter_button","android.widget.ImageButton","Shutter")
        root.append(shutter);self.assertEqual(S.stock_target(root,safe,"SHUTTER"),(100,100,300,220))
        self.assertIsNone(S.stock_target(root,safe,"DONE"))
        shutter.set("content-desc","Video");self.assertIsNone(S.stock_target(root,safe,"SHUTTER"));shutter.set("content-desc","Shutter")
        shutter.set("bounds","[100,1100][300,1250]");self.assertIsNone(S.stock_target(root,safe,"SHUTTER"));shutter.set("bounds","[100,100][300,220]")
        root.append(ET.fromstring(ET.tostring(shutter)))
        with self.assertRaises(S.Hold):S.stock_target(root,safe,"SHUTTER")
        root.remove(root[-1]);root.remove(shutter)
        done=node(S.STOCK,S.STOCK+":id/done_button","android.widget.ImageButton","Review done");root.append(done)
        self.assertEqual(S.stock_target(root,safe,"DONE"),(100,100,300,220))
        cancel=node(S.STOCK,S.STOCK+":id/cancel_button","android.widget.ImageButton","Review cancel",b="[350,100][550,220]");root.append(cancel)
        self.assertEqual(S.stock_target(root,safe,"CANCEL"),(350,100,550,220))
    def test_stock_bar_bounds_never_weakened(self):
        safe=(0,48,720,1184);self.assertEqual(S.stock_source_safe(RAW,720,1280),safe)
        hidden=RAW.replace("visible=true flags= sideHint=TOP boundingRects=null","visible=false flags= sideHint=TOP boundingRects=null",1).replace("visible=true flags=SUPPRESS_SCRIM","visible=false flags=SUPPRESS_SCRIM")
        self.assertEqual(S.stock_source_safe(hidden,720,1280),safe)
        for bad in (hidden.replace("type=statusBars","type=unknown"),hidden.replace("frame=[0,0][720,48]","frame=[0,0][0,0]",1),hidden.replace("mDisplayId=0","mDisplayId=1"),hidden.replace("    Control map:","        InsetsSource id=beef type=systemOverlays frame=[0,0][720,100] visible=true flags= sideHint=TOP boundingRects=null\n    Control map:")):
            with self.assertRaises(S.Hold):S.stock_source_safe(bad,720,1280)
    def test_decline_location_only(self):
        safe=(0,48,720,1184);root=ET.Element("hierarchy")
        root.append(node(S.STOCK,"android:id/alertTitle","android.widget.TextView",text="Remember photo locations?"))
        root.append(node(S.STOCK,"android:id/button2","android.widget.Button",text="No thanks",b="[350,300][600,390]"))
        self.assertEqual(S.location_decline(root,safe),(350,300,600,390))
        root[1].set("text","Yes")
        with self.assertRaises(S.Hold):S.location_decline(root,safe)
    def test_native_modal_never_taps_underlying_stock_control(self):
        safe=(0,48,720,1184);root=ET.Element("hierarchy")
        root.append(node(S.STOCK,S.STOCK+":id/shutter_button","android.widget.ImageButton","Shutter"))
        root.append(node(S.STOCK,S.STOCK+":id/done_button","android.widget.ImageButton","Review done"))
        root.append(node(S.STOCK,S.STOCK+":id/cancel_button","android.widget.ImageButton","Review cancel"))
        title=node(S.STOCK,"android:id/alertTitle","android.widget.TextView",text="Unexpected warning")
        negative=node(S.STOCK,"android:id/button2","android.widget.Button",text="No thanks",b="[350,300][600,390]")
        for modal in (title,negative):
            root.append(modal)
            with self.assertRaises(S.Hold):S.location_decline(root,safe)
            for action in ("SHUTTER","DONE","CANCEL"):
                with self.assertRaises(S.Hold):S.stock_target(root,safe,action)
            root.remove(modal)
        title.set("text","Remember photo locations?");root.extend([title,negative])
        self.assertEqual(S.location_decline(root,safe),(350,300,600,390))
        with self.assertRaises(S.Hold):S.stock_target(root,safe,"SHUTTER")
        duplicate=ET.fromstring(ET.tostring(title));root.append(duplicate)
        with self.assertRaises(S.Hold):S.location_decline(root,safe)
        root.remove(duplicate);title.set("visible-to-user","false");negative.set("visible-to-user","false")
        self.assertIsNone(S.location_decline(root,safe))
        self.assertEqual(S.stock_target(root,safe,"SHUTTER"),(100,100,300,220))
    def test_stock_diagnostic_is_finite_and_does_not_admit_alternate_controls(self):
        safe=(0,48,720,1184);r=ET.Element("hierarchy")
        check=lambda code:self.assertEqual(S.stock_control_diagnostic(r,safe,"SHUTTER"),code)
        check("ID_ABSENT")
        row=node(S.STOCK,"untrusted:arbitrary","android.widget.ImageButton","Shutter")
        r.append(row);check("DESCRIPTION_ONLY");self.assertIsNone(S.stock_target(r,safe,"SHUTTER"))
        row.set("resource-id",S.STOCK+":id/bottombar_capture");row.set("content-desc","");check("CAPTURE_BAR_ONLY")
        row.set("resource-id",S.STOCK+":id/shutter_cancel_button");check("CANCEL_BAR_ONLY")
        row.set("resource-id",S.STOCK+":id/shutter_button");row.set("visible-to-user","false");check("ID_HIDDEN")
        row.set("visible-to-user","true");row.set("class","arbitrary");check("CLASS_MISMATCH")
        row.set("class","android.widget.ImageButton");check("DESCRIPTION_MISMATCH")
        row.set("content-desc","Shutter");row.set("enabled","false");check("DISABLED")
        row.set("enabled","true");row.set("clickable","false");check("NOT_CLICKABLE")
        row.set("clickable","true");row.set("bounds","[99,100][9,220]");check("BOUNDS_INVALID")
        row.set("bounds","[100,100][150,150]");check("TARGET_SMALL")
        row.set("bounds","[100,1100][300,1250]");check("UNSAFE_INSETS")
        row.set("bounds","[100,100][300,220]");check("READY")
        r.append(ET.fromstring(ET.tostring(row)));check("ID_AMBIGUOUS");r.remove(r[-1])
        r.append(node(S.STOCK,"android:id/button2","android.widget.Button",text="Unknown")) ;check("NATIVE_DIALOG")
        with self.assertRaises(S.Hold):S.stock_target(r,safe,"SHUTTER")
    def test_stock_exact_jpeg_decode_and_retained_manifest(self):
        j=record();req=[(P,0x4000),(Q,0x4001)];photo=S.snapshot(enc(j),M,req,"finished")
        self.assertEqual(S.validate_jpeg(JPEG,photo),(160,120))
        with self.assertRaises(S.Hold):S.verify_photo_bytes(JPEG+b"x",photo)
        bad=copy.deepcopy(j);bad["items"].append(item(Q,"photo",JPEG))
        with self.assertRaises(S.Hold):S.snapshot(enc(bad),M,req,"finished")
        bad=copy.deepcopy(j);bad["automatic_upload"]=True
        with self.assertRaises(C.CameraHold):S.snapshot(enc(bad),M,req,"finished")
        corrupt=JPEG[:40]+b"\xff\xd9";bad_item=item(P,"photo",corrupt)
        with self.assertRaises(S.Hold):S.validate_jpeg(corrupt,bad_item)
    def test_zip_excludes_mutable_stage(self):
        j=record();req=[(P,0x4000),(Q,0x4001)];exported={k:j[k] for k in ("meeting_id","title","started_at","ended_at","consent","items")}
        exported.update(recovery_required=True,unverified_local_media=[],retained_unverified_camera_source_count=2)
        files={"meeting.json":enc(exported),P+".jpg":JPEG,A+".m4a":b"A",B+".m4a":b"B"}
        S.validate_zip(zip_bytes(files),enc(j),M,req)
        files[Q+".camera.tmp"]=b"retained-but-not-exported"
        with self.assertRaises(S.Hold):S.validate_zip(zip_bytes(files),enc(j),M,req)
    def test_exact_receipt_and_no_fixture_install(self):
        import importlib.util
        lane=Path(__file__).resolve().parents[2]/"experiments/product-stock-camera-smoke"
        spec=importlib.util.spec_from_file_location("stock_receipt",lane/"receipt_filter.py");R=importlib.util.module_from_spec(spec);spec.loader.exec_module(R)
        expected=[R.SCOPE]
        for stage in R.STAGES:
            expected.append("PRODUCT_CAPTURE:"+stage+":BEGIN")
            if stage=="FINISH":expected.extend(R.FINISH_UI)
            if stage=="MEDIA":expected.extend(["PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:1234","PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:2345"])
            if stage=="COMPLETE":expected.append("PRODUCT_CAPTURE_CLEANUP:INACTIVE")
            expected.append("PRODUCT_CAPTURE:"+stage+":PASS")
        safe,invalid=R.collect("\n".join(expected));self.assertTrue(R.verified(safe,invalid))
        self.assertFalse(R.verified([x for x in safe if x!="PRODUCT_CAPTURE:PHOTO_RETENTION:PASS"],False))
        child=(lane/"run-in-namespace.sh").read_text();outer=(lane/"ci-product-capture-once.sh").read_text()
        self.assertIn("-camera-back virtualscene -camera-front none",child)
        self.assertNotIn("camera-fixture-debug.apk",child+outer);self.assertNotIn("am start",child)
        self.assertNotIn("adb root",child.replace("Never invoke adb root/unroot.",""))
if __name__=="__main__":unittest.main()
