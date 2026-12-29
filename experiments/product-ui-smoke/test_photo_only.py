import json,unittest
from pathlib import Path
from observed_receipt import receipts,PHOTO_ONLY_STAGES,TRANSFER_STEPS,POST_READ_STEPS

def fixture():
    out=["PRODUCT_UI_STAGE:"+s+":PASS" for s in ("PREFLIGHT","LAUNCH","INITIAL_CAPTURE","UNCONSENTED_START","HISTORY_EMPTY","FIXTURE","HISTORY_DETAIL","FINAL","CLEANUP")]
    out += ["PRODUCT_UI_MEDIA_STEP:"+step+":"+state for step in TRANSFER_STEPS for state in ("BEGIN","PASS")]
    for stage in PHOTO_ONLY_STAGES:
        out.append("PRODUCT_UI_OBSERVED_ACTION:"+stage+":TAP_SENT")
        out.append("PRODUCT_UI_OBSERVATION:"+json.dumps({"stage":stage,"safe":[0,0,720,1280],"target":[100,100,300,220],"point":[200,160],"before_png":"a"*64,"after_png":"b"*64}))
        out.append("PRODUCT_UI_OBSERVED:"+stage+":PASS")
        if stage in {"PHOTO6_CLOSE","PHOTO8_CLOSE"}:
            photo=stage.split("_")[0];out.extend(["PRODUCT_UI_PHOTO_RETURN_DIAG:"+stage+":ROW_VISIBLE","PRODUCT_UI_MEDIA_STEP:"+photo+"_RETURN:BEGIN","PRODUCT_UI_MEDIA_STEP:"+photo+"_RETURN:PASS"])
        if stage in {"PHOTO6_OPEN","PHOTO8_OPEN"}:
            photo=stage.split("_")[0];out.extend(["PRODUCT_UI_MEDIA_STEP:"+photo+"_PROOF:BEGIN","PRODUCT_UI_PHOTO_VISUAL:"+photo[-1]+":"+"c"*64,"PRODUCT_UI_MEDIA_STEP:"+photo+"_PROOF:PASS","PRODUCT_UI_MEDIA_PROOF:EXIF"+photo[-1]])
    out += ["PRODUCT_UI_MEDIA_STEP:"+step+":"+state for step in POST_READ_STEPS for state in ("BEGIN","PASS")]
    out.append("PRODUCT_UI_SCOPE:OBSERVED_PHOTO_ONLY_PASS")
    return "\n".join(out)

class PhotoOnlyTest(unittest.TestCase):
    def test_exact_photo_scope(self):
        raw=fixture();self.assertEqual(receipts(raw,photo_only=True),PHOTO_ONLY_STAGES)
        for bad in (raw.replace("EXIF6","EXIF8"),raw.replace("PHOTO8_PROOF:PASS","PHOTO8_PROOF:HOLD"),raw.replace("OBSERVED_PHOTO_ONLY_PASS","OBSERVED_MEDIA_ONLY_PASS"),raw+"\nPRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PLAY:PASS",raw+"\nPRODUCT_UI_OBSERVED_ACTION:MEDIA_PLAY:TAP_SENT",raw+"\nPRODUCT_UI_OBSERVED:MEDIA_PLAY:PASS",raw+"\nPRODUCT_UI_MEDIA_PROOF:PLAY_PROGRESS",raw.replace("PRODUCT_UI_MEDIA_PROOF:EXIF6\n",""),raw.replace("PRODUCT_UI_STAGE:CLEANUP:PASS","PRODUCT_UI_STAGE:CLEANUP:HOLD"),raw.replace("POST_READ_PHOTO6:PASS","POST_READ_PHOTO6:HOLD"),raw.replace("PRODUCT_UI_PHOTO_VISUAL:6:","PRODUCT_UI_PHOTO_VISUAL:8:"),raw+"\nPRODUCT_UI_PHOTO_VISUAL:6:"+"c"*64,raw.replace("PHOTO6_CLOSE:ROW_VISIBLE","PHOTO6_CLOSE:MODAL_PRESENT"),raw.replace("PHOTO8_RETURN:PASS","PHOTO8_RETURN:HOLD")):
            with self.assertRaises(ValueError):receipts(bad,photo_only=True)
        with self.assertRaises(ValueError):receipts(raw,media_only=True)
        with self.assertRaises(ValueError):receipts(raw,media_only=True,photo_only=True)
    def test_source_exact_mode(self):
        root=Path(__file__).resolve().parents[2]
        wf=(root/".github/workflows/meetmekit-photo-once.yml").read_text()
        for marker in ("branches: [codex/meetmekit-photo-qualification]","paths: ['.github/workflows/meetmekit-photo-once.yml']","github.event.before == 'dd0b33076371882d275a08e4e3b270b8444fa0b8'","contents: read","persist-credentials: false","timeout-minutes: 20","ci-product-ui-once.sh photo-only"):
            self.assertIn(marker,wf)
        outer=(root/"experiments/product-ui-smoke/ci-product-ui-once.sh").read_text()
        child=(root/"experiments/product-ui-smoke/run-in-namespace.sh").read_text()
        self.assertIn('expected_ref=refs/heads/codex/meetmekit-photo-qualification',outer)
        self.assertIn('OBSERVER_NOT_INSTALLED',outer)
        self.assertIn('journey=--observe-photo-only;receipt_mode=(--photo-only)',child)
        self.assertIn('if [[ "$mode" == photo-only ]];then\n  echo "PRODUCT_UI_CHILD:OBSERVER_NOT_INSTALLED"\nelse\nobserver_touched=1',child)
        self.assertIn('observer_after=$(read_receipt adb_local shell pm list packages "$observer")',child)
        smoke=(root/"android/tests/product_settings_smoke.py").read_text()
        self.assertIn('if not photo_only:\n            from playback_snapshot',smoke)
        self.assertIn('if not photo_only:\n            audio_desc=',smoke)
        self.assertIn('photo_orientation_oracle(png,bounds,orientation)',smoke)
        self.assertIn('require(current is not None and box(current.get(\'bounds\',\'\'))==bounds',smoke)
if __name__=="__main__":unittest.main()
