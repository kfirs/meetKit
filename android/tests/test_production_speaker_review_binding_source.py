"""Unregistered production mode and legacy fixture boundary, not Android UI proof."""
import pathlib,unittest
P=pathlib.Path(__file__).resolve().parents[2]/'android/app/src/main/java/com/inpersonmeetkit/app'
S=(P/'SpeakerReviewSelection.java').read_text();V=(P/'SpeakerReviewPanel.java').read_text()
class Source(unittest.TestCase):
 def test_factory_absent_from_normal_product(self):
  for path in P.glob('*.java'):
   if path.name not in ('SpeakerReviewSelection.java','SpeakerReviewPanel.java'):
    self.assertNotIn('SpeakerReviewPanel.production(',path.read_text(),path.name)
    self.assertNotIn('SpeakerReviewSelection.production(',path.read_text(),path.name)
  self.assertIn('static SpeakerReviewPanel production(Activity a,SpeakerReviewSelection.Binding b)',V)
  self.assertIn('SpeakerReviewPanel(Activity a){this(a,null);}',V)
  self.assertIn('selection=production?SpeakerReviewSelection.production(scope,binding)',V)
  self.assertIn('private final boolean production;',S)
  self.assertIn('if(production&&binding instanceof ProductionBinding)',S)
 def test_lease_and_no_fallback(self):
  self.assertIn('openVerifiedAliasLease(scope,t);current()',S)
  self.assertIn('verified.requireCurrent(selected,timeline);current()',S)
  self.assertIn('if(durable==null)presenter=new SpeakerReviewPresenter',S)
  self.assertIn('durable.canName(row.key):!production',S)
  self.assertIn('if(production){',S)
  self.assertIn('if(durable==null||!durable.canName(key))throw',S)
  self.assertIn('durable.assign(key,name,true,offset)',S)
  self.assertNotIn('openDatabase(',S+V)
  self.assertNotIn('execSQL(',S+V)
 def test_readonly_view_and_worker_edit_guard(self):
  for x in ('name.setEnabled(canEdit&&!busy)','save.setEnabled(canEdit&&!busy)','clear.setEnabled(canEdit&&!busy)','nameUnavailable.setVisibility(show&&!canEdit?VISIBLE:GONE)','editable.contains(chosen.key)','editable=out.editable'):
   self.assertIn(x,V)
  self.assertIn('editable=Collections.emptySet();chosen=null',V)
  self.assertIn('if(show)sampleEvidence(editorEvidence,chosen)',V)
  self.assertIn('listen.setEnabled(false)',V)
  self.assertIn('name.setSaveEnabled(false)',V)
 def test_retirement_and_legacy_boundary(self):
  self.assertIn('retired.set(true);PrivateSpeakerAliasCore d=durable;if(d!=null)d.retire()',S)
  self.assertIn('if(d!=null)d.close()',S)
  self.assertIn('if(owned!=null)owned.close()',S)
  self.assertIn('if(cleanupHeld)throw new IllegalStateException("speaker_alias_cleanup_held")',S)
  self.assertNotIn('exact.close()',V)
  self.assertIn('WORK.retire(old,',V)
  self.assertIn('WORK.submit(exact,',V)
  self.assertIn('else presenter.name(identity,key,name,true,this::current)',S)
  self.assertIn('b instanceof ProductionBinding',S)
  self.assertIn('SpeakerReviewPanel(Activity a,SpeakerReviewSelection.Binding b){this(a,b,b instanceof SpeakerReviewSelection.ProductionBinding);}',V)
if __name__=='__main__':unittest.main()
