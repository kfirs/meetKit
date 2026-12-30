#!/usr/bin/env bash
# Executed only in the fresh loopback-only host namespace by ci-product-ui-once.sh.
set -euo pipefail
repo=$1;base=$2;aapt=$3;apksigner=$4;python=$5;netns=$6;digest=$7;signer=$8;decoder_version=$9;capture_scope=${10}
case "$capture_scope" in camera-provider) :;; *) echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_SCOPE";exit 1;;esac
cd "$repo"
[[ -n "${ANDROID_HOME:-}" && -n "${ANDROID_AVD_HOME:-}" && "$(id -u)" != 0 && ! -e /dev/snd ]] && ! compgen -G "/dev/video*" >/dev/null || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_CONTEXT";exit 1; }
lane="$repo/experiments/product-camera-provider-smoke";shared="$repo/experiments/product-ui-smoke"
source "$shared/receipt_helpers.sh"
MEETKIT_SETUP_MARKER_PREFIX=PRODUCT_VIRTUAL_CAPTURE_CHILD
source "$shared/guest_setup.sh"
# Check exact parent-provisioned ffmpeg/ffprobe inside the isolated child before emulator startup. No package installation here.
source "$repo/experiments/product-capture-smoke/decoder_preflight.sh"
[[ "$decoder_version" =~ ^[0-9A-Za-z.+:~_-]{1,64}$ ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_DECODER_VERSION";exit 1; }
decoder_check PRODUCT_VIRTUAL_CAPTURE_CHILD "$decoder_version" || exit 1
adb_local(){ timeout -k 2 12 adb -s emulator-5554 "$@"; }
adb_probe(){ timeout -k 1 3 adb -s emulator-5554 "$@"; }
# Independent proof the child actually inherited a one-interface loopback namespace.
links=$(ip -o link show)
[[ $(printf '%s\n' "$links"|wc -l) == 1 && "$links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_NAMESPACE";exit 1; }
epid="";sinkpid="";instrument_pid="";camera_fixture=com.meetmekit.syntheticcamera;camera_fixture_touched=0
cleanup(){
  local rc=$? failed=0
  trap - EXIT;set +e
  if ((camera_fixture_touched)); then
    uid=$(read_receipt adb_local shell id -u) || uid=""
    removed="";remaining="UNKNOWN"
    if [[ "$uid" == 2000 ]];then
      removed=$(read_receipt adb_local uninstall "$camera_fixture") || removed=""
      remaining=$(read_receipt adb_local shell pm list packages "$camera_fixture") || remaining="UNKNOWN"
    fi
    if [[ "$uid" == 2000 && "$removed" == Success && -z "$remaining" ]];then
      echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_REMOVED
    else echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_TEARDOWN;failed=1;fi
  fi
  if [[ -n "$instrument_pid" ]];then
    # Only the exact host adb client owned by this child; guest fixture already uninstalled.
    for _ in 1 2 3 4 5;do kill -0 "$instrument_pid" 2>/dev/null || break;sleep 1;done
    if kill -0 "$instrument_pid" 2>/dev/null;then kill -TERM "$instrument_pid" 2>/dev/null || true;failed=1;fi
    wait "$instrument_pid" 2>/dev/null || true
  fi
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
  qemu=$(read_receipt adb_probe shell getprop ro.kernel.qemu) || return 1
  sdk=$(read_receipt adb_probe shell getprop ro.build.version.sdk) || return 1
  inventory=$(read_receipt timeout -k 1 3 adb devices) || return 1
  [[ "$qemu" == 1 && "$sdk" == 35 && "$inventory" == $'List of devices attached\nemulator-5554\tdevice' ]]
}
sole || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_DEVICE";exit 1; }
echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:BOOT"
# Exact host process/netns proof before any guest radio command.
setup_step HOST_BOUNDARY env PYTHONPATH="$repo/android/tests" "$python" - "$epid" "$netns" <<'PYHOST'
import pathlib,sys,os
from product_settings_smoke import verify_host_emulator,HostBoundaryHold
try:
    if verify_host_emulator(int(sys.argv[1]),sys.argv[2],"MeetMeKitVirtualCapture","emulator-5554",pathlib.Path(os.environ["ANDROID_HOME"]),audio_capture=True) is not True:
        raise HostBoundaryHold("IDENTITY")
except HostBoundaryHold as exc:
    print("HOST_BOUNDARY_HOLD:"+exc.code,file=sys.stderr)
    raise SystemExit(1)
PYHOST
# Rootless guest: exact ordinary shell UID plus radio controls. The host's
# newly created named loopback-only namespace, not guest NIC removal, prevents
# external egress for this synthetic fixture. Never invoke adb root/unroot.
guest_rootless_setup
# Host external-egress and guest UID/identity are mandatory before AND after
# optional bounded radio and topology diagnostics. No guest privilege change.
setup_capture PROOF_NETWORK "$base/guest-boundary.txt" env PYTHONPATH="$repo/android/tests" "$python" - "$epid" "$netns" <<'PYNET'
import pathlib,sys,os,subprocess
from product_settings_smoke import verify_host_emulator,HostBoundaryHold,observe_guest_topology,observe_guest_radios
from product_capture_smoke import verify_capture_boundary,Hold
def sh(*args):
    return subprocess.check_output(["adb","-s","emulator-5554","shell",*args],text=True,timeout=4,stderr=subprocess.PIPE).strip()
def host_and_sole():
    if verify_host_emulator(int(sys.argv[1]),sys.argv[2],"MeetMeKitVirtualCapture","emulator-5554",pathlib.Path(os.environ["ANDROID_HOME"]),audio_capture=True) is not True:
        raise HostBoundaryHold("IDENTITY")
    if subprocess.check_output(["adb","devices"],text=True,timeout=4,stderr=subprocess.PIPE).split()!=["List","of","devices","attached","emulator-5554","device"]:
        raise Hold("EMULATOR_SOLE")
    if (sh("getprop","ro.kernel.qemu"),sh("getprop","ro.build.version.sdk"))!=("1","35"):
        raise Hold("EMULATOR_IDENTITY")
    return True
try:
    radio,topology=verify_capture_boundary(host_and_sole,lambda:sh("id","-u"),
        lambda:observe_guest_radios(sh),lambda:observe_guest_topology(sh))
    print(radio)
    print(topology)
except HostBoundaryHold as exc:
    print("HOST_BOUNDARY_HOLD:"+exc.code,file=sys.stderr)
    raise SystemExit(1)
except (Hold,subprocess.SubprocessError,OSError,UnicodeError):
    raise SystemExit(1)
PYNET
mapfile -t guest_diagnostics <"$base/guest-boundary.txt"
[[ "${#guest_diagnostics[@]}" == 2 ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_PROOF_NETWORK";exit 1; }
guest_radio=${guest_diagnostics[0]}
guest_boundary=${guest_diagnostics[1]}
case "$guest_radio" in RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER) echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:$guest_radio";; *) echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_PROOF_NETWORK";exit 1;;esac
case "$guest_boundary" in GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE) echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:$guest_boundary";; *) echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_PROOF_NETWORK";exit 1;;esac
pkg=com.inpersonmeetkit.app
packages=$(read_receipt adb_local shell pm list packages "$pkg") || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_PACKAGE_QUERY";exit 1; }
[[ -z "$packages" ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_PREEXISTING_PACKAGE";exit 1; }
# Harness alone installs the exact package from fresh state and uses visible
# consent plus OS permission dialogs. No install -g, no pm grant, no pregrant.
adb_local shell settings put system font_scale 1.0
adb_local shell settings put system screen_off_timeout 600000
adb_local shell wm dismiss-keyguard >/dev/null
[[ "$(read_receipt adb_local shell settings get system screen_off_timeout)" == 600000 ]] || { echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_SCREEN_TIMEOUT";exit 1; }
[[ "$(read_receipt adb_local shell id -u)" == 2000 ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_IDENTITY;exit 1; }
prior=$(read_receipt adb_local shell pm list packages "$camera_fixture") || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_PREEXISTING;exit 1; }
[[ -z "$prior" ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_PREEXISTING;exit 1; }
camera_fixture_touched=1
received=$(read_receipt adb_local install --streaming --no-incremental "$base/apk/camera-fixture-debug.apk") || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_INSTALL;exit 1; }
[[ "$received" == Success || "$received" == "Performing Streamed Install"$'\n'"Success" ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_INSTALL;exit 1; }
fixture_path=$(read_receipt adb_local shell pm path "$camera_fixture") || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_PATH;exit 1; }
[[ "$fixture_path" =~ ^package:/data/app/[A-Za-z0-9_./=~-]+/base\.apk$ ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_PATH;exit 1; }
fixture_sha=$(sha256sum "$base/apk/camera-fixture-debug.apk");fixture_sha=${fixture_sha%% *}
actual=$(read_receipt adb_local shell sha256sum "${fixture_path#package:}") || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_HASH;exit 1; }
[[ "${actual%% *}" == "$fixture_sha" ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_HASH;exit 1; }
# Same-package TEST-ONLY instrumentation supplies bounded process liveness only.
# It never starts an activity, runs provider operations, adopts shell identity, or uses UiAutomation.
target=$(read_receipt adb_local shell pm list instrumentation "$camera_fixture") || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_TARGET;exit 1; }
[[ "$target" == "instrumentation:com.meetmekit.syntheticcamera/.FixtureLiveness (target=com.meetmekit.syntheticcamera)" ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_TARGET;exit 1; }
fixture_uid=$(read_receipt adb_local shell -T run-as "$camera_fixture" id -u 2>/dev/null) || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_IDENTITY;exit 1; }
[[ "$fixture_uid" =~ ^[1-9][0-9]{4,}$ ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_IDENTITY;exit 1; }
echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_INSTALLED
# Fixed exact instrumentation target, no permission/compatibility flags or extras.
timeout -k 3 480 adb -s emulator-5554 shell -T am instrument -w "$camera_fixture/.FixtureLiveness" >"$base/fixture-instrument.log" 2>&1 & instrument_pid=$!
ready=""
for _ in $(seq 1 20);do
  kill -0 "$instrument_pid" 2>/dev/null || break
  ready=$(read_receipt adb_probe shell -T run-as "$camera_fixture" head -c 33 files/liveness-state 2>/dev/null) || ready=""
  [[ "$ready" == READY ]] && break
  sleep .5
done
[[ "$ready" == READY ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_LIVENESS_READY;exit 1; }
echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_LIVENESS_READY
echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:SMOKE"
set +e
timeout -k 5 540 "$python" "$repo/android/tests/product_camera_provider_smoke.py" --serial emulator-5554 --avd MeetMeKitVirtualCapture --emulator-pid "$epid" --netns "$netns" --apk "$base/apk/product-debug.apk" --sha256 "$digest" --signer-sha256 "$signer" --aapt "$aapt" --apksigner "$apksigner" --virtual-silence-host-mic-disabled --scope "$capture_scope" 2>&1 | "$python" "$shared/bounded_log.py" "$base/capture.log" 1048576
capture_status=("${PIPESTATUS[@]}")
set -e
# Exact fixed optional diagnostic only; never raw guest data.
"$python" "$lane/receipt_filter.py" "$base/capture.log" --late-diagnostics || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_CAMERA_DIAGNOSTIC;exit 1; }
grep -E '^PRODUCT_CAPTURE_NOTE_(COMMAND_HOLD:(WINDOW|IME|INPUT|APPOPS|NOTIFICATION|JOURNAL|DUMP|OTHER)|SNAPSHOT_HOLD:(OUTPUT|ENCODING|RECEIPT_COUNT|HELPER_UNKNOWN|HELPER_CONNECT|HELPER_ROOT|HELPER_TRAVERSAL|RECEIPT_STATUS|BASE64|SCHEMA|SCOPE|GEOMETRY|VALUE|WINDOW|TIMEOUT|COMMAND|READ|STDERR))$' "$base/capture.log" | tail -4 || true
grep -Fx "PRODUCT_CAPTURE_GUEST_TOPOLOGY:GUEST_TOPOLOGY_UNAVAILABLE" "$base/capture.log" | head -1 || true
grep -E '^PRODUCT_CAPTURE_GUEST_RADIO:(RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)$' "$base/capture.log" | sort -u || true
if [[ "${capture_status[*]}" == "0 0" ]] && "$python" "$lane/receipt_filter.py" "$base/capture.log" --require-pass --scope "$capture_scope"; then
  final=$(read_receipt adb_local shell -T run-as "$camera_fixture" head -c 33 files/liveness-state 2>/dev/null) || final=""
  [[ "$final" == COMPLETE ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_LIVENESS_COMPLETE;exit 1; }
  for _ in 1 2 3 4 5;do kill -0 "$instrument_pid" 2>/dev/null || break;sleep 1;done
  ! kill -0 "$instrument_pid" 2>/dev/null && wait "$instrument_pid" && [[ $(grep -cx 'INSTRUMENTATION_CODE: -1' "$base/fixture-instrument.log") == 1 ]] || { echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_HOLD_LIVENESS_COMPLETE;exit 1; }
  instrument_pid=""
  echo PRODUCT_VIRTUAL_CAPTURE_CHILD:CAMERA_FIXTURE_LIVENESS_COMPLETE
  echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:PASS"
else
  "$python" "$lane/receipt_filter.py" "$base/capture.log" --filter || true
  echo "PRODUCT_VIRTUAL_CAPTURE_CHILD:HOLD_SMOKE";exit 1
fi
