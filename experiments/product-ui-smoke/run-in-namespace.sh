#!/usr/bin/env bash
# Executed only in the fresh loopback-only host namespace by ci-product-ui-once.sh.
set -euo pipefail
repo=$1;base=$2;aapt2=$3;python=$4
cd "$repo"
[[ -n "${ANDROID_HOME:-}" && -n "${ANDROID_AVD_HOME:-}" && "$(id -u)" != 0 && ! -e /dev/snd ]] || { echo "PRODUCT_UI_CHILD:HOLD_CONTEXT";exit 1; }
lane="$repo/experiments/product-ui-smoke"
source "$lane/receipt_helpers.sh"
source "$lane/guest_setup.sh"
adb_local(){ timeout -k 2 12 adb -s emulator-5554 "$@"; }
adb_probe(){ timeout -k 1 3 adb -s emulator-5554 "$@"; }
# Independent proof the child actually inherited a one-interface loopback namespace.
links=$(ip -o link show)
[[ $(printf '%s\n' "$links"|wc -l) == 1 && "$links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "PRODUCT_UI_CHILD:HOLD_NAMESPACE";exit 1; }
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
  if ((failed)); then echo "PRODUCT_UI_CHILD:HOLD_TEARDOWN";exit 1;fi
  exit "$rc"
}
trap cleanup EXIT
mkdir -p "$ANDROID_AVD_HOME/MeetMeKitUI.avd"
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
[[ "${accel_status[*]}" == "0 0" ]] && grep -qi 'KVM.*usable' "$base/accel.log" || { echo "PRODUCT_UI_CHILD:HOLD_KVM";exit 1; }
timeout -k 2 8 adb start-server >/dev/null
inventory=$(read_receipt timeout -k 2 5 adb devices) || { echo "PRODUCT_UI_CHILD:HOLD_INVENTORY";exit 1; }
[[ "$inventory" == "List of devices attached" ]] || { echo "PRODUCT_UI_CHILD:HOLD_EXISTING_DEVICE";exit 1; }
mkfifo "$base/emulator-log.pipe"
"$python" "$lane/bounded_log.py" "$base/emulator.log" 1048576 <"$base/emulator-log.pipe" &
sinkpid=$!
"$ANDROID_HOME/emulator/emulator" -avd MeetMeKitUI -no-metrics -no-window -no-audio -accel on -gpu swiftshader_indirect -no-snapshot -no-boot-anim -camera-back none -camera-front none -port 5554 >"$base/emulator-log.pipe" 2>&1 &
epid=$!
boot=0
for _ in $(seq 1 45); do
  kill -0 "$epid" 2>/dev/null || { echo "PRODUCT_UI_CHILD:HOLD_BOOT";exit 1; }
  if timeout -k 2 3 adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null|tr -d '\r'|grep -qx 1; then boot=1;break;fi
  sleep 3
done
((boot)) || { echo "PRODUCT_UI_CHILD:HOLD_BOOT";exit 1; }
sole(){
  local qemu sdk inventory
  qemu=$(read_receipt adb_probe shell getprop ro.kernel.qemu) || return 1
  sdk=$(read_receipt adb_probe shell getprop ro.build.version.sdk) || return 1
  inventory=$(read_receipt timeout -k 2 5 adb devices) || return 1
  [[ "$qemu" == 1 && "$sdk" == 35 && "$inventory" == $'List of devices attached\nemulator-5554\tdevice' ]]
}
sole || { echo "PRODUCT_UI_CHILD:HOLD_DEVICE";exit 1; }
echo "PRODUCT_UI_CHILD:BOOT"
# Root guest only to disable networking in this brand-new disposable AOSP image.
# Never grant the app or privileged credentials. Drop root before installation.
guest_adbd_transition root
setup_step AIRPLANE adb_local shell cmd connectivity airplane-mode enable
setup_step WIFI adb_local shell svc wifi disable
setup_step DATA adb_local shell svc data disable
# No interface name from the guest may be interpreted as a shell command.
setup_capture LINKS "$base/guest-links.txt" adb_local shell ip -o link show
setup_capture LINK_PARSE "$base/guest-interface-names.txt" "$python" - "$base/guest-links.txt" <<'PY'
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
  [[ "$iface" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,14}$ && "$iface" != lo ]] || { setup_hold LINK_PARSE;exit 1; }
  setup_step LINK_DOWN adb_local shell ip link set dev "$iface" down
  setup_step ADDR4_FLUSH adb_local shell ip -4 address flush dev "$iface"
  setup_step ADDR6_FLUSH adb_local shell ip -6 address flush dev "$iface"
  setup_step ROUTE4_FLUSH adb_local shell ip -4 route flush table all dev "$iface"
  setup_step ROUTE6_FLUSH adb_local shell ip -6 route flush table all dev "$iface"
