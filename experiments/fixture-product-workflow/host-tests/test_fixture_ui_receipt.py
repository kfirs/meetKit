"""Golden host-only journal-bound receipt and manual helper negative cases."""
import importlib.util,pathlib,sys,unittest,xml.etree.ElementTree as ET,tempfile,uuid,json,hashlib,hmac
root=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from fixture_product_journal_oracle import journal,FIXTURE_SHA,BYTES,TITLE
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,root/path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
m=module('fixture','verify-fixture-journey-ui.py');a=module('manual','author-manual-fixture-return.py')
class Checks(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=pathlib.Path(self.tmp.name).resolve()
  self.mid=str(uuid.uuid4());self.seg=str(uuid.uuid4());self.d=self.base/self.mid;self.d.mkdir()
  now='2026-12-31T09:00:00Z'
  self.doc=dict(meeting_id=self.mid,title=TITLE,started_at=now,consent=True,items=[dict(id=self.seg,kind='audio',captured_at=now,filename=self.seg+'.m4a',mime='audio/mp4',sha256=FIXTURE_SHA,size_bytes=BYTES)],state='finished',automatic_upload=False,endpoint='',token_key='',ended_at=now,delivery='local')
  self.record();(self.d/(self.seg+'.m4a')).write_bytes((root/'assets/aac/short.m4a').read_bytes());self.j=journal(self.d)
 def record(self):(self.d/'meeting.json').write_text(json.dumps(self.doc,separators=(',',':'),ensure_ascii=False))
 def xml(self,phase='SYNTHETIC_TRANSCRIPT_READY',digest_change=False):
  r=ET.Element('hierarchy');text=m.REF;p,s,v=m.expected(text,self.j)
  if digest_change:v='0'*64
  ET.SubElement(r,'node',{'package':m.PKG,'content-desc':'Synthetic journey status','text':phase});ET.SubElement(r,'node',{'package':m.PKG,'content-desc':'Actual synthetic model transcript','text':'ACTUAL MODEL TEXT · synthetic only · review required\n'+text+'\nSynthetic source frames: 254976\nSynthetic fixture provenance: '+p+'\nSynthetic selection seal: '+s+'\nSynthetic version: '+v});return r
 def test_ready(self):
  r=m.verify(self.xml(),'ready',self.j);self.assertEqual(r['word_edits'],0);self.assertEqual(r['critical_matches'],8);self.assertEqual(r['journal_meeting_id'],self.mid)
 def test_digest_denied(self):
  with self.assertRaises(ValueError):m.verify(self.xml(digest_change=True),'ready',self.j)
 def test_no_ready_from_reopen(self):
  with self.assertRaises(ValueError):m.verify(self.xml('SYNTHETIC_TRANSCRIPT_REOPENED'),'ready',self.j)
 def test_scripted_exact_result(self):
  r=self.xml('FIXTURE_RESULT_STORED_VERIFIED');n=ET.SubElement(r,'node',{'package':m.PKG,'content-desc':'Synthetic returned result','text':'SCRIPTED FIXTURE — NOT AN AI SUMMARY\nSCRIPTED FIXTURE ONLY. Selected transcript passed through the local test transport. This is not an AI summary.\n\nobservation: Fixture result: review the actual recognized transcript separately.'});self.assertEqual(m.verify(r,'stored',self.j)['result_kind'],'scripted')
  n.set('text',n.get('text')+' altered')
  with self.assertRaises(ValueError):m.verify(r,'stored',self.j)
 def test_foreign_ui(self):
  r=self.xml();r[0].set('package','other')
  with self.assertRaises(ValueError):m.verify(r,'ready',self.j)
 def test_journal_changed_even_same_uuid(self):
  self.doc['ended_at']='2026-12-31T10:00:00Z';self.record()
  with self.assertRaises(ValueError):m.verify(self.xml(),'ready',journal(self.d))
 def test_no_fake_completion(self):
  self.doc['audio_completion_v1']={};self.record()
  with self.assertRaises(ValueError):journal(self.d)
 def test_wrong_meeting(self):
  self.doc['meeting_id']=str(uuid.uuid4());self.record()
  with self.assertRaises(ValueError):journal(self.d)
 def test_wrong_audio(self):
  p=self.d/(self.seg+'.m4a');p.write_bytes(b'x'*BYTES)
  with self.assertRaises(ValueError):journal(self.d)
 def test_extra_and_duplicate(self):
  extra=self.d/'extra';extra.write_bytes(b'x')
  with self.assertRaises(ValueError):journal(self.d)
  extra.unlink();p=self.d/'meeting.json';p.write_text(p.read_text()[:-1]+',"delivery":"local"}')
  with self.assertRaises(ValueError):journal(self.d)
 def staged(self,wrong=False):
  ex=self.base/'manual-fixture-exchange-v1';ex.mkdir();authored=self.base/'insights.json';authored.write_text(json.dumps({'summary':'Reviewed independently','entries':[{'kind':'observation','text':'Synthetic only'}]}))
  _,seal,version=m.expected(m.REF,self.j);meeting=str(uuid.uuid4()) if wrong else self.mid
  e=dict(owner_id=a.OWNER,agent_config_id=a.CONFIG,agent_principal='synthetic-manual-reviewer',meeting_id=meeting,seal_digest=seal,transcript_version_digest=version,schema='meetmekit.selected-transcript-handoff.v1',scope='transcript_only',language='he',transcript=m.REF,review_required=True)
  rid=str(uuid.UUID(bytes=hashlib.md5(('meetmekit.synthetic-fixture-request.v1\nMANUAL\n'+version).encode()).digest(),version=3))
  r={k:e[k] for k in a.IDENT};r.update(request_id=rid,envelope_digest=a.digest(e))
  key=b'k'*32
  for name,v in [('request.json',e),('receipt.json',r),('ready.json',dict(schema='meetmekit.synthetic-manual-staged.v1',request_digest=a.digest(e),receipt_digest=a.digest(r),key_digest=hashlib.sha256(key).hexdigest()))]:(ex/name).write_bytes(a.canonical(v))
  (ex/'review-test-key.bin').write_bytes(key);return ex,authored,key
 def test_signed_manual_cold(self):
  ex,authored,key=self.staged();resp=a.body(ex,authored,self.j)
  self.assertEqual(resp['hmac_sha256'],hmac.new(key,(a.SCHEMA+'\n').encode()+a.canonical(resp['result']),hashlib.sha256).hexdigest())
  r=self.xml('FIXTURE_RESULT_COLD_READ_VERIFIED');n=ET.SubElement(r,'node',{'package':m.PKG,'content-desc':'Synthetic returned result','text':'MANUAL SYNTHETIC REVIEW — AUTHENTICATED TEST FILE ONLY\nReviewed independently\n\nobservation: Synthetic only'})
  self.assertEqual(m.verify(r,'cold',self.j,resp)['result_kind'],'manual_authenticated_test_file')
  with self.assertRaises(ValueError):m.verify(r,'cold',self.j)
  wrong=json.loads(json.dumps(resp));wrong['result']['agent_config_id']=str(uuid.uuid4())
  with self.assertRaises(ValueError):m.verify(r,'cold',self.j,wrong)
  wrong=json.loads(json.dumps(resp));wrong['result']['request_id']=str(uuid.uuid4())
  with self.assertRaises(ValueError):m.verify(r,'cold',self.j,wrong)
  n.set('text',n.get('text')+' changed')
  with self.assertRaises(ValueError):m.verify(r,'cold',self.j,resp)
 def test_manual_arbitrary_uuid_denied(self):
  ex,authored,key=self.staged(wrong=True)
  with self.assertRaises(ValueError):a.body(ex,authored,self.j)
 def test_manual_wrong_journal_digest_denied(self):
  ex,authored,key=self.staged();self.doc['ended_at']='2026-12-31T11:00:00Z';self.record()
  with self.assertRaises(ValueError):a.body(ex,authored,journal(self.d))
if __name__=='__main__':unittest.main()
