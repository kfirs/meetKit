import copy
import importlib.util
import pathlib
import tempfile
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[2]
SPEC=importlib.util.spec_from_file_location("fixture_recipe",ROOT/"android/tools/permissionless_fixture_recipe.py")
RECIPE=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RECIPE)

class Fixtures(unittest.TestCase):
    def test_both_exact_source_sets_distinct(self):
        pins=RECIPE.read_pins()
        a=RECIPE.validate_sources(ROOT,pins,"agentreviewlab")
        b=RECIPE.validate_sources(ROOT,pins,"speakerreviewlab")
        self.assertEqual((len(a),len(b)),(7,9))
        self.assertEqual(set(a).intersection(b),set())
        self.assertNotEqual(pins["fixtures"]["agentreviewlab"]["package"],pins["fixtures"]["speakerreviewlab"]["package"])
    def test_wrong_label_hold(self):
        pins=RECIPE.read_pins();pins=copy.deepcopy(pins)
        pins["fixtures"]["agentreviewlab"]["label"]="Unknown"
        with self.assertRaisesRegex(ValueError,"fixture_identity"):
            RECIPE.validate_sources(ROOT,pins,"agentreviewlab")
    def test_wrong_manifest_component_hold(self):
        spec=RECIPE.read_pins()["fixtures"]["agentreviewlab"]
        raw=(ROOT/"android/tests/fixtures/agentreviewlab/AndroidManifest.xml").read_text()
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"manifest.xml"
            p.write_text(raw.replace("</application>","<activity android:name=\".Other\"/></application>"))
            with self.assertRaisesRegex(ValueError,"fixture_component"):
                RECIPE.validate_manifest(p,spec)
    def test_source_digest_mismatch_hold(self):
        pins=RECIPE.read_pins();pins=copy.deepcopy(pins)
        p=pins["fixtures"]["speakerreviewlab"]["product_sources"]["SpeakerReviewPanel"]
        p["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"fixture_digest_mismatch"):
            RECIPE.validate_sources(ROOT,pins,"speakerreviewlab")
    def test_plan_only(self):
        pins=RECIPE.read_pins();spec=pins["fixtures"]["agentreviewlab"];paths=RECIPE.validate_sources(ROOT,pins,"agentreviewlab")
        with tempfile.TemporaryDirectory() as d:
            work=pathlib.Path(d)/"never-created"
            tools={name:pathlib.Path("/synthetic-sdk")/name for name in pins["sdk_tools"]}
            plan=RECIPE.build_plan(ROOT,"agentreviewlab",spec,paths,tools,work)
            self.assertEqual(plan["state"],"VERIFIED_INPUTS_PLAN_ONLY")
            self.assertTrue(plan["no_signature"])
            self.assertEqual(plan["dex_class_inventory"]["class_families"],spec["class_families"])
            self.assertFalse(work.exists())
            self.assertIn("--target-sdk-version",plan["link"])
            with self.assertRaisesRegex(ValueError,"fixture_work_not_fresh_private"):
                RECIPE.build_plan(ROOT,"agentreviewlab",spec,paths,tools,ROOT/"fixture-output")
if __name__=="__main__":unittest.main()
