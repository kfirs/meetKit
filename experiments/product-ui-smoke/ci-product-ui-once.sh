#!/usr/bin/env bash
# Inert until an exact, separately authorized one-shot workflow invokes it.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
repo="$PWD"; lane="$repo/experiments/product-ui-smoke"
mode=${1:-history-media}
[[ $# -le 1 && ( "$mode" == history-media || "$mode" == media-only || "$mode" == insets-diagnostic-only || "$mode" == settings-export || "$mode" == local-export-only ) ]] || { echo "PRODUCT_UI:HOLD_MODE"; exit 1; }
expected_ref=refs/heads/codex/meetkit-wave2-3-adapters
if [[ "$mode" == settings-export ]];then expected_ref=refs/heads/codex/meetkit-settings-export-v5-qualification;fi
if [[ "$mode" == local-export-only ]];then expected_ref=refs/heads/codex/meetkit-local-export-v5-qualification;fi
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 && "${GITHUB_REPOSITORY:-}" == kfirs/meetKit && "${GITHUB_REF:-}" == "$expected_ref" && "${GITHUB_EVENT_NAME:-}" == push ]] || { echo "PRODUCT_UI:HOLD_CONTEXT"; exit 1; }
[[ "${MEETKIT_APPROVED_PARENT:-}" =~ ^[0-9a-f]{40}$ && "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ && "$(git rev-parse HEAD)" == "$GITHUB_SHA" && "$(git show -s --format=%P HEAD)" == "$MEETKIT_APPROVED_PARENT" ]] || { echo "PRODUCT_UI:HOLD_REVISION"; exit 1; }
if [[ "$mode" == settings-export ]];then [[ "$MEETKIT_APPROVED_PARENT" == 7f7ebf03ab52b85793911acd12ece3414c829c9c ]] || { echo "PRODUCT_UI:HOLD_REVISION";exit 1; };fi
if [[ "$mode" == local-export-only ]];then [[ "$MEETKIT_APPROVED_PARENT" == 53d6921a57e48c47b88b1db25c83e919e0e2e494 ]] || { echo "PRODUCT_UI:HOLD_REVISION";exit 1; };fi
python - "${GITHUB_EVENT_PATH:?}" "$MEETKIT_APPROVED_PARENT" "$GITHUB_SHA" <<'PY' >/dev/null
import json,sys
e=json.load(open(sys.argv[1]));assert e.get("before")==sys.argv[2] and e.get("after")==sys.argv[3] and not e.get("forced") and not e.get("deleted")
PY
[[ -c /dev/kvm && ! -e /dev/snd ]] || { echo "PRODUCT_UI:HOLD_HARDWARE"; exit 1; }
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
  sudo setfacl -m "u:$(id -un):rw" /dev/kvm
fi
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo "PRODUCT_UI:HOLD_KVM";exit 1; }
base=$(mktemp -d "${RUNNER_TEMP:?}/meetmekit-product-ui.XXXXXX")
ns="meetmekit-ui-${base##*.}"; ns_created=0;qualified=0;diagnostic_complete=0;digest=""
export HOME="$base/home" ANDROID_USER_HOME="$base/home" ANDROID_HOME="$base/sdk" ANDROID_SDK_ROOT="$base/sdk" ANDROID_AVD_HOME="$base/avd"
mkdir -p "$HOME" "$ANDROID_AVD_HOME" "$base/tools" "$ANDROID_HOME/system-images/android-35/default"
cleanup(){
  local rc=$? failed=0 pids
  trap - EXIT; set +e
  if ((ns_created)); then
    pids=$(timeout -k 2 5 sudo ip netns pids "$ns") || failed=1
    if [[ -n "$pids" ]]; then
      if [[ "$pids" =~ ^[0-9[:space:]]+$ ]]; then
        # Only processes in the newly created, private network namespace.
        timeout -k 2 5 sudo kill -TERM $pids >/dev/null 2>&1 || true
        sleep 2
        pids=$(timeout -k 2 5 sudo ip netns pids "$ns") || failed=1
        if [[ -n "$pids" && "$pids" =~ ^[0-9[:space:]]+$ ]]; then timeout -k 2 5 sudo kill -KILL $pids >/dev/null 2>&1 || true; sleep 2; fi
      else failed=1;fi
    fi
    pids=$(timeout -k 2 5 sudo ip netns pids "$ns") || failed=1
    [[ -z "$pids" ]] || failed=1
    if ((failed==0)); then timeout -k 2 5 sudo ip netns del "$ns" >/dev/null 2>&1 || failed=1;fi
  fi
  if ((failed==0)); then timeout -k 2 10 rm -rf -- "$base" || failed=1;fi
  if ((failed));then echo "PRODUCT_UI:HOLD_TEARDOWN";exit 1;fi
  echo "PRODUCT_UI:TEARDOWN_COMPLETE"
  if ((rc==0 && diagnostic_complete==1)); then
    echo "PRODUCT_UI:INSETS_DIAGNOSTIC_ONLY_COMPLETE"
    printf 'MeetMeKit synthetic empty-guest insets diagnostic captured; not UI, media, recording or device qualification. Source %s.\n' "$GITHUB_SHA" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  elif ((rc==0 && qualified==1)) && [[ "$mode" == local-export-only ]]; then
    echo "PRODUCT_UI:PHONE_LOCAL_EXPORT_ONLY_NO_MIC_PASS"
    printf 'MeetMeKit synthetic local ZIP export ONLY; local preferences, recording, actual camera, agent connection and physical device not exercised. Source %s; ephemeral APK SHA256 %s.\n' "$GITHUB_SHA" "$digest" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  elif ((rc==0 && qualified==1)) && [[ "$mode" == settings-export ]]; then
    echo "PRODUCT_UI:PHONE_LOCAL_SETTINGS_EXPORT_NO_MIC_PASS"
    printf 'MeetMeKit synthetic local preferences and local ZIP export phone smoke PASS; not recording, real camera, actual agent connection or physical device qualification. Source %s; ephemeral APK SHA256 %s.\n' "$GITHUB_SHA" "$digest" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  elif ((rc==0 && qualified==1)) && [[ "$mode" == media-only ]]; then
    echo "PRODUCT_UI:PHONE_OBSERVED_MEDIA_ONLY_NO_MIC_PASS"
    printf 'MeetMeKit synthetic local-media-only playback/EXIF phone smoke PASS; prior notes-history paging and reopen not re-exercised. No microphone, real camera, agent, or physical device qualification; source %s; ephemeral APK SHA256 %s.\n' "$GITHUB_SHA" "$digest" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  elif ((rc==0 && qualified==1)); then
    echo "PRODUCT_UI:PHONE_OBSERVED_HISTORY_MEDIA_NO_MIC_PASS"
    printf 'MeetMeKit observed local-history and synthetic playback/EXIF photo no-mic phone smoke PASS; agent configuration, microphone, real camera and physical device not tested; source %s; ephemeral test APK SHA256 %s. No recording/camera/agent or physical device qualification.\n' "$GITHUB_SHA" "$digest" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  fi
  exit "$rc"
}
trap cleanup EXIT
download(){
  local url=$1 out=$2 checksum=$3
  curl --silent --show-error --fail --location --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 20 --max-time 280 "$url" -o "$out"
  printf '%s  %s\n' "$checksum" "$out" | sha1sum -c --status
}
# Exact official fixed SHA1 pins reused from checked-in recorder lab.
download https://dl.google.com/android/repository/platform-35_r02.zip "$base/tools/platform.zip" 0bb560a90a7a2cbd0dd8348224d518b638fe7949 & p1=$!
download https://dl.google.com/android/repository/build-tools_r35_linux.zip "$base/tools/buildtools.zip" 2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc & p2=$!
download https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.39.0/ecj-3.39.0.jar "$base/tools/ecj.jar" da787c5669578ffd5324bf29c18b361904a5a1bb & p3=$!
download https://dl.google.com/android/repository/emulator-linux_x64-17302827.zip "$base/emulator.zip" 353722f5ea175d007df3dab42df06b362f51bead & p4=$!
download https://dl.google.com/android/repository/platform-tools_r37.0.4-linux.zip "$base/platform-tools.zip" ea47cb02c83c6194957d618fe62c3d68bccd7f38 & p5=$!
download https://dl.google.com/android/repository/sys-img/android/x86_64-35_r02.zip "$base/image.zip" 2d857d170c0d1b827149565da34b3383e5306f7f & p6=$!
ok=1; for p in "$p1" "$p2" "$p3" "$p4" "$p5" "$p6"; do wait "$p" >/dev/null 2>&1 || ok=0; done
((ok)) || { echo "PRODUCT_UI:HOLD_SDK";exit 1; }
echo "PRODUCT_UI:SDK_PINNED"
unzip -q "$base/emulator.zip" -d "$ANDROID_HOME"
unzip -q "$base/platform-tools.zip" -d "$ANDROID_HOME"
unzip -q "$base/image.zip" -d "$ANDROID_HOME/system-images/android-35/default"
unzip -q "$base/tools/buildtools.zip" -d "$base/bt"
unzip -q "$base/tools/platform.zip" -d "$base/platform"
bt="$base/bt/android-15"
set +e
bash "$lane/build-product-package.sh" "$repo" "$base" 2>&1 | python "$lane/bounded_log.py" "$base/build.log" 1048576
build_status=("${PIPESTATUS[@]}")
set -e
[[ "${build_status[*]}" == "0 0" ]] || { echo "PRODUCT_UI:HOLD_BUILD_OR_PACKAGE";exit 1; }
digest=$(sha256sum "$base/apk/product-debug.apk"|cut -d' ' -f1)
printf 'PRODUCT_UI:PACKAGE_PASS SHA256=%s\n' "$digest"
# Prepare exact synthetic local media before private network namespace; no real audio or photo input.
fixture_python=/usr/bin/python3
if [[ "$mode" == history-media || "$mode" == media-only || "$mode" == settings-export || "$mode" == local-export-only ]]; then
if [[ "$mode" != settings-export && "$mode" != local-export-only ]];then
set +e
bash "$lane/observer/build.sh" "$repo" "$base" 2>&1 | python "$lane/bounded_log.py" "$base/observer-build.log" 1048576
observer_status=("${PIPESTATUS[@]}")
set -e
[[ "${observer_status[*]}" == "0 0" ]] && grep -qx 'OBSERVER_PACKAGE:PASS' "$base/observer-build.log" || { echo "PRODUCT_UI:HOLD_OBSERVER_BUILD";exit 1; }
echo "PRODUCT_UI:OBSERVER_PACKAGE_PASS"
fi
source "$lane/pillow_preflight.sh"
source "$repo/experiments/product-capture-smoke/decoder_preflight.sh"
original_path=$PATH;export PATH="/usr/bin:/bin:$PATH"
decoder_setup_host "$base/decoder-ubuntu.sources" || { echo "PRODUCT_UI:HOLD_MEDIA_DECODER";exit 1; }
pillow_setup_host "$base/pillow-ubuntu.sources" || exit 1
"$fixture_python" -I "$repo/android/tests/local_media_fixture.py" "$base/media-fixture" >/dev/null 2>&1 || { echo "PRODUCT_UI:HOLD_MEDIA_FIXTURE";exit 1; }
export PATH="$original_path"
fi
# New private Linux network namespace without external interfaces or veth.
# ADB and emulator share its loopback; runner network remains separate.
timeout -k 2 5 sudo ip netns add "$ns" >/dev/null 2>&1 || { echo "PRODUCT_UI:HOLD_NAMESPACE";exit 1; }
ns_created=1
timeout -k 2 5 sudo ip netns exec "$ns" ip link set lo up >/dev/null 2>&1
host_links=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o link show)
[[ $(printf '%s\n' "$host_links"|wc -l) == 1 && "$host_links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "PRODUCT_UI:HOLD_HOST_NETWORK";exit 1; }
host4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 route show table all)
host6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 route show table all)
hostaddr4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 address show)
hostaddr6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 address show)
PYTHONPATH="$repo/android/tests" python - "$host_links" "$hostaddr4" "$hostaddr6" "$host4" "$host6" <<'PYNET' >/dev/null
import sys
from product_settings_smoke import verify_isolated_network
verify_isolated_network(*sys.argv[1:])
PYNET
echo "PRODUCT_UI:HOST_LOOPBACK_ONLY"
# Drop sudo privileges and all runner secrets before entering child. Only local
# tool paths and synthetic APK supplied. Never emit raw runner/ADB/UI logs.
set +e
timeout -k 10 780 sudo ip netns exec "$ns" runuser -u "$(id -un)" -- env -i HOME="$HOME" ANDROID_HOME="$ANDROID_HOME" ANDROID_SDK_ROOT="$ANDROID_HOME" ANDROID_USER_HOME="$HOME" ANDROID_AVD_HOME="$ANDROID_AVD_HOME" PATH="$ANDROID_HOME/platform-tools:/usr/local/bin:/usr/bin:/bin" QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetmekit-ui-audio bash "$lane/run-in-namespace.sh" "$repo" "$base" "$bt/aapt2" "$fixture_python" "$ns" "$mode" 2>&1 | python "$lane/bounded_log.py" "$base/child.log" 1048576
child_status=("${PIPESTATUS[@]}")
set -e
if [[ "$mode" == insets-diagnostic-only ]];then
  [[ "${child_status[*]}" == "0 0" ]] || { echo "PRODUCT_UI:HOLD_INSETS_DIAGNOSTIC";exit 1; }
  "$fixture_python" "$lane/insets_diagnostic_receipt.py" "$base/child.log" --child || { echo "PRODUCT_UI:HOLD_INSETS_DIAGNOSTIC_RECEIPT";exit 1; }
  diagnostic_complete=1
  exit 0
