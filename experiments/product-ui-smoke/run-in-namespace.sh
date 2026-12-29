#!/usr/bin/env bash
# Executed only in the fresh loopback-only host namespace by ci-product-ui-once.sh.
set -euo pipefail
repo=$1;base=$2;aapt2=$3;python=$4;ns=$5;mode=${6:-history-media}
[[ $# -le 6 && ( "$mode" == history-media || "$mode" == media-only || "$mode" == insets-diagnostic-only || "$mode" == local-preferences-only ) ]] || { echo "PRODUCT_UI_CHILD:HOLD_MODE";exit 1; }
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
epid="";sinkpid="";observer_touched=0
observer=com.meetmekit.syntheticobserver
cleanup(){
  local rc=$? failed=0
  trap - EXIT;set +e
  if ((observer_touched));then
    if ! guest_shell_identity;then failed=1
    else
      local listed after
      listed=$(read_receipt adb_local shell pm list packages "$observer") || failed=1
      if [[ "$listed" == "package:$observer" ]];then
        adb_local shell am force-stop "$observer" >/dev/null 2>&1 || failed=1
        adb_local uninstall "$observer" >/dev/null 2>&1 || failed=1
      elif [[ -n "$listed" ]];then failed=1;fi
      after=$(read_receipt adb_local shell pm list packages "$observer") || failed=1
      [[ -z "$after" ]] || failed=1
      if ((failed==0));then echo "PRODUCT_UI_CHILD:OBSERVER_REMOVED";fi
    fi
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
if [[ "$mode" == insets-diagnostic-only ]];then
  set +e
  timeout -k 5 80 "$python" "$repo/android/tests/product_settings_smoke.py" --serial emulator-5554 --fresh-disposable-emulator --apk "$base/apk/product-debug.apk" --aapt2 "$aapt2" --profile phone --insets-diagnostic-only --emulator-pid "$epid" --netns "$ns" 2>&1 | "$python" "$lane/bounded_log.py" "$base/diagnostic.log" 1048576
  diag_status=("${PIPESTATUS[@]}")
  set -e
  [[ "${diag_status[*]}" == "0 0" ]] || { echo "PRODUCT_UI_CHILD:HOLD_INSETS_DIAGNOSTIC";exit 1; }
  "$python" "$lane/insets_diagnostic_receipt.py" "$base/diagnostic.log" || { echo "PRODUCT_UI_CHILD:HOLD_INSETS_DIAGNOSTIC_RECEIPT";exit 1; }
  setup_step FINISH_STOP adb_local shell am force-stop "$pkg"
  setup_step SHELL_UID guest_shell_identity
  echo "PRODUCT_UI_CHILD:INSETS_DIAGNOSTIC_ONLY_COMPLETE"
  exit 0
fi
if [[ "$mode" == local-preferences-only ]];then
  guest_shell_identity || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_IDENTITY";exit 1; }
  [[ "$(read_receipt adb_local shell pm list packages "$observer")" == "" && ! -e "$base/media-fixture" && ! -e "$base/apk/observer-debug.apk" ]] || { echo "PRODUCT_UI_CHILD:HOLD_PREFERENCE_SCOPE";exit 1; }
  echo "PRODUCT_UI_CHILD:OBSERVER_NOT_USED"
  set +e
  timeout -k 5 420 "$python" "$repo/android/tests/product_settings_smoke.py" --serial emulator-5554 --fresh-disposable-emulator --apk "$base/apk/product-debug.apk" --aapt2 "$aapt2" --profile phone --local-preferences-only --emulator-pid "$epid" --netns "$ns" 2>&1 | "$python" "$lane/bounded_log.py" "$base/prefs.log" 1048576
  pref_status=("${PIPESTATUS[@]}")
  set -e
  grep -E '^PRODUCT_UI_LOCAL_PREFERENCES:(OPEN|NAME_ADD|AGENT_CANCEL_OPEN|AGENT_CANCEL|AGENT_CANCEL_READBACK|AGENT_OPEN|AGENT_SELECT|AGENT_DRAFT_READBACK|LANGUAGE_OPEN|LANGUAGE_SELECT|LANGUAGE_DRAFT_READBACK|DRAFT_NOT_SAVED|DRAFT_REOPEN|SAVE_OPEN|SAVE_CONFIRM|SAVED_READBACK|COLD_REOPEN):(BEGIN|PASS|HOLD_(FIELD|VALUE|FOREIGN_OVERLAY|IDENTITY|ACTIONABLE|TARGET_48DP|DIALOG_TITLE|DIALOG_PRESENT|LABEL|CURRENT_OPTION|OPTION_IDENTITY|PREFERENCES_CONFIRMATION|OWNER|CHANGED|CONTRACT|SETTINGS_SCOPE|SETTINGS_SCROLL_SCOPE))$' "$base/prefs.log" | tail -34 || true
  grep -E '^PRODUCT_UI_(STAGE:(PREFLIGHT|LAUNCH|INITIAL_CAPTURE|UNCONSENTED_START|SETTINGS_AGENT|SETTINGS_LANGUAGE|PREFERENCE_SAVE|REOPEN|FINAL|CLEANUP):(BEGIN|PASS|HOLD)|FIELD:AGENT_NAME:(TAP|FOCUS|INPUT|READBACK|IME_DISMISS):(BEGIN|PASS|HOLD)|SCOPE:LOCAL_PREFERENCES_ONLY_PASS)$' "$base/prefs.log" | tail -40 || true
  [[ "${pref_status[*]}" == "0 0" ]] || { echo "PRODUCT_UI_CHILD:HOLD_NO_MIC_SMOKE";exit 1; }
  "$python" "$lane/observed_receipt.py" "$base/prefs.log" --local-preferences-only || { echo "PRODUCT_UI_CHILD:HOLD_MISSING_RECEIPT";exit 1; }
  setup_step FINISH_STOP adb_local shell am force-stop "$pkg"
  setup_step SHELL_UID guest_shell_identity
  echo "PRODUCT_UI_CHILD:LOCAL_PREFERENCES_ONLY_PASS"
  exit 0
fi
# Separate verified no-permission, self-targeted instrumentation package,
# only inside this fresh disposable isolated emulator. Never product APK.
guest_shell_identity || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_IDENTITY";exit 1; }
observer_prior=$(read_receipt adb_local shell pm list packages "$observer") || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_PREEXISTING";exit 1; }
[[ -z "$observer_prior" ]] || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_PREEXISTING";exit 1; }
observer_touched=1
observer_receipt=$(read_receipt adb_local install -t --no-incremental "$base/apk/observer-debug.apk") || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_INSTALL";exit 1; }
[[ "$observer_receipt" == "Performing Streamed Install"$'\n'"Success" || "$observer_receipt" == Success ]] || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_INSTALL";exit 1; }
observer_path=$(read_receipt adb_local shell pm path "$observer") || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_PACKAGE";exit 1; }
[[ "$observer_path" =~ ^package:/data/app/[A-Za-z0-9_./=~-]+/base\.apk$ ]] || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_PACKAGE";exit 1; }
observer_sha=$(sha256sum "$base/apk/observer-debug.apk");observer_sha=${observer_sha%% *}
observer_remote=$(read_receipt adb_local shell sha256sum "${observer_path#package:}") || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_PACKAGE";exit 1; }
[[ "${observer_remote%% *}" == "$observer_sha" ]] || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_PACKAGE";exit 1; }
observer_target=$(read_receipt adb_local shell pm list instrumentation "$observer") || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_TARGET";exit 1; }
[[ "$observer_target" == "instrumentation:$observer/.PlaybackSnapshot (target=$observer)" || "$observer_target" == "instrumentation:$observer/$observer.PlaybackSnapshot (target=$observer)" ]] || { echo "PRODUCT_UI_CHILD:HOLD_OBSERVER_TARGET";exit 1; }
echo "PRODUCT_UI_CHILD:OBSERVER_INSTALLED"
echo "PRODUCT_UI_CHILD:SMOKE"
journey=--observe-history;receipt_mode=();scope_marker=PRODUCT_UI_CHILD:OBSERVED_HISTORY_MEDIA_PASS
if [[ "$mode" == media-only ]];then journey=--observe-media-only;receipt_mode=(--media-only);scope_marker=PRODUCT_UI_CHILD:OBSERVED_MEDIA_ONLY_PASS;fi
set +e
timeout -k 5 420 "$python" "$repo/android/tests/product_settings_smoke.py" --serial emulator-5554 --fresh-disposable-emulator --apk "$base/apk/product-debug.apk" --aapt2 "$aapt2" --profile phone "$journey" --synthetic-media-fixture "$base/media-fixture" --emulator-pid "$epid" --netns "$ns" 2>&1 | "$python" "$lane/bounded_log.py" "$base/smoke.log" 1048576
smoke_status=("${PIPESTATUS[@]}")
set -e
# Publish only fixed bounded stage and usability markers, including timeout.
grep -E '^PRODUCT_UI_(POPUP_HOLD:(AGENT_SELECT|LANGUAGE_SELECT):(WINDOW_UNKNOWN|WINDOW_FOREIGN|OWNER_MISMATCH|PERMISSION_OVERLAY|ROW_AMBIGUOUS|ROW_NOT_VISIBLE|ROW_CHANGED|READBACK_UNCONFIRMED|TIMEOUT)|FIELD_HOLD:(AGENT_NAME|SERVER_ORIGIN|SERVER_TOKEN):(TARGET_48DP|TARGET_SCROLL_REGION|TARGET_INTERIOR_UNDERSIZED|TARGET_CLIPPED|DUMP_UNAVAILABLE|PERMISSION_OVERLAY|WINDOW_UNKNOWN|WINDOW_FOREIGN|IME_UNKNOWN|IME_RELATION|FIELD_AMBIGUOUS|FIELD_WRONG_FOCUS|FIELD_NOT_PROTECTED|FIELD_EXISTING_VALUE|FIELD_NO_VISIBLE|FIELD_NOT_FOCUSED|FIELD_UNCONFIRMED_VALUE|FOCUS_TIMEOUT|IME_NOT_HIDDEN)|FIELD:(AGENT_NAME|SERVER_ORIGIN|SERVER_TOKEN):(TAP|FOCUS|INPUT|READBACK|IME_DISMISS):(BEGIN|PASS|HOLD)|SETTINGS:(OPEN|AGENT_UNCONNECTED|AGENT_ADD|AGENT_SPINNER|AGENT_SELECT|LANGUAGE_SPINNER|LANGUAGE_SELECT|LANGUAGE_DISCLAIMER|PREFERENCE_SAVE|PREFERENCE_CONFIRM|PREFERENCE_READBACK|REOPEN_READBACK|SERVER_OPEN|SERVER_SAVE|SERVER_CONFIRM|SERVER_READBACK):(BEGIN|PASS|HOLD)|SCOPE:(HISTORY_NOT_TESTED|SETTINGS_ONLY_PASS|OBSERVED_HISTORY_MEDIA_PASS|OBSERVED_MEDIA_ONLY_PASS)|OBSERVED:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):PASS|OBSERVED_HOLD:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):(INSETS_BOUNDED|INSETS_DISPLAY|INSETS_SCREEN|INSETS_SCREEN_MISSING_OR_DUPLICATE|INSETS_SCREEN_FORMAT|INSETS_CONTROLLER|INSETS_STATE_HEADER|INSETS_STATE_END|INSETS_SOURCE_ROW|INSETS_FORMAT|INSETS_FRAME|INSETS_CONFLICT|INSETS_BARS_MISSING|INSETS_NONEDGE|INSETS_SAFE|SCREENSHOT_BOUND|SCREENSHOT_FORMAT|SCREENSHOT_CRC|STAGE|WINDOW|TARGET|TARGET_AMBIGUOUS|TARGET_CHANGED|TARGET_OCCLUDED|TARGET_48DP|SEEK_MISSING|SEEK_DISABLED|SEEK_NOT_VISIBLE|SEEK_IDENTITY|SEEK_GEOMETRY|POSTCONDITION_ALREADY_TRUE|WINDOW_AFTER|SCREEN_UNCHANGED|POSTCONDITION_TIMEOUT|PERMISSION_OVERLAY)|HISTORY:(OPEN|READY|PAGE_ONE|NOTE_ONE|NEXT_PAGE|NOTE_TWELVE|PREVIOUS_PAGE|REFRESH|TRANSCRIPT|AGENT_DISABLED|BACK_TAP|BACK_LIST|REOPEN_TAP|REOPEN_READY|LIST_RETURN|DETAIL_ANCHOR|DETAIL_TITLE|DETAIL_STATUS):(BEGIN|PASS|HOLD)|PREFLIGHT:(APK|HOST_BOUNDARY|PACKAGE_PATH|PACKAGE_SHA|LAUNCHER|FRESHNESS|PERMISSIONS|VIEWPORT):(BEGIN|PASS|HOLD)|PERMISSION_HOLD:PERMISSION_(EVIDENCE_FORMAT|RECORD_INVALID|NOTIFY_INVALID|RECORD_AMBIGUOUS|NOTIFY_AMBIGUOUS|RECORD_UNEXPECTED_GRANTED|NOTIFY_UNEXPECTED_GRANTED|BOTH_MISSING|RECORD_MISSING|NOTIFY_MISSING|READ_UNAVAILABLE)|STAGE:(PREFLIGHT|LAUNCH|INITIAL_CAPTURE|UNCONSENTED_START|HISTORY_EMPTY|FIXTURE|HISTORY_DETAIL|SETTINGS_AGENT|SETTINGS_LANGUAGE|PREFERENCE_SAVE|REOPEN|SERVER_ORIGIN|SERVER_TOKEN|SERVER_SAVE|FINAL|CLEANUP):(BEGIN|PASS|HOLD)|MEDIA_STEP:(IMPORT|DIRECTORY|MANIFEST|MANIFEST_SCOPE|EXACT_FILES|LOCAL_BYTES|SHELL_V2|CREATE_DIR|COPY_AUDIO|COPY_PHOTO6|COPY_PHOTO8|COPY_MANIFEST|READ_AUDIO|READ_PHOTO6|READ_PHOTO8|READ_MANIFEST|LIST_REFRESH|MEDIA_RANGE|PLAY_PROGRESS|PAUSED_STABLE|PHOTO6_PROOF|PHOTO8_PROOF|PHOTO6_RETURN|PHOTO8_RETURN):(BEGIN|PASS)|MEDIA_STEP_HOLD:(IMPORT|DIRECTORY|MANIFEST|MANIFEST_SCOPE|EXACT_FILES|LOCAL_BYTES|SHELL_V2|CREATE_DIR|COPY_AUDIO|COPY_PHOTO6|COPY_PHOTO8|COPY_MANIFEST|READ_AUDIO|READ_PHOTO6|READ_PHOTO8|READ_MANIFEST|LIST_REFRESH|MEDIA_RANGE|PLAY_PROGRESS|PAUSED_STABLE|PHOTO6_PROOF|PHOTO8_PROOF|PHOTO6_RETURN|PHOTO8_RETURN):(PREDICATE|COMMAND|READ|PARSE|IMPORT|CONTRACT|SHELL_V2_UNAVAILABLE|PATH_SCOPE|WRITE_RECEIPT|READ_STDERR|SIZE_FORMAT|SIZE_MISMATCH|HASH_FORMAT|HASH_MISMATCH|BYTE_MISMATCH)|OBSERVED_PHASE_HOLD:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):(REVEAL|OBSERVATION):(PREDICATE|COMMAND|READ|PARSE|IMPORT|CONTRACT|SHELL_V2_UNAVAILABLE|PATH_SCOPE|WRITE_RECEIPT|READ_STDERR|SIZE_FORMAT|SIZE_MISMATCH|HASH_FORMAT|HASH_MISMATCH|BYTE_MISMATCH)|OBSERVED_ACTION:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):TAP_SENT|OBSERVED_CHECKPOINT_HOLD:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):(REVEAL|BEFORE_BOUNDARY|BEFORE_WINDOW|BEFORE_INSETS|BEFORE_TREE|BEFORE_STATE|BEFORE_TARGET|BEFORE_SCREENSHOT|TAP|AFTER_DEADLINE|AFTER_WINDOW|AFTER_TREE|AFTER_STATE|AFTER_SCREENSHOT|AFTER_INSETS|AFTER_BOUNDARY|AFTER_WAIT):(NONE|OWN_BEFORE|INSTRUMENT|OWN_FAILURE|RETRY_WAIT|OWN_AFTER):(UNBOUND|NAME|TYPE|ATTRIBUTE|KEY|INDEX|STOP|ASSERTION|SNAPSHOT|OBSERVED|RUNTIME|OTHER)|OBSERVED_COMMAND_HOLD:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):(BEFORE|TAP|AFTER):(WINDOW|INSETS|DUMP|TREE_READ|TREE_CLEAN|TAP|SCREENSHOT|OTHER):(TIMEOUT|EXIT|READ)|PHOTO_CLOSE_DIAG:(PHOTO6_CLOSE|PHOTO8_CLOSE):(READY|ID_MISSING|ID_AMBIGUOUS|CLASS|LABEL_CASE|LABEL_OTHER|HIDDEN|DISABLED|NOT_CLICKABLE|BOUNDS|UNDERSIZED|OCCLUDED|OVERLAY)|PHOTO_RETURN_DIAG:(PHOTO6_CLOSE|PHOTO8_CLOSE):(MODAL_PRESENT|OVERLAY|WRONG_HEADING|AMBIGUOUS|ROW_VISIBLE|HEADER_BACK_VISIBLE|DETAIL_NOT_VISIBLE)|PLAYBACK_READY_HOLD:(MEDIA_PLAY|MEDIA_PAUSE):(PLAYBACK_TARGET_MISSING|PLAYBACK_TARGET_DISABLED|PLAYBACK_TARGET_IDENTITY|PLAYBACK_TARGET_GEOMETRY)|PLAYBACK_SNAPSHOT:(MEDIA_PLAY|MEDIA_PAUSE|PROGRESS):PASS|PLAYBACK_SNAPSHOT_RETRY:(MEDIA_PLAY|MEDIA_PAUSE|PROGRESS):(BEFORE|AFTER):(SNAPSHOT_HELPER_ROOT_NOT_READY|SNAPSHOT_HELPER_NODES_MISSING)|PLAYBACK_SNAPSHOT_HOLD:(MEDIA_PLAY|MEDIA_PAUSE|PROGRESS):(BEFORE|TAP|AFTER):(SNAPSHOT_OUTPUT_BOUND|SNAPSHOT_OUTPUT_ENCODING|SNAPSHOT_CODE_COUNT|SNAPSHOT_RESULT_COUNT|SNAPSHOT_HELPER_UNKNOWN|SNAPSHOT_EXIT_CODE|SNAPSHOT_BASE64|SNAPSHOT_STDERR|SNAPSHOT_WINDOW|SNAPSHOT_HELPER_ROOT_NOT_READY|SNAPSHOT_HELPER_ROOT_SCOPE|SNAPSHOT_HELPER_NODES_MISSING|SNAPSHOT_HELPER_TRAVERSAL|SNAPSHOT_HELPER_CONNECT|SNAPSHOT_HELPER_FAILURE|SNAPSHOT_SCHEMA|SNAPSHOT_SCOPE|SNAPSHOT_GEOMETRY|SNAPSHOT_VALUE|SNAPSHOT_MISSING|SNAPSHOT_TIMEOUT|SNAPSHOT_COMMAND|SNAPSHOT_READ)|MEDIA_PROOF:(PLAY_PROGRESS|PAUSED_STABLE|SEEK_POSITION|EXIF6|EXIF8)|USABILITY:EDITABLE_TARGET_LT48DP:(AGENT_NAME|SERVER_ORIGIN|SERVER_TOKEN))$' "$base/smoke.log" | tail -100 || true
if [[ "${smoke_status[*]}" == "0 0" ]]; then
  [[ $(grep -c '^OFFLINE verified:' "$base/smoke.log") == 6 ]] || { echo "PRODUCT_UI_CHILD:HOLD_ISOLATION_RECEIPT";exit 1; }
  "$python" "$lane/observed_receipt.py" "$base/smoke.log" "${receipt_mode[@]}" || { echo "PRODUCT_UI_CHILD:HOLD_SMOKE_RECEIPT";exit 1; }
  if grep -Eq '^OFFLINE verified: .* GUEST_TOPOLOGY_UNAVAILABLE (RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)$' "$base/smoke.log"; then echo "PRODUCT_UI_CHILD:GUEST_TOPOLOGY_UNAVAILABLE";fi
  for radio in RADIO_UNAVAILABLE RADIO_OTHER; do
    if grep -Eq "^OFFLINE verified: .* (GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE) $radio$" "$base/smoke.log"; then echo "PRODUCT_UI_CHILD:$radio";fi
  done
  setup_step FINISH_STOP adb_local shell am force-stop "$pkg"
  setup_step SHELL_UID guest_shell_identity
  echo "$scope_marker"
else grep -E '^HOST_BOUNDARY_HOLD:(IDENTITY|NAMESPACE|PRIVILEGE|EXECUTABLE|ARGV|MEDIA|ENVIRONMENT|ENV_FORMAT|ENV_PATHS|ENV_AUDIO|ENV_OVERRIDE|ENV_LIBRARY|ENV_ENGINE|ADB_OVERRIDE|HOST_NETWORK)$' "$base/smoke.log" | tail -2 || true; echo "PRODUCT_UI_CHILD:HOLD_SMOKE";exit 1;fi
