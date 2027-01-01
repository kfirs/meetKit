"""Narrow source/SQLite schema contracts, not Android DB qualification."""
import pathlib,re,sqlite3,unittest
P=pathlib.Path(__file__).resolve().parents[2]/'android/app/src/main/java/com/inpersonmeetkit/app'
CORE=(P/'PrivateSpeakerAliasCore.java').read_text()
STORE=(P/'AndroidPrivateSpeakerAliasStore.java').read_text()
class Test(unittest.TestCase):
 def test_unregistered_normal_product(self):
  for path in P.glob('*.java'):
   if path.name not in {'PrivateSpeakerAliasCore.java','AndroidPrivateSpeakerAliasStore.java','SpeakerReviewSelection.java'}:
    self.assertNotIn('PrivateSpeakerAliasCore',path.read_text(),path.name)
    self.assertNotIn('AndroidPrivateSpeakerAliasStore',path.read_text(),path.name)
  self.assertIn('if(!explicit)',CORE)
  self.assertIn('authority.requireCurrent(selected,timeline)',CORE)
  self.assertNotIn('FixtureAlias',CORE+STORE)
  self.assertNotIn('AgentTranscriptHandoff',CORE+STORE)
 def test_transaction_and_no_startup_ddl(self):
  self.assertNotIn('openDatabase(',STORE)
  self.assertNotIn('execSQL(',STORE)
  self.assertIn('lease.require(db)',STORE)
  self.assertIn('db.beginTransaction()',STORE)
  self.assertIn('if(!Arrays.equals(actual,expected))return false',STORE)
  self.assertIn('require(scope);gate.current();db.setTransactionSuccessful()',STORE)
  self.assertIn('finally{db.endTransaction();}',STORE)
  self.assertIn('Arrays.equals(readBounded(scope),replacement)',STORE)
  self.assertIn('MAX_TOTAL_BYTES',STORE)
  self.assertIn('MAX_SCOPES',STORE)
 def test_scope_and_key_policy(self):
  for key in ('s.owner','s.installation','s.meeting','s.epoch','s.seal','s.version','timelineIdentity'):
   self.assertIn(key,CORE)
  self.assertIn('positive.get(section).contains(row.key.speaker)',CORE)
  self.assertIn('k.equals(issued.get(key(k)))',CORE)
  self.assertIn('snapshot.revision+1',CORE)
  self.assertIn('Arrays.equals(previous,store.read(scope))',CORE)
 def test_proposed_schema_constraints_sqlite(self):
  sql=re.search(r'PROPOSED_DDL="([^"]+)"',STORE).group(1)
  db=sqlite3.connect(':memory:');db.execute(sql)
  db.execute('insert into private_speaker_alias_v1 values (?,?)',('a'*64,b'fixture'))
  for key,value in [('short',b'fixture'),('b'*64,b''),('c'*64,b'x'*196609),('d'*64,'text'),('a'*64,b'duplicate')]:
   with self.assertRaises(sqlite3.IntegrityError): db.execute('insert into private_speaker_alias_v1 values (?,?)',(key,value))
  self.assertEqual(db.execute('select payload from private_speaker_alias_v1').fetchone()[0],b'fixture')
  db.close()
if __name__=='__main__':unittest.main()
