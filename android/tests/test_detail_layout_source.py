import pathlib,re,unittest
SOURCE=pathlib.Path(__file__).resolve().parents[1]/'app/src/main/java/com/inpersonmeetkit/app/MainActivity.java'
class Detail(unittest.TestCase):
 def setUp(self):
  self.s=SOURCE.read_text()
  self.layout=self.s[self.s.index('selectedPanel=new LinearLayout'):self.s.index('agentsPanel=panel()')]
 def test_back_export_before_evidence_same_guard(self):
  self.assertLess(self.layout.index('Back to previous meetings'),self.layout.index('Original evidence'))
  self.assertLess(self.layout.index('Export local ZIP'),self.layout.index('Original evidence'))
  self.assertEqual(self.layout.count('Export local ZIP'),1)
  self.assertIn('selectedDetail!=null&&currentSelection(selectedDetail.id,selectionGeneration)&&!operation.get())export(selectedMeeting)',self.layout)
  self.assertIn('selectedExport.setEnabled(false)',self.layout)
  self.assertIn('historyPairChild(back,compactDetail,true)',self.layout)
  self.assertIn('historyPairChild(selectedExport,compactDetail,false)',self.layout)
 def test_owner_and_recovery_truth(self):
  self.assertIn('selectedStatus.setText("Finished local record\\n"+FinishUiOutcome.localTiming(m.started,m.finished,java.time.ZoneId.systemDefault(),Locale.getDefault())+',self.s)
  self.assertIn('LivingProductState.delivery(m.delivery)',self.s)
  self.assertIn('selectedTransferDetail.setText(m.transferExplanation()+"\\n"+m.agentExplanation())',self.s)
  self.assertGreater(self.layout.index('selectedAgentStatus=compactLabel'),self.layout.index('heading("Agent review")'))
  self.assertIn('send.setEnabled(false)',self.layout)
 def test_rows_preserved_no_fake_media(self):
  self.assertIn('for(int i=from;i<to;i++)',self.s)
  self.assertIn('LegacySelectedMeeting.Row r=m.rows.get(i)',self.s)
  self.assertIn('if(r.playable())',self.s)
  self.assertIn('openSelectedMedia(m.id,r)',self.s)
  self.assertIn('open.setMinimumHeight(dp(48));open.setMinHeight(dp(48))',self.s)
  self.assertIn('if(row.sameMedia(r))',self.s)
 def test_compact_adaptation_not_truncated(self):
  self.assertIn('DetailLayoutPolicy.compactRows(getResources().getConfiguration().screenWidthDp,getResources().getConfiguration().fontScale)',self.layout)
  self.assertIn('group.setOrientation(horizontal?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL)',self.s)
  self.assertIn('horizontal?0:-1,-2,horizontal?1f:0f',self.s)
  self.assertNotIn('setMaxLines',self.layout)
  self.assertNotIn('setEllipsize',self.layout)
if __name__=='__main__':unittest.main()
