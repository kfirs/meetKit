"""Read-only test fixture; no Android/emulator/network."""
import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from verify_d1_main_snapshot import verify as verify_source,Hold as SourceHold
from verify_d1_apk_assets import verify as verify_asset,Hold as AssetHold
from d1_build_receipt import EXPECTED, verified,collect
HERE=Path(__file__).resolve().parent
class Test(unittest.TestCase):
    def test_snapshot_exact(self):
        verify_source(HERE.parent.parent,json.loads((HERE/'d1-main-snapshot-pins.json').read_text()))
    def test_source_mutants(self):
        with tempfile.TemporaryDirectory() as d:
            repo=Path(d);root=repo/'android/app/src/main/java';root.mkdir(parents=True)
            pins={"app_files":{},"runtime":{}}
            for i in range(89):
                p=root/f"File{i}.java";p.write_text("//synthetic")
                pins["app_files"][p.relative_to(repo).as_posix()]={"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
            verify_source(repo,pins)
            extra=root/'Extra.java';extra.write_text("x")
            with self.assertRaisesRegex(SourceHold,"APP_INVENTORY"):verify_source(repo,pins)
            extra.unlink()
            file=root/'File0.java';file.write_text("//changed!!")
            with self.assertRaises(SourceHold):verify_source(repo,pins)
            file.write_text("//synthetic");file.unlink();file.symlink_to(root/"File1.java")
            with self.assertRaisesRegex(SourceHold,"APP_SYMLINK"):verify_source(repo,pins)
    def test_apk_assets(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"apk.zip";name="assets/models/model.onnx";data=b"synthetic"
            pins={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())}
            def write(files):
                with zipfile.ZipFile(p,"w") as z:
                    for n,b in files:z.writestr(n,b)
            write([(name,data)])
            verify_asset(p,pins)
            for files in ([(name,b"x"*len(data))],[(name,data),("assets/aac/fixture.m4a",b"audio")],[(name,data),("lib/x86_64/extra.so",b"extra")]):
                write(files)
                with self.assertRaises(AssetHold):verify_asset(p,pins)
    def test_wrapper_build_scope(self):
        outer=(HERE/"ci-product-capture-once.sh").read_text()
        build=(HERE/"build-journeytest-overlay.sh").read_text()
        child=(HERE/"run-in-namespace.sh").read_text()
        template=(HERE/"workflow.template.yml").read_text()
        self.assertLess(outer.index("verify_d1_main_snapshot.py"),outer.index("download_pinned_sdk.py"))
        self.assertIn('d1_build_receipt.py" "$base/build.log" --require-pass',outer)
        self.assertIn("verify_d1_apk_assets.py",build)
        self.assertIn("github.run_attempt == 1",template)
        self.assertNotIn("upload-artifact",template)
        self.assertIn('pm list packages com.inpersonmeetkit.app',child)
        self.assertNotIn("grpc-pinned",outer+child)
    def test_build_receipt(self):
        good="\n".join(EXPECTED)
        self.assertTrue(verified(good))
        for bad in (EXPECTED[:-1],EXPECTED+(EXPECTED[-1],),EXPECTED+("D1_BUILD_STAGE:JAVA:HOLD",),EXPECTED+("D1_BUILD_STAGE:UNKNOWN:PASS",),EXPECTED[::-1]):
            self.assertFalse(verified("\n".join(bad)))
        self.assertEqual(collect("raw secret\n"+good)[0],EXPECTED)
if __name__=="__main__":unittest.main()