done <"$base/guest-interface-names.txt"
guest_adbd_transition unroot
# V2 exact strict guest isolation proof before installation and app launch.
setup_capture PROOF_LINK "$base/link.txt" adb_local shell ip -o link show
setup_capture PROOF_ADDR4 "$base/addr4.txt" adb_local shell ip -o -4 address show
setup_capture PROOF_ADDR6 "$base/addr6.txt" adb_local shell ip -o -6 address show
setup_capture PROOF_ROUTE4 "$base/route4.txt" adb_local shell ip -o -4 route show table all
setup_capture PROOF_ROUTE6 "$base/route6.txt" adb_local shell ip -o -6 route show table all
airplane=$(setup_receipt PROOF_AIRPLANE adb_local shell settings get global airplane_mode_on)
wifi=$(setup_receipt PROOF_WIFI adb_local shell settings get global wifi_on)
mobile=$(setup_receipt PROOF_MOBILE adb_local shell settings get global mobile_data)
setup_marker PROOF_SETTINGS
[[ "$airplane" == 1 && "$wifi" == 0 && "$mobile" == 0 ]] || { setup_hold PROOF_SETTINGS;exit 1; }
setup_step PROOF_NETWORK env PYTHONPATH="$repo/android/tests" "$python" - "$base" <<'PY'
import pathlib,sys
from product_settings_smoke import verify_isolated_network
root=pathlib.Path(sys.argv[1])
verify_isolated_network(*[(root/(n+".txt")).read_text() for n in ("link","addr4","addr6","route4","route6")])
PY
echo "PRODUCT_UI_CHILD:GUEST_ISOLATED"
pkg=com.inpersonmeetkit.app
packages=$(read_receipt adb_local shell pm list packages "$pkg") || { echo "PRODUCT_UI_CHILD:HOLD_PACKAGE_QUERY";exit 1; }
[[ -z "$packages" ]] || { echo "PRODUCT_UI_CHILD:HOLD_PREEXISTING_PACKAGE";exit 1; }
# Fresh install, never grant all permissions or replace existing package.
install_receipt=$(read_receipt timeout -k 2 45 adb -s emulator-5554 install "$base/apk/product-debug.apk") || { echo "PRODUCT_UI_CHILD:HOLD_INSTALL";exit 1; }
[[ "$install_receipt" == Success || "$install_receipt" == $'Performing Streamed Install\nSuccess' ]] || { echo "PRODUCT_UI_CHILD:HOLD_INSTALL";exit 1; }
setup_step REVOKE_MIC adb_local shell pm revoke "$pkg" android.permission.RECORD_AUDIO
setup_step REVOKE_NOTIFICATION adb_local shell pm revoke "$pkg" android.permission.POST_NOTIFICATIONS
app_uid=$(read_receipt adb_local shell run-as "$pkg" id -u) || { echo "PRODUCT_UI_CHILD:HOLD_RUN_AS";exit 1; }
[[ "$app_uid" =~ ^[1-9][0-9]{4,}$ ]] || { echo "PRODUCT_UI_CHILD:HOLD_RUN_AS";exit 1; }
setup_step FONT adb_local shell settings put system font_scale 1.0
setup_step SCREEN_TIMEOUT adb_local shell settings put system screen_off_timeout 600000
setup_step KEYGUARD adb_local shell wm dismiss-keyguard
echo "PRODUCT_UI_CHILD:INSTALL"
echo "PRODUCT_UI_CHILD:SMOKE"
set +e
timeout -k 5 420 "$python" "$repo/android/tests/product_settings_smoke.py" --serial emulator-5554 --fresh-disposable-emulator --apk "$base/apk/product-debug.apk" --aapt2 "$aapt2" --profile phone 2>&1 | "$python" "$lane/bounded_log.py" "$base/smoke.log" 1048576
smoke_status=("${PIPESTATUS[@]}")
set -e
if [[ "${smoke_status[*]}" == "0 0" ]]; then
  [[ $(grep -c '^OFFLINE verified:' "$base/smoke.log") == 11 ]] || { echo "PRODUCT_UI_CHILD:HOLD_ISOLATION_RECEIPT";exit 1; }
  grep -q '^PASS: exact product label/icon/launcher,' "$base/smoke.log" || { echo "PRODUCT_UI_CHILD:HOLD_SMOKE_RECEIPT";exit 1; }
  setup_step FINISH_STOP adb_local shell am force-stop "$pkg"
  echo "PRODUCT_UI_CHILD:PASS"
else echo "PRODUCT_UI_CHILD:HOLD_SMOKE";exit 1;fi
