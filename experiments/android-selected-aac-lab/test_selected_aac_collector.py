import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('run-selected-aac-lab.py')))
def result(counts,texts,kind='LAB_SELECTED_RESULT',mode='short',key=None):
 return kind+'\nFrames: '+str(sum(counts))+'\nSegments: '+str(len(counts))+'\nVersion: '+(key or M['expected_version'](mode))+''.join('\nSegment frames: '+str(n)+'\n'+text for n,text in zip(counts,texts))
class Tests(unittest.TestCase):
 def test_short(self):
  stats,text=M['parse_selected'](result([254976],[M['REFERENCE']]),'short');self.assertEqual(stats['word_edits'],0);self.assertEqual(stats['char_edits'],0);self.assertNotIn(M['REFERENCE'],str(stats))
 def test_long(self):
  v=' '.join([M['REFERENCE']]*4);stats,_=M['parse_selected'](result([1019904,1026048],[v,v],mode='long'),'long');self.assertEqual(stats['word_edits'],0);self.assertEqual(stats['frames'],2045952)
 def test_silence(self):self.assertEqual(M['parse_selected'](result([80896],[''],mode='silence'),'silence')[0]['speech_chars'],0)
 def test_wrong_frame_count(self):
  with self.assertRaises(M['Hold']):M['parse_selected'](result([100],['fake']),'short')
 def test_wrong_segment_count(self):
  with self.assertRaises(M['Hold']):M['parse_selected'](result([254976,10],['synthetic','extra']),'short')
 def test_cold_reopen_same(self):
  a=M['parse_selected'](result([254976],['synthetic']),'short');b=M['parse_selected'](result([254976],['synthetic'],'LAB_SELECTED_REOPEN'),'short');self.assertEqual(a,b)
 def test_wrong_version(self):
  for key in ('a'*64,M['expected_version']('silence')):
   with self.assertRaises(M['Hold']):M['parse_selected'](result([254976],[M['REFERENCE']],key=key),'short')
  self.assertEqual(len({M['expected_version'](x) for x in ('short','long','silence')}),3)
 def test_voiced_empty(self):
  with self.assertRaises(M['Hold']):M['parse_selected'](result([254976],['']),'short')
  with self.assertRaises(M['Hold']):M['parse_selected'](result([1019904,1026048],[M['REFERENCE'],''],mode='long'),'long')
 def test_silence_nonempty(self):
  for text in (' ','invented'):
   with self.assertRaises(M['Hold']):M['parse_selected'](result([80896],[text],mode='silence'),'silence')
 def test_exact_terminal_receipts(self):
  for terminal in ('LAB_SELECTED_PROCESSING','LAB_SELECTED_PACK_VERIFIED','LAB_SELECTED_CANCELED','LAB_SELECTED_NO_READY_VERSION'):
   self.assertTrue(M['exact_status'](terminal,terminal));self.assertFalse(M['exact_status'](terminal+' extra',terminal))
  for header in ('LAB_SELECTED_RESULT','LAB_SELECTED_REOPEN'):
   self.assertTrue(M['exact_status'](header+'\nresult',header));self.assertFalse(M['exact_status'](header+'_HELD',header));self.assertFalse(M['exact_status'](header,header))
if __name__=='__main__':unittest.main()
