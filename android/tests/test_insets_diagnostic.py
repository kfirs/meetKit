"""Host-only tests for diagnostic data minimization and non-promotion."""
import importlib.util
from pathlib import Path
import unittest
from insets_diagnostic import report,PREFIX
from test_product_usability_observer import RAW
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("diagnostic_receipt",ROOT/"experiments/product-ui-smoke/insets_diagnostic_receipt.py")
receipt=importlib.util.module_from_spec(spec);spec.loader.exec_module(receipt)

class DiagnosticTests(unittest.TestCase):
    def test_known_and_mismatched_structure(self):
        good=report(RAW,720,1280)
        self.assertIn(PREFIX+"PARSER_SAFE:0:48:720:1184",good)
        bad=RAW.replace("    InsetsState","   InsetsState")
        result=report(bad,720,1280)
        self.assertIn(PREFIX+"PARSER_HOLD:INSETS_STATE_HEADER",result)
        self.assertIn(PREFIX+"NEXT:1:3:STATE",result)
        self.assertTrue(any(x.endswith(":RECT:0:0:720:1280") for x in result))
        self.assertTrue(any(x.endswith(":ID:statusBars:VISIBLE:SHORT:0:0:720:48") for x in result))
    def test_private_strings_never_emitted(self):
        bad=RAW.replace("    InsetsState","    private-window-name secret01").replace("id=abc","id=secretTOKEN").replace("type=statusBars","type=PrivateClient")
        result="\n".join(report(bad,720,1280))
        for private in ("private-window-name","secret01","secretTOKEN","PrivateClient","DisplayShape","abc"):
            self.assertNotIn(private,result)
        self.assertIn("NEXT:1:4:OTHER",result)
        self.assertIn("UNKNOWN",result)
    def test_receipt_stage_separation(self):
        rows=report(RAW,720,1280);data="\n".join(rows)
        scope="\nPRODUCT_UI_SCOPE:INSETS_DIAGNOSTIC_ONLY\nPRODUCT_UI_STAGE:CLEANUP:PASS"
        self.assertEqual(receipt.receipts(data+scope),rows)
        self.assertEqual(receipt.receipts(data+"\nPRODUCT_UI_CHILD:INSETS_DIAGNOSTIC_ONLY_COMPLETE",child=True),rows)
        for invalid in (data,data+scope+"\nPRODUCT_UI_SCOPE:OBSERVED_HISTORY_MEDIA_PASS",data.replace(":RECT:0:0:720:1280",":PRIVATE") +scope,data+scope+"\n"+PREFIX+"PARSER_HOLD:OTHER"):
            with self.assertRaises(ValueError):receipt.receipts(invalid)
    def test_bounds(self):
        for raw in ("", "x"*2_000_001,RAW+"\n"+("InsetsState\n"*100)):
            with self.assertRaises(ValueError):report(raw,720,1280)
    def test_actual_route_is_pre_touch_and_no_dependencies(self):
        source=(ROOT/"android/tests/product_settings_smoke.py").read_text()
        branch=source[source.index("        if args.insets_diagnostic_only:"):source.index('        advance("INITIAL_CAPTURE")')]
        self.assertIn("report(raw,width,height)",branch)
        self.assertIn("settings_window_evidence",branch)
        self.assertIn("Permission state changed",branch)
        self.assertIn("items=$(ls -A files/meetings) || exit 1",branch)
        self.assertNotIn('tap(',branch);self.assertNotIn('reveal(',branch)
        host=(ROOT/"experiments/product-ui-smoke/ci-product-ui-once.sh").read_text()
        deps=host[host.index('if [[ "$mode" == history-media || "$mode" == media-only ]]; then'):host.index('# New private Linux')]
        self.assertIn("pillow_setup_host",deps);self.assertIn("decoder_setup_host",deps);self.assertIn("local_media_fixture.py",deps)
        child=(ROOT/"experiments/product-ui-smoke/run-in-namespace.sh").read_text()
        diagnostic=child[child.index('if [[ "$mode" == insets-diagnostic-only ]];then'):child.index('echo "PRODUCT_UI_CHILD:SMOKE"')]
        self.assertIn("--insets-diagnostic-only",diagnostic);self.assertIn("FINISH_STOP",diagnostic);self.assertNotIn("--observe-history",diagnostic);self.assertNotIn("OBSERVED_HISTORY_MEDIA_PASS",diagnostic)
if __name__=="__main__":unittest.main()
