#!/usr/bin/env bash
# Executed only in the fresh loopback-only host namespace by ci-product-ui-once.sh.
set -euo pipefail
repo=$1;base=$2;aapt=$3;apksigner=$4;python=$5;netns=$6;digest=$7;signer=$8
cd "$repo"
[[ -n "${ANDROID_HOME:-}" && -n "${ANDROID_AVD_HOME:-}" && "$(id -u)" != 0 && ! -e /dev/snd ]] && ! compgen -G "/dev/video*" >/dev/null || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_CONTEXT";exit 1; }
lane="$repo/experiments/product-capture-smoke";shared="$repo/experiments/product-ui-smoke"
source "$shared/receipt_helpers.sh"
adb_local(){ timeout -k 2 12 adb -s emulator-5554 "$@"; }
# Independent proof the child actually inherited a one-interface loopback namespace.
links=$(ip -o link show)
[[ $(printf '%s\n' "$links"|wc -l) == 1 && "$links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_NAMESPACE";exit 1; }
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
  if ((failed)); then echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_TEARDOWN";exit 1;fi
  exit "$rc"
}
trap cleanup EXIT
mkdir -p "$ANDROID_AVD_HOME/MeetMeKitVirtualCapture.avd"
cat >"$ANDROID_AVD_HOME/MeetMeKitVirtualCapture.ini" <<AVD
avd.ini.encoding=UTF-8
path=$ANDROID_AVD_HOME/MeetMeKitVirtualCapture.avd
path.rel=avd/MeetMeKitVirtualCapture.avd
target=android-35
AVD
cat >"$ANDROID_AVD_HOME/MeetMeKitVirtualCapture.avd/config.ini" <<'AVD'
AvdId=MeetMeKitVirtualCapture
abi.type=x86_64
hw.cpu.arch=x86_64
hw.cpu.ncore=2
hw.ramSize=2048
hw.lcd.width=720
hw.lcd.height=1280
hw.lcd.density=320
hw.keyboard=yes
hw.audioInput=yes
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
timeout -k 2 15 "$ANDROID_HOME/emulator/emulator" -accel-check 2>&1 | "$python" "$shared/bounded_log.py" "$base/accel.log" 65536
accel_status=("${PIPESTATUS[@]}")
set -e
[[ "${accel_status[*]}" == "0 0" ]] && grep -qi 'KVM.*usable' "$base/accel.log" || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_KVM";exit 1; }
timeout -k 2 8 adb start-server >/dev/null
inventory=$(read_receipt timeout -k 2 5 adb devices) || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_INVENTORY";exit 1; }
[[ "$inventory" == "List of devices attached" ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_EXISTING_DEVICE";exit 1; }
mkfifo "$base/emulator-log.pipe"
"$python" "$shared/bounded_log.py" "$base/emulator.log" 1048576 <"$base/emulator-log.pipe" &
sinkpid=$!
env -i HOME="$HOME" PATH="$PATH" ANDROID_HOME="$ANDROID_HOME" ANDROID_SDK_ROOT="$ANDROID_HOME" ANDROID_USER_HOME="$HOME" ANDROID_AVD_HOME="$ANDROID_AVD_HOME" QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetkit-ci-audio LANG=C.UTF-8 TMPDIR="$base/tmp" "$ANDROID_HOME/emulator/emulator" -avd MeetMeKitVirtualCapture -no-metrics -no-window -accel on -gpu swiftshader_indirect -no-snapshot -no-boot-anim -camera-back none -camera-front none -port 5554 >"$base/emulator-log.pipe" 2>&1 &
epid=$!
boot=0
for _ in $(seq 1 45); do
  kill -0 "$epid" 2>/dev/null || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_BOOT";exit 1; }
  if timeout -k 2 3 adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null|tr -d '\r'|grep -qx 1; then boot=1;break;fi
  sleep 3
done
((boot)) || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_BOOT";exit 1; }
sole(){
  local qemu sdk inventory
  qemu=$(read_receipt adb_local shell getprop ro.kernel.qemu) || return 1
  sdk=$(read_receipt adb_local shell getprop ro.build.version.sdk) || return 1
  inventory=$(read_receipt timeout -k 2 5 adb devices) || return 1
  [[ "$qemu" == 1 && "$sdk" == 35 && "$inventory" == $'List of devices attached\nemulator-5554\tdevice' ]]
}
sole || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_DEVICE";exit 1; }
echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:BOOT"
# Root guest only to disable networking in this brand-new disposable AOSP image.
# Never grant the app or privileged credentials. Drop root before installation.
adb_local root >/dev/null
adb_local wait-for-device
sole && guest_uid=$(read_receipt adb_local shell id -u) && [[ "$guest_uid" == 0 ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_GUEST_ROOT";exit 1; }
adb_local shell cmd connectivity airplane-mode enable >/dev/null
adb_local shell svc wifi disable >/dev/null
adb_local shell svc data disable >/dev/null
# No interface name from the guest may be interpreted as a shell command.
adb_local shell ip -o link show >"$base/guest-links.txt"
"$python" - "$base/guest-links.txt" <<'PY' >"$base/guest-interface-names.txt"
import re,sys,pathlib
lines=pathlib.Path(sys.argv[1]).read_text().splitlines()
assert lines
names=[]
for line in lines:
    m=re.match(r"^\d+: ([A-Za-z0-9][A-Za-z0-9_.-]{0,14})(?:@[A-Za-z0-9][A-Za-z0-9_.-]{0,14})?: <",line)
    if not m:raise SystemExit(1)
    name=m[1]
    assert name not in names
    names.append(name)
assert "lo" in names
for name in names:
    if name!="lo":print(name)
PY
while IFS= read -r iface; do
  [[ "$iface" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,14}$ && "$iface" != lo ]] || exit 1
  adb_local shell ip link set dev "$iface" down
  adb_local shell ip -4 address flush dev "$iface"
  adb_local shell ip -6 address flush dev "$iface"
  adb_local shell ip -4 route flush table all dev "$iface"
  adb_local shell ip -6 route flush table all dev "$iface"
done <"$base/guest-interface-names.txt"
adb_local unroot >/dev/null
adb_local wait-for-device
sole && guest_uid=$(read_receipt adb_local shell id -u) && [[ "$guest_uid" == 2000 ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_GUEST_SHELL";exit 1; }
# V2 exact strict guest isolation proof before installation and app launch.
for mode in link addr4 addr6 route4 route6; do
  case "$mode" in
    link) adb_local shell ip -o link show ;;
    addr4) adb_local shell ip -o -4 address show ;;
    addr6) adb_local shell ip -o -6 address show ;;
    route4) adb_local shell ip -o -4 route show table all ;;
    route6) adb_local shell ip -o -6 route show table all ;;
  esac >"$base/$mode.txt"
