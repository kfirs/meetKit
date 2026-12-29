"""Validate exact standalone artifact source and synthetic media, no web/device calls."""
from pathlib import Path
import re,hashlib,base64,wave,io,unittest
ROOT=Path(__file__).resolve().parent
HTML=(ROOT/'MeetMeKit-participants-v2.html').read_text(encoding='utf-8')
class Artifact(unittest.TestCase):
 def test_csp_and_source(self):
  for tag,source in [('script',(ROOT/'state.cjs').read_text()+'\n'+(ROOT/'ui.js').read_text()),('style',(ROOT/'mock.css').read_text())]:
   found=re.search(f'<{tag}>(.*?)</{tag}>',HTML,re.S).group(1);self.assertEqual(found,source);h=base64.b64encode(hashlib.sha256(found.encode()).digest()).decode();self.assertIn(f"'sha256-{h}'",HTML)
  self.assertIn("default-src 'none'",HTML);self.assertIn("connect-src 'none'",HTML);self.assertIn("media-src data:",HTML)
  for forbidden in ('fetch(','XMLHttpRequest','localStorage','navigator.mediaDevices','autoplay','src="https:'):
   self.assertNotIn(forbidden,HTML)
 def test_exact_synthetic_audio(self):
  samples=re.findall('src="data:audio/wav;base64,([A-Za-z0-9+/=]+)"',HTML);self.assertEqual(len(samples),2)
  for i,encoded in enumerate(samples,1):
   data=base64.b64decode(encoded,validate=True);self.assertEqual(data,(ROOT/f'clip{i}.wav').read_bytes());self.assertEqual(hashlib.sha256(data).hexdigest(),('dc56cb25c7d6868f5573ea95d9879082461e0720f33f762459d82673de547a05','c8e82e187176919e4dcaec98e2bba7e5dda48573f6b56b54a4020561e2b5c593')[i-1]);
   with wave.open(io.BytesIO(data)) as w:self.assertEqual((w.getnchannels(),w.getframerate(),w.getsampwidth()),(1,16000,2));self.assertTrue(1<w.getnframes()/w.getframerate()<5)
if __name__=='__main__':unittest.main()
