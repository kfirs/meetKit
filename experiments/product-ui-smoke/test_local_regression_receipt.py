"""Pure synthetic receipts/guard checks only. No runner/device actions."""
import unittest,pathlib,re,ast,subprocess
from observed_receipt import LOCAL_PREFERENCE_STAGES,SETTINGS_EXPORT_STAGES,DIALOG_PHASES,LOCAL_EXPORT_ISOLATION_STAGES
from local_regression_receipt import receipts,PREF_STAGES,COLD_STAGES
ROOT=pathlib.Path(__file__).resolve().parent;REPO=ROOT.parent.parent
SCOPE={'local-preferences-only':('LOCAL_PREFERENCES_ONLY',PREF_STAGES),'local-export-only':('LOCAL_EXPORT_ONLY',LOCAL_EXPORT_ISOLATION_STAGES)}
def rows(mode):
 pref=mode=='local-preferences-only';kind,offline=SCOPE[mode]
 if pref:
  r=['PRODUCT_UI_LOCAL_PREFERENCES:'+p+':'+s for p in LOCAL_PREFERENCE_STAGES for s in ('BEGIN','PASS')]
  at=r.index('PRODUCT_UI_LOCAL_PREFERENCES:COLD_REOPEN:PASS');r[at:at]=['PRODUCT_UI_COLD_PREFS:'+p+':'+state for p in COLD_STAGES for state in ('BEGIN','PASS')]
  r += ['PRODUCT_UI_STAGE:'+p+':PASS' for p in ('PREFLIGHT','LAUNCH','INITIAL_CAPTURE','UNCONSENTED_START','SETTINGS_AGENT','SETTINGS_LANGUAGE','PREFERENCE_SAVE','REOPEN','FINAL','CLEANUP')]
  r += ['PRODUCT_UI_FIELD:AGENT_NAME:'+p+':'+s for p in ('TAP','FOCUS','INPUT','READBACK','IME_DISMISS') for s in ('BEGIN','PASS')]
 else:
  r=['PRODUCT_UI_LOCAL_EXPORT:'+p+':'+s for p in SETTINGS_EXPORT_STAGES[9:] for s in ('BEGIN','PASS')]
  r += ['PRODUCT_UI_STAGE:'+p+':PASS' for p in ('PREFLIGHT','LAUNCH','INITIAL_CAPTURE','UNCONSENTED_START','HISTORY_EMPTY','FIXTURE','HISTORY_DETAIL','FINAL','CLEANUP')]
  r += ['PRODUCT_UI_EXPORT_DIALOG:'+a+':'+p+':'+s for a,p in DIALOG_PHASES for s in ('BEGIN','PASS')]
 r += ['PRODUCT_UI_SCOPE:'+kind+'_PASS']
 r += ['OFFLINE verified: '+stage+' GUEST_TOPOLOGY_UNAVAILABLE RADIO_OTHER' for stage in offline]
 return r
