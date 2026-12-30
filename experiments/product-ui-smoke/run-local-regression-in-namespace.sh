#!/usr/bin/env bash
# Executed only in the fresh loopback-only host namespace by ci-local-regression-once.sh.
set -euo pipefail
repo=$1;base=$2;aapt2=$3;python=$4;ns=$5;mode=${6:?explicit local regression scope}
[[ $# == 6 && ( "$mode" == local-preferences-only || "$mode" == local-export-only ) ]] || { echo "PRODUCT_UI_CHILD:HOLD_MODE";exit 1; }
cd "$repo"
[[ -n "${ANDROID_HOME:-}" && -n "${ANDROID_AVD_HOME:-}" && "$(id -u)" != 0 && ! -e /dev/snd ]] && ! compgen -G "/dev/video*" >/dev/null && ! compgen -G "/dev/media*" >/dev/null || { echo "PRODUCT_UI_CHILD:HOLD_CONTEXT";exit 1; }
lane="$repo/experiments/product-ui-smoke"
source "$lane/receipt_helpers.sh"
source "$lane/guest_setup.sh"
adb_local(){ timeout -k 2 12 adb -s emulator-5554 "$@"; }
adb_probe(){ timeout -k 1 3 adb -s emulator-5554 "$@"; }
# Independent proof the child actually inherited a one-interface loopback namespace.
links=$(ip -o link show)
[[ $(printf '%s\n' "$links"|wc -l) == 1 && "$links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "PRODUCT_UI_CHILD:HOLD_NAMESPACE";exit 1; }
epid="";sinkpid=""
observer=com.meetmekit.syntheticobserver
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
[[ "${accel_status[*]}" == "0 0" ]] && grep -qi 'KVM.*usable' "$base/accel.log" || { echo "PRODUCT_UI_CHILD:HOLD_KVM";exit 1; }
timeout -k 2 8 adb start-server >/dev/null
inventory=$(read_receipt timeout -k 2 5 adb devices) || { echo "PRODUCT_UI_CHILD:HOLD_INVENTORY";exit 1; }
[[ "$inventory" == "List of devices attached" ]] || { echo "PRODUCT_UI_CHILD:HOLD_EXISTING_DEVICE";exit 1; }
mkfifo "$base/emulator-log.pipe"
"$python" "$lane/bounded_log.py" "$base/emulator.log" 1048576 <"$base/emulator-log.pipe" &
sinkpid=$!
ui_emulator_exec -avd MeetMeKitUI -no-metrics -no-window -no-audio -accel on -gpu swiftshader_indirect -no-snapshot -no-boot-anim -camera-back none -camera-front none -port 5554 >"$base/emulator-log.pipe" 2>&1 &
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
echo "PRODUCT_UI_CHILD:$topology"
echo "PRODUCT_UI_CHILD:$radio"
pkg=com.inpersonmeetkit.app
packages=$(read_receipt adb_local shell pm list packages "$pkg") || { echo "PRODUCT_UI_CHILD:HOLD_PACKAGE_QUERY";exit 1; }
[[ -z "$packages" ]] || { echo "PRODUCT_UI_CHILD:HOLD_PREEXISTING_PACKAGE";exit 1; }
# Fresh streamed install, no incremental/replace/grant. Verify the exact
# installed package bytes before permissions or launch; stdout only diagnostic.
install_receipt=$(setup_receipt INSTALL_VERIFY env PYTHONPATH="$repo/android/tests" "$python" - "$base/apk/product-debug.apk" <<'PYINSTALL'
import sys,pathlib
from product_settings_smoke import install_exact_ui_apk,InstallHold
try:print(install_exact_ui_apk("emulator-5554",pathlib.Path(sys.argv[1])))
except InstallHold as exc:
    print("PRODUCT_UI_CHILD:HOLD_"+exc.code,file=sys.stderr);raise SystemExit(1)
PYINSTALL
)
[[ "$install_receipt" == INSTALL_KNOWN_RECEIPT || "$install_receipt" == INSTALL_EXACT_BYTES_RECEIPT ]] || { setup_hold INSTALL_VERIFY;exit 1; }
echo "PRODUCT_UI_CHILD:$install_receipt"
setup_step REVOKE_MIC adb_local shell pm revoke "$pkg" android.permission.RECORD_AUDIO
setup_step REVOKE_NOTIFICATION adb_local shell pm revoke "$pkg" android.permission.POST_NOTIFICATIONS
app_uid=$(read_receipt adb_local shell run-as "$pkg" id -u) || { echo "PRODUCT_UI_CHILD:HOLD_RUN_AS";exit 1; }
[[ "$app_uid" =~ ^[1-9][0-9]{4,}$ ]] || { echo "PRODUCT_UI_CHILD:HOLD_RUN_AS";exit 1; }
setup_step FONT adb_local shell settings put system font_scale 1.0
setup_step NAVIGATION adb_local shell cmd overlay enable-exclusive --category com.android.internal.systemui.navbar.threebutton
[[ "$(read_receipt adb_local shell settings get secure navigation_mode)" == 0 ]] || { echo "PRODUCT_UI_CHILD:HOLD_NAVIGATION_MODE";exit 1; }
setup_step SCREEN_TIMEOUT adb_local shell settings put system screen_off_timeout 600000
setup_step KEYGUARD adb_local shell wm dismiss-keyguard
echo "PRODUCT_UI_CHILD:INSTALL"
guest_shell_identity || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_IDENTITY";exit 1; }
[[ "$(read_receipt adb_local shell pm list packages "$observer")" == "" && ! -e "$base/apk/observer-debug.apk" ]] || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_PREEXISTING";exit 1; }
echo "PRODUCT_UI_CHILD:OBSERVER_NOT_USED"
fixture=()
if [[ "$mode" == local-export-only ]];then
  [[ -d "$base/media-fixture" && ! -L "$base/media-fixture" ]] || exit 1
  fixture=(--synthetic-media-fixture "$base/media-fixture");journey=--local-export-only;scope_marker=PRODUCT_UI_CHILD:LOCAL_EXPORT_ONLY_PASS;expected_offline=6
else
  [[ ! -e "$base/media-fixture" ]] || { echo "PRODUCT_UI_CHILD:HOLD_PREFERENCE_SCOPE";exit 1; }
  journey=--local-preferences-only;scope_marker=PRODUCT_UI_CHILD:LOCAL_PREFERENCES_ONLY_PASS;expected_offline=5
fi
echo "PRODUCT_UI_CHILD:SMOKE"
set +e
timeout -k 5 420 "$python" "$repo/android/tests/product_settings_smoke.py" --serial emulator-5554 --fresh-disposable-emulator --apk "$base/apk/product-debug.apk" --aapt2 "$aapt2" --profile phone "$journey" "${fixture[@]}" --emulator-pid "$epid" --netns "$ns" 2>&1 | "$python" "$lane/bounded_log.py" "$base/smoke.log" 1048576
smoke_status=("${PIPESTATUS[@]}")
set -e
grep -E '^PRODUCT_UI_(STAGE:(PREFLIGHT|LAUNCH|INITIAL_CAPTURE|UNCONSENTED_START|HISTORY_EMPTY|FIXTURE|HISTORY_DETAIL|SETTINGS_AGENT|SETTINGS_LANGUAGE|PREFERENCE_SAVE|REOPEN|FINAL|CLEANUP):(BEGIN|PASS|HOLD)|FIELD:AGENT_NAME:(TAP|FOCUS|INPUT|READBACK|IME_DISMISS):(BEGIN|PASS|HOLD)|SCOPE:(LOCAL_PREFERENCES_ONLY_PASS|LOCAL_EXPORT_ONLY_PASS))$' "$base/smoke.log" | tail -50 || true
grep -E '^PRODUCT_UI_LOCAL_PREFERENCES:(OPEN|NAME_ADD|AGENT_CANCEL_OPEN|AGENT_CANCEL|AGENT_CANCEL_READBACK|AGENT_OPEN|AGENT_SELECT|AGENT_DRAFT_READBACK|LANGUAGE_OPEN|LANGUAGE_SELECT|LANGUAGE_DRAFT_READBACK|DRAFT_NOT_SAVED|DRAFT_REOPEN|SAVE_OPEN|SAVE_CONFIRM|SAVED_READBACK|COLD_REOPEN):(BEGIN|PASS|HOLD_(FIELD|VALUE|FOREIGN_OVERLAY|IDENTITY|ACTIONABLE|TARGET_48DP|DIALOG_TITLE|DIALOG_PRESENT|LABEL|CURRENT_OPTION|OPTION_IDENTITY|PREFERENCES_CONFIRMATION|OWNER|CHANGED|CONTRACT|SETTINGS_SCOPE|SETTINGS_SCROLL_SCOPE))$' "$base/smoke.log" | tail -34 || true
grep -E '^PRODUCT_UI_COLD_PREFS:(STOP|PERSISTED|LAUNCH|READY|UPLOAD|UI_READBACK):(BEGIN|PASS|HOLD_(PERSISTED_FORMAT|PERSISTED_MISMATCH|PERSISTED_STAT|PERSISTED_CHANGED|SHELL_V2|PROCESS_RECEIPT|PROCESS_NOT_NEW|OVERLAY|CONTROL_IDENTITY|CAPTURE_SCOPE|CAPTURE_STATUS|UPLOAD_LABEL|UPLOAD_STATE|UPLOAD_TARGET|READINESS_TIMEOUT|WINDOW_CHANGED|PERSISTED_READ|PERSISTED_BACKUP|LAUNCH_RECEIPT|UI_VALUE|COLD_OWNER|CONTRACT))$' "$base/smoke.log" | tail -12 || true
grep -E '^PRODUCT_UI_LOCAL_EXPORT:(EXPORT_OPEN|EXPORT_CONFIRM_CANCEL|EXPORT_OPEN_AGAIN|PICKER_CANCEL|EXPORT_OPEN_FINAL|PICKER_LOCAL_SAVE|ZIP_VERIFIED|HISTORY_UNCHANGED):(BEGIN|PASS|HOLD)$' "$base/smoke.log" | tail -16 || true
grep -E '^PRODUCT_UI_EXPORT_DIALOG:(CANCEL|CHOOSE_CANCEL|CHOOSE_SAVE):(TOUCH|RETURN|ABSENCE|RESOLVER|PICKER|BACK|TARGET|SAVE_TOUCH):(BEGIN|PASS|HOLD_(PICKER_WINDOW_FORMAT|PICKER_ACTIVITY_FORMAT|PICKER_FOREIGN_COMPONENT|PICKER_COMPONENT_REJECTED|PICKER_STILL_PRODUCT|PICKER_TRANSITION|PICKER_COMPONENT_MISMATCH|PICKER_FOREIGN_OVERLAY|PICKER_SCOPE|PICKER_FILENAME|PICKER_TARGET|PICKER_PERMISSION|PICKER_LOCAL_ROOT|PICKER_SAVE|DIALOG_OWNER|DIALOG_TITLE|DIALOG_FOREIGN_OVERLAY|DIALOG_BUTTON_ID|DIALOG_BUTTON_LABEL|DIALOG_BUTTON_STATE|DIALOG_TARGET|DIALOG_CHANGED|DIALOG_RETURN|DIALOG_CONTRACT))$' "$base/smoke.log" | tail -30 || true
[[ "${smoke_status[*]}" == "0 0" ]] || { echo "PRODUCT_UI_CHILD:HOLD_SMOKE";exit 1; }
[[ $(grep -c '^OFFLINE verified:' "$base/smoke.log") == "$expected_offline" ]] || { echo "PRODUCT_UI_CHILD:HOLD_ISOLATION_RECEIPT";exit 1; }
"$python" "$lane/local_regression_receipt.py" "$base/smoke.log" "$mode" || { echo "PRODUCT_UI_CHILD:HOLD_SMOKE_RECEIPT";exit 1; }
if grep -Eq '^OFFLINE verified: .* GUEST_TOPOLOGY_UNAVAILABLE (RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)$' "$base/smoke.log";then echo "PRODUCT_UI_CHILD:GUEST_TOPOLOGY_UNAVAILABLE";fi
for radio in RADIO_UNAVAILABLE RADIO_OTHER;do
  if grep -Eq "^OFFLINE verified: .* (GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE) $radio$" "$base/smoke.log";then echo "PRODUCT_UI_CHILD:$radio";fi
done
setup_step FINISH_STOP adb_local shell am force-stop "$pkg"
setup_step SHELL_UID guest_shell_identity
echo "$scope_marker"
