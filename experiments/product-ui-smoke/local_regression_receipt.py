"""Dedicated integrated local preferences/export scope; no mixed or raw receipt."""
from pathlib import Path
import sys
from observed_receipt import preference_only_receipts,local_export_only_receipts,LOCAL_EXPORT_ISOLATION_STAGES,LOCAL_EXPORT_TOPOLOGY,LOCAL_EXPORT_RADIO
PREF_STAGES=('before launch','after launch','after unconsented Start','after local preferences','final cleanup')
MAX=1048576
RECOVERY_SCOPE='PRODUCT_UI_SCOPE:RECOVERY_EXPORT_ONLY_PASS'
RECOVERY_PROOFS=tuple('PRODUCT_UI_RECOVERY_EXPORT:'+x+':PASS' for x in ('FIXTURE_EXACT','ZIP_STAGE_EXCLUDED','ORIGINALS_UNCHANGED'))
def receipts(raw,mode):
 if not isinstance(raw,str) or len(raw.encode())>MAX:raise ValueError('BOUNDED')
 lines=raw.splitlines()
 if mode=='local-preferences-only':
  preference_only_receipts(raw);expected=PREF_STAGES
  if any(x.startswith('PRODUCT_UI_EXPORT_DIALOG:') for x in lines):raise ValueError('WRONG_SCOPE')
 elif mode=='local-export-only':
  local_export_only_receipts(raw);expected=LOCAL_EXPORT_ISOLATION_STAGES
  if any(x.startswith('PRODUCT_UI_LOCAL_PREFERENCES:') for x in lines):raise ValueError('WRONG_SCOPE')
 elif mode=='recovery-export-only':
  if [x for x in lines if x.startswith('PRODUCT_UI_SCOPE:')]!=[RECOVERY_SCOPE] or [x for x in lines if x.startswith('PRODUCT_UI_RECOVERY_EXPORT:')]!=list(RECOVERY_PROOFS):raise ValueError('RECOVERY_SCOPE')
  for proof,begin,end in zip(RECOVERY_PROOFS,('PRODUCT_UI_STAGE:FIXTURE:BEGIN','PRODUCT_UI_LOCAL_EXPORT:ZIP_VERIFIED:BEGIN','PRODUCT_UI_LOCAL_EXPORT:HISTORY_UNCHANGED:BEGIN'),('PRODUCT_UI_STAGE:FIXTURE:PASS','PRODUCT_UI_LOCAL_EXPORT:ZIP_VERIFIED:PASS','PRODUCT_UI_LOCAL_EXPORT:HISTORY_UNCHANGED:PASS')):
   if not lines.index(begin)<lines.index(proof)<lines.index(end):raise ValueError('RECOVERY_ORDER')
  local_export_only_receipts('\n'.join('PRODUCT_UI_SCOPE:LOCAL_EXPORT_ONLY_PASS' if x==RECOVERY_SCOPE else x for x in lines));expected=LOCAL_EXPORT_ISOLATION_STAGES
  if any(x.startswith('PRODUCT_UI_LOCAL_PREFERENCES:') for x in lines):raise ValueError('WRONG_SCOPE')
 else:raise ValueError('MODE')
 if mode!='recovery-export-only' and any(x.startswith('PRODUCT_UI_RECOVERY_EXPORT:') for x in lines):raise ValueError('WRONG_SCOPE')
 rows=[x for x in lines if x.startswith('OFFLINE verified:')]
 if len(rows)!=len(expected):raise ValueError('ISOLATION_COUNT')
 for row,name in zip(rows,expected):
  prefix='OFFLINE verified: '+name+' '
  if not row.startswith(prefix):raise ValueError('ISOLATION_STAGE')
  parts=row[len(prefix):].split(' ')
  if len(parts)!=2 or parts[0] not in LOCAL_EXPORT_TOPOLOGY or parts[1] not in LOCAL_EXPORT_RADIO:raise ValueError('ISOLATION_EVIDENCE')
 return mode
if __name__=='__main__':
 try:
  if len(sys.argv)!=3:raise ValueError('MODE')
  with Path(sys.argv[1]).open('rb') as f:raw=f.read(MAX+1).decode('utf8','strict')
  scope=receipts(raw,sys.argv[2]);print('PRODUCT_UI_OBSERVED_RECEIPT:'+scope.replace('-','_').upper()+'_PASS')
 except (ValueError,OSError,UnicodeError,TypeError,KeyError):raise SystemExit(1)
