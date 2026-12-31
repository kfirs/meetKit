import pathlib,subprocess,unittest,re
R=pathlib.Path(__file__).resolve().parent
class Tests(unittest.TestCase):
 def test_finite_markers(self):
  outer=(R/'ci-once.sh').read_text();pat=next(l.split("'")[1] for l in outer.splitlines() if l.startswith('grep -E') and 'FIXTURE_BUILD' in l)
  phases='TOOL_ACQUIRE MODEL_STAGE ASSETS TOOLS EXTRACT SOURCE_PINS JAVA_COMPILE RESOURCE_LINK DEX DEX_PACKAGE ALIGN SIGN VERIFY PERMISSIONS'.split()
  good=['FIXTURE_BUILD:'+x+':PASS' for x in phases]+['FIXTURE_BUILD:HOLD_'+x for x in ['SETUP']+phases]
  bad=['FIXTURE_BUILD:UNKNOWN:PASS','FIXTURE_BUILD:JAVA_COMPILE:PASS raw','FIXTURE_BUILD:HOLD_JAVA_COMPILE=/private','secret','FIXTURE_BUILD:HOLD_AUTH']
  r=subprocess.run(['grep','-E',pat],input='\n'.join(good+bad)+'\n',text=True,capture_output=True,check=True)
  self.assertEqual(r.stdout.splitlines(),good)
 def test_build_error_trap(self):
  prefix=(R/'build-x86.sh').read_text().split('cd "$(dirname "$0")"')[0]
  for stage in ('TOOLS','JAVA_COMPILE','DEX','SIGN'):
   z=subprocess.run(['bash','-c',prefix+'stage='+stage+'\nfalse\n'],capture_output=True,text=True)
   self.assertNotEqual(z.returncode,0);self.assertEqual(z.stdout.splitlines(),['FIXTURE_BUILD:HOLD_'+stage])
 def test_build_invocation_matches_required_three_args(self):
  outer=(R/'ci-once.sh').read_text();build=(R/'build-x86.sh').read_text()
  self.assertIn('repo=${1:?reviewed MeetKit checkout}; assets=${2:?exact prepared assets}; out=${3:?fresh output directory}',build)
  self.assertIn('prepare-x86-assets.py --fresh-assets-dir "$base/lab-assets"',outer)
  self.assertEqual(outer.count('bash build-x86.sh "$repo" "$base/lab-assets" "$base/build"'),1)
  self.assertNotIn('bash build-x86.sh "$repo" "$base/build"',outer)
 def test_exact_attempt_and_branch(self):
  outer=(R/'ci-once.sh').read_text();template=(R/'workflow.template.yml').read_text()
  self.assertIn('"${GITHUB_RUN_ATTEMPT:-}" == 1',outer)
  self.assertIn('github.run_attempt == 1',template)
  self.assertIn("branches: [codex/meetkit-fixture-product-workflow-diagnostics]",template)
  self.assertNotIn("workflow_dispatch",template)
if __name__=='__main__':unittest.main()
