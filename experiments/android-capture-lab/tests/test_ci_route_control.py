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
    *"getprop ro.kernel.qemu") echo 1;if [[ "$TEST_RELEASE" == device_query_failed ]];then return 124;fi;;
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
timeout(){ if [[ "$1" == -k ]];then shift 2;fi;shift; "$@"; }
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
    def test_failed_device_identity_does_not_accept_partial_output(self):
        r=self.run_case(0,0,0,"device_query_failed")
        self.assertEqual(r.returncode,1);self.assertNotIn("RUN:",r.stdout)
    def test_both_control_holds_skip_lock(self):
        r=self.run_case(1,1,0)
        self.assertEqual(r.returncode,1);self.assertIn("RUN:notification",r.stdout);self.assertNotIn("RUN:lock",r.stdout)
    def test_all_three_required(self):
        self.assertEqual(self.run_case(0,0,0).returncode,0)
        self.assertEqual(self.run_case(0,1,0).returncode,1)
    def test_teardown_hung_adb_bounded_and_preserves_hold(self):
        source=(LAB/"ci-emulator-once.sh").read_text()
        teardown=source[source.index("cleanup(){"):source.index("trap cleanup EXIT")]
        # Test exact shell control flow on non-device commands; compress wait
        # and timeout durations, not the termination logic.
        with tempfile.TemporaryDirectory() as d:
            home=pathlib.Path(d);base=home/"synthetic-base";lab=home/"lab"
            (base/"sdk/platform-tools").mkdir(parents=True);(lab/"build").mkdir(parents=True)
            fake=base/"sdk/platform-tools/adb";fake.write_text("#!/bin/bash\ntrap '' TERM\nwhile true;do sleep 1;done\n");fake.chmod(0o755)
            env=dict(os.environ,BASE=str(base),LABROOT=str(lab),ANDROID_HOME=str(base/"sdk"))
            script='''set -euo pipefail
base="$BASE";lab="$LABROOT"
export PATH="$ANDROID_HOME/platform-tools:$PATH"
timeout(){ if [[ "$1" == -k ]];then shift 3;else shift;fi;command timeout -k .1 .2 "$@"; }
sleep(){ command sleep .02; }
bash -c 'trap "" TERM; while true;do sleep 1;done' >/dev/null 2>&1 &
epid=$!
command sleep .1
'''+teardown+'''trap cleanup EXIT
exit 1
'''
            import time
            began=time.monotonic()
            r=subprocess.run(["bash","-c",script],env=env,text=True,capture_output=True,timeout=5)
            self.assertEqual(r.returncode,1)
            self.assertLess(time.monotonic()-began,4)
            for marker in ("BEGIN","EMU_REQUEST","TERM","KILL","EMU_EXITED","ADB_STOP","ADB_HOLD","HOLD"):
                self.assertIn("LAB_TEARDOWN:"+marker,r.stdout)
            self.assertTrue(base.exists())
if __name__=="__main__":unittest.main()
