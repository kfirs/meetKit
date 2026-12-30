"""Synthetic pure boundary tests. No device, real audio, or camera."""
import io,json,unittest,zipfile
import recovery_export_fixture as R
from local_export_proof import exact_zip as normal_zip,Hold

class RecoveryTests(unittest.TestCase):
 def setUp(self):
  self.audio=b'synthetic-audio-contract-fixture';self.jpg=b'\xff\xd8synthetic-jpeg\xff\xd9';second=b'\xff\xd8second-jpeg\xff\xd9'
  items=[R.row('audio',R.AUDIO_ID,self.audio,R.STAMP),R.row('photo',R.PHOTO6_ID,self.jpg,R.STAMP),R.row('photo',R.PHOTO8_ID,second,R.STAMP)]
  m=dict(meeting_id=R.MEETING_ID,title=R.SOURCE_TITLE,state='finished',delivery='local',consent=True,automatic_upload=False,endpoint='',token_key='',started_at=R.STAMP,ended_at='2026-12-29T10:00:24Z',items=items)
  source={'AUDIO':self.audio,'PHOTO6':self.jpg,'PHOTO8':second,'MANIFEST':json.dumps(m).encode()}
  self.source=tuple((role,R.SOURCE_NAMES[role],raw,R.digest(raw)) for role,raw in source.items())
  self.prepared=R.prepare(self.source);self.files={name:raw for _,name,raw,_ in self.prepared};self.fixture=json.loads(self.files['meeting.json']);self.media={name:raw for role,name,raw,_ in self.prepared if role in R.MEDIA_ROLES}
  self.meta={k:self.fixture[k] for k in R.FIELDS};self.meta.update(retained_unverified_camera_source_count=2,unverified_local_media=[],recovery_required=True)
 def zipped(self,meta=None,media=None):
  out=io.BytesIO()
  with zipfile.ZipFile(out,'w') as z:
   z.writestr('meeting.json',json.dumps(meta if meta is not None else self.meta))
   for k,v in (self.media if media is None else media).items():z.writestr(k,v)
  return out.getvalue()
 def test_exact_recovery(self):
  self.assertEqual(self.files[R.NAMES['STAGE_SAVE']],self.jpg+R.LATE)
  self.assertEqual(self.files[R.NAMES['STAGE_CANCEL']],R.LATE)
  self.assertEqual(self.files[R.NAMES['PHOTO']],self.jpg)
  self.assertNotIn(R.CANCEL_ID+'.jpg',self.files)
  self.assertEqual(R.exact_zip(self.zipped(),self.fixture,self.media),R.digest(self.zipped()))
  with self.assertRaises(Hold):normal_zip(self.zipped(),self.fixture,self.media)
 def test_excludes_stage_name_and_contents(self):
  for role in ('STAGE_SAVE','STAGE_CANCEL'):
   bad=dict(self.media);bad[R.NAMES[role]]=self.files[R.NAMES[role]]
   with self.assertRaises(Hold):R.exact_zip(self.zipped(media=bad),self.fixture,self.media)
  bad=dict(self.media);bad[R.NAMES['PHOTO']]=self.files[R.NAMES['STAGE_SAVE']]
  with self.assertRaises(Hold):R.exact_zip(self.zipped(media=bad),self.fixture,self.media)
  bad=dict(self.media);bad[R.CANCEL_ID+'.jpg']=R.LATE
  with self.assertRaises(Hold):R.exact_zip(self.zipped(media=bad),self.fixture,self.media)
 def test_only_positive_aggregate_metadata(self):
  for key,value in (('retained_unverified_camera_source_count',0),('retained_unverified_camera_source_count',True),('retained_camera_sources',R.RETAINED),('open_photo',{}),('unverified_local_media',[R.NAMES['STAGE_CANCEL']]),('recovery_required',False),('consent',1),('endpoint','fixture.invalid')):
   bad=dict(self.meta);bad[key]=value
   with self.assertRaises(Hold):R.exact_zip(self.zipped(meta=bad),self.fixture,self.media)
 def test_source_and_target_fences(self):
  bad=list(self.source);role,name,raw,sha=bad[0];bad[0]=(role,name,raw+b'x',sha)
  with self.assertRaises(Hold):R.prepare(tuple(bad))
  with self.assertRaises(Hold):R.target('STAGE_SAVE','../anything',R.LATE,R.digest(R.LATE))
  with self.assertRaises(Hold):R.target('STAGE_CANCEL',R.NAMES['PHOTO'],R.LATE,R.digest(R.LATE))
  for role,name,raw,sha in self.prepared:self.assertEqual(R.target(role,name,raw,sha),R.DIR+'/'+name)
 def test_immutable_readback_and_exact_directory(self):
  def fake(serial,*cmd,data=b''):
   self.assertEqual(serial,'emulator-5554');dest=cmd[-1];file=dest.split('/')[-1]
   if 'ls' in cmd:return ('\n'.join(self.files)+'\n').encode()
   raw=self.files[file]
   if 'stat' in cmd:return str(len(raw)).encode()
   if 'sha256sum' in cmd:return (R.digest(raw)+'  '+dest).encode()
   if 'head' in cmd:return raw
   raise AssertionError('unexpected')
  for role,name,raw,sha in self.prepared:R.readback('emulator-5554',role,name,raw,sha,fake)
  R.exact_directory('emulator-5554',fake)
  self.files[R.NAMES['STAGE_CANCEL']]+=b'changed'
  role,name,raw,sha=next(x for x in self.prepared if x[0]=='STAGE_CANCEL')
  with self.assertRaises(Hold):R.readback('emulator-5554',role,name,raw,sha,fake)
  self.files[R.CANCEL_ID+'.jpg']=R.LATE
  with self.assertRaises(Hold):R.exact_directory('emulator-5554',fake)
if __name__=='__main__':unittest.main(verbosity=2)
