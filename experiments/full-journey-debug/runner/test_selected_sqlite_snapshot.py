import hashlib,json,pathlib,re,sqlite3,tempfile,unittest,uuid
from journeytest_native_adapter import parse_selected_sqlite,Hold,canonical,sha
ROOT=pathlib.Path(__file__).resolve().parents[3]
DDL=[json.loads(x) for x in re.findall(r'^\s*("CREATE [^\n]+?")\s*,?\s*$',(ROOT/'android/app/src/main/java/com/inpersonmeetkit/app/SelectedTranscriptSqliteSchema.java').read_text(),re.M)]
assert len(DDL)==9
class Snapshot(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.execute('PRAGMA foreign_keys=ON');self.c.execute('PRAGMA application_id=1296781905');self.c.execute('PRAGMA user_version=1');[self.c.execute(d) for d in DDL];self.c.commit()
  self.scope=dict(installation=str(uuid.uuid4()),meeting_id=str(uuid.uuid4()),seal_digest='a'*64,transcript_version_digest='b'*64,language='he',owner=str(uuid.uuid4()),config=str(uuid.uuid4()),principal='isolated-active-qa-agent');self.key=sha(canonical(self.scope));self.envelope='c'*64
 def tearDown(self):self.c.close()
 def raw(self):self.c.commit();return self.c.serialize()
 def test_empty_then_intent_receipt_result(self):
  self.assertEqual(parse_selected_sqlite(self.raw()),dict(intent=[],receipt=[],result=[]));self.c.execute('INSERT INTO intent VALUES(?,?,?)',(self.key,canonical(self.scope),self.envelope));self.assertEqual(len(parse_selected_sqlite(self.raw())['intent']),1)
  r=dict(owner_id=self.scope['owner'],agent_config_id=self.scope['config'],agent_principal=self.scope['principal'],meeting_id=self.scope['meeting_id'],seal_digest=self.scope['seal_digest'],transcript_version_digest=self.scope['transcript_version_digest'],request_id=str(uuid.uuid4()),envelope_digest=self.envelope);self.c.execute('INSERT INTO receipt VALUES(?,?,?)',(self.key,r['request_id'],canonical(r)));self.assertEqual(parse_selected_sqlite(self.raw())['receipt'][0][2],r)
  v=dict(request_id=r['request_id'],result_id=str(uuid.uuid4()),summary='Synthetic',review_required=True);v['result_digest']=sha(canonical(v));self.c.execute('INSERT INTO result VALUES(?,?,?)',(self.key,v['result_id'],canonical(v)));self.assertEqual(parse_selected_sqlite(self.raw())['result'][0][2],v)
 def test_wrong_scope_and_schema(self):
  self.c.execute('INSERT INTO intent VALUES(?,?,?)',('d'*64,canonical(self.scope),self.envelope));self.assertRaises(Hold,parse_selected_sqlite,self.raw())
 def test_mismatch_schema(self):
  self.c.execute('DROP TRIGGER intent_no_delete');self.assertRaises(Hold,parse_selected_sqlite,self.raw())
if __name__=='__main__':unittest.main()
