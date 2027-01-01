import pathlib,re,unittest,xml.etree.ElementTree as E
root=pathlib.Path(__file__).resolve().parents[2]/'android/app/src/main'
def read(folder):
 return {x.get('name'):x.text for x in E.parse(root/'res'/folder/'speaker_review_strings.xml').getroot()}
class Test(unittest.TestCase):
 def test_resources(self):
  en=read('values');he=read('values-b+he');self.assertEqual(set(en),set(he));self.assertEqual(len(en),28)
  for k,t in en.items():
   self.assertTrue(t and he[k]);self.assertTrue(t!=he[k] or k=="speaker_review_named");self.assertEqual(re.findall(r'%\d+\$[sd]',t),re.findall(r'%\d+\$[sd]',he[k]))
 def test_panel(self):
  s=(root/'java/com/inpersonmeetkit/app/SpeakerReviewPanel.java').read_text()
  self.assertIn('@SuppressLint("ViewConstructor")',s);self.assertEqual(s.count('@SuppressLint'),1)
  self.assertNotIn('SetTextI18n',s);self.assertIn('BidiFormatter.getInstance(locale()).unicodeWrap(value)',s)
  self.assertIn('wrap(r.localAlias)',s);self.assertIn('r.sectionNumber,r.speakerNumber',s)
  self.assertIn('name.setSaveEnabled(false)',s);self.assertIn('listen.setEnabled(false)',s)
  self.assertEqual(set(re.findall(r'R\.string\.(speaker_review_\w+)',s)),set(read('values')))
if __name__=='__main__':unittest.main()
