"""Real host SQLite controls for exact R4 DDL; not Android backend qualification."""
import hashlib,json,os,pathlib,re,sqlite3,subprocess,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
SRC=(ROOT/'android/app/src/main/java/com/inpersonmeetkit/app/SelectedTranscriptSqliteSchema.java').read_text()
DDL=[json.loads(x) for x in re.findall(r'^\s*("CREATE [^\n]+?")\s*,?\s*$',SRC,re.M)]
assert len(DDL)==9
VERSION=1;APPID=1296781905
KEY='a'*64;OTHER='b'*64
SCOPE=b'{"scope":"synthetic-only"}';ENV='c'*64;RECEIPT=b'{"request_id":"stub"}';RESULT=b'{"summary":"stub"}'
REQUEST='11111111-1111-4111-8111-111111111111';RID='22222222-2222-4222-8222-222222222222'
def open_db(p):
 c=sqlite3.connect(p,isolation_level=None);assert c.execute('PRAGMA journal_mode=DELETE').fetchone()==('delete',);c.execute('PRAGMA synchronous=FULL');c.execute('PRAGMA foreign_keys=ON');assert c.execute('PRAGMA synchronous').fetchone()==(2,);assert c.execute('PRAGMA foreign_keys').fetchone()==(1,);return c
def create(p):
 c=open_db(p);c.execute('BEGIN IMMEDIATE')
 for ddl in DDL:c.execute(ddl)
 c.execute('PRAGMA application_id='+str(APPID));c.execute('PRAGMA user_version='+str(VERSION));c.execute('COMMIT');return c
def reserve(c,k=KEY):c.execute('INSERT INTO intent VALUES(?,?,?)',(k,SCOPE,ENV))
def stage_receipt(c,k=KEY,r=REQUEST,p=RECEIPT):c.execute('INSERT INTO receipt VALUES(?,?,?)',(k,r,p))
def stage_result(c,k=KEY,r=RID,p=RESULT):c.execute('INSERT INTO result VALUES(?,?,?)',(k,r,p))
def crash(db,counter):
 c=open_db(db);c.execute('BEGIN IMMEDIATE');reserve(c);c.execute('COMMIT')
 with open(counter,'ab') as f:f.write(b'prepare\n');f.flush();os.fsync(f.fileno())
 c.execute('BEGIN IMMEDIATE');stage_receipt(c);os._exit(71)
class SQLiteControls(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.temp.name)/'fixture.sqlite';self.c=create(self.path)
 def tearDown(self):self.c.close();self.temp.cleanup()
 def test_exact_schema_and_immutable_cold_result(self):
  c=self.c;self.assertEqual({x[0] for x in c.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'")},set(DDL));self.assertEqual(c.execute('PRAGMA application_id').fetchone(),(APPID,));self.assertEqual(c.execute('PRAGMA user_version').fetchone(),(VERSION,))
  reserve(c);stage_receipt(c);stage_result(c);c.close();self.c=open_db(self.path);self.assertEqual(self.c.execute('SELECT payload FROM result WHERE selection=?',(KEY,)).fetchone(),(RESULT,));self.assertEqual(self.c.execute('PRAGMA quick_check').fetchone(),('ok',));self.assertEqual(self.c.execute('PRAGMA foreign_key_check').fetchall(),[])
  for table in ('intent','receipt','result'):
   for statement in ('UPDATE '+table+' SET selection=selection','DELETE FROM '+table):
    with self.assertRaises(sqlite3.IntegrityError):self.c.execute(statement)
 def test_uniqueness_bounds_and_parent(self):
  c=self.c
  with self.assertRaises(sqlite3.IntegrityError):stage_receipt(c)
  with self.assertRaises(sqlite3.IntegrityError):stage_result(c)
  reserve(c)
  with self.assertRaises(sqlite3.IntegrityError):reserve(c)
  stage_receipt(c);reserve(c,OTHER)
  with self.assertRaises(sqlite3.IntegrityError):stage_receipt(c,OTHER)
  with self.assertRaises(sqlite3.IntegrityError):stage_result(c,OTHER)
  with self.assertRaises(sqlite3.IntegrityError):stage_result(c,p=b'x'*65537)
  with self.assertRaises(sqlite3.IntegrityError):stage_result(c,p='not BLOB')
  stage_result(c)
  with self.assertRaises(sqlite3.IntegrityError):stage_result(c,p=b'changed')
 def test_crash_after_prepare_before_receipt_commit_blocks_reoffer(self):
  self.c.close();counter=self.path.parent/'attempts.txt';r=subprocess.run([sys.executable,__file__,'--crash-child',str(self.path),str(counter)],timeout=10);self.assertEqual(r.returncode,71)
  self.c=open_db(self.path);self.assertEqual(self.c.execute('SELECT selection FROM intent').fetchall(),[(KEY,)]);self.assertEqual(self.c.execute('SELECT * FROM receipt').fetchall(),[]);self.assertEqual(self.c.execute('SELECT * FROM result').fetchall(),[])
  with self.assertRaises(sqlite3.IntegrityError):reserve(self.c)
  self.assertEqual(counter.read_bytes(),b'prepare\n')
 def test_explicit_rollback_partial_receipt(self):
  c=self.c;reserve(c);c.execute('BEGIN IMMEDIATE');stage_receipt(c);c.execute('ROLLBACK');self.assertEqual(c.execute('SELECT * FROM receipt').fetchall(),[])
  with self.assertRaises(sqlite3.IntegrityError):reserve(c)
if __name__=='__main__':
 if len(sys.argv)==4 and sys.argv[1]=='--crash-child':crash(sys.argv[2],sys.argv[3])
 unittest.main()
