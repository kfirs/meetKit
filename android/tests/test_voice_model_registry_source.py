"""Source boundary/metadata parity; host Java exercises actual registry protocol."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1] / "app/src/main/java/com/inpersonmeetkit/app"

class VoiceModelRegistrySourceTest(unittest.TestCase):
    def test_no_registry_activation_or_new_authority(self):
        allowed = {"VoiceModelRegistry.java", "VoiceModelCatalog.java", "VoiceModelReleaseApproval.java", "ParakeetModelCandidate.java"}
        for source in ROOT.glob("*.java"):
            if source.name not in allowed:
                text = source.read_text()
                self.assertNotRegex(text, r"\bVoiceModel(?:Registry|Catalog|ReleaseApproval)\b", source.name)
        # Separate inert descriptor, never a compiled registration or release grant.
        candidate=(ROOT/"ParakeetModelCandidate.java").read_text()
        self.assertIn("Qualification.CANDIDATE",candidate)
        self.assertNotIn("Qualification.QUALIFIED",candidate)
        self.assertNotRegex(candidate,r"\bnew\s+VoiceModelRegistry\s*\(")
        self.assertNotRegex(candidate,r"\b(?:install|activate|selection|withSelected|verifyRelease|openEngine)\s*\(")
        for forbidden in ("Class.forName", "DexClassLoader", "System.load", "HttpURLConnection", "java.net.", "ProcessBuilder", "EngineAdapter"):
            self.assertNotIn(forbidden,candidate)
        self.assertNotIn("ParakeetModelCandidate",(ROOT/"VoiceModelCatalog.java").read_text())
        registry=(ROOT/"VoiceModelRegistry.java").read_text()
        for forbidden in ("Class.forName", "DexClassLoader", "System.load", "HttpURLConnection", "java.net.", "ProcessBuilder"):
            self.assertNotIn(forbidden, registry)

    def test_pins_for_existing_candidates_match_existing_authority(self):
        catalog=(ROOT/"VoiceModelCatalog.java").read_text()
        for filename in ("LocalTranscriptLab.java", "EnglishModelCandidate.java"):
            source=(ROOT/filename).read_text()
            for sha in re.findall(r'"([a-f0-9]{64})"', source.split("interface ")[0].split("static final String SYNTHETIC_SILENCE")[0]):
                self.assertIn(sha, catalog)
        self.assertEqual(2, catalog.count("Qualification.CANDIDATE"))
        self.assertNotIn("Qualification.QUALIFIED",catalog)

    def test_release_key_not_shipped(self):
        release=(ROOT/"VoiceModelReleaseApproval.java").read_text()
        self.assertIn("PublicKey pinned",release)
        self.assertNotIn("BEGIN PUBLIC KEY",release)
        self.assertNotIn("KeyPairGenerator",release)

if __name__ == "__main__":
    unittest.main()

