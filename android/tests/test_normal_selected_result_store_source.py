from pathlib import Path
import unittest
P=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
def read(n):return (P/(n+".java")).read_text()
class NormalSelectedStoreSource(unittest.TestCase):
    def test_separate_unregistered_private_preopened_schema(self):
        native=read("AndroidNormalSelectedResultStore");core=read("NormalSelectedResultStore");old=read("AndroidSelectedTranscriptSqliteStore")
        self.assertIn('PACKAGE="com.meetmekit.app",FILE="normal-selected-results-v1.sqlite"',native)
        self.assertIn("SQLiteDatabase database()",native)
        self.assertIn("db==lease.database()",native)
        self.assertIn("getNoBackupFilesDir().getCanonicalFile()",native)
        self.assertNotIn("SQLiteDatabase.openDatabase",native)
        self.assertNotIn("CREATE TABLE",native+core)
        self.assertIn("LegacyTranscriptProductCoordinator.available",old)
        self.assertNotIn("AndroidNormalSelectedResultStore",read("MainActivity"))
        self.assertNotIn("NormalSelectedResultStore",read("SelectedAgentDetailSession"))
        self.assertIn("PRAGMA application_id",core);self.assertIn("PRAGMA secure_delete",core)
        self.assertIn("NormalSelectedResultSchema.DDL",core)
    def test_exact_scope_immutable_durable_intent_and_result(self):
        s=read("NormalSelectedResultStore");schema=read("NormalSelectedResultSchema")
        for key in ("installation","enrollment_id","owner_id","agent_config_id","agent_principal","meeting_id","seal_digest","transcript_version_digest","language"):
            self.assertIn('"'+key+'"',s)
        self.assertIn("scope.matches(s,c)",s);self.assertIn("NormalSelectedResultSchema.MAX_ROWS",s)
        self.assertIn("validateReceipt(frozen,s,c)",s);self.assertIn("validateResult(frozen,frozenReceipt,s,c)",s)
        self.assertIn("liveRow()==null",s)
        self.assertIn("normal_selected_transition",schema);self.assertIn("normal_selected_no_delete",schema)
        self.assertNotIn("transport.prepare",s)
    def test_withdrawal_immediate_local_and_metadata_only(self):
        s=read("NormalSelectedResultStore")
        self.assertIn("fence.retire();clear.run();return new WithdrawalTicket",s)
        self.assertIn("t.used.compareAndSet(false,true)",s)
        self.assertIn("state='cancel_pending',receipt=NULL,result=NULL",s)
        self.assertIn('need("cancel_pending".equals(state(r)))',s)
        self.assertIn("ticket.authority.confirmed(ticket.scope,exact.clone(),raw.clone())",s)
        self.assertIn("state='canceled' WHERE scope_key=? AND state='cancel_pending'",s)
        self.assertNotIn("java.net",s)
    def test_heavy_source_authority_outside_transaction(self):
        s=read("NormalSelectedResultStore")
        self.assertIn("exact(s,c,a);T out=db.transaction(this::fast,work);exact(s,c,a);return out;",s)
        self.assertIn("current();gate.run();result=work.run();current();gate.run();durability();commit=true;",s)
if __name__=="__main__":unittest.main()
