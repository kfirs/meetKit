import pathlib,importlib.util,unittest,xml.etree.ElementTree as ET,subprocess
from unittest.mock import patch
R=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('runner',R/'run-fixture.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
SAFE=(0,48,720,1220)
def tree(bounds='[40,250][680,350]',scrollable='true'):
 r=ET.Element('hierarchy');sc=ET.SubElement(r,'node',{'class':'android.widget.ScrollView','package':m.P,'scrollable':scrollable,'bounds':'[0,48][720,1220]'})
 ET.SubElement(sc,'node',{'text':'Share with scripted test fixture','package':m.P,'clickable':'true','enabled':'true','bounds':bounds})
 return r
class T(unittest.TestCase):
 def test_visible_and_non_scrollable(self):
  self.assertEqual(m.search_target(tree(), 'Share with scripted test fixture',SAFE), (('360','300'),None))
  self.assertEqual(m.search_target(tree(scrollable='false'),'Share with scripted test fixture',SAFE),(('360','300'),None))
 def test_bottom_top_clipped_only_scroll(self):
  self.assertEqual(m.search_target(tree('[40,1180][680,1220]'),'Share with scripted test fixture',SAFE),(None,'down'))
  self.assertEqual(m.search_target(tree('[40,48][680,90]'),'Share with scripted test fixture',SAFE),(None,'up'))
  self.assertEqual(m.search_target(tree('[40,1170][680,1260]'),'Share with scripted test fixture',SAFE),(None,'down'))
 def test_interior_undersized_and_duplicate(self):
  with self.assertRaises(m.GateHold) as e:m.search_target(tree('[40,250][680,290]'),'Share with scripted test fixture',SAFE)
  self.assertEqual(e.exception.code,'TARGET_UNDERSIZED')
  r=tree();r[0].append(r[0][0])
  with self.assertRaises(m.GateHold) as e:m.search_target(r,'Share with scripted test fixture',SAFE)
  self.assertEqual(e.exception.code,'TARGET_AMBIGUOUS')
 def test_foreign_and_modal_target_no_scroll(self):
  r=tree();r[0][0].set('package','foreign')
  self.assertEqual(m.search_target(r,'Share with scripted test fixture',SAFE),(None,None))
  with patch.object(m,'xml',return_value=r),patch.object(m,'safe_bounds',return_value=SAFE),patch.object(m,'scroll') as s:
   with self.assertRaises(m.GateHold) as e:m.tap(None,'Share synthetic text',lambda _:None)
   self.assertEqual(e.exception.code,'MODAL_TARGET');s.assert_not_called()
 def test_hidden_target_never_tapped(self):
  r=tree();r[0][0].set('visible-to-user','false')
  self.assertEqual(m.search_target(r,'Share with scripted test fixture',SAFE),(None,None))
  with patch.object(m,'xml',return_value=r),patch.object(m,'safe_bounds',return_value=SAFE),patch.object(m,'scroll') as scroll,patch.object(m,'sh') as sh:
   with self.assertRaises(m.GateHold):m.tap(None,'Share with scripted test fixture')
   sh.assert_not_called();self.assertEqual(scroll.call_count,6)
 def test_modal_exact_readback_before_touch(self):
  r=tree();r[0][0].set('text','Share synthetic text')
  rec=[]
  with patch.object(m,'xml',return_value=r),patch.object(m,'safe_bounds',return_value=SAFE),patch.object(m,'boundary'),patch.object(m,'foreground'),patch.object(m,'sh') as sh:
   m.tap(None,'Share synthetic text',lambda x:rec.append(x))
   self.assertEqual(len(rec),2);sh.assert_called_once_with('input','tap','360','300')
 def test_status_scroll_readonly(self):
  a=tree();b=tree();ET.SubElement(b,'node',{'package':m.P,'content-desc':'Synthetic journey status','text':'READY'})
  with patch.object(m,'xml',side_effect=[a,b]),patch.object(m,'scroll') as scroll:
   self.assertIs(m.wait_status(None,{'READY'},10),b);scroll.assert_called_once_with(None,'up')
 def test_result_two_actual_roots(self):
  top=tree();bottom=tree();ET.SubElement(bottom,'node',{'package':m.P,'content-desc':'Synthetic returned result','text':'RESULT'})
  with patch.object(m,'exact_journal',return_value={'x':1}),patch.object(m,'result_view',return_value=bottom),patch.object(m,'wait_status',return_value=top),patch.object(m,'verify_ui',return_value={'same':True}) as v:
   self.assertEqual(m.verify_result(None,top,'stored',{},'test'),{'same':True})
   self.assertEqual(v.call_count,2)
   self.assertIs(v.call_args.args[-1],bottom)
 def test_finite_detail_and_hold_whitelist(self):
  s=(R/'ci-once.sh').read_text();pats=[l.split("'")[1] for l in s.splitlines() if l.startswith('grep -E') and ('FIXTURE_DETAIL:' in l or 'FIXTURE_ADMISSION:' in l)]
  good=['FIXTURE_DETAIL:SCRIPTED_TARGET:PASS','FIXTURE_DETAIL:SCRIPTED_PREVIEW:PASS','FIXTURE_DETAIL:SCRIPTED_RECEIPT_VERIFIED:PASS','FIXTURE_ADMISSION:HOLD_TARGET_CLIPPED','FIXTURE_ADMISSION:HOLD_RECEIPT_ORACLE']
  bad=['FIXTURE_DETAIL:SCRIPTED_TARGET:PASS raw','FIXTURE_ADMISSION:HOLD_SECRET','FIXTURE_DETAIL:UNKNOWN:PASS','raw text']
  r=subprocess.run(['grep','-E','|'.join('('+p+')' for p in pats)],input='\n'.join(good+bad)+'\n',capture_output=True,text=True,check=True)
  self.assertEqual(r.stdout.splitlines(),good)
if __name__=='__main__':unittest.main()
