"""Validate fixed synthetic lab results; no transcript, paths, raw command output."""
import argparse,json,math,pathlib,re
RESULT='HE_FILE_LAB_RESULT:'
SCOPE='HE_FILE_LAB_SCOPE:ACTUAL_X86_SYNTHETIC_RUNTIME_ONLY'
CLEANUP='HE_FILE_LAB_CLEANUP:PASS'
FIELDS={'repeat','frames','pack_ms','native_ms','rtf_native','reference_words','word_edits','reference_chars','char_edits','critical_literal_matches','critical_terms'}
# All HOLD codes are bounded enums emitted by the reviewed lab/runner, not messages.
HOLD=re.compile(r'HE_FILE_LAB:HOLD:(?:APK_SIZE|APK_HASH|APK_PERMISSIONS|FRESH_PACKAGE|INSTALL|INSTALLED_PATH|INSTALLED_HASH|LAB_WINDOW|LAB_UI|LAB_START_MISSING|LAB_START_AMBIGUOUS|LAB_START_LABEL|LAB_START_NOT_ACTION|LAB_START_NOT_READY|LAB_TOUCH|LAB_STALE|LAB_STATUS|LAB_NATIVE_HELD|LAB_TIMEOUT|TEXT_BOUND|TEXT_EMPTY|RESULT_SCHEMA|RESULT_SCOPE|COMMAND_RECEIPT|CLEANUP_PACKAGE_SCOPE|UNINSTALL|UNINSTALL_PROOF|COMMAND_OR_CONTRACT)')
def require(ok):
 if not ok:raise ValueError('Invalid fixed lab receipt')
def no_duplicate(pairs):
 d={}
 for k,v in pairs:
  require(k not in d);d[k]=v
 return d
def result(line):
 d=json.loads(line[len(RESULT):],object_pairs_hook=no_duplicate,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite')))
 require(type(d) is dict and set(d)==FIELDS)
 require(all(type(d[k]) is int for k in FIELDS-{'rtf_native'}))
 require(type(d['rtf_native']) in (int,float) and math.isfinite(d['rtf_native']))
 require(d['repeat'] in (1,2) and d['frames']==254790 and d['reference_words']==24 and d['critical_terms']==8)
 require(0<=d['pack_ms']<=180000 and 0<d['native_ms']<=180000 and 0<=d['critical_literal_matches']<=8)
 require(d['reference_chars']==96 and 0<=d['word_edits']<=4096 and 0<=d['char_edits']<=4096)
 require(math.isclose(d['rtf_native'],d['native_ms']/1000/(d['frames']/16000),rel_tol=1e-12,abs_tol=1e-12))
 return d
def parse(path,diagnostic=False):
 require(path.is_file() and not path.is_symlink() and path.stat().st_size<=1048576)
 rows=path.read_text(encoding='utf8',errors='strict').splitlines();results=[];markers=[];holds=[]
 for line in rows:
  if line.startswith(RESULT):
   r=result(line);results.append(r);markers.append('RESULT')
   if diagnostic:print(RESULT+json.dumps(r,separators=(',',':')),flush=True)
  elif line in (CLEANUP,SCOPE):
   markers.append(line)
   if diagnostic:print(line,flush=True)
  elif HOLD.fullmatch(line):
   holds.append(line)
   if diagnostic:print(line,flush=True)
  elif line.startswith('HE_FILE_LAB_CHILD:'):
   if re.fullmatch(r'HE_FILE_LAB_CHILD:(?:BOOT|GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE|RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER|RUNTIME_COMPLETE|HOLD_(?:MODE|CONTEXT|NAMESPACE|TEARDOWN|KVM|INVENTORY|EXISTING_DEVICE|BOOT|DEVICE))',line):
    if diagnostic:print(line,flush=True)
    if ':HOLD_' in line:holds.append(line)
  elif line.startswith('HE_FILE_LAB:HOLD:'):raise ValueError('Unknown lab hold')
 if diagnostic:return
 require(not holds and markers==['RESULT','RESULT',CLEANUP,SCOPE] and [d['repeat'] for d in results]==[1,2] and results[0]['reference_chars']==results[1]['reference_chars'])
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('path',type=pathlib.Path);p.add_argument('--diagnostic',action='store_true');a=p.parse_args();parse(a.path,a.diagnostic)
