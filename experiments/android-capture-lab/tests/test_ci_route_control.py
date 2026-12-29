"""Pure shell routing/cleanup tests; fake adb, never spawn a device."""
import os,pathlib,subprocess,tempfile,unittest
LAB=pathlib.Path(__file__).resolve().parents[1]
PRELUDE=r'''
set -euo pipefail
base="$TEST_DIR"
lab="$TEST_LAB"
GITHUB_STEP_SUMMARY="$base/summary"
export GITHUB_STEP_SUMMARY
adb(){
  case "$*" in
    "devices") printf 'List of devices attached\nemulator-5554\tdevice\n';;
    *"getprop ro.kernel.qemu") echo 1;;
    *"getprop ro.build.version.sdk") echo 35;;
    *"pm list packages com.inpersonmeetkit.capturetest.recordercheck")
      if [[ -e "$base/installed" ]];then echo package:com.inpersonmeetkit.capturetest.recordercheck;fi;;
    *"am force-stop com.inpersonmeetkit.capturetest.recordercheck") echo STOP >>"$base/actions";;
    *"appops get com.inpersonmeetkit.capturetest.recordercheck RECORD_AUDIO")
      if [[ "$TEST_RELEASE" == active ]];then echo "RECORD_AUDIO: allow; running";else echo "RECORD_AUDIO: allow; duration=+2s";fi;;
    *"uninstall com.inpersonmeetkit.capturetest.recordercheck") rm "$base/installed";echo Success;;
    *"statusbar collapse"|*"input keyevent 224"|*"wm dismiss-keyguard") :;;
    *) return 99;;
  esac
}
timeout(){ shift; "$@"; }
run_journey(){
  echo "RUN:$1"
  touch "$base/installed"
  case "$1" in foreground) return "$TEST_FOREGROUND";; notification) return "$TEST_NOTIFICATION";; lock) return "$TEST_LOCK";; esac
}
'''
class RouteControl(unittest.TestCase):
    def run_case(self,fg,note,lock,release="inactive"):
        source=(LAB/"ci-emulator-once.sh").read_text()
        routing=source.split("# The emulator is newly created by this job.",1)[1]
        routing="# The emulator is newly created by this job."+routing
        with tempfile.TemporaryDirectory() as d:
            env=dict(os.environ,TEST_DIR=d,TEST_LAB=str(LAB),TEST_FOREGROUND=str(fg),TEST_NOTIFICATION=str(note),TEST_LOCK=str(lock),TEST_RELEASE=release)
            return subprocess.run(["bash","-c",PRELUDE+"\n"+routing],env=env,text=True,capture_output=True,timeout=15)
    def test_foreground_hold_does_not_block_independent_notification(self):
        r=self.run_case(1,0,0)
        self.assertEqual(r.returncode,1);self.assertIn("RUN:notification",r.stdout);self.assertIn("RUN:lock",r.stdout)
        self.assertIn("LAB_CLEANUP:INACTIVE",r.stdout)
    def test_unconfirmed_release_skips_further_capture(self):
        r=self.run_case(1,0,0,"active")
        self.assertEqual(r.returncode,1);self.assertNotIn("RUN:notification",r.stdout);self.assertNotIn("RUN:lock",r.stdout)
        self.assertIn("LAB_CLEANUP:HOLD",r.stdout)
    def test_both_control_holds_skip_lock(self):
        r=self.run_case(1,1,0)
        self.assertEqual(r.returncode,1);self.assertIn("RUN:notification",r.stdout);self.assertNotIn("RUN:lock",r.stdout)
    def test_all_three_required(self):
        self.assertEqual(self.run_case(0,0,0).returncode,0)
        self.assertEqual(self.run_case(0,1,0).returncode,1)
if __name__=="__main__":unittest.main()
