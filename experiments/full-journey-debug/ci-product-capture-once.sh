#!/usr/bin/env bash
# Inert until an exact, separately authorized one-shot workflow invokes it.
set -euo pipefail
umask 077
# Scope fixed before any startup; separately reviewed one-shot may select full.
capture_scope=core
animation_proof=0
[[ "$animation_proof" == 0 && "$capture_scope" == core ]] || exit 1
cd "$(git rev-parse --show-toplevel)"
repo="$PWD"; lane="$repo/experiments/full-journey-debug"; shared="$repo/experiments/product-ui-smoke"
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 && "${GITHUB_REPOSITORY:-}" == kfirs/meetKit && "${GITHUB_REF:-}" == refs/heads/codex/meetkit-d1-composite && "${GITHUB_EVENT_NAME:-}" == push && "${GITHUB_RUN_ATTEMPT:-}" == 1 ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_CONTEXT"; exit 1; }
[[ "${MEETKIT_CAPTURE_APPROVED_PARENT:-}" =~ ^[0-9a-f]{40}$ && "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ && "$(git rev-parse HEAD)" == "$GITHUB_SHA" && "$(git show -s --format=%P HEAD)" == "$MEETKIT_CAPTURE_APPROVED_PARENT" ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_REVISION"; exit 1; }
python - "${GITHUB_EVENT_PATH:?}" "$MEETKIT_CAPTURE_APPROVED_PARENT" "$GITHUB_SHA" <<'PY' >/dev/null
import json,sys
e=json.load(open(sys.argv[1]));assert e.get("before")==sys.argv[2] and e.get("after")==sys.argv[3] and not e.get("forced") and not e.get("deleted")
PY
[[ "${MEETKIT_CAPTURE_LAB_RUN_ID:-}" =~ ^[0-9]+$ && "${MEETKIT_CAPTURE_LAB_SHA:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_DIAGNOSTIC_APPROVAL";exit 1; }
python "$lane/verify_d1_main_snapshot.py" "$repo" || { echo D1_MAIN_SNAPSHOT:HOLD;exit 1; }
[[ -c /dev/kvm && ! -e /dev/snd ]] && ! compgen -G "/dev/video*" >/dev/null || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_HARDWARE"; exit 1; }
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
  sudo setfacl -m "u:$(id -un):rw" /dev/kvm
fi
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_KVM";exit 1; }
base=$(mktemp -d "${RUNNER_TEMP:?}/meetmekit-journeytest.XXXXXX")
ns="meetmekit-journeytest-${base##*.}"; ns_created=0;qualified=0;digest="";signer=""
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
  if ((failed==0 && rc==0 && qualified==1)) && [[ "$animation_proof" == 1 ]];then
    python "$lane/animation_receipt.py" "$base/child.log" "$base/animation-png" "$RUNNER_TEMP/meetmekit-synthetic-animation" --scope "$capture_scope" || failed=1
  fi
  if ((failed==0)); then timeout -k 2 10 rm -rf -- "$base" || failed=1;fi
  if ((failed));then echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_TEARDOWN";exit 1;fi
  echo "PRODUCT_VIRTUAL_CAPTURE:TEARDOWN_COMPLETE"
  if ((rc==0 && qualified==1)); then
    echo "JOURNEYTEST:D1_NORMAL_FINISH_PASS"
    printf 'MeetMeKit disposable journeytest actual stock virtual-silence native recording, normal Finish private writer witness and cold identical originals PASS; source %s; ephemeral test APK SHA256 %s; signer SHA256 %s; prior diagnostic run %s at %s. No physical audio/camera, gRPC, transcript inference, external agent, real meeting, phone or product release.\n' "$GITHUB_SHA" "$digest" "$signer" "$MEETKIT_CAPTURE_LAB_RUN_ID" "$MEETKIT_CAPTURE_LAB_SHA" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  fi
  exit "$rc"
}
trap cleanup EXIT
# Serialize official pin acquisition. One bounded 429 retry, never fallback.
python "$lane/test_download_pinned_sdk.py" >/dev/null 2>&1 || { echo "JOURNEYTEST_PREFLIGHT:HOLD_SERIAL_SDK_PARSER";exit 1; }
python "$lane/download_pinned_sdk.py" "$base" || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_SDK";exit 1; }
echo "PRODUCT_VIRTUAL_CAPTURE:SDK_PINNED"
unzip -q "$base/emulator.zip" -d "$ANDROID_HOME"
unzip -q "$base/platform-tools.zip" -d "$ANDROID_HOME"
unzip -q "$base/image.zip" -d "$ANDROID_HOME/system-images/android-35/default"
unzip -q "$base/tools/buildtools.zip" -d "$base/bt"
unzip -q "$base/tools/platform.zip" -d "$base/platform"
bt="$base/bt/android-15"
set +e
bash "$lane/build-journeytest-overlay.sh" "$repo" "$base" 2>&1 | python "$shared/bounded_log.py" "$base/build.log" 1048576
build_status=("${PIPESTATUS[@]}")
set -e
python "$lane/d1_build_receipt.py" "$base/build.log" --filter || true
[[ "${build_status[*]}" == "0 0" ]] && python "$lane/d1_build_receipt.py" "$base/build.log" --require-pass >/dev/null || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_BUILD_OR_PACKAGE";exit 1; }
digest=$(sha256sum "$base/apk/journeytest-debug.apk"|cut -d' ' -f1)
certs=$("$bt/apksigner" verify --print-certs "$base/apk/journeytest-debug.apk") || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_SIGNER";exit 1; }
signer=$(printf '%s\n' "$certs"|python "$lane/receipt_filter.py" --signer) || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_SIGNER";exit 1; }
printf 'PRODUCT_VIRTUAL_CAPTURE:PACKAGE_PASS SHA256=%s SIGNER_SHA256=%s\n' "$digest" "$signer"
if [[ "$capture_scope" == full ]];then
  set +e
  bash "$lane/note-observer/build.sh" "$repo" "$base" 2>&1 | python "$shared/bounded_log.py" "$base/note-observer-build.log" 1048576
  note_build_status=("${PIPESTATUS[@]}")
  set -e
  [[ "${note_build_status[*]}" == "0 0" ]] && grep -qx NOTE_OBSERVER_PACKAGE:PASS "$base/note-observer-build.log" || { echo PRODUCT_VIRTUAL_CAPTURE:HOLD_NOTE_OBSERVER_BUILD;exit 1; }
  echo PRODUCT_VIRTUAL_CAPTURE:NOTE_OBSERVER_PACKAGE_PASS
fi
# Official signed Ubuntu ffmpeg package if absent; provision on disposable host before namespace.
# Prefer exact /usr/bin tools in both parent and child; no third-party downloader.
export PATH="/usr/bin:/bin:$PATH"
source "$lane/decoder_preflight.sh"
decoder_setup_host "$base/decoder-ubuntu.sources" || exit 1
decoder_version=$(decoder_package_version) || { decoder_marker PRODUCT_VIRTUAL_CAPTURE HOLD_DECODER_PACKAGE;exit 1; }
mkdir -p "$base/tmp"
# Host-only deterministic capture harness tests, separate from device journey.
test -f "$lane/runner/test_product_capture_smoke.py" && python "$lane/runner/test_product_capture_smoke.py" >/dev/null 2>&1 || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_CAPTURE_PARSER";exit 1; }
python "$lane/runner/test_product_active_ergonomics.py" >/dev/null 2>&1 && python "$lane/runner/test_product_capture_animation.py" >/dev/null 2>&1 && PYTHONPATH="$lane/runner" python "$lane/test_animation_receipt.py" >/dev/null 2>&1 || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_ACTIVE_LAYOUT_PARSER";exit 1; }
if [[ "$capture_scope" == full ]];then python "$lane/runner/test_note_snapshot.py" >/dev/null 2>&1 || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_NOTE_PARSER";exit 1; };fi
for test in test_normal_finish_oracle.py test_normal_finish_hooks.py test_normal_finish_network.py test_d1_ui_actions.py test_composite_wake_lock.py;do
  PYTHONDONTWRITEBYTECODE=1 python "$lane/runner/$test" >/dev/null 2>&1 || { echo "JOURNEYTEST_PREFLIGHT:HOLD_D1_PARSER";exit 1; }
done
python "$lane/test_composite_privacy.py" >/dev/null 2>&1 && python "$lane/test_d1_main_overlay.py" >/dev/null 2>&1 && python "$lane/test_journey_receipt.py" >/dev/null 2>&1 || { echo "JOURNEYTEST_PREFLIGHT:HOLD_JOURNEY_RECEIPT";exit 1; }
echo "JOURNEYTEST_PREFLIGHT:HOST_GUARD_TESTS:PASS"
# New private Linux network namespace without external interfaces or veth.
# ADB and emulator share its loopback; runner network remains separate.
timeout -k 2 5 sudo ip netns add "$ns" >/dev/null 2>&1 || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_NAMESPACE";exit 1; }
ns_created=1
timeout -k 2 5 sudo ip netns exec "$ns" ip link set lo up >/dev/null 2>&1
host_links=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o link show)
[[ $(printf '%s\n' "$host_links"|wc -l) == 1 && "$host_links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_HOST_NETWORK";exit 1; }
host4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 route show table all)
host6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 route show table all)
hostaddr4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 address show)
hostaddr6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 address show)
PYTHONPATH="$lane/runner" python - "$host_links" "$hostaddr4" "$hostaddr6" "$host4" "$host6" <<'PYNET' >/dev/null
import sys
from product_settings_smoke import verify_isolated_network
verify_isolated_network(*sys.argv[1:])
PYNET
# Fresh namespace must contain no pre-existing services/processes before the
# only child launcher. No backend or other real service is ever started there.
existing_pids=$(timeout -k 2 5 sudo ip netns pids "$ns") || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_HOST_PROCESSES";exit 1; }
[[ -z "$existing_pids" ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_HOST_PROCESSES";exit 1; }
echo "PRODUCT_VIRTUAL_CAPTURE:HOST_LOOPBACK_ONLY"
# Drop sudo privileges and all runner secrets before entering child. Only local
# tool paths and synthetic APK supplied. Never emit raw runner/ADB/UI logs.
set +e
timeout -k 10 1040 sudo ip netns exec "$ns" runuser -u "$(id -un)" -- env -i HOME="$HOME" ANDROID_HOME="$ANDROID_HOME" ANDROID_SDK_ROOT="$ANDROID_HOME" ANDROID_USER_HOME="$HOME" ANDROID_AVD_HOME="$ANDROID_AVD_HOME" PATH="$ANDROID_HOME/platform-tools:/usr/bin:/bin:/usr/local/bin" QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetkit-ci-audio TMPDIR="$base/tmp" LANG=C.UTF-8 GITHUB_ACTIONS=true RUNNER_OS=Linux RUNNER_ARCH=X64 GITHUB_REPOSITORY=kfirs/meetKit GITHUB_REF=refs/heads/codex/meetkit-d1-composite GITHUB_RUN_ATTEMPT=1 bash "$lane/run-in-namespace.sh" "$repo" "$base" "$bt/aapt" "$bt/apksigner" "$(command -v python)" "$ns" "$digest" "$signer" "$decoder_version" "$capture_scope" "$animation_proof" 2>&1 | python "$shared/bounded_log.py" "$base/child.log" 1048576
child_status=("${PIPESTATUS[@]}")
set -e
# Emit only allowlisted finite capture stages/durations, never raw child data.
python "$lane/receipt_filter.py" "$base/child.log" --filter || true
python "$lane/journey_receipt.py" "$base/child.log" --filter || true
# Keep only finite console/ADB family counts and owner class, never socket text/PID.
grep -E '^HOST_(CONSOLE|ADB)_LISTENERS:V4_(0|1|2|MANY):V6_(0|1|2|MANY):OTHER_(0|1|2|MANY):OWNER_(NONE|MATCH|FOREIGN|INVALID)$' "$base/child.log" | sort -u | head -16 || true
grep -E '^PRODUCT_CAPTURE_VIEWPORT:(RECORDING|PAUSED|RESUMED):PASS$' "$base/child.log" || true
grep -E '^PRODUCT_(CAPTURE_NOTE_COMMAND_HOLD:(WINDOW|IME|INPUT|APPOPS|NOTIFICATION|JOURNAL|DUMP|OTHER)|CAPTURE_NOTE_SNAPSHOT_RETRY:HELPER_ROOT_NOT_READY|CAPTURE_NOTE_SNAPSHOT_HOLD:(OUTPUT|ENCODING|RECEIPT_COUNT|HELPER_UNKNOWN|HELPER_CONNECT|HELPER_ROOT_QUERY|HELPER_ROOT_NOT_READY|HELPER_ROOT_SCOPE|HELPER_TRAVERSAL|RECEIPT_STATUS|BASE64|SCHEMA|SCOPE|GEOMETRY|VALUE|WINDOW|TIMEOUT|COMMAND|READ|STDERR)|VIRTUAL_CAPTURE_CHILD:NOTE_OBSERVER_(INSTALLED|REMOVED|HOLD_[A-Z_]{1,24}))$' "$base/child.log" | tail -8 || true
grep -Fx 'PRODUCT_CAPTURE_RESUME_TOUCH:SENT' "$base/child.log" | head -1 || true
grep -E '^PRODUCT_CAPTURE_RECOVERED_COMMAND:(RESUME|FINISH):(WINDOW|IME|INPUT|APPOPS|NOTIFICATION|JOURNAL|DUMP|OTHER)$' "$base/child.log" | sort -u || true
grep -Fx "PRODUCT_CAPTURE_GUEST_TOPOLOGY:GUEST_TOPOLOGY_UNAVAILABLE" "$base/child.log" | head -1 || true
grep -E '^PRODUCT_CAPTURE_GUEST_RADIO:(RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)$' "$base/child.log" | sort -u || true
grep -E '^PRODUCT_VIRTUAL_CAPTURE_CHILD:(DECODER_READY|DECODER_VERSION:[0-9A-Za-z.+:~_-]{1,64}|GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE|RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)$' "$base/child.log" | tail -4 || true
if [[ "${child_status[*]}" == "0 0" ]]; then
  guest_markers=$(grep -Ec '^PRODUCT_VIRTUAL_CAPTURE_CHILD:(GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE)$' "$base/child.log") || true
  radio_markers=$(grep -Ec '^PRODUCT_VIRTUAL_CAPTURE_CHILD:(RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)$' "$base/child.log") || true
  if [[ "$capture_scope" == full ]];then
    [[ $(grep -cx PRODUCT_VIRTUAL_CAPTURE_CHILD:NOTE_OBSERVER_INSTALLED "$base/child.log") == 1 && $(grep -cx PRODUCT_VIRTUAL_CAPTURE_CHILD:NOTE_OBSERVER_REMOVED "$base/child.log") == 1 ]] || { echo PRODUCT_VIRTUAL_CAPTURE:HOLD_NOTE_OBSERVER_RECEIPT;exit 1; }
  fi
  if [[ "$guest_markers" == 1 && "$radio_markers" == 1 ]] && grep -qx 'PRODUCT_VIRTUAL_CAPTURE_CHILD:PASS' "$base/child.log" && python "$lane/receipt_filter.py" "$base/child.log" --require-pass --scope "$capture_scope" --require-viewport >/dev/null && python "$lane/journey_receipt.py" "$base/child.log" --require-pass >/dev/null; then
    # After child exit and before namespace teardown, independently recheck
    # host confinement. No missing or foreign interface can qualify.
    post_links=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o link show) || exit 1
    [[ $(printf '%s\n' "$post_links"|wc -l) == 1 && "$post_links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_HOST_NETWORK";exit 1; }
    post4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 route show table all) || exit 1
    post6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 route show table all) || exit 1
    postaddr4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 address show) || exit 1
    postaddr6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 address show) || exit 1
    PYTHONPATH="$lane/runner" python - "$post_links" "$postaddr4" "$postaddr6" "$post4" "$post6" <<'PYNET2' >/dev/null