class Tests(unittest.TestCase):
 def test_exact_modes(self):
  for m in SCOPE:self.assertEqual(receipts('\n'.join(rows(m)),m),m)
 def test_fail_closed_cross_scope_and_isolation_count(self):
  for mode,other in (('local-preferences-only','local-export-only'),('local-export-only','local-preferences-only')):
   data=rows(mode);alt=rows(other)
   for bad in (alt,data[:-1],data+[data[-1]],data[:-2]+[data[-1],data[-2]],data[:-1]+[data[-1].replace('RADIO_OTHER','UNKNOWN')],data+[alt[0]],data+["PRODUCT_UI_STAGE:FINAL:HOLD"]):
    with self.assertRaises(ValueError):receipts('\n'.join(bad),mode)
 def test_cold_phase_required(self):
  data=rows('local-preferences-only')
  for bad in (data[:-1]+['PRODUCT_UI_COLD_PREFS:READY:PASS'],[x for x in data if x!='PRODUCT_UI_COLD_PREFS:PERSISTED:PASS'],rows('local-export-only')+['PRODUCT_UI_COLD_PREFS:READY:PASS']):
   with self.assertRaises(ValueError):receipts('\n'.join(bad),'local-export-only' if 'PRODUCT_UI_SCOPE:LOCAL_EXPORT_ONLY_PASS' in bad else 'local-preferences-only')
 def test_scope_cannot_hide_export_dialog_in_preferences(self):
  with self.assertRaises(ValueError):receipts('\n'.join(rows('local-preferences-only')+['PRODUCT_UI_EXPORT_DIALOG:CANCEL:TOUCH:PASS']),'local-preferences-only')
 def test_dedicated_exact_dual_guards(self):
  base='898f211abaf78922ebc2495e3134d0be36827ec3';branch='codex/meetkit-v3-local-regression';outer=(ROOT/'ci-local-regression-once.sh').read_text()
  for slug,mode in (('preferences','local-preferences-only'),('export','local-export-only')):
   path='.github/workflows/meetmekit-v3-local-'+slug+'-once.yml';s=(REPO/path).read_text()
   approved=base if slug=='preferences' else '72bc5a174797b0655815700911e99d02b62babe9'
   self.assertEqual(s.count(approved),2);self.assertIn('branches: ['+branch+']',s);self.assertIn("paths: ['"+path+"']",s)
   self.assertIn("github.repository == 'kfirs/meetKit' && github.ref == 'refs/heads/"+branch+"' && github.event.before == '"+approved+"'",s)
   for x in ('contents: read','persist-credentials: false','fetch-depth: 2','cancel-in-progress: false','timeout-minutes: 20','group: meetmekit-v3-'+slug+'-one-shot','ci-local-regression-once.sh '+mode,'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1'):self.assertIn(x,s)
   for x in ('schedule:','workflow_dispatch','upload-artifact','secrets.'):self.assertNotIn(x,s)
  self.assertIn('[[ $# == 1 && "$mode" == local-preferences-only ]]',outer)
  for x in (base,'refs/heads/'+branch,'git show -s --format=%P HEAD',"e.get(\"forced\") is False","e.get(\"deleted\") is False","versionCode='3'"):self.assertIn(x,outer)
 def test_strict_both_scope_synthetic_boundary(self):
  outer=(ROOT/'ci-local-regression-once.sh').read_text();inner=(ROOT/'run-local-regression-in-namespace.sh').read_text()
  for x in ('verify_isolated_network','sudo ip netns add','runuser -u','env -i','QEMU_AUDIO_DRV=none','! -e /dev/snd','/dev/video*','/dev/media*','HOLD_TEARDOWN','TEARDOWN_COMPLETE','build-product-package.sh','run-local-regression-in-namespace.sh'):self.assertIn(x,outer)
  for x in ('hw.audioInput=no','hw.audioOutput=no','hw.camera.back=none','hw.camera.front=none','-no-audio','-camera-back none','-camera-front none','guest_rootless_setup','verify_ui_external_boundary','OBSERVER_NOT_USED','! -e "$base/media-fixture"','expected_offline=5','expected_offline=6','local_regression_receipt.py','REVOKE_MIC','REVOKE_NOTIFICATION','NAVIGATION_MODE'):self.assertIn(x,inner)
  for x in ('observer/build.sh','shell pm grant','adb root','adb unroot','upload-artifact','--settings-export','--observe-media-only'):self.assertNotIn(x,outer+inner)
 def test_product_preference_chooser_invariant_and_actual_export_closure(self):
  old=subprocess.check_output(['git','show','e5e9653090731bf8fdcbe2c53f7a370ccd9938ab:android/tests/product_settings_smoke.py'],cwd=REPO,text=True)
  new=(REPO/'android/tests/product_settings_smoke.py').read_text()
  def fn(s,n):return next(x for x in ast.walk(ast.parse(s)) if isinstance(x,ast.FunctionDef) and x.name==n)
  prev=ast.get_source_segment(old,fn(old,'local_preferences_only'))
  now=ast.get_source_segment(new,fn(new,'local_preferences_only'))
  self.assertEqual(now[:now.index('        with phase("COLD_REOPEN"):')],prev[:prev.index('        with phase("COLD_REOPEN"):')])
  cold=now[now.index('        with phase("COLD_REOPEN"):'):]
  self.assertEqual(cold.count('sh("am","force-stop",PACKAGE)'),1);self.assertEqual(cold.count('sh("am","start","-W"'),1)
  for x in ('stable_persisted(before_stat,r.returncode,r.stdout,r.stderr,after_stat)','shell_v2_required(args.serial)','new_process(before_pid,after_pid)','ready(False)','ready(True)','SUMMARY','cold_reveal','no_capture()','process()==after_pid'):self.assertIn(x,cold)
  self.assertNotIn('save_launcher',cold)
  export=ast.get_source_segment(new,fn(new,'local_export_only'))
  self.assertIn('advance("FIXTURE");offline("before synthetic fixture")',export)
  for x in ('expected_picker=choose("CHOOSE_CANCEL")','expected_picker=choose("CHOOSE_SAVE")','PICKER_LOCAL_SAVE','ZIP_VERIFIED','HISTORY_UNCHANGED','exact_zip(data,manifest','readback_fixture','return_selected_after_cancel','shell_v2_required'):
   self.assertIn(x,export)
  for x in ('select_spinner','SETTINGS_OPEN','SERVER_TOKEN','type_text('):self.assertNotIn(x,export)
if __name__=='__main__':unittest.main()