fi
grep -E '^PRODUCT_UI_(POPUP_HOLD:(AGENT_SELECT|LANGUAGE_SELECT):(WINDOW_UNKNOWN|WINDOW_FOREIGN|OWNER_MISMATCH|PERMISSION_OVERLAY|ROW_AMBIGUOUS|ROW_NOT_VISIBLE|ROW_CHANGED|READBACK_UNCONFIRMED|TIMEOUT)|FIELD_HOLD:(AGENT_NAME|SERVER_ORIGIN|SERVER_TOKEN):(TARGET_48DP|TARGET_SCROLL_REGION|TARGET_INTERIOR_UNDERSIZED|TARGET_CLIPPED|DUMP_UNAVAILABLE|PERMISSION_OVERLAY|WINDOW_UNKNOWN|WINDOW_FOREIGN|IME_UNKNOWN|IME_RELATION|FIELD_AMBIGUOUS|FIELD_WRONG_FOCUS|FIELD_NOT_PROTECTED|FIELD_EXISTING_VALUE|FIELD_NO_VISIBLE|FIELD_NOT_FOCUSED|FIELD_UNCONFIRMED_VALUE|FOCUS_TIMEOUT|IME_NOT_HIDDEN)|FIELD:(AGENT_NAME|SERVER_ORIGIN|SERVER_TOKEN):(TAP|FOCUS|INPUT|READBACK|IME_DISMISS):(BEGIN|PASS|HOLD)|SETTINGS:(OPEN|AGENT_UNCONNECTED|AGENT_ADD|AGENT_SPINNER|AGENT_SELECT|LANGUAGE_SPINNER|LANGUAGE_SELECT|LANGUAGE_DISCLAIMER|PREFERENCE_SAVE|PREFERENCE_CONFIRM|PREFERENCE_READBACK|REOPEN_READBACK|SERVER_OPEN|SERVER_SAVE|SERVER_CONFIRM|SERVER_READBACK):(BEGIN|PASS|HOLD)|SCOPE:(HISTORY_NOT_TESTED|SETTINGS_ONLY_PASS|OBSERVED_HISTORY_MEDIA_PASS|OBSERVED_MEDIA_ONLY_PASS)|OBSERVED:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):PASS|OBSERVED_HOLD:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):(INSETS_BOUNDED|INSETS_DISPLAY|INSETS_SCREEN|INSETS_SCREEN_MISSING_OR_DUPLICATE|INSETS_SCREEN_FORMAT|INSETS_CONTROLLER|INSETS_STATE_HEADER|INSETS_STATE_END|INSETS_SOURCE_ROW|INSETS_FORMAT|INSETS_FRAME|INSETS_CONFLICT|INSETS_BARS_MISSING|INSETS_NONEDGE|INSETS_SAFE|SCREENSHOT_BOUND|SCREENSHOT_FORMAT|SCREENSHOT_CRC|STAGE|WINDOW|TARGET|TARGET_AMBIGUOUS|TARGET_CHANGED|TARGET_OCCLUDED|TARGET_48DP|SEEK_MISSING|SEEK_DISABLED|SEEK_NOT_VISIBLE|SEEK_IDENTITY|SEEK_GEOMETRY|POSTCONDITION_ALREADY_TRUE|WINDOW_AFTER|SCREEN_UNCHANGED|POSTCONDITION_TIMEOUT|PERMISSION_OVERLAY)|HISTORY:(OPEN|READY|PAGE_ONE|NOTE_ONE|NEXT_PAGE|NOTE_TWELVE|PREVIOUS_PAGE|REFRESH|TRANSCRIPT|AGENT_DISABLED|BACK_TAP|BACK_LIST|REOPEN_TAP|REOPEN_READY|LIST_RETURN|DETAIL_ANCHOR|DETAIL_TITLE|DETAIL_STATUS):(BEGIN|PASS|HOLD)|PREFLIGHT:(APK|HOST_BOUNDARY|PACKAGE_PATH|PACKAGE_SHA|LAUNCHER|FRESHNESS|PERMISSIONS|VIEWPORT):(BEGIN|PASS|HOLD)|PERMISSION_HOLD:PERMISSION_(EVIDENCE_FORMAT|RECORD_INVALID|NOTIFY_INVALID|RECORD_AMBIGUOUS|NOTIFY_AMBIGUOUS|RECORD_UNEXPECTED_GRANTED|NOTIFY_UNEXPECTED_GRANTED|BOTH_MISSING|RECORD_MISSING|NOTIFY_MISSING|READ_UNAVAILABLE)|STAGE:(PREFLIGHT|LAUNCH|INITIAL_CAPTURE|UNCONSENTED_START|HISTORY_EMPTY|FIXTURE|HISTORY_DETAIL|SETTINGS_AGENT|SETTINGS_LANGUAGE|PREFERENCE_SAVE|REOPEN|SERVER_ORIGIN|SERVER_TOKEN|SERVER_SAVE|FINAL|CLEANUP):(BEGIN|PASS|HOLD)|MEDIA_STEP:(IMPORT|DIRECTORY|MANIFEST|MANIFEST_SCOPE|EXACT_FILES|LOCAL_BYTES|SHELL_V2|CREATE_DIR|COPY_AUDIO|COPY_PHOTO6|COPY_PHOTO8|COPY_MANIFEST|READ_AUDIO|READ_PHOTO6|READ_PHOTO8|READ_MANIFEST|LIST_REFRESH|MEDIA_RANGE|PLAY_PROGRESS|PAUSED_STABLE|PHOTO6_PROOF|PHOTO8_PROOF|PHOTO6_RETURN|PHOTO8_RETURN):(BEGIN|PASS)|MEDIA_STEP_HOLD:(IMPORT|DIRECTORY|MANIFEST|MANIFEST_SCOPE|EXACT_FILES|LOCAL_BYTES|SHELL_V2|CREATE_DIR|COPY_AUDIO|COPY_PHOTO6|COPY_PHOTO8|COPY_MANIFEST|READ_AUDIO|READ_PHOTO6|READ_PHOTO8|READ_MANIFEST|LIST_REFRESH|MEDIA_RANGE|PLAY_PROGRESS|PAUSED_STABLE|PHOTO6_PROOF|PHOTO8_PROOF|PHOTO6_RETURN|PHOTO8_RETURN):(PREDICATE|COMMAND|READ|PARSE|IMPORT|CONTRACT|SHELL_V2_UNAVAILABLE|PATH_SCOPE|WRITE_RECEIPT|READ_STDERR|SIZE_FORMAT|SIZE_MISMATCH|HASH_FORMAT|HASH_MISMATCH|BYTE_MISMATCH)|OBSERVED_PHASE_HOLD:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):(REVEAL|OBSERVATION):(PREDICATE|COMMAND|READ|PARSE|IMPORT|CONTRACT|SHELL_V2_UNAVAILABLE|PATH_SCOPE|WRITE_RECEIPT|READ_STDERR|SIZE_FORMAT|SIZE_MISMATCH|HASH_FORMAT|HASH_MISMATCH|BYTE_MISMATCH)|OBSERVED_ACTION:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):TAP_SENT|OBSERVED_CHECKPOINT_HOLD:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):(REVEAL|BEFORE_BOUNDARY|BEFORE_WINDOW|BEFORE_INSETS|BEFORE_TREE|BEFORE_STATE|BEFORE_TARGET|BEFORE_SCREENSHOT|TAP|AFTER_DEADLINE|AFTER_WINDOW|AFTER_TREE|AFTER_STATE|AFTER_SCREENSHOT|AFTER_INSETS|AFTER_BOUNDARY|AFTER_WAIT):(NONE|OWN_BEFORE|INSTRUMENT|OWN_FAILURE|RETRY_WAIT|OWN_AFTER):(UNBOUND|NAME|TYPE|ATTRIBUTE|KEY|INDEX|STOP|ASSERTION|SNAPSHOT|OBSERVED|RUNTIME|OTHER)|OBSERVED_COMMAND_HOLD:(MEETINGS|OPEN|NEXT|PREVIOUS|BACK|REOPEN|MEDIA_LIST|MEDIA_OPEN|MEDIA_AUDIO|MEDIA_PLAY|MEDIA_PAUSE|MEDIA_SEEK|MEDIA_STOP|MEDIA_AUDIO_REOPEN|MEDIA_CLOSE|PHOTO6_OPEN|PHOTO6_CLOSE|PHOTO8_OPEN|PHOTO8_CLOSE|SETTINGS):(BEFORE|TAP|AFTER):(WINDOW|INSETS|DUMP|TREE_READ|TREE_CLEAN|TAP|SCREENSHOT|OTHER):(TIMEOUT|EXIT|READ)|PHOTO_CLOSE_DIAG:(PHOTO6_CLOSE|PHOTO8_CLOSE):(READY|ID_MISSING|ID_AMBIGUOUS|CLASS|LABEL_CASE|LABEL_OTHER|HIDDEN|DISABLED|NOT_CLICKABLE|BOUNDS|UNDERSIZED|OCCLUDED|OVERLAY)|PHOTO_RETURN_DIAG:(PHOTO6_CLOSE|PHOTO8_CLOSE):(MODAL_PRESENT|OVERLAY|WRONG_HEADING|AMBIGUOUS|ROW_VISIBLE|HEADER_BACK_VISIBLE|DETAIL_NOT_VISIBLE)|PLAYBACK_READY_HOLD:(MEDIA_PLAY|MEDIA_PAUSE):(PLAYBACK_TARGET_MISSING|PLAYBACK_TARGET_DISABLED|PLAYBACK_TARGET_IDENTITY|PLAYBACK_TARGET_GEOMETRY)|PLAYBACK_SNAPSHOT:(MEDIA_PLAY|MEDIA_PAUSE|PROGRESS):PASS|PLAYBACK_SNAPSHOT_RETRY:(MEDIA_PLAY|MEDIA_PAUSE|PROGRESS):(BEFORE|AFTER):(SNAPSHOT_HELPER_ROOT_NOT_READY|SNAPSHOT_HELPER_NODES_MISSING)|PLAYBACK_SNAPSHOT_HOLD:(MEDIA_PLAY|MEDIA_PAUSE|PROGRESS):(BEFORE|TAP|AFTER):(SNAPSHOT_OUTPUT_BOUND|SNAPSHOT_OUTPUT_ENCODING|SNAPSHOT_CODE_COUNT|SNAPSHOT_RESULT_COUNT|SNAPSHOT_HELPER_UNKNOWN|SNAPSHOT_EXIT_CODE|SNAPSHOT_BASE64|SNAPSHOT_STDERR|SNAPSHOT_WINDOW|SNAPSHOT_HELPER_ROOT_NOT_READY|SNAPSHOT_HELPER_ROOT_SCOPE|SNAPSHOT_HELPER_NODES_MISSING|SNAPSHOT_HELPER_TRAVERSAL|SNAPSHOT_HELPER_CONNECT|SNAPSHOT_HELPER_FAILURE|SNAPSHOT_SCHEMA|SNAPSHOT_SCOPE|SNAPSHOT_GEOMETRY|SNAPSHOT_VALUE|SNAPSHOT_MISSING|SNAPSHOT_TIMEOUT|SNAPSHOT_COMMAND|SNAPSHOT_READ)|MEDIA_PROOF:(PLAY_PROGRESS|PAUSED_STABLE|SEEK_POSITION|EXIF6|EXIF8)|USABILITY:EDITABLE_TARGET_LT48DP:(AGENT_NAME|SERVER_ORIGIN|SERVER_TOKEN))$' "$base/child.log" | tail -100 || true
grep -E '^PRODUCT_UI_SETTINGS_EXPORT:(SETTINGS_OPEN|AGENT_NAME_FOCUS|AGENT_NAME_READBACK|AGENT_ADD|AGENT_SELECT|LANGUAGE_SELECT|PREF_CONFIRM|PREF_READBACK|PREF_COLD_REOPEN|EXPORT_OPEN|EXPORT_CONFIRM_CANCEL|EXPORT_OPEN_AGAIN|PICKER_CANCEL|EXPORT_OPEN_FINAL|PICKER_LOCAL_SAVE|ZIP_VERIFIED|HISTORY_UNCHANGED):(BEGIN|PASS|HOLD)$' "$base/child.log" | tail -34 || true
grep -E '^PRODUCT_UI_LOCAL_EXPORT:(EXPORT_OPEN|EXPORT_CONFIRM_CANCEL|EXPORT_OPEN_AGAIN|PICKER_CANCEL|EXPORT_OPEN_FINAL|PICKER_LOCAL_SAVE|ZIP_VERIFIED|HISTORY_UNCHANGED):(BEGIN|PASS|HOLD)$' "$base/child.log" | tail -16 || true
grep -E '^PRODUCT_UI_EXPORT_DIALOG:(CANCEL|CHOOSE_CANCEL|CHOOSE_SAVE):(TOUCH|RETURN|ABSENCE|RESOLVER|PICKER|BACK|TARGET|SAVE_TOUCH):(BEGIN|PASS|HOLD_(PICKER_WINDOW_FORMAT|PICKER_ACTIVITY_FORMAT|PICKER_FOREIGN_COMPONENT|PICKER_COMPONENT_REJECTED|PICKER_STILL_PRODUCT|PICKER_TRANSITION|PICKER_COMPONENT_MISMATCH|PICKER_FOREIGN_OVERLAY|PICKER_SCOPE|PICKER_FILENAME|PICKER_TARGET|PICKER_PERMISSION|PICKER_LOCAL_ROOT|PICKER_SAVE|DIALOG_OWNER|DIALOG_TITLE|DIALOG_FOREIGN_OVERLAY|DIALOG_BUTTON_ID|DIALOG_BUTTON_LABEL|DIALOG_BUTTON_STATE|DIALOG_TARGET|DIALOG_CHANGED|DIALOG_RETURN|DIALOG_CONTRACT))$' "$base/child.log" | tail -30 || true
if [[ "${child_status[*]}" == "0 0" ]]; then
  expected_scope=PRODUCT_UI_CHILD:OBSERVED_HISTORY_MEDIA_PASS
  [[ "$mode" != media-only ]] || expected_scope=PRODUCT_UI_CHILD:OBSERVED_MEDIA_ONLY_PASS
  [[ "$mode" != settings-export ]] || expected_scope=PRODUCT_UI_CHILD:SETTINGS_EXPORT_PASS
  [[ "$mode" != local-export-only ]] || expected_scope=PRODUCT_UI_CHILD:LOCAL_EXPORT_ONLY_PASS
  observer_receipt_ok=0
  if [[ "$mode" == settings-export || "$mode" == local-export-only ]];then
    [[ $(grep -cx "PRODUCT_UI_CHILD:OBSERVER_NOT_USED" "$base/child.log") == 1 && $(grep -cx "PRODUCT_UI_CHILD:OBSERVER_INSTALLED" "$base/child.log") == 0 && $(grep -cx "PRODUCT_UI_CHILD:OBSERVER_REMOVED" "$base/child.log") == 0 ]] && observer_receipt_ok=1
  else
    [[ $(grep -cx "PRODUCT_UI_CHILD:OBSERVER_INSTALLED" "$base/child.log") == 1 && $(grep -cx "PRODUCT_UI_CHILD:OBSERVER_REMOVED" "$base/child.log") == 1 ]] && observer_receipt_ok=1
  fi
  if grep -qx "$expected_scope" "$base/child.log" && [[ "$observer_receipt_ok" == 1 ]]; then
    grep -E '^PRODUCT_UI_CHILD:(GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE|RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER|INSTALL_KNOWN_RECEIPT|INSTALL_EXACT_BYTES_RECEIPT|OBSERVER_INSTALLED|OBSERVER_REMOVED)$' "$base/child.log" | tail -6 || true
    qualified=1
  else echo "PRODUCT_UI:HOLD_MISSING_RECEIPT";exit 1;fi
