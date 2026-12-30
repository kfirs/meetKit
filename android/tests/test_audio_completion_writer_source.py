"""Source-only exact integration guard; no runtime/media claims."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]/'app/src/main/java/com/inpersonmeetkit/app'
def source(path):return (ROOT/path).read_text()
class WriterSource(unittest.TestCase):
 def test_disabled_no_provisioning(self):
  s=source('LegacyAudioSealPlatform.java');self.assertIn('static final boolean ENABLED=false;',s);self.assertIn('if(!ENABLED)return null;',s);self.assertIn('getNoBackupFilesDir()',s)
  for action in ('mkdir(', 'createNewFile(', 'FileOutputStream(', 'startService(', 'MediaRecorder('):self.assertNotIn(action,s)
 def test_actual_same_fd_and_pre_native_inode(self):
  v=source('LegacyAacValidator.java');p=source('LegacyAudioSealPlatform.java');svc=source('CaptureService.java')
  self.assertLess(v.index('LegacyAudioSealPlatform.before(trustedProofTarget,in,expectedBytes)'),v.index('x.setDataSource(in.getFD(),0,expectedBytes)'))
  self.assertLess(v.index('x.setDataSource(in.getFD(),0,expectedBytes)'),v.index('LegacyAudioSealPlatform.after(before,in,frames,outputRate,1)'))
  self.assertIn('Os.fstat(in.getFD())',p);self.assertIn('Os.lstat(f.getPath())',p);self.assertIn('before.sha.equals(hash(in,before.bytes))',p);self.assertIn('decoded.bytes.identity.startsWith(captureInode+\":\")',p)
  self.assertLess(svc.index('LegacyAudioSealPlatform.captureInode('),svc.index('current.start(file,'))
  self.assertIn('validation.originalDigest.equals(item.getString("sha256"))',svc)
 def test_native_release_dominates_completion(self):
  r=source('LegacyRecorder.java');svc=source('CaptureService.java');p=source('LegacyAudioSealPlatform.java')
  self.assertIn('drainVerified&&released()&&cleanStop()&&!signals.faulted()',r)
  self.assertIn('signals.drain(3000)&&!signals.faulted();if(confirmed)drainVerified=true',r)
  self.assertIn('current.verifiedRelease()',p)
  end=svc.split('private void end(',1)[1].split('private boolean audioSealStopped',1)[0]
  self.assertLess(end.index('drainedClean()'),end.index('LegacyAacValidator.observed('));self.assertLess(end.index('MeetingStore.closeSegment('),end.index('audioCompletion.committed('))
  self.assertIn('PROCESS.current()==null&&!inputUnconfirmed&&microphoneMeeting.isEmpty()',svc)
 def test_only_normal_finish_and_private_manifest(self):
  s=source('MeetingStore.java');finish=s.split('static synchronized JSONObject finish(Context c,String id,',1)[1].split('static synchronized void delivery',1)[0]
  self.assertIn('audioSeal.receiptIfCurrent(j,active(c),guard)',finish);self.assertLess(finish.index('j.put(LegacyAudioCompletionWriter.FIELD,completion)'),finish.index('save(c,j)'))
  self.assertIn('j.remove(LegacyAudioCompletionWriter.FIELD);j.put("state","interrupted")',s)
  self.assertIn('j.has(LegacyAudioCompletionWriter.FIELD)||CaptureOwnership.provisionedOrRequired(c)',s)
  manifest=s.split('static JSONObject manifest(',1)[1].split('static List<JSONObject> recent',1)[0];self.assertNotIn('completion',manifest);self.assertIn('"meeting_id","title","started_at","ended_at","consent","items"',manifest)
if __name__=='__main__':unittest.main(verbosity=2)
