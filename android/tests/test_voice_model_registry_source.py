"""Source boundary/metadata parity; host Java exercises actual registry protocol."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1] / "app/src/main/java/com/inpersonmeetkit/app"

class VoiceModelRegistrySourceTest(unittest.TestCase):
    def test_no_registry_activation_or_new_authority(self):
        allowed = {"VoiceModelRegistry.java", "VoiceModelCatalog.java", "VoiceModelReleaseApproval.java",
                   "VoiceModelRegistryMetadata.java", "VoiceModelSqliteCore.java", "AndroidVoiceModelRegistryStore.java", "ParakeetModelCandidate.java", "SpeakerDiarizationCandidate.java", "VoiceModelQualityEvidence.java"}
        for source in ROOT.glob("*.java"):
            if source.name not in allowed:
                text = source.read_text()
                self.assertNotRegex(text, r"\b(?:VoiceModel(?:Registry|Catalog|ReleaseApproval|RegistryMetadata|SqliteCore)|AndroidVoiceModelRegistryStore)\b", source.name)
        # Separate inert descriptor, never a compiled registration or release grant.
        candidate=(ROOT/"ParakeetModelCandidate.java").read_text()
        self.assertIn("Qualification.CANDIDATE",candidate)
        self.assertNotIn("Qualification.QUALIFIED",candidate)
        self.assertNotRegex(candidate,r"\bnew\s+VoiceModelRegistry\s*\(")
        self.assertNotRegex(candidate,r"\b(?:install|activate|selection|withSelected|verifyRelease|openEngine)\s*\(")
        for forbidden in ("Class.forName", "DexClassLoader", "System.load", "HttpURLConnection", "java.net.", "ProcessBuilder", "EngineAdapter"):
            self.assertNotIn(forbidden,candidate)
        self.assertNotRegex(candidate,r"\b(?:VoiceModelSqliteCore|VoiceModelRegistryMetadata|AndroidVoiceModelRegistryStore)\b")
        self.assertNotIn("ParakeetModelCandidate",(ROOT/"VoiceModelCatalog.java").read_text())
        # New standalone typed metadata is allowed, but no current caller or registration/authority surface.
        candidate=(ROOT/"SpeakerDiarizationCandidate.java").read_text()
        self.assertIn("Qualification.CANDIDATE",candidate)
        self.assertIn("productAvailable(){return false;}",candidate)
        self.assertNotIn("Qualification.QUALIFIED",candidate)
        for forbidden in ("new VoiceModelRegistry(", "VoiceModelCatalog", "VoiceModelReleaseApproval", "EngineAdapter", "AssetStore", "Installer", "Authority", "withSelected", ".install("):
            self.assertNotIn(forbidden,candidate)
        self.assertNotRegex(candidate,r"\b(?:VoiceModelSqliteCore|VoiceModelRegistryMetadata|AndroidVoiceModelRegistryStore)\b")
        for source in ROOT.glob("*.java"):
            if source.name!="SpeakerDiarizationCandidate.java":self.assertNotIn("SpeakerDiarizationCandidate",source.read_text(),source.name)
        quality=(ROOT/"VoiceModelQualityEvidence.java").read_text()
        self.assertIn("quality_descriptor_identity",quality)
        self.assertNotIn("Qualification.QUALIFIED",quality)
        for forbidden in ("new VoiceModelRegistry(", "VoiceModelCatalog", "VoiceModelReleaseApproval", "EngineAdapter", "AssetStore", "Installer", "withSelected", ".install("):
            self.assertNotIn(forbidden,quality)
        for source in ROOT.glob("*.java"):
            if source.name!="VoiceModelQualityEvidence.java":
                self.assertNotIn("VoiceModelQualityEvidence",source.read_text(),source.name)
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

    def test_private_store_remains_unregistered_and_fail_closed(self):
        android=(ROOT/"AndroidVoiceModelRegistryStore.java").read_text()
        core=(ROOT/"VoiceModelSqliteCore.java").read_text()
        for required in ("getNoBackupFilesDir()", "Build.VERSION.SDK_INT>=29", "fresh==explicitlyCreateNew",
                         "requireRollbackHeader", "setJournalMode(\"DELETE\").setSynchronousMode(\"FULL\")",
                         "AndroidSelectedTranscriptDirectorySync.sync(dir)", "st.st_nlink==1",
                         "st.st_dev==dev&&st.st_ino==ino", "setErrorHandler(ignored->{})"):
            self.assertIn(required, android)
        for forbidden in ("CREATE_IF_NECESSARY", "OPEN_CREATE", ".delete(", "deleteDatabase(", "getWritableDatabase"):
            self.assertNotIn(forbidden, android)
        self.assertIn("host.verifyInstalled",core)
        self.assertIn("registry_store_owner_fence",core)
        self.assertIn("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL",core)
        self.assertNotIn("name NOT LIKE",core)
        self.assertIn("INSERT INTO model_selection",core)
        self.assertNotIn("UPDATE model_selection",core)
        self.assertNotIn("DELETE FROM model_selection",core)

    def test_release_key_not_shipped(self):
        release=(ROOT/"VoiceModelReleaseApproval.java").read_text()
        self.assertIn("PublicKey pinned",release)
        self.assertNotIn("BEGIN PUBLIC KEY",release)
        self.assertNotIn("KeyPairGenerator",release)

if __name__ == "__main__":
    unittest.main()
