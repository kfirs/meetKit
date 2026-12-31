from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]/"app/src/main"
P=ROOT/"java/com/inpersonmeetkit/app"
class Scope(unittest.TestCase):
    def test_no_registration_or_test_gate_broadening(self):
        for name in ("MainActivity","CaptureService","LocalFlowQualification","LegacyAudioSealPlatform","LegacyTranscriptProductCoordinator","LegacyAudioProvenance"):
            for new in ("LocalHebrewPilotSqliteCore","AndroidLocalHebrewPilotSqliteStore"):
                self.assertNotIn(new,(P/(name+".java")).read_text())
        self.assertNotIn("AndroidLocalHebrewPilotSqliteStore",(ROOT/"AndroidManifest.xml").read_text())
        self.assertIn('debuggable&&"com.inpersonmeetkit.app.journeytest".equals(packageName)',(P/"LocalFlowQualification.java").read_text())
        s=(P/"AndroidLocalHebrewPilotSqliteStore.java").read_text()
        for bad in ("LocalFlowQualification","CREATE_IF_NECESSARY|","deleteDatabase","getDatabasePath","java.net","AgentTranscriptHandoff"):
            self.assertNotIn(bad,s)
    def test_native_open_preflight_no_mode_conversion(self):
        s=(P/"AndroidLocalHebrewPilotSqliteStore.java").read_text()
        self.assertLess(s.index("requireRollbackHeader(header,size)"),s.index("SQLiteDatabase.openDatabase("))
        self.assertIn('!"-wal".equals(suffix)&&!"-shm".equals(suffix)',s)
        self.assertIn('.setJournalMode("DELETE").setSynchronousMode("FULL")',s)
        self.assertNotIn("disableWriteAheadLogging",s)
        self.assertNotIn("PRAGMA journal_mode=DELETE",s)
    def test_sql_retirement_and_exact_read_boundaries(self):
        s=(P/"LocalHebrewPilotSqliteCore.java").read_text()
        self.assertIn("e.identity.authorityEpoch>=Math.max(bound.authorityEpoch,h.observed)",s)
        self.assertIn("h.pending==DISCONNECT&&expected.same(allowed(h).identity)",s)
        self.assertIn("update(h,h.steady(h.observed,Math.max(h.retired,e.epoch),false,h.state))",s)
        self.assertIn("begin.capture(w.original)",s)
        self.assertIn("verifySchema()",s)
        schema=(P/"LocalHebrewPilotSqliteSchema.java").read_text()
        self.assertIn("pilot_event_no_update",schema);self.assertIn("pilot_event_no_delete",schema)
        self.assertIn("pilot_one_original_begin",schema)
if __name__=="__main__":unittest.main()