else
  # Public receipt allows only literal bounded enum stage markers.
  grep -E '^PRODUCT_UI_CHILD:(BOOT|GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE|RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER|INSTALL_KNOWN_RECEIPT|INSTALL_EXACT_BYTES_RECEIPT|INSTALL|SMOKE|OBSERVER_INSTALLED|OBSERVER_REMOVED|SETUP_(SHELL_UID|HOST_BOUNDARY|AIRPLANE|WIFI|DATA|PROOF_LINK|PROOF_ADDR4|PROOF_ADDR6|PROOF_ROUTE4|PROOF_ROUTE6|PROOF_AIRPLANE|PROOF_WIFI|PROOF_MOBILE|PROOF_SETTINGS|PROOF_NETWORK|INSTALL_VERIFY|REVOKE_MIC|REVOKE_NOTIFICATION|FONT|NAVIGATION|SCREEN_TIMEOUT|KEYGUARD|FINISH_STOP)|HOLD_[A-Z_]{1,32})$' "$base/child.log" | tail -32 || true
  grep -E '^HOST_BOUNDARY_HOLD:(IDENTITY|NAMESPACE|PRIVILEGE|EXECUTABLE|ARGV|MEDIA|ENVIRONMENT|ENV_FORMAT|ENV_PATHS|ENV_AUDIO|ENV_OVERRIDE|ENV_LIBRARY|ENV_ENGINE|ADB_OVERRIDE|HOST_NETWORK)$' "$base/child.log" | tail -2 || true
  echo "PRODUCT_UI:HOLD_NO_MIC_SMOKE";exit 1
fi
