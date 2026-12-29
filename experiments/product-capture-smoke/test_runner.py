"""Static wrapper and receipt fixtures only, never invoke emulator/capture."""
import importlib.util
from pathlib import Path
import re
import subprocess
import unittest

ROOT=Path(__file__).resolve().parent;REPO=ROOT.parent.parent
spec=importlib.util.spec_from_file_location("receipt_filter",ROOT/"receipt_filter.py")
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)

def passing():
    lines=[]
    for stage in r.STAGES:
        lines.append(f"PRODUCT_CAPTURE:{stage}:BEGIN")
        if stage=="MEDIA":lines.extend(["PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:10240","PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:12288"])
        if stage=="COMPLETE":lines.append("PRODUCT_CAPTURE_CLEANUP:INACTIVE")
        lines.append(f"PRODUCT_CAPTURE:{stage}:PASS")
    return lines

class CaptureRunnerTest(unittest.TestCase):
    def test_exact_complete_receipt_and_privacy(self):
        good=passing()
        safe,bad=r.collect("\n".join(["private unrecognized content",*good,"ignored UI dump"]))
        self.assertEqual(safe,good);self.assertFalse(bad);self.assertTrue(r.verified(safe,bad))
        for lines in (good[:-1],good+["PRODUCT_CAPTURE_CLEANUP:UNKNOWN"],[x for x in good if "SEGMENT_MS:10240" not in x],
                      [x.replace("SEGMENT_MS:10240","SEGMENT_MS:180001") for x in good],good+["PRODUCT_CAPTURE:BAD:PASS"],
                      [x.replace("ACTIVE:PASS","ACTIVE:HOLD") for x in good],good+["PRODUCT_CAPTURE_HOLD:LOCK:UNKNOWN"]):
            with self.subTest(lines=lines[-3:]):
                safe,bad=r.collect("\n".join(lines));self.assertFalse(r.verified(safe,bad))
        safe,bad=r.collect("\n".join(good*4));self.assertTrue(bad);self.assertLessEqual(len(safe),r.MAX_MARKERS)

    def test_signer(self):
        sha="a"*64
        self.assertEqual(r.signer_digest("Signer #1 certificate SHA-256 digest: "+sha),sha)
        for bad in ("","Signer #2 certificate SHA-256 digest: "+sha,"Signer #1 certificate SHA-256 digest: "+sha+"\nSigner #2 certificate SHA-256 digest: "+sha):
            with self.assertRaises(ValueError):r.signer_digest(bad)

    def test_static_guard_scope(self):
        outer=(ROOT/"ci-product-capture-once.sh").read_text()
        inner=(ROOT/"run-in-namespace.sh").read_text()
        for f in ("ci-product-capture-once.sh","run-in-namespace.sh"):subprocess.run(["bash","-n",str(ROOT/f)],check=True)
        for text in ("MEETKIT_CAPTURE_APPROVED_PARENT","MEETKIT_CAPTURE_LAB_RUN_ID","MEETKIT_CAPTURE_LAB_SHA","git show -s --format=%P","ip netns add","verify_isolated_network","env -i","runuser","shared/build-product-package.sh","shared/bounded_log.py","HOLD_TEARDOWN","--require-pass","bt/apksigner","bt/aapt","$ns","$signer"):
            self.assertIn(text,outer)
        for text in ("hw.audioInput=yes","hw.audioOutput=no","hw.camera.back=none","hw.camera.front=none","QEMU_AUDIO_DRV=none","PULSE_SERVER=unix:/nonexistent-meetkit-ci-audio","env -i","adb_local unroot","verify_isolated_network","--emulator-pid","--netns","--sha256","--signer-sha256","--virtual-silence-host-mic-disabled","480","ffmpeg","ffprobe"):
            self.assertIn(text,inner)
        self.assertNotRegex(inner,r"(?m)^\s*adb_local shell pm (?:grant|revoke)\b|^\s*adb_local install\b|\bulimit\s+-f")
        self.assertNotIn("-no-audio",inner)
        self.assertNotIn("upload-artifact",outer)
        pins=lambda s:set(re.findall(r"^download (https://\S+).*?\b([0-9a-f]{40})\b",s,re.M))
        self.assertEqual(pins(outer),pins((REPO/"experiments/product-ui-smoke/ci-product-ui-once.sh").read_text()))
        t=(ROOT/"workflow.template.yml").read_text()
        for token in ("REPLACE_WITH_APPROVED_EXACT_40_HEX_PARENT","REPLACE_WITH_APPROVED_PASS_RUN_ID","REPLACE_WITH_APPROVED_LAB_EXACT_40_HEX","timeout-minutes: 20","persist-credentials: false","contents: read"):
            self.assertIn(token,t)
        self.assertNotIn("workflow_dispatch",t);self.assertNotIn("upload-artifact",t)
        active=REPO/".github/workflows/meetmekit-product-capture-once.yml"
        if active.exists():
            # This exact independently approved one-shot may be installed.
            # Nothing beyond these four placeholder substitutions is allowed.
            expected=t.replace("REPLACE_WITH_APPROVED_EXACT_40_HEX_PARENT","4bfdf8e22ec57720ab61db744c42cbff068b216a")
            expected=expected.replace("REPLACE_WITH_APPROVED_PASS_RUN_ID","52538349894")
            expected=expected.replace("REPLACE_WITH_APPROVED_LAB_EXACT_40_HEX","531409571620700ca966e60e2825258425901c48")
            self.assertEqual(active.read_text(),expected)

if __name__=="__main__":unittest.main()