done
airplane=$(read_receipt adb_local shell settings get global airplane_mode_on) || exit 1
wifi=$(read_receipt adb_local shell settings get global wifi_on) || exit 1
mobile=$(read_receipt adb_local shell settings get global mobile_data) || exit 1
[[ "$airplane" == 1 && "$wifi" == 0 && "$mobile" == 0 ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_GUEST_SETTINGS";exit 1; }
PYTHONPATH="$repo/android/tests" "$python" - "$base" <<'PY'
import pathlib,sys
from product_settings_smoke import verify_isolated_network
root=pathlib.Path(sys.argv[1])
verify_isolated_network(*[(root/(n+".txt")).read_text() for n in ("link","addr4","addr6","route4","route6")])
PY
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_DECODER";exit 1; }
echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:GUEST_ISOLATED"
pkg=com.inpersonmeetkit.app
packages=$(read_receipt adb_local shell pm list packages "$pkg") || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_PACKAGE_QUERY";exit 1; }
[[ -z "$packages" ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_PREEXISTING_PACKAGE";exit 1; }
# Harness alone installs the exact package from fresh state and uses visible
# consent plus OS permission dialogs. No install -g, no pm grant, no pregrant.
adb_local shell settings put system font_scale 1.0
adb_local shell settings put system screen_off_timeout 600000
adb_local shell wm dismiss-keyguard >/dev/null
[[ "$(read_receipt adb_local shell settings get system screen_off_timeout)" == 600000 ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_SCREEN_TIMEOUT";exit 1; }
echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:SMOKE"
set +e
timeout -k 5 480 "$python" "$repo/android/tests/product_capture_smoke.py" --serial emulator-5554 --avd MeetMeKitVirtualCapture --emulator-pid "$epid" --netns "$netns" --apk "$base/apk/product-debug.apk" --sha256 "$digest" --signer-sha256 "$signer" --aapt "$aapt" --apksigner "$apksigner" --virtual-silence-host-mic-disabled 2>&1 | "$python" "$shared/bounded_log.py" "$base/capture.log" 1048576
capture_status=("${PIPESTATUS[@]}")
set -e
if [[ "${capture_status[*]}" == "0 0" ]] && "$python" "$lane/receipt_filter.py" "$base/capture.log" --require-pass; then
  echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:PASS"
else
  "$python" "$lane/receipt_filter.py" "$base/capture.log" --filter || true
  echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_SMOKE";exit 1
fi
