"""Source-contract regressions; real IME/layout requires Android runtime."""
import pathlib,re,unittest
P=pathlib.Path(__file__).resolve().parents[2]/'android/app/src/main/java/com/inpersonmeetkit/app/SpeakerReviewPanel.java'
S=P.read_text()
def method(start,end):return S[S.index(start):S.index(end)]
class EditorViewport(unittest.TestCase):
 def test_editor_not_below_full_list(self):
  render=method('private void render(){','backToSpeakers.setVisibility')
  self.assertIn('show=live&&chosen!=null',render)
  self.assertIn('if(live&&!show)for',render)
  for field in ('intro','rows','open','previous','next'):
   self.assertIn(field+'.setVisibility(show?GONE:VISIBLE)',render)
  self.assertIn('name.setVisibility(show?VISIBLE:GONE)',render)
  for field in ('save','clear','listen'):
   self.assertIn(field+'.setVisibility(show?VISIBLE:GONE)',render)
  self.assertIn('listen.setEnabled(false)',render)
  self.assertIn('status.setText(owner.getString(R.string.speaker_review_status_summary',S)
 def test_compact_editor_preserves_only_selected_evidence(self):
  constructor=method('SpeakerReviewPanel(Activity a,SpeakerReviewSelection.Binding b)', '@Override protected void onAttachedToWindow')
  self.assertLess(constructor.index('clear=button('),constructor.index('addView(editorEvidence,'))
  self.assertLess(constructor.index('addView(editorEvidence,'),constructor.index('listen=button('))
  sample=method('private void sampleEvidence(', 'private void render()')
  self.assertIn('if(row.canListen)',sample)
  self.assertIn('wrap(seconds(row.startFrame)),wrap(seconds(row.endFrame))',sample)
  self.assertIn('row.sampleText.isEmpty()?str(R.string.speaker_review_no_words):row.sampleText',sample)
  self.assertIn('else label(target,str(R.string.speaker_review_no_sample))',sample)
  self.assertNotIn('assign(',sample)
  render=S[S.index('private void render()'):]
  self.assertIn('editorEvidence.removeAllViews()',render)
  self.assertIn('editorEvidence.setVisibility(show?VISIBLE:GONE)',render)
  self.assertIn('if(show)sampleEvidence(editorEvidence,chosen)',render)
  self.assertEqual(render.count('sampleEvidence(editorEvidence,'),1)
  self.assertIn('sampleEvidence(rows,r)',render)
  self.assertIn('listen.setEnabled(false)',render)
 def test_user_choice_and_return_are_not_assignment(self):
  choose=method('private void choose(', 'private void leaveEditor()')
  back=method('private void leaveEditor()', 'private void assign(')
  for code in (choose,back):
   self.assertIn('resetEditor();render()',code)
   self.assertNotIn('.assign(',code)
   self.assertNotIn('submit(',code)
  self.assertIn('selection==exact&&current()&&!busy&&chosen==row',choose)
  self.assertIn('chosen=null;',back)
  self.assertIn('backToSpeakers.setEnabled(show&&!busy)',S)
  self.assertIn('chosen!=null)return;int to=',S)
 def test_focus_reveal_deduplicated_and_lifecycle_bound(self):
  reveal=method('private void revealFocusedEditor()', 'private void scrollEditor()')
  for gate in ('!current()','busy','chosen==null','!name.isShown()','!name.hasFocus()','!name.isEnabled()'):
   self.assertIn(gate,reveal)
  for metric in ('getWindowVisibleDisplayFrame','viewport.getWidth()','viewport.getHeight()','getPaddingBottom()'):
   self.assertIn(metric,reveal)
  self.assertIn('geometry.equals(lastEditorViewport)',reveal)
  self.assertIn('window.isEmpty()',reveal)
  self.assertIn('lastEditorViewport=geometry;',reveal)
  self.assertEqual(S.count('requestRectangleOnScreen'),1)
  self.assertIn('addOnGlobalLayoutListener(editorLayout)',S)
  self.assertIn('removeOnGlobalLayoutListener(editorLayout)',S)
  self.assertNotIn('showSoftInput',S)
  self.assertNotIn('requestFocus(',S)
 def test_only_explicit_edit_mutates_and_reset_drops_draft(self):
  assign=method('private void assign(', 'private String str(')
  self.assertIn('!current()||busy||chosen==null||!page.contains(chosen)',assign)
  self.assertIn('s->s.assign(k,text,true,existing)',assign)
  self.assertEqual(S.count('s->s.assign('),1)
  reset=method('private void resetEditor()', 'private void choose(')
  self.assertIn('name.clearFocus();name.setText("")',reset)
  self.assertIn('name.setSaveEnabled(false)',S)
  self.assertIn('old.retire()',S)
  self.assertIn('chosen=null;resetEditor();',S)
  self.assertIn('selection!=exact',S)
if __name__=='__main__':unittest.main()
