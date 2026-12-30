#!/usr/bin/env bash
# Inert until an exact, separately authorized one-shot workflow invokes it.
set -euo pipefail
umask 077
# Scope fixed before any startup; separately reviewed one-shot may select full.
capture_scope=core
animation_proof=0
[[ "$animation_proof" == 0 || "$animation_proof" == 1 ]] || exit 1
cd "$(git rev-parse --show-toplevel)"
repo="$PWD"; lane="$repo/experiments/full-journey-debug"; shared="$repo/experiments/product-ui-smoke"
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 && "${GITHUB_REPOSITORY:-}" == kfirs/meetKit && "${GITHUB_REF:-}" == refs/heads/codex/meetkit-journeytest-f2 && "${GITHUB_EVENT_NAME:-}" == push ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_CONTEXT"; exit 1; }
[[ "${MEETKIT_CAPTURE_APPROVED_PARENT:-}" =~ ^[0-9a-f]{40}$ && "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ && "$(git rev-parse HEAD)" == "$GITHUB_SHA" && "$(git show -s --format=%P HEAD)" == "$MEETKIT_CAPTURE_APPROVED_PARENT" ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_REVISION"; exit 1; }
python - "${GITHUB_EVENT_PATH:?}" "$MEETKIT_CAPTURE_APPROVED_PARENT" "$GITHUB_SHA" <<'PY' >/dev/null
import json,sys
e=json.load(open(sys.argv[1]));assert e.get("before")==sys.argv[2] and e.get("after")==sys.argv[3] and not e.get("forced") and not e.get("deleted")
PY
[[ "${MEETKIT_CAPTURE_LAB_RUN_ID:-}" =~ ^[0-9]+$ && "${MEETKIT_CAPTURE_LAB_SHA:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_DIAGNOSTIC_APPROVAL";exit 1; }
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
    echo "JOURNEYTEST:FULL_SYNTHETIC_FIXTURE_PASS"
    printf 'MeetMeKit disposable journeytest actual synthetic virtual-speech recorder/transcript/fixture-agent return/history PASS; source %s; ephemeral test APK SHA256 %s; signer SHA256 %s; approved diagnostic run %s at %s. No physical microphone, camera, live provider, real meeting or physical device qualification. Agent responder is an isolated deterministic fixture, not independent model analysis.\n' "$GITHUB_SHA" "$digest" "$signer" "$MEETKIT_CAPTURE_LAB_RUN_ID" "$MEETKIT_CAPTURE_LAB_SHA" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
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
((ok)) || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_SDK";exit 1; }
echo "PRODUCT_VIRTUAL_CAPTURE:SDK_PINNED"
unzip -q "$base/emulator.zip" -d "$ANDROID_HOME"
unzip -q "$base/platform-tools.zip" -d "$ANDROID_HOME"
unzip -q "$base/image.zip" -d "$ANDROID_HOME/system-images/android-35/default"
unzip -q "$base/tools/buildtools.zip" -d "$base/bt"
unzip -q "$base/tools/platform.zip" -d "$base/platform"
bt="$base/bt/android-15"
# Pinned dependency acquisition on disposable host before loopback isolation.
[[ "$(python -c 'import sys;print(str(sys.version_info.major)+"."+str(sys.version_info.minor))')" == 3.12 ]] || { echo "JOURNEYTEST_PREFLIGHT:HOLD_PYTHON_VERSION";exit 1; }
wheel_dir="$base/wheels";mkdir "$wheel_dir" "$base/grpc-pinned"
grpc_wheel=grpcio-1.76.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl
typing_wheel=typing_extensions-4.15.0-py3-none-any.whl
wheel(){
  local url=$1 out=$2 hash=$3
  curl --silent --show-error --fail --location --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 20 --max-time 120 "$url" -o "$out" && printf '%s  %s\n' "$hash" "$out" | sha256sum -c --status
}
wheel "https://files.pythonhosted.org/packages/f5/86/f6ec2164f743d9609691115ae8ece098c76b894ebe4f7c94a655c6b03e98/$grpc_wheel" "$wheel_dir/$grpc_wheel" 980a846182ce88c4f2f7e2c22c56aefd515daeb36149d1c897f83cf57999e0b6 || { echo "JOURNEYTEST_PREFLIGHT:HOLD_GRPC_PIN";exit 1; }
wheel "https://files.pythonhosted.org/packages/18/67/36e9267722cc04a6b9f15c7f3441c2363321a3ea07da7ae0c0707beb2a9c/$typing_wheel" "$wheel_dir/$typing_wheel" f0fa19c6845758ab08074a0cfa8b7aecb71c999ca73d62883bc25cc018c4e548 || { echo "JOURNEYTEST_PREFLIGHT:HOLD_GRPC_PIN";exit 1; }
python -m pip install --disable-pip-version-check --no-cache-dir --no-index --no-deps --target "$base/grpc-pinned" "$wheel_dir/$grpc_wheel" "$wheel_dir/$typing_wheel" >/dev/null 2>&1 || { echo "JOURNEYTEST_PREFLIGHT:HOLD_GRPC_INSTALL";exit 1; }
PYTHONPATH="$base/grpc-pinned" python -c 'import grpc;assert grpc.__version__=="1.76.0"' || { echo "JOURNEYTEST_PREFLIGHT:HOLD_GRPC_IMPORT";exit 1; }
printf '%s  %s\n' 49c279d81bc4fe8087e82b3345a4355095f28a678248f77345123c8dff7a97dc "$ANDROID_HOME/emulator/lib/emulator_controller.proto" | sha256sum -c --status || { echo "JOURNEYTEST_PREFLIGHT:HOLD_GRPC_DESCRIPTOR";exit 1; }
echo "JOURNEYTEST_PREFLIGHT:PINNED_GRPC_AND_DESCRIPTOR:PASS"
set +e
bash "$lane/build-journeytest-overlay.sh" "$repo" "$base" 2>&1 | python "$shared/bounded_log.py" "$base/build.log" 1048576
build_status=("${PIPESTATUS[@]}")
set -e
[[ "${build_status[*]}" == "0 0" ]] || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_BUILD_OR_PACKAGE";exit 1; }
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
python "$lane/runner/test_product_active_ergonomics.py" >/dev/null 2>&1 && python "$lane/runner/test_product_capture_animation.py" >/dev/null 2>&1 && python "$lane/test_animation_receipt.py" >/dev/null 2>&1 || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_ACTIVE_LAYOUT_PARSER";exit 1; }
if [[ "$capture_scope" == full ]];then python "$lane/runner/test_note_snapshot.py" >/dev/null 2>&1 || { echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_NOTE_PARSER";exit 1; };fi
for test in test_journeytest_scope.py test_journeytest_after_capture.py test_pinned_virtual_speech.py test_positive_speech_receipt.py;do
  PYTHONPATH="$base/grpc-pinned:$lane/runner" python "$lane/runner/$test" >/dev/null 2>&1 || { echo "JOURNEYTEST_PREFLIGHT:HOLD_FIXTURE_PARSER";exit 1; }
done
python "$lane/test_journey_receipt.py" >/dev/null 2>&1 || { echo "JOURNEYTEST_PREFLIGHT:HOLD_JOURNEY_RECEIPT";exit 1; }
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
timeout -k 10 1040 sudo ip netns exec "$ns" runuser -u "$(id -un)" -- env -i HOME="$HOME" ANDROID_HOME="$ANDROID_HOME" ANDROID_SDK_ROOT="$ANDROID_HOME" ANDROID_USER_HOME="$HOME" ANDROID_AVD_HOME="$ANDROID_AVD_HOME" PATH="$ANDROID_HOME/platform-tools:/usr/bin:/bin:/usr/local/bin" QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetkit-ci-audio TMPDIR="$base/tmp" LANG=C.UTF-8 GITHUB_ACTIONS=true RUNNER_OS=Linux RUNNER_ARCH=X64 GITHUB_REPOSITORY=kfirs/meetKit GITHUB_REF=refs/heads/codex/meetkit-journeytest-f2 bash "$lane/run-in-namespace.sh" "$repo" "$base" "$bt/aapt" "$bt/apksigner" "$(command -v python)" "$ns" "$digest" "$signer" "$decoder_version" "$capture_scope" "$animation_proof" 2>&1 | python "$shared/bounded_log.py" "$base/child.log" 1048576
child_status=("${PIPESTATUS[@]}")
set -e
# Emit only allowlisted finite capture stages/durations, never raw child data.
python "$lane/receipt_filter.py" "$base/child.log" --filter || true
python "$lane/journey_receipt.py" "$base/child.log" --filter || true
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
  grep -E '^(PRODUCT_VIRTUAL_CAPTURE_CHILD:(BOOT|GUEST_LOOPBACK_ONLY_HOST_BOUNDARY|GUEST_VIRTUAL_ROUTES_RETAINED|GUEST_TOPOLOGY_UNAVAILABLE|RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER|INSTALL|SMOKE|SETUP_[A-Z_]{1,32}|HOLD_[A-Z_]{1,32})|HOST_BOUNDARY_HOLD:(IDENTITY|NAMESPACE|PRIVILEGE|EXECUTABLE|ARGV|MEDIA|ENVIRONMENT|ENV_FORMAT|ENV_PATHS|ENV_AUDIO|ENV_OVERRIDE|ENV_LIBRARY|ENV_ENGINE|ADB_OVERRIDE|HOST_NETWORK))$' "$base/child.log" | tail -32 || true
  echo "PRODUCT_VIRTUAL_CAPTURE:HOLD_PRODUCT_SYNTHETIC";exit 1
fi
