"""Dedicated integrated local preferences/export scope; no mixed or raw receipt."""
from pathlib import Path
import sys
from observed_receipt import preference_only_receipts,local_export_only_receipts,LOCAL_EXPORT_ISOLATION_STAGES,LOCAL_EXPORT_TOPOLOGY,LOCAL_EXPORT_RADIO
COLD_STAGES=('STOP','PERSISTED','LAUNCH','READY','UPLOAD','UI_READBACK')
PREF_STAGES=('before launch','after launch','after unconsented Start','after local preferences','final cleanup')
MAX=1048576
def receipts(raw,mode):
 if not isinstance(raw,str) or len(raw.encode())>MAX:raise ValueError('BOUNDED')
 lines=raw.splitlines()
 if mode=='local-preferences-only':
  preference_only_receipts(raw);expected=PREF_STAGES
  cold=[x for x in lines if x.startswith('PRODUCT_UI_COLD_PREFS:')]
  if cold!=['PRODUCT_UI_COLD_PREFS:'+stage+':'+state for stage in COLD_STAGES for state in ('BEGIN','PASS')]:raise ValueError('COLD_STAGES')
  if not (lines.index('PRODUCT_UI_LOCAL_PREFERENCES:COLD_REOPEN:BEGIN') < lines.index(cold[0]) <= lines.index(cold[-1]) < lines.index('PRODUCT_UI_LOCAL_PREFERENCES:COLD_REOPEN:PASS')):raise ValueError('COLD_PHASE_SCOPE')
  if any(x.startswith('PRODUCT_UI_EXPORT_DIALOG:') for x in lines):raise ValueError('WRONG_SCOPE')
 elif mode=='local-export-only':
  local_export_only_receipts(raw);expected=LOCAL_EXPORT_ISOLATION_STAGES
  if any(x.startswith(('PRODUCT_UI_LOCAL_PREFERENCES:','PRODUCT_UI_COLD_PREFS:')) for x in lines):raise ValueError('WRONG_SCOPE')
 else:raise ValueError('MODE')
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
