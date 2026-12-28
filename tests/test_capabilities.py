import tempfile
import unittest
from pathlib import Path
from scripts.check_capabilities import check

class CapabilityChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cards = self.root / "agents-output/capabilities"
        self.cards.mkdir(parents=True)
        (self.root / "real.py").touch()
        self.index = self.cards / "index.md"
        self.index.write_text("[Card](card.md)\n")
        self.card = self.cards / "card.md"
        self.card.write_text('---\ntype: Capability\ntitle: "Card"\ndescription: "Example"\n---\n# Overview\n\n# Open these files\n\n- `real.py`\n')

    def test_valid(self):
        self.assertEqual([], check(self.root))

    def test_missing_source_and_orphan(self):
        (self.root / "real.py").unlink()
        self.index.write_text("# Empty index\n")
        errors = "\n".join(check(self.root))
        self.assertIn("missing reference: real.py", errors)
        self.assertIn("not listed", errors)

    def test_invalid_type_and_external_path(self):
        self.card.write_text(self.card.read_text().replace("Capability", "Unknown").replace("real.py", "../../outside.py"))
        errors = "\n".join(check(self.root))
        self.assertIn("invalid capability fields", errors)
        self.assertIn("reference outside repo", errors)

if __name__ == "__main__":
    unittest.main()
