"""Rebuild the standalone offline fictional demo from checked-in synthetic assets."""
from pathlib import Path
import hashlib,base64,wave
root=Path(__file__).resolve().parent
read=lambda p:(root/p).read_text(encoding='utf-8')
style=read('mock.css');script=read('state.cjs')+'\n'+read('ui.js')
hash64=lambda x:base64.b64encode(hashlib.sha256(x.encode()).digest()).decode()
csp=f"default-src 'none'; script-src 'sha256-{hash64(script)}'; style-src 'sha256-{hash64(style)}'; connect-src 'none'; media-src data:; form-action 'none'; base-uri 'none'"
html=read('shell.html').replace('@@CSP@@',csp).replace('@@STYLE@@',style).replace('@@SCRIPT@@',script)
for i in (1,2):
 p=root/f'clip{i}.wav'; b=base64.b64encode(p.read_bytes()).decode()
 with wave.open(str(p)) as w:duration=w.getnframes()/w.getframerate()
 html=html.replace(f'@@CLIP{i}@@','data:audio/wav;base64,'+b).replace(f'@@LENGTH{i}@@',f'{duration:.1f}')
assert '@@' not in html
(root/'MeetMeKit-participants-v2.html').write_text(html,encoding='utf-8')
