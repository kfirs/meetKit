#!/usr/bin/env bash
# Inert until exact one-shot authorization. Synthetic selected Hebrew AAC lab, never product.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
repo="$PWD"; lane="$repo/experiments/product-ui-smoke"; lab="$repo/experiments/android-v7-store-lab"
[[ $# == 0 ]] || exit 1
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 && "${GITHUB_REPOSITORY:-}" == kfirs/meetKit && "${GITHUB_REF:-}" == refs/heads/codex/meetkit-v7-store-x86-qualification && "${GITHUB_EVENT_NAME:-}" == push ]] || { echo "SELECTED_AAC_LAB_RUN:HOLD_CONTEXT"; exit 1; }
[[ "${MEETKIT_APPROVED_PARENT:-}" == 33ccfe0a2cde2582993cc3d123279c906c726b6f && "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ && "$(git rev-parse HEAD)" == "$GITHUB_SHA" && "$(git show -s --format=%P HEAD)" == "$MEETKIT_APPROVED_PARENT" ]] || { echo "SELECTED_AAC_LAB_RUN:HOLD_REVISION"; exit 1; }
python - "${GITHUB_EVENT_PATH:?}" "$MEETKIT_APPROVED_PARENT" "$GITHUB_SHA" <<'PYGUARD'
import json,sys
e=json.load(open(sys.argv[1]));
if not (e.get('before')==sys.argv[2] and e.get('after')==sys.argv[3] and e.get('forced') is False and e.get('deleted') is False):raise SystemExit(1)
PYGUARD
[[ -c /dev/kvm && ! -e /dev/snd ]] && ! compgen -G "/dev/video*" >/dev/null && ! compgen -G "/dev/media*" >/dev/null || { echo "SELECTED_AAC_LAB_RUN:HOLD_HARDWARE"; exit 1; }
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
  sudo setfacl -m "u:$(id -un):rw" /dev/kvm
fi
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo "SELECTED_AAC_LAB_RUN:HOLD_KVM";exit 1; }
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
  if ((failed));then echo "SELECTED_AAC_LAB_RUN:HOLD_TEARDOWN";exit 1;fi
  echo "SELECTED_AAC_LAB_RUN:TEARDOWN_COMPLETE"
  if ((rc==0 && qualified==1));then
    echo "SELECTED_AAC_LAB_RUN:ACTUAL_X86_SYNTHETIC_V7_STORE_ONLY"
    printf 'V7 synthetic selected store plus actual AAC native x86 lab PASS; explicit selection, cold reopen, cancel, long, silence, malformed, mutation and simulated cleanup uncertainty. No real speech quality, ARM64, recording, English, diarization, product or physical device qualification. Source %s; ephemeral APK SHA256 %s.\n' "$GITHUB_SHA" "$digest" >>"${GITHUB_STEP_SUMMARY:?}" || exit 1
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 143' TERM HUP
trap 'exit 130' INT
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
((ok)) || { echo "SELECTED_AAC_LAB_RUN:HOLD_SDK";exit 1; }
echo "SELECTED_AAC_LAB_RUN:SDK_PINNED"
unzip -q "$base/emulator.zip" -d "$ANDROID_HOME"
unzip -q "$base/platform-tools.zip" -d "$ANDROID_HOME"
unzip -q "$base/image.zip" -d "$ANDROID_HOME/system-images/android-35/default"
unzip -q "$base/tools/buildtools.zip" -d "$base/bt"
unzip -q "$base/tools/platform.zip" -d "$base/platform"
bt="$base/bt/android-15"
cp -a "$lab" "$base/lab"
set +e
( cd "$base/lab" && timeout -k 5 300 bash -c 'python -I acquire.py && python -I prepare-x86-assets.py --fresh-assets-dir "$1/lab-assets" --fetch-pinned-public-model && bash build-x86.sh "$2" "$1/lab-assets" "$1/lab-build"' bash "$base" "$repo" ) 2>&1 | python "$lane/bounded_log.py" "$base/lab-build.log" 1048576
build_status=("${PIPESTATUS[@]}")
set -e
[[ "${build_status[*]}" == "0 0" && $(grep -cx 'LAB_BUILD:PASS_X86_64_V7_STORE_PERMISSIONLESS' "$base/lab-build.log") == 1 ]] || { echo "SELECTED_AAC_LAB_RUN:HOLD_BUILD";exit 1; }
digest=$(sha256sum "$base/lab-build/lab-debug.apk");digest=${digest%% *}
[[ "$digest" =~ ^[0-9a-f]{64}$ ]] || exit 1
printf 'SELECTED_AAC_LAB_RUN:PACKAGE_PASS SHA256=%s\n' "$digest"
# New private Linux network namespace without external interfaces or veth.
# ADB and emulator share its loopback; runner network remains separate.
timeout -k 2 5 sudo ip netns add "$ns" >/dev/null 2>&1 || { echo "SELECTED_AAC_LAB_RUN:HOLD_NAMESPACE";exit 1; }
ns_created=1
timeout -k 2 5 sudo ip netns exec "$ns" ip link set lo up >/dev/null 2>&1
host_links=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o link show)
[[ $(printf '%s\n' "$host_links"|wc -l) == 1 && "$host_links" =~ ^[0-9]+:\ lo:\ \<LOOPBACK,UP,LOWER_UP\> ]] || { echo "SELECTED_AAC_LAB_RUN:HOLD_HOST_NETWORK";exit 1; }
host4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 route show table all)
host6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 route show table all)
hostaddr4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 address show)
hostaddr6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 address show)
PYTHONPATH="$repo/android/tests" python - "$host_links" "$hostaddr4" "$hostaddr6" "$host4" "$host6" <<'PYNET' >/dev/null
import sys
from product_settings_smoke import verify_isolated_network
verify_isolated_network(*sys.argv[1:])
PYNET
echo "SELECTED_AAC_LAB_RUN:HOST_LOOPBACK_ONLY"
# Drop sudo privileges and all runner secrets before entering child. Only local
# tool paths and synthetic APK supplied. Never emit raw runner/ADB/UI logs.
set +e
timeout -k 10 700 sudo ip netns exec "$ns" runuser -u "$(id -un)" -- env -i HOME="$HOME" ANDROID_HOME="$ANDROID_HOME" ANDROID_SDK_ROOT="$ANDROID_HOME" ANDROID_USER_HOME="$HOME" ANDROID_AVD_HOME="$ANDROID_AVD_HOME" PATH="$ANDROID_HOME/platform-tools:/usr/local/bin:/usr/bin:/bin" QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetmekit-ui-audio bash "$lab/run-x86-in-namespace.sh" "$repo" "$base" /usr/bin/python3 "$ns" "$digest" 2>&1 | python "$lane/bounded_log.py" "$base/child.log" 1048576
child_status=("${PIPESTATUS[@]}")
set -e
# Fixed enum receipts and bounded numeric fields only; never publish raw ADB/ASR text.
python -I "$lab/runtime-receipt.py" "$base/child.log" --diagnostic
[[ "${child_status[*]}" == "0 0" ]] || { echo "SELECTED_AAC_LAB_RUN:HOLD_CHILD";exit 1; }
python -I "$lab/runtime-receipt.py" "$base/child.log"
[[ $(grep -cx "SELECTED_AAC_LAB_CHILD:RUNTIME_COMPLETE" "$base/child.log") == 1 ]] || exit 1
qualified=1
