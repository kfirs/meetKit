#!/usr/bin/env bash
set -euo pipefail
repo=$1;base=$2;ns=$3;python=$4
cd "$repo"
[[ -n "${ANDROID_HOME:-}" && -n "${ANDROID_AVD_HOME:-}" && "$(id -u)" != 0 && ! -e /dev/snd ]] && ! compgen -G '/dev/video*' >/dev/null || exit 1
lane="$repo/experiments/product-ui-smoke";fixture="$repo/experiments/fixture-product-workflow"
source "$lane/receipt_helpers.sh"
MEETKIT_SETUP_MARKER_PREFIX=PRODUCT_UI_CHILD
source "$lane/guest_setup.sh"
adb_local(){ timeout -k 2 12 adb -s emulator-5554 "$@"; }
adb_probe(){ timeout -k 1 3 adb -s emulator-5554 "$@"; }
links=$(ip -o link show)
[[ $(printf '%s\n' "$links"|wc -l) == 1 && "$links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || exit 1
epid="";sinkpid=""
# Parent always retires the exact private namespace; child tries normal teardown.
cleanup(){ local rc=$?;trap - EXIT;set +e
 if [[ -n "$epid" ]];then timeout -k 2 5 adb -s emulator-5554 emu kill >/dev/null 2>&1 || true;fi
 timeout -k 2 5 adb kill-server >/dev/null 2>&1 || true
 exit "$rc"
}
trap cleanup EXIT
mkdir -p "$ANDROID_AVD_HOME/MeetMeKitUI.avd" "$base/tmp"
cat >"$ANDROID_AVD_HOME/MeetMeKitUI.ini" <<AVD
avd.ini.encoding=UTF-8
path=$ANDROID_AVD_HOME/MeetMeKitUI.avd
path.rel=avd/MeetMeKitUI.avd
target=android-35
AVD
cat >"$ANDROID_AVD_HOME/MeetMeKitUI.avd/config.ini" <<'AVD'
AvdId=MeetMeKitUI
abi.type=x86_64
hw.cpu.arch=x86_64
hw.cpu.ncore=2
hw.ramSize=2048
hw.lcd.width=720
hw.lcd.height=1280
hw.lcd.density=320
hw.keyboard=yes
hw.audioInput=no
hw.audioOutput=no
hw.camera.back=none
hw.camera.front=none
hw.gpu.enabled=yes
hw.gpu.mode=swiftshader_indirect
hw.sdCard=no
disk.dataPartition.size=3221225472
image.sysdir.1=system-images/android-35/default/x86_64/
tag.id=default
tag.display=Default
PlayStore.enabled=false
fastboot.forceColdBoot=yes
fastboot.forceFastBoot=no
AVD
set +e
timeout -k 2 15 "$ANDROID_HOME/emulator/emulator" -accel-check 2>&1 | "$python" "$lane/bounded_log.py" "$base/accel.log" 65536
accel_status=("${PIPESTATUS[@]}")
set -e
[[ "${accel_status[*]}" == "0 0" ]] && grep -qi 'KVM.*usable' "$base/accel.log" || { echo "FIXTURE_CHILD:HOLD_KVM";exit 1; }
timeout -k 2 8 adb start-server >/dev/null
inventory=$(read_receipt timeout -k 2 5 adb devices) || { echo "FIXTURE_CHILD:HOLD_INVENTORY";exit 1; }
[[ "$inventory" == "List of devices attached" ]] || { echo "FIXTURE_CHILD:HOLD_EXISTING_DEVICE";exit 1; }
mkfifo "$base/emulator-log.pipe"
"$python" "$lane/bounded_log.py" "$base/emulator.log" 1048576 <"$base/emulator-log.pipe" &
sinkpid=$!
ui_emulator_exec -avd MeetMeKitUI -no-metrics -no-window -no-audio -accel on -gpu swiftshader_indirect -no-snapshot -no-boot-anim -camera-back none -camera-front none -port 5554 >"$base/emulator-log.pipe" 2>&1 &
epid=$!
boot=0
for _ in $(seq 1 45); do
  kill -0 "$epid" 2>/dev/null || { echo "FIXTURE_CHILD:HOLD_BOOT";exit 1; }
  if timeout -k 2 3 adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null|tr -d '\r'|grep -qx 1; then boot=1;break;fi
  sleep 3
done
((boot)) || { echo "FIXTURE_CHILD:HOLD_BOOT";exit 1; }
sole(){
  local qemu sdk inventory
  qemu=$(read_receipt adb_probe shell getprop ro.kernel.qemu) || return 1
  sdk=$(read_receipt adb_probe shell getprop ro.build.version.sdk) || return 1
  inventory=$(read_receipt timeout -k 2 5 adb devices) || return 1
  [[ "$qemu" == 1 && "$sdk" == 35 && "$inventory" == $'List of devices attached\nemulator-5554\tdevice' ]]
}
sole || { echo "FIXTURE_CHILD:HOLD_DEVICE";exit 1; }
echo "FIXTURE_CHILD:BOOT"
# Host namespace is the egress boundary; no guest root transitions.
setup_step HOST_BOUNDARY env PYTHONPATH="$repo/android/tests" "$python" - "$epid" "$ns" <<'PYHOST'
import os,sys,pathlib
from product_settings_smoke import verify_ui_host_boundary,HostBoundaryHold
try:verify_ui_host_boundary(int(sys.argv[1]),sys.argv[2],"MeetMeKitUI","emulator-5554",pathlib.Path(os.environ["ANDROID_HOME"]))
except HostBoundaryHold as exc:
    print("HOST_BOUNDARY_HOLD:"+exc.code,file=sys.stderr);raise SystemExit(1)
PYHOST
guest_rootless_setup
# Host and exact guest identity proof is mandatory before and after the
# optional virtual radio/topology diagnostics. No radio/route state assumed.
classification=$(setup_receipt PROOF_NETWORK env PYTHONPATH="$repo/android/tests" "$python" - "$epid" "$ns" <<'PY'
import os,sys,pathlib,subprocess
from product_settings_smoke import verify_ui_external_boundary,verify_ui_host_boundary,HostBoundaryHold
sh=lambda *cmd:subprocess.check_output(["adb","-s","emulator-5554","shell",*cmd],text=True,stderr=subprocess.PIPE,timeout=8).strip()
probe=lambda *cmd:subprocess.check_output(["adb","-s","emulator-5554","shell",*cmd],text=True,stderr=subprocess.PIPE,timeout=4).strip()
try:
    result=verify_ui_external_boundary(lambda:verify_ui_host_boundary(int(sys.argv[1]),sys.argv[2],"MeetMeKitUI","emulator-5554",pathlib.Path(os.environ["ANDROID_HOME"])),lambda:subprocess.check_output(["adb","devices"],text=True,timeout=5).strip(),sh,probe)
except HostBoundaryHold as exc:
    print("HOST_BOUNDARY_HOLD:"+exc.code,file=sys.stderr);raise SystemExit(1)
print(*result)
PY
)
[[ "$classification" =~ ^(GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE)\ (RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)$ ]] || { setup_hold PROOF_NETWORK;exit 1; }
read -r topology radio <<<"$classification"
echo "FIXTURE_CHILD:$topology"
echo "FIXTURE_CHILD:$radio"
# No gRPC controller is used; explicit port suppresses default listener.
grpc_rows=$(timeout -k 1 5 ss -H -ltnp 'sport = :8554') || { echo FIXTURE_CHILD:HOLD_GRPC_READ;exit 1; }
[[ -z "$grpc_rows" ]] || { echo FIXTURE_CHILD:HOLD_GRPC_PRESENT;exit 1; }
# Runtime console/ADB ownership positive on exact observed loopback pair or singleton.
PYTHONPATH="$repo/experiments/full-journey-debug/runner" "$python" - "$epid" <<'PYSOCK'
import subprocess,sys
from pinned_virtual_speech import verify_fixed_listener
for port in (5554,5555):
 verify_fixed_listener(subprocess.check_output(['ss','-H','-ltnp',f'sport = :{port}'],text=True,stderr=subprocess.PIPE,timeout=5),int(sys.argv[1]),port)
PYSOCK
pkg=com.inpersonmeetkit.fixtureproductjourneylab
[[ -z "$(read_receipt adb_local shell pm list packages "$pkg")" ]] || { echo FIXTURE_CHILD:HOLD_PREEXISTING;exit 1; }
timeout -k 3 60 adb -s emulator-5554 install --streaming --no-incremental "$base/build/lab-debug.apk" >/dev/null 2>&1 || { echo FIXTURE_CHILD:HOLD_INSTALL;exit 1; }
path=$(read_receipt adb_local shell pm path "$pkg")
[[ "$path" =~ ^package:/data/app/[A-Za-z0-9_./=~-]+/base\.apk$ ]] || { echo FIXTURE_CHILD:HOLD_PACKAGE_PATH;exit 1; }
path=${path#package:}
expected=$(sha256sum "$base/build/lab-debug.apk"|cut -d' ' -f1)
got=$(read_receipt adb_local shell sha256sum "$path")
[[ "$got" == "$expected  $path" || "$got" == "$expected $path" ]] || { echo FIXTURE_CHILD:HOLD_PACKAGE_HASH;exit 1; }
for perm in RECORD_AUDIO CAMERA INTERNET; do [[ "$(read_receipt adb_local shell dumpsys package check-permission "android.permission.$perm" "$pkg" 0)" == -1 ]] || { echo FIXTURE_CHILD:HOLD_PERMISSION;exit 1; };done
[[ "$(read_receipt adb_local shell run-as "$pkg" id -u)" =~ ^[1-9][0-9]{4,}$ ]] || { echo FIXTURE_CHILD:HOLD_RUN_AS;exit 1; }
adb_local shell settings put system screen_off_timeout 600000 >/dev/null
adb_local shell wm dismiss-keyguard >/dev/null
echo FIXTURE_CHILD:INSTALL
PYTHONPATH="$repo/android/tests" "$python" "$base/lab/ci/run-fixture.py" --pid "$epid" --netns "$ns" --base "$base"
