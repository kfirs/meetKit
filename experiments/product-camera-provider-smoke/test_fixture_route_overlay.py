"""No Android/device: exact-source-only variant and receipt scope tests."""
import sys,tempfile,unittest,importlib.util
from pathlib import Path
from fixture_route_overlay import *
REPO=Path(__file__).resolve().parents[2]
class OverlayTests(unittest.TestCase):
    def test_exact_main_only(self):
        raw=(REPO/MAIN).read_bytes();self.assertEqual(sha(raw),BEFORE)
        result=patch_main(raw);self.assertEqual(sha(result),AFTER)
        self.assertEqual(result.replace(TARGET,b"",1),raw)
        self.assertEqual(result.count(TARGET),1)
        for wrong in (raw+b" ",raw.replace(ANCHOR,b"",1),raw+ANCHOR,result):
            with self.assertRaises(OverlayHold):patch_main(wrong)
    def test_stage_actual_git_tree_no_other_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve()/"fixture-route-overlay";expected=expected_files(REPO)
            self.assertEqual(stage(REPO,p),len(expected))
            self.assertEqual(sha((p/MAIN).read_bytes()),AFTER)
            self.assertEqual(sha((REPO/MAIN).read_bytes()),BEFORE)
            for n,(digest,mode) in expected.items():
                if n!=MAIN:self.assertEqual(blob((p/n).read_bytes()),digest)
            with self.assertRaises(OverlayHold):stage(REPO,p)
            with self.assertRaises(OverlayHold):stage(REPO,Path(tmp).resolve()/"other")
    def test_route_no_resolver_or_foreign_tap(self):
        source=(REPO/"android/tests/product_camera_provider_smoke.py").read_text()
        lane=source.split("def wait_camera_fixture():",1)[1].split("def camera_result(",1)[0]
        self.assertIn("if comp==C.FIXTURE_COMPONENT:return",lane)
        self.assertIn('require(comp in product_components or comp is None,"CAMERA_FOREIGN_RESPONDER")',lane)
        for bad in ("RESOLVER_COMPONENT","real_native_touch","modal_action","am start"):self.assertNotIn(bad,lane)
        self.assertIn('PRODUCT_CAPTURE_SCOPE:CAMERA_PROVIDER_EXPLICIT_INSTRUMENTED_VARIANT',source)
    def test_original_scope_rejected(self):
        path=Path(__file__).with_name("receipt_filter.py")
        spec=importlib.util.spec_from_file_location("route_receipt",path);r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
        self.assertEqual(r.SCOPE,"PRODUCT_CAPTURE_SCOPE:CAMERA_PROVIDER_EXPLICIT_INSTRUMENTED_VARIANT")
        for previous in ("PRODUCT_CAPTURE_SCOPE:CAMERA_PROVIDER_FIXTURE_ONLY","PRODUCT_CAPTURE_SCOPE:CAMERA_PROVIDER_EXPLICIT_TEST_VARIANT","PRODUCT_CAPTURE_SCOPE:CAMERA_PROVIDER_EXPLICIT_DIAGNOSTIC_VARIANT"):
            safe,invalid=r.collect(previous)
            self.assertTrue(invalid);self.assertFalse(r.verified(safe,invalid))
    def test_runner_exclusively_builds_overlay(self):
        outer=Path(__file__).with_name("ci-product-capture-once.sh").read_text()
        self.assertIn('python "$lane/fixture_route_overlay.py" "$repo" "$base/fixture-route-overlay"',outer)
        self.assertIn('bash "$shared/build-product-package.sh" "$base/fixture-route-overlay" "$base"',outer)
        self.assertNotIn('bash "$shared/build-product-package.sh" "$repo" "$base"',outer)
        self.assertIn("EXPLICIT_DIAGNOSTIC_VARIANT_PACKAGE_PASS",outer)
        self.assertIn("not stock/release APK",outer)
if __name__=="__main__":unittest.main(verbosity=2)
