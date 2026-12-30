import hashlib,re,struct,tempfile,unittest,zlib
from pathlib import Path
from visual_artifact_receipt import check,stage,ergonomics,NARROW_PHASES,STAGES,VisualHold
ROOT=Path(__file__).resolve().parents[2]
def chunk(k,b):return struct.pack(">I",len(b))+k+b+struct.pack(">I",zlib.crc32(k+b)&0xffffffff)
def image():return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",640,1280,8,2,0,0,0))+chunk(b"IDAT",zlib.compress((b"\0"+b"\0"*1920)*1280))+chunk(b"IEND",b"")
def receipt():
    return ["PRODUCT_UI_NARROW:PROFILE:PASS"]+[f"PRODUCT_UI_NARROW:{p}:{s}" for p in NARROW_PHASES for s in ("BEGIN","PASS")]
class Narrow(unittest.TestCase):
    def test_strict_receipt(self):
        good=receipt();self.assertEqual(ergonomics(good),"PASS")
        for bad in (good[:-1],good+good[-1:],good[:-1]+["PRODUCT_UI_NARROW:SAVE_REACHABLE:HOLD"],good[:2]+good[3:]):
            with self.assertRaises(VisualHold):ergonomics(bad)
    def test_exact_three(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();folder=root/"visual-png";folder.mkdir();b=image();sha=hashlib.sha256(b).hexdigest()
            for n in STAGES:(folder/(n+".png")).write_bytes(b)
            log=root/"receipt";good=receipt()+["PRODUCT_UI_VISUAL:"+n+":PASS" for n in STAGES]+[f"PRODUCT_UI_VISUAL_IMAGE:{n}:640:1280:{sha}" for n in STAGES]+["PRODUCT_UI_SCOPE:NARROW_LARGE_VISUAL_PASS","PRODUCT_UI_STAGE:CLEANUP:PASS"]
            log.write_text("\n".join(good));self.assertEqual(len(check(log,folder)[2]),3)
            dest=root/"meetmekit-synthetic-visual";self.assertEqual(len(stage(log,folder,dest)),3)
            log.write_text("\n".join(good[:-1]))
            with self.assertRaises(VisualHold):check(log,folder)
    def test_exact_runner_and_no_write(self):
        outer=(ROOT/"experiments/product-ui-smoke/ci-product-ui-once.sh").read_text();child=(ROOT/"experiments/product-ui-smoke/run-in-namespace.sh").read_text();flow=(ROOT/".github/workflows/meetmekit-product-ui-once.yml").read_text()
        base="f2f09363a1a7c2e4a8ba75f4793d3fdbb85e007d";branch="codex/meetkit-v3-fallback-narrow-qualification"
        self.assertIn(base,outer);self.assertIn(base,flow);self.assertIn(branch,outer);self.assertIn(branch,flow)
        paths=re.search(r"expected_paths=\$\(cat <<'PATHS'\n(.*?)\nPATHS\n\)",outer,re.S).group(1).splitlines()
        self.assertEqual(paths,sorted(set(paths)));self.assertTrue(all(not x.startswith("android/app/") for x in paths))
        self.assertIn("hw.lcd.width=640",child);self.assertIn("hw.lcd.density=320",child);self.assertIn("font_scale 1.5",child);self.assertIn("--profile narrow-large --observe-visual-only",child)
        self.assertEqual(re.findall(r"meetmekit-synthetic-visual/([a-z-]+\.png)",flow),[n+".png" for n in STAGES])
        s=(ROOT/"android/tests/product_settings_smoke.py").read_text();t=s[s.index("    def observe_narrow_large():"):s.index("    def observe_visual_only():")]
        self.assertIn("permissions()==initial",t);self.assertIn("CaptureService",t);self.assertIn("foreign_guard(t,safe())",t);self.assertIn('expected_checked="false"',t);self.assertEqual(t.count('sh("input","tap"'),1)
        self.assertIn('phase("MEETINGS_TOUCH"',t);self.assertIn('phase("SETTINGS_TOUCH"',t)
        self.assertNotIn('run-as',t);self.assertNotIn('visual_fixture_write',t);self.assertNotIn('upload_options(True)',t)
if __name__=="__main__":unittest.main()
