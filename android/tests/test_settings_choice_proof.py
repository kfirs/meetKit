import unittest,xml.etree.ElementTree as ET
from settings_choice_proof import *
class Tests(unittest.TestCase):
 def setUp(self):self.safe=(0,48,720,1184);self.dpi=320
 def button(self,root,resource,label,desc=None,bounds='[50,300][670,410]'):
  attrs={'package':PACKAGE,'resource-id':resource,'class':'android.widget.Button','text':label,'enabled':'true','clickable':'true','bounds':bounds}
  if desc is not None:attrs['content-desc']=desc
  return ET.SubElement(root,'node',attrs)
 def title(self,root,heading):ET.SubElement(root,'node',{'package':PACKAGE,'resource-id':'android:id/alertTitle','class':'android.widget.TextView','text':heading,'bounds':'[50,100][670,180]'})
 def launch(self,field,current):
  ident,desc,*_=FIELDS[field];root=ET.Element('hierarchy');n=self.button(root,exact_id(ident),current,desc+': '+current);return root,n
 def choices(self,field):
  _,_,heading,ident,old,new=FIELDS[field];root=ET.Element('hierarchy');self.title(root,heading)
  self.button(root,exact_id(ident),old,old+', selected','[50,300][670,410]');n=self.button(root,exact_id(ident),new,new,'[50,430][670,550]');self.button(root,exact_id('settings_choice_cancel'),'Cancel','Cancel','[50,600][670,710]');return root,n
 def test_exact_launchers(self):
  for field,(_,_,_,_,old,new) in FIELDS.items():
   for v in (old,new):
    r,n=self.launch(field,v);self.assertEqual(launcher(r,field,v,self.safe,self.dpi)[0],(360,355))
 def test_no_fake_desc_or_geometry(self):
  r,n=self.launch('agent',FIELDS['agent'][4]);n.set('content-desc','Preferred agent')
  with self.assertRaises(Hold):launcher(r,'agent',FIELDS['agent'][4],self.safe,self.dpi)
  n.set('content-desc','Preferred agent: '+FIELDS['agent'][4]);n.set('bounds','[50,300][670,395]')
  with self.assertRaisesRegex(Hold,'TARGET_48DP'):launcher(r,'agent',FIELDS['agent'][4],self.safe,self.dpi)
 def test_current_selected_and_exact_option_cancel(self):
  for field,(_,_,_,_,old,new) in FIELDS.items():
   root,n=self.choices(field);self.assertEqual(choice(root,field,'choose',old,self.safe,self.dpi)[0],(360,490));self.assertEqual(choice(root,field,'cancel',old,self.safe,self.dpi)[0],(360,655))
   n.set('clickable','false')
   with self.assertRaisesRegex(Hold,'ACTIONABLE'):choice(root,field,'choose',old,self.safe,self.dpi)
 def test_wrong_option_duplicate_overlay(self):
  r,n=self.choices('agent');old=FIELDS['agent'][4];n.set('text','FixtureAgent extra')
  with self.assertRaisesRegex(Hold,'OPTION_IDENTITY'):choice(r,'agent','choose',old,self.safe,self.dpi)
  n.set('text','FixtureAgent');d=ET.SubElement(r,'node',dict(n.attrib))
  with self.assertRaisesRegex(Hold,'OPTION_IDENTITY'):choice(r,'agent','choose',old,self.safe,self.dpi)
  r.remove(d);overlay=ET.SubElement(r,'node',{'package':'foreign','bounds':'[0,400][720,800]','clickable':'false'})
  with self.assertRaisesRegex(Hold,'FOREIGN_OVERLAY'):choice(r,'agent','choose',old,self.safe,self.dpi)
  r.remove(overlay);ET.SubElement(r,'node',{'package':'com.android.systemui','bounds':'[0,0][720,48]'})
  self.assertEqual(choice(r,'agent','choose',old,self.safe,self.dpi)[0],(360,490))
 def test_titleless_modal_rejects_underlying_launcher_save_and_scroll(self):
  r=ET.Element('hierarchy');nav=self.button(r,exact_id('nav_settings'),'Settings','Settings, Agents, selected','[500,1050][720,1180]');nav.set('selected','true')
  sc=ET.SubElement(r,'node',{'package':PACKAGE,'class':'android.widget.ScrollView','scrollable':'true','bounds':'[0,48][720,1040]'})
  self.button(sc,exact_id('settings_agent_choice'),'FixtureAgent','Preferred agent: FixtureAgent','[50,300][670,410]');self.button(sc,exact_id('settings_save_preferences'),'Save agent and language preferences',bounds='[50,700][670,810]')
  for rid in DIALOG_MARKERS:
   modal=ET.SubElement(r,'node',{'package':PACKAGE,'resource-id':rid,'bounds':'[50,150][670,850]'})
   for call in (lambda:launcher(r,'agent','FixtureAgent',self.safe,self.dpi),lambda:save_launcher(r,self.safe,self.dpi),lambda:settings_scroll_proof(r,'language',self.safe,self.dpi)):
    with self.subTest(rid=rid),self.assertRaisesRegex(Hold,'DIALOG_PRESENT'):call()
   modal.set('visible-to-user','false');self.assertEqual(launcher(r,'agent','FixtureAgent',self.safe,self.dpi)[0],(360,355));self.assertEqual(save_launcher(r,self.safe,self.dpi)[0],(360,755));r.remove(modal)
 def test_exact_owned_settings_scroll_scope_and_direction(self):
  r=ET.Element('hierarchy');nav=self.button(r,exact_id('nav_settings'),'Settings','Settings, Agents, selected','[500,1050][720,1180]');nav.set('selected','true')
  sc=ET.SubElement(r,'node',{'package':PACKAGE,'class':'android.widget.ScrollView','scrollable':'true','bounds':'[0,48][720,1040]'})
  self.button(sc,exact_id('settings_agent_choice'),'FixtureAgent','Preferred agent: FixtureAgent','[50,500][670,610]')
  proof=settings_scroll_proof(r,'save',self.safe,self.dpi);self.assertGreater(proof[1],proof[2])
  nav.set('selected','false')
  with self.assertRaisesRegex(Hold,'SETTINGS_SCOPE'):settings_scroll_proof(r,'save',self.safe,self.dpi)
  nav.set('selected','true');modal=ET.SubElement(r,'node',{'package':PACKAGE,'resource-id':'android:id/alertTitle','bounds':'[50,100][670,180]'})
  with self.assertRaisesRegex(Hold,'DIALOG_PRESENT'):settings_scroll_proof(r,'save',self.safe,self.dpi)
  r.remove(modal);foreign=ET.SubElement(r,'node',{'package':'foreign','bounds':'[0,300][720,800]','clickable':'false'})
  with self.assertRaisesRegex(Hold,'FOREIGN_OVERLAY'):settings_scroll_proof(r,'save',self.safe,self.dpi)
  r.remove(foreign);save=self.button(sc,exact_id('settings_save_preferences'),'Save agent and language preferences',bounds='[50,700][670,795]')
  with self.assertRaisesRegex(Hold,'TARGET_48DP'):settings_scroll_proof(r,'save',self.safe,self.dpi)
  save.set('bounds','[50,990][670,1040]');self.assertGreater(settings_scroll_proof(r,'save',self.safe,self.dpi)[1],settings_scroll_proof(r,'save',self.safe,self.dpi)[2])
 def test_save_launcher_exact(self):
  r=ET.Element('hierarchy');n=self.button(r,exact_id('settings_save_preferences'),'Save agent and language preferences');self.assertEqual(save_launcher(r,self.safe,self.dpi)[0],(360,355));n.set('text','SAVE')
  with self.assertRaisesRegex(Hold,'LABEL'):save_launcher(r,self.safe,self.dpi)
 def test_save_exact_message_and_buttons(self):
  r=ET.Element('hierarchy');self.title(r,'Save local preferences?');m=ET.SubElement(r,'node',{'package':PACKAGE,'resource-id':'android:id/message','text':'Preferred agent: FixtureAgent\nTranscript language: Hebrew\nThese choices do not connect an agent, change past meetings, grant access, download a model or send any data.','bounds':'[50,200][670,500]'})
  self.button(r,'android:id/button1','SAVE',bounds='[360,730][670,850]');self.button(r,'android:id/button2','CANCEL',bounds='[50,730][350,850]')
  self.assertEqual(confirm_save(r,'save',self.safe,self.dpi)[0],(515,790));self.assertEqual(confirm_save(r,'cancel',self.safe,self.dpi)[0],(200,790));m.set('text','Different selected agent')
  with self.assertRaisesRegex(Hold,'PREFERENCES_CONFIRMATION'):confirm_save(r,'save',self.safe,self.dpi)
if __name__=='__main__':unittest.main()
