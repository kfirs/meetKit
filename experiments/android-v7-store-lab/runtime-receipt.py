"""Strict fixed synthetic selected AAC receipt. Never emit raw transcript/UI/host logs."""
import argparse,json,pathlib,re,runpy
C=runpy.run_path(str(pathlib.Path(__file__).with_name('run-selected-aac-lab.py')))
RESULT='SELECTED_AAC_LAB_RESULT:'
CHECK='SELECTED_AAC_LAB_CHECK:'
CLEANUP='SELECTED_AAC_LAB_CLEANUP:PASS'
SCOPE='SELECTED_AAC_LAB_SCOPE:ACTUAL_SYNTHETIC_V7_STORE_ONLY'
HOLD='SELECTED_AAC_LAB:HOLD:'
CHILD='SELECTED_AAC_LAB_CHILD:'
MODES=('short','long','silence')
EXPECTED_FRAMES={'short':(254976,),'long':(1019904,1026048),'silence':(80896,)}
EXPECTED_MARKERS=('RESULT:short',CHECK+'COLD_REOPEN_PASS',CHECK+'CANCEL_NO_READY_PASS','RESULT:long','RESULT:silence',CHECK+'MALFORMED_NO_READY_PASS',CHECK+'MUTATION_NO_READY_PASS',CHECK+'SIMULATED_UNKNOWN_CLEANUP_NO_READY_PASS',CLEANUP,SCOPE)
CHILD_MARKERS=frozenset('BOOT GUEST_LOOPBACK_ONLY_HOST_BOUNDARY GUEST_VIRTUAL_ROUTES_RETAINED GUEST_TOPOLOGY_UNAVAILABLE RADIO_OFF_VERIFIED RADIO_UNAVAILABLE RADIO_OTHER RUNTIME_COMPLETE HOLD_CONTEXT HOLD_NAMESPACE HOLD_TEARDOWN HOLD_KVM HOLD_INVENTORY HOLD_EXISTING_DEVICE HOLD_BOOT HOLD_DEVICE'.split())
BASE_FIELDS={'mode','frames','segment_frames','version','speech_chars','observed_ms'}
VOICE_FIELDS={'reference_words','word_edits','reference_chars','char_edits','critical_literal_matches','critical_terms'}
def require(ok):
 if not ok:raise ValueError('Invalid fixed selected AAC receipt')
def unique_pairs(pairs):
 d={}
 for k,v in pairs:
  require(k not in d);d[k]=v
 return d
def result(line):
 d=json.loads(line[len(RESULT):],object_pairs_hook=unique_pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite')))
 require(type(d) is dict and type(d.get('mode')) is str and d['mode'] in MODES)
 voice=d['mode']!='silence';require(set(d)==BASE_FIELDS|(VOICE_FIELDS if voice else set()))
 require(type(d['version']) is str and d['version']==C['expected_version'](d['mode']))
 require(type(d['observed_ms']) is int and 0<d['observed_ms']<=360000)
 exp=EXPECTED_FRAMES[d['mode']];seg=d['segment_frames']
 require(type(seg) is list and len(seg)==len(exp) and all(type(x) is int and x==y for x,y in zip(seg,exp)))
 require(type(d['frames']) is int and d['frames']==sum(seg))
 require(type(d['speech_chars']) is int and (0<d['speech_chars']<=60000 if voice else d['speech_chars']==0))
 if voice:
  multiplier=1 if d['mode']=='short' else 8
  require(all(type(d[k]) is int for k in VOICE_FIELDS))
  require(d['reference_words']==24*multiplier and d['reference_chars']==96*multiplier)
  require(d['critical_terms']==8*len(exp) and 0<=d['critical_literal_matches']<=d['critical_terms'])
  require(0<=d['word_edits']<=60768 and 0<=d['char_edits']<=60768)
 return d
def parse(path,diagnostic=False):
 require(path.is_file() and not path.is_symlink() and path.stat().st_size<=1048576)
 rows=path.read_text(encoding='utf8',errors='strict').splitlines();markers=[];holds=[]
 for line in rows:
  if line.startswith(RESULT):
   r=result(line);markers.append('RESULT:'+r['mode'])
   if diagnostic:print(RESULT+json.dumps(r,separators=(',',':')),flush=True)
  elif line in (CLEANUP,SCOPE,CHECK+'COLD_REOPEN_PASS',CHECK+'CANCEL_NO_READY_PASS',CHECK+'MALFORMED_NO_READY_PASS',CHECK+'MUTATION_NO_READY_PASS',CHECK+'SIMULATED_UNKNOWN_CLEANUP_NO_READY_PASS'):
   markers.append(line)
   if diagnostic:print(line,flush=True)
  elif line.startswith(HOLD):
   require(line[len(HOLD):] in C['HOLD_CODES']);holds.append(line)
   if diagnostic:print(line,flush=True)
  elif line.startswith(CHILD):
   code=line[len(CHILD):];require(code in CHILD_MARKERS)
   if code.startswith('HOLD_'):holds.append(line)
   if diagnostic:print(line,flush=True)
  elif line.startswith('SELECTED_AAC_LAB_') or line.startswith('SELECTED_AAC_LAB:'):raise ValueError('Unknown scoped receipt')
 if diagnostic:return
 require(not holds and tuple(markers)==EXPECTED_MARKERS)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('path',type=pathlib.Path);p.add_argument('--diagnostic',action='store_true');a=p.parse_args();parse(a.path,a.diagnostic)