import sys
from product_settings_smoke import verify_isolated_network
verify_isolated_network(*sys.argv[1:])
PYNET2
    echo "PRODUCT_VIRTUAL_CAPTURE:HOST_LOOPBACK_ONLY_AFTER"
    qualified=1
  else echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_MISSING_RECEIPT";exit 1;fi
else
  # Public receipt allows only literal bounded enum stage markers.
  grep -E '^(PRODUCT_VIRTUAL_CAPTURE_CHILD:(BOOT|GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE|RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER|INSTALL|SMOKE|SETUP_[A-Z_]{1,32}|HOLD_[A-Z_]{1,32})|HOST_BOUNDARY_HOLD:(IDENTITY|NAMESPACE|PRIVILEGE|EXECUTABLE|ARGV|MEDIA|ENVIRONMENT|ENV_FORMAT|ENV_PATHS|ENV_AUDIO|ENV_OVERRIDE|ENV_LIBRARY|ENV_ENGINE|ADB_OVERRIDE|HOST_NETWORK|CONSOLE_LISTENER_ABSENT|CONSOLE_LISTENER_DUPLICATE|CONSOLE_LISTENER_LOOPBACK|CONSOLE_LISTENER_OWNER|CONSOLE_LISTENER_READ|ADB_LISTENER_ABSENT|ADB_LISTENER_DUPLICATE|ADB_LISTENER_LOOPBACK|ADB_LISTENER_OWNER|ADB_LISTENER_READ|GRPC_QUERY_FAILED|GRPC_UNEXPECTED))$' "$base/child.log" | tail -32 || true
  echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_PRODUCT_SYNTHETIC";exit 1
fi
