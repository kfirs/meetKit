"""Pure test-only exact recovery scope and source guards."""
import unittest,pathlib
from local_regression_receipt import receipts,RECOVERY_SCOPE,RECOVERY_PROOFS
from test_local_regression_receipt import rows,ROOT,REPO
class Tests(unittest.TestCase):
 def observed(self):
  base=rows('local-export-only');base[base.index('PRODUCT_UI_SCOPE:LOCAL_EXPORT_ONLY_PASS')]=RECOVERY_SCOPE
  base.remove('PRODUCT_UI_STAGE:FIXTURE:PASS');base.insert(0,'PRODUCT_UI_STAGE:FIXTURE:PASS')
  for proof,begin,end in zip(RECOVERY_PROOFS,('PRODUCT_UI_STAGE:FIXTURE:BEGIN','PRODUCT_UI_LOCAL_EXPORT:ZIP_VERIFIED:BEGIN','PRODUCT_UI_LOCAL_EXPORT:HISTORY_UNCHANGED:BEGIN'),('PRODUCT_UI_STAGE:FIXTURE:PASS','PRODUCT_UI_LOCAL_EXPORT:ZIP_VERIFIED:PASS','PRODUCT_UI_LOCAL_EXPORT:HISTORY_UNCHANGED:PASS')):
   if begin not in base:base.insert(base.index(end),begin)
   base.insert(base.index(end),proof)
  return base
 def test_exact_recovery_scope(self):
  values=self.observed();self.assertEqual(receipts('\n'.join(values),'recovery-export-only'),'recovery-export-only')
  with self.assertRaises(ValueError):receipts('\n'.join(values),'local-export-only')
  with self.assertRaises(ValueError):receipts('\n'.join(rows('local-export-only')),'recovery-export-only')
  with self.assertRaises(ValueError):receipts('\n'.join(rows('local-export-only')+[RECOVERY_PROOFS[0]]),'local-export-only')
  for proof in RECOVERY_PROOFS:
   for bad in ([x for x in values if x!=proof],values+[proof],[x for x in values if x!=proof]+[proof]):
    with self.assertRaises(ValueError):receipts('\n'.join(bad),'recovery-export-only')
 def test_scope_guard(self):
  path='.github/workflows/meetmekit-recovery-export-once.yml';s=(REPO/path).read_text();self.assertIn("paths: ['"+path+"']",s);self.assertIn('branches: [codex/meetmekit-v3-recovery-export-qualification]',s)
  self.assertEqual(s.count('72bc5a174797b0655815700911e99d02b62babe9'),2)
  for value in ('contents: read','persist-credentials: false','timeout-minutes: 20','cancel-in-progress: false','ci-local-regression-once.sh recovery-export-only'):self.assertIn(value,s)
  for value in ('workflow_dispatch','secrets.','upload-artifact'):self.assertNotIn(value,s)
  outer=(ROOT/'ci-local-regression-once.sh').read_text();inner=(ROOT/'run-local-regression-in-namespace.sh').read_text()
  expected=['.github/workflows/meetmekit-recovery-export-once.yml', 'android/tests/local_export_proof.py', 'android/tests/product_settings_smoke.py', 'android/tests/recovery_export_fixture.py', 'android/tests/test_local_export_proof.py', 'android/tests/test_recovery_export_fixture.py', 'experiments/product-ui-smoke/README-recovery-export.md', 'experiments/product-ui-smoke/ci-local-regression-once.sh', 'experiments/product-ui-smoke/local_regression_receipt.py', 'experiments/product-ui-smoke/observed_receipt.py', 'experiments/product-ui-smoke/run-local-regression-in-namespace.sh', 'experiments/product-ui-smoke/test_local_regression_receipt.py', 'experiments/product-ui-smoke/test_recovery_export_receipt.py']
  self.assertEqual(outer.split("expected_paths=$(cat <<'RECOVERY_EXPORT_PATHS'\n",1)[1].split('\nRECOVERY_EXPORT_PATHS\n)',1)[0].splitlines(),sorted(expected))
  self.assertIn('30a7cbc0893c9cffe9510fbf75c7c20de1f70651',outer)
  self.assertIn('expected_ref=refs/heads/codex/meetmekit-v3-recovery-export-qualification',outer);self.assertIn('journey=--recovery-export-only;scope_marker=PRODUCT_UI_CHILD:RECOVERY_EXPORT_ONLY_PASS',inner)
  self.assertIn('OBSERVER_NOT_USED',inner);self.assertIn('-camera-back none -camera-front none',inner)
  self.assertIn('QEMU_AUDIO_DRV=none',outer);self.assertIn('REVOKE_MIC',inner);self.assertIn('REVOKE_NOTIFICATION',inner)
  source=(REPO/'android/tests/product_settings_smoke.py').read_text();self.assertIn('else:exact_zip(data,manifest',source);self.assertIn('recovery_fixture.exact_zip(data,manifest',source)
  for value in ('FIXTURE_EXACT','ZIP_STAGE_EXCLUDED','ORIGINALS_UNCHANGED','Local only · recovery required','Camera source retained privately · local only. Safe cleanup not yet available.'):self.assertIn(value,source)
if __name__=='__main__':unittest.main(verbosity=2)
