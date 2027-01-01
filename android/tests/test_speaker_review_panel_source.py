import pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
P=ROOT/'android/app/src/main/java/com/inpersonmeetkit/app'
class Source(unittest.TestCase):
 def test_default_and_no_clip(self):
  s=(P/'SpeakerReviewPanel.java').read_text()
  self.assertIn('SpeakerReviewPanel(Activity a){this(a,null);}',s)
  self.assertIn('if(binding!=null&&scope!=null',s)
  self.assertIn('listen.setEnabled(false)',s)
  for token in ('MediaPlayer','AudioTrack','Intent','SharedPreferences','HttpURLConnection','FileInputStream','listenCurrent('):
   self.assertNotIn(token,s)
 def test_local_visible_boundary(self):
  s=(P/'SpeakerReviewPanel.java').read_text()
  self.assertIn('selection!=exact',s);self.assertIn('!current()||!exact.available()',s)
  self.assertIn('old.retire()',s);self.assertIn('name.setText("")',s)
  self.assertIn('name.setSaveEnabled(false)',s);self.assertIn('IME_FLAG_NO_PERSONALIZED_LEARNING',s)
  self.assertIn('setMinHeight(dp(48))',s);self.assertIn('new ArrayBlockingQueue<>(1)',s)
 def test_exact_worker_scope(self):
  s=(P/'SpeakerReviewSelection.java').read_text()
  for field in ('owner','installation','meeting','epoch','witness','textResult'):
   self.assertIn('t.expected.'+field,s)
  self.assertIn('binding.current(scope)',s)
  self.assertIn('if(!explicit||opened||presenter!=null||durable!=null)',s)
  self.assertIn('presenter.name(identity,key,name,true,this::current)',s)
  self.assertIn('label.speaker<0',s);self.assertIn('Reason.OVERLAP',s)
if __name__=='__main__':unittest.main()
