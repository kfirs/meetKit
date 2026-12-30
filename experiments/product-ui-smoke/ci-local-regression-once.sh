#!/usr/bin/env bash
# Inert until an exact, separately authorized one-shot workflow invokes it.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
repo="$PWD"; lane="$repo/experiments/product-ui-smoke"
mode=${1:?explicit local regression scope}
[[ $# == 1 && "$mode" == recovery-export-only ]] || { echo "PRODUCT_UI:HOLD_MODE"; exit 1; }
expected_ref=refs/heads/codex/meetkit-integrated-local-regression
expected_parent=c6a95ec57ddcf22be18d2d0e8ed1c38b9f3070e3
if [[ "$mode" == recovery-export-only ]];then
  expected_ref=refs/heads/codex/meetmekit-v3-recovery-export-qualification
  expected_parent=72bc5a174797b0655815700911e99d02b62babe9
fi
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 && "${GITHUB_REPOSITORY:-}" == kfirs/meetKit && "${GITHUB_REF:-}" == "$expected_ref" && "${GITHUB_EVENT_NAME:-}" == push ]] || { echo "PRODUCT_UI:HOLD_CONTEXT"; exit 1; }
[[ "${MEETKIT_APPROVED_PARENT:-}" == "$expected_parent" && "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ && "$(git rev-parse HEAD)" == "$GITHUB_SHA" && "$(git show -s --format=%P HEAD)" == "$MEETKIT_APPROVED_PARENT" ]] || { echo "PRODUCT_UI:HOLD_REVISION";exit 1; }
python - "${GITHUB_EVENT_PATH:?}" "$MEETKIT_APPROVED_PARENT" "$GITHUB_SHA" <<'PY' >/dev/null
import json,sys
e=json.load(open(sys.argv[1]));
if not (e.get("before")==sys.argv[2] and e.get("after")==sys.argv[3] and e.get("forced") is False and e.get("deleted") is False):raise SystemExit(1)
PY
if [[ "$mode" == recovery-export-only ]];then
  expected_paths=$(cat <<'RECOVERY_EXPORT_PATHS'
.github/workflows/meetmekit-recovery-export-once.yml
android/tests/local_export_proof.py
android/tests/product_settings_smoke.py
android/tests/recovery_export_fixture.py
android/tests/test_local_export_proof.py
android/tests/test_recovery_export_fixture.py
experiments/product-ui-smoke/README-recovery-export.md
experiments/product-ui-smoke/ci-local-regression-once.sh
experiments/product-ui-smoke/local_regression_receipt.py
experiments/product-ui-smoke/observed_receipt.py
experiments/product-ui-smoke/run-local-regression-in-namespace.sh
experiments/product-ui-smoke/test_local_regression_receipt.py
experiments/product-ui-smoke/test_recovery_export_receipt.py
RECOVERY_EXPORT_PATHS
)
  [[ "$(git diff-tree --no-commit-id --name-only -r HEAD | LC_ALL=C sort)" == "$expected_paths" && "$(git rev-parse HEAD:android/app)" == 30a7cbc0893c9cffe9510fbf75c7c20de1f70651 ]] || { echo "PRODUCT_UI:HOLD_RECOVERY_PATHS";exit 1; }
fi
[[ -c /dev/kvm && ! -e /dev/snd ]] && ! compgen -G "/dev/video*" >/dev/null && ! compgen -G "/dev/media*" >/dev/null || { echo "PRODUCT_UI:HOLD_HARDWARE"; exit 1; }
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
  sudo setfacl -m "u:$(id -un):rw" /dev/kvm
fi
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo "PRODUCT_UI:HOLD_KVM";exit 1; }
base=$(mktemp -d "${RUNNER_TEMP:?}/meetmekit-product-ui.XXXXXX")
ns="meetmekit-ui-${base##*.}"; ns_created=0;qualified=0;digest=""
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
  if ((rc==0 && qualified==1)) && [[ "$mode" == recovery-export-only ]];then
    echo "PRODUCT_UI:PHONE_RECOVERY_EXPORT_ONLY_NO_MIC_PASS"
    printf 'Integrated versionCode3 synthetic sealed recovery ZIP ONLY; retained staging excluded; no recording, actual camera, agent connection, physical device or release claim. Source %s; ephemeral APK SHA256 %s.\n' "$GITHUB_SHA" "$digest" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  elif ((rc==0 && qualified==1)) && [[ "$mode" == local-export-only ]];then
    echo "PRODUCT_UI:PHONE_LOCAL_EXPORT_ONLY_NO_MIC_PASS"
    printf 'Integrated versionCode2 synthetic local ZIP export ONLY; local preferences, recording, actual camera, agent connection and physical device not exercised. Source %s; ephemeral APK SHA256 %s.\n' "$GITHUB_SHA" "$digest" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  elif ((rc==0 && qualified==1)) && [[ "$mode" == local-preferences-only ]];then
    echo "PRODUCT_UI:PHONE_LOCAL_PREFERENCES_ONLY_NO_MIC_PASS"
    printf 'Integrated versionCode2 synthetic local preferences ONLY; no export, recording, actual camera, agent connection or physical device. Source %s; ephemeral APK SHA256 %s.\n' "$GITHUB_SHA" "$digest" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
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
python - "$base/badging.txt" <<'PYVERSION'
import pathlib,re,sys
p=pathlib.Path(sys.argv[1]);raw=p.read_text()
if not re.search(r"^package: name='com\.inpersonmeetkit\.app' versionCode='3' versionName='0\.1'(?:\s|$)",raw,re.M):raise SystemExit(1)
PYVERSION
digest=$(sha256sum "$base/apk/product-debug.apk"|cut -d' ' -f1)
printf 'PRODUCT_UI:PACKAGE_PASS SHA256=%s\n' "$digest"
# Prepare exact synthetic local media before private network namespace; no real audio or photo input.
fixture_python=/usr/bin/python3
if [[ "$mode" == local-export-only || "$mode" == recovery-export-only ]];then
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
timeout -k 10 780 sudo ip netns exec "$ns" runuser -u "$(id -un)" -- env -i HOME="$HOME" ANDROID_HOME="$ANDROID_HOME" ANDROID_SDK_ROOT="$ANDROID_HOME" ANDROID_USER_HOME="$HOME" ANDROID_AVD_HOME="$ANDROID_AVD_HOME" PATH="$ANDROID_HOME/platform-tools:/usr/local/bin:/usr/bin:/bin" QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetmekit-ui-audio bash "$lane/run-local-regression-in-namespace.sh" "$repo" "$base" "$bt/aapt2" "$fixture_python" "$ns" "$mode" 2>&1 | python "$lane/bounded_log.py" "$base/child.log" 1048576
child_status=("${PIPESTATUS[@]}")
set -e
grep -E '^PRODUCT_UI_(STAGE:(PREFLIGHT|LAUNCH|INITIAL_CAPTURE|UNCONSENTED_START|HISTORY_EMPTY|FIXTURE|HISTORY_DETAIL|SETTINGS_AGENT|SETTINGS_LANGUAGE|PREFERENCE_SAVE|REOPEN|FINAL|CLEANUP):(BEGIN|PASS|HOLD)|FIELD:AGENT_NAME:(TAP|FOCUS|INPUT|READBACK|IME_DISMISS):(BEGIN|PASS|HOLD)|SCOPE:(LOCAL_PREFERENCES_ONLY_PASS|LOCAL_EXPORT_ONLY_PASS|RECOVERY_EXPORT_ONLY_PASS))$' "$base/child.log" | tail -50 || true
grep -E '^PRODUCT_UI_LOCAL_PREFERENCES:(OPEN|NAME_ADD|AGENT_CANCEL_OPEN|AGENT_CANCEL|AGENT_CANCEL_READBACK|AGENT_OPEN|AGENT_SELECT|AGENT_DRAFT_READBACK|LANGUAGE_OPEN|LANGUAGE_SELECT|LANGUAGE_DRAFT_READBACK|DRAFT_NOT_SAVED|DRAFT_REOPEN|SAVE_OPEN|SAVE_CONFIRM|SAVED_READBACK|COLD_REOPEN):(BEGIN|PASS|HOLD_(FIELD|VALUE|FOREIGN_OVERLAY|IDENTITY|ACTIONABLE|TARGET_48DP|DIALOG_TITLE|DIALOG_PRESENT|LABEL|CURRENT_OPTION|OPTION_IDENTITY|PREFERENCES_CONFIRMATION|OWNER|CHANGED|CONTRACT|SETTINGS_SCOPE|SETTINGS_SCROLL_SCOPE))$' "$base/child.log" | tail -34 || true
grep -E '^PRODUCT_UI_LOCAL_EXPORT:(EXPORT_OPEN|EXPORT_CONFIRM_CANCEL|EXPORT_OPEN_AGAIN|PICKER_CANCEL|EXPORT_OPEN_FINAL|PICKER_LOCAL_SAVE|ZIP_VERIFIED|HISTORY_UNCHANGED):(BEGIN|PASS|HOLD)$' "$base/child.log" | tail -16 || true
grep -E '^PRODUCT_UI_EXPORT_DIALOG:(CANCEL|CHOOSE_CANCEL|CHOOSE_SAVE):(TOUCH|RETURN|ABSENCE|RESOLVER|PICKER|BACK|TARGET|SAVE_TOUCH):(BEGIN|PASS|HOLD_(PICKER_WINDOW_FORMAT|PICKER_ACTIVITY_FORMAT|PICKER_FOREIGN_COMPONENT|PICKER_COMPONENT_REJECTED|PICKER_STILL_PRODUCT|PICKER_TRANSITION|PICKER_COMPONENT_MISMATCH|PICKER_FOREIGN_OVERLAY|PICKER_SCOPE|PICKER_FILENAME|PICKER_TARGET|PICKER_PERMISSION|PICKER_LOCAL_ROOT|PICKER_SAVE|DIALOG_OWNER|DIALOG_TITLE|DIALOG_FOREIGN_OVERLAY|DIALOG_BUTTON_ID|DIALOG_BUTTON_LABEL|DIALOG_BUTTON_STATE|DIALOG_TARGET|DIALOG_CHANGED|DIALOG_RETURN|DIALOG_CONTRACT))$' "$base/child.log" | tail -30 || true
grep -E '^PRODUCT_UI_RECOVERY_EXPORT:(FIXTURE_EXACT|ZIP_STAGE_EXCLUDED|ORIGINALS_UNCHANGED):PASS$' "$base/child.log" | tail -3 || true
if [[ "${child_status[*]}" == "0 0" ]]; then
  if [[ "$mode" == recovery-export-only ]];then expected_scope=PRODUCT_UI_CHILD:RECOVERY_EXPORT_ONLY_PASS;elif [[ "$mode" == local-export-only ]];then expected_scope=PRODUCT_UI_CHILD:LOCAL_EXPORT_ONLY_PASS;else expected_scope=PRODUCT_UI_CHILD:LOCAL_PREFERENCES_ONLY_PASS;fi
  if [[ $(grep -cx "$expected_scope" "$base/child.log") == 1 && $(grep -cx "PRODUCT_UI_CHILD:OBSERVER_NOT_USED" "$base/child.log") == 1 && $(grep -cx "PRODUCT_UI_CHILD:OBSERVER_INSTALLED" "$base/child.log") == 0 && $(grep -cx "PRODUCT_UI_CHILD:OBSERVER_REMOVED" "$base/child.log") == 0 ]];then
    grep -E '^PRODUCT_UI_CHILD:(GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE|RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER|INSTALL_KNOWN_RECEIPT|INSTALL_EXACT_BYTES_RECEIPT|OBSERVER_NOT_USED|LOCAL_EXPORT_ONLY_PASS|LOCAL_PREFERENCES_ONLY_PASS|RECOVERY_EXPORT_ONLY_PASS)$' "$base/child.log" | tail -10 || true
    qualified=1
  else echo "PRODUCT_UI:HOLD_MISSING_RECEIPT";exit 1;fi
else
  # Public receipt allows only literal bounded enum stage markers.
  grep -E '^PRODUCT_UI_CHILD:(BOOT|GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE|RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER|INSTALL_KNOWN_RECEIPT|INSTALL_EXACT_BYTES_RECEIPT|INSTALL|SMOKE|OBSERVER_INSTALLED|OBSERVER_REMOVED|SETUP_(SHELL_UID|HOST_BOUNDARY|AIRPLANE|WIFI|DATA|PROOF_LINK|PROOF_ADDR4|PROOF_ADDR6|PROOF_ROUTE4|PROOF_ROUTE6|PROOF_AIRPLANE|PROOF_WIFI|PROOF_MOBILE|PROOF_SETTINGS|PROOF_NETWORK|INSTALL_VERIFY|REVOKE_MIC|REVOKE_NOTIFICATION|FONT|NAVIGATION|SCREEN_TIMEOUT|KEYGUARD|FINISH_STOP)|HOLD_[A-Z_]{1,32})$' "$base/child.log" | tail -32 || true
  grep -E '^HOST_BOUNDARY_HOLD:(IDENTITY|NAMESPACE|PRIVILEGE|EXECUTABLE|ARGV|MEDIA|ENVIRONMENT|ENV_FORMAT|ENV_PATHS|ENV_AUDIO|ENV_OVERRIDE|ENV_LIBRARY|ENV_ENGINE|ADB_OVERRIDE|HOST_NETWORK)$' "$base/child.log" | tail -2 || true
  echo "PRODUCT_UI:HOLD_NO_MIC_SMOKE";exit 1
fi
