#!/usr/bin/env bash
# Executed only in the fresh loopback-only host namespace by ci-selected-aac-once.sh.
set -euo pipefail
repo=$1;base=$2;python=$3;ns=$4;digest=$5
[[ $# == 5 && "$digest" =~ ^[0-9a-f]{64}$ ]] || exit 1
cd "$repo"
[[ -n "${ANDROID_HOME:-}" && -n "${ANDROID_AVD_HOME:-}" && "$(id -u)" != 0 && ! -e /dev/snd ]] && ! compgen -G "/dev/video*" >/dev/null && ! compgen -G "/dev/media*" >/dev/null || { echo "SELECTED_AAC_LAB_CHILD:HOLD_CONTEXT";exit 1; }
lane="$repo/experiments/product-ui-smoke"
source "$lane/receipt_helpers.sh"
source "$lane/guest_setup.sh"
adb_local(){ timeout -k 2 12 adb -s emulator-5554 "$@"; }
adb_probe(){ timeout -k 1 3 adb -s emulator-5554 "$@"; }
# Independent proof the child actually inherited a one-interface loopback namespace.
links=$(ip -o link show)
[[ $(printf '%s\n' "$links"|wc -l) == 1 && "$links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "SELECTED_AAC_LAB_CHILD:HOLD_NAMESPACE";exit 1; }
epid="";sinkpid=""
cleanup(){
  local rc=$? failed=0
  trap - EXIT;set +e
  if [[ -n "$epid" ]]; then
    timeout -k 2 5 adb -s emulator-5554 emu kill >/dev/null 2>&1 || true
    if kill -0 "$epid" 2>/dev/null; then kill -TERM "$epid" 2>/dev/null || true; sleep 2; fi
    if kill -0 "$epid" 2>/dev/null; then kill -KILL "$epid" 2>/dev/null || true; sleep 2; fi
    if kill -0 "$epid" 2>/dev/null; then failed=1;else wait "$epid" 2>/dev/null || true;fi
  fi
  if [[ -n "$sinkpid" ]]; then
    for _ in 1 2 3 4 5; do kill -0 "$sinkpid" 2>/dev/null || break; sleep 1; done
    if kill -0 "$sinkpid" 2>/dev/null; then kill -TERM "$sinkpid" 2>/dev/null || true;failed=1
    else wait "$sinkpid" 2>/dev/null || failed=1;fi
  fi
  timeout -k 2 5 adb kill-server >/dev/null 2>&1 || failed=1
  if ((failed)); then echo "SELECTED_AAC_LAB_CHILD:HOLD_TEARDOWN";exit 1;fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 143' TERM HUP
trap 'exit 130' INT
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
hw.lcd.height=1600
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
[[ "${accel_status[*]}" == "0 0" ]] && grep -qi 'KVM.*usable' "$base/accel.log" || { echo "SELECTED_AAC_LAB_CHILD:HOLD_KVM";exit 1; }
timeout -k 2 8 adb start-server >/dev/null
inventory=$(read_receipt timeout -k 2 5 adb devices) || { echo "SELECTED_AAC_LAB_CHILD:HOLD_INVENTORY";exit 1; }
[[ "$inventory" == "List of devices attached" ]] || { echo "SELECTED_AAC_LAB_CHILD:HOLD_EXISTING_DEVICE";exit 1; }
mkfifo "$base/emulator-log.pipe"
"$python" "$lane/bounded_log.py" "$base/emulator.log" 1048576 <"$base/emulator-log.pipe" &
sinkpid=$!
ui_emulator_exec -avd MeetMeKitUI -no-metrics -no-window -no-audio -accel on -gpu swiftshader_indirect -no-snapshot -no-boot-anim -camera-back none -camera-front none -port 5554 >"$base/emulator-log.pipe" 2>&1 &
epid=$!
boot=0
for _ in $(seq 1 45); do
  kill -0 "$epid" 2>/dev/null || { echo "SELECTED_AAC_LAB_CHILD:HOLD_BOOT";exit 1; }
  if timeout -k 2 3 adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null|tr -d '\r'|grep -qx 1; then boot=1;break;fi
  sleep 3
done
((boot)) || { echo "SELECTED_AAC_LAB_CHILD:HOLD_BOOT";exit 1; }
sole(){
  local qemu sdk inventory
  qemu=$(read_receipt adb_probe shell getprop ro.kernel.qemu) || return 1
  sdk=$(read_receipt adb_probe shell getprop ro.build.version.sdk) || return 1
  inventory=$(read_receipt timeout -k 2 5 adb devices) || return 1
  [[ "$qemu" == 1 && "$sdk" == 35 && "$inventory" == $'List of devices attached\nemulator-5554\tdevice' ]]
}
sole || { echo "SELECTED_AAC_LAB_CHILD:HOLD_DEVICE";exit 1; }
echo "SELECTED_AAC_LAB_CHILD:BOOT"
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
echo "SELECTED_AAC_LAB_CHILD:$topology"
echo "SELECTED_AAC_LAB_CHILD:$radio"
setup_step SCREEN_TIMEOUT adb_local shell settings put system screen_off_timeout 600000
setup_step KEYGUARD adb_local shell wm dismiss-keyguard
set +e
timeout -k 5 500 "$python" -I "$repo/experiments/android-selected-aac-lab/run-selected-aac-lab.py" --repo "$repo" --apk "$base/lab-build/lab-debug.apk" --apk-sha256 "$digest" --aapt "$base/lab-build/buildtools/android-15/aapt" --apksigner "$base/lab-build/buildtools/android-15/apksigner" --emulator-pid "$epid" --netns "$ns" --fresh-disposable-emulator 2>&1 | "$python" "$lane/bounded_log.py" "$base/probe.log" 1048576
status=("${PIPESTATUS[@]}")
set -e
"$python" -I "$repo/experiments/android-selected-aac-lab/runtime-receipt.py" "$base/probe.log" --diagnostic
[[ "${status[*]}" == "0 0" ]] || exit 1
"$python" -I "$repo/experiments/android-selected-aac-lab/runtime-receipt.py" "$base/probe.log"
echo 'SELECTED_AAC_LAB_CHILD:RUNTIME_COMPLETE'
