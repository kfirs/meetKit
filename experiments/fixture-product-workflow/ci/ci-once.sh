#!/usr/bin/env bash
# One-shot isolated permissionless synthetic journal/ASR/local signed return test.
set -euo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
repo=$PWD;lane="$repo/experiments/fixture-product-workflow";shared="$repo/experiments/product-ui-smoke";prior="$repo/experiments/product-transcription-smoke"
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 && "${GITHUB_REPOSITORY:-}" == kfirs/meetKit && "${GITHUB_REF:-}" == refs/heads/codex/meetkit-fixture-product-workflow-scripted && "${GITHUB_EVENT_NAME:-}" == push && "${GITHUB_RUN_ATTEMPT:-}" == 1 ]] || { echo FIXTURE_WORKFLOW:HOLD_CONTEXT;exit 1; }
[[ "${MEETKIT_APPROVED_PARENT:-}" =~ ^[0-9a-f]{40}$ && "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ && "$(git rev-parse HEAD)" == "$GITHUB_SHA" && "$(git show -s --format=%P HEAD)" == "$MEETKIT_APPROVED_PARENT" ]] || { echo FIXTURE_WORKFLOW:HOLD_REVISION;exit 1; }
python - "${GITHUB_EVENT_PATH:?}" "$MEETKIT_APPROVED_PARENT" "$GITHUB_SHA" <<'PY' >/dev/null
import json,sys
e=json.load(open(sys.argv[1]));assert e.get("before")==sys.argv[2] and e.get("after")==sys.argv[3] and not e.get("forced") and not e.get("deleted")
PY
[[ -c /dev/kvm && ! -e /dev/snd ]] && ! compgen -G '/dev/video*' >/dev/null || { echo FIXTURE_WORKFLOW:HOLD_HARDWARE;exit 1; }
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then sudo setfacl -m "u:$(id -un):rw" /dev/kvm;fi
[[ -r /dev/kvm && -w /dev/kvm ]] || exit 1
base=$(mktemp -d "${RUNNER_TEMP:?}/meetmekit-permissionless.XXXXXX"); ns="meetmekit-fixture-${base##*.}";ns_created=0;qualified=0
export HOME="$base/home" ANDROID_USER_HOME="$base/home" ANDROID_HOME="$base/sdk" ANDROID_SDK_ROOT="$base/sdk" ANDROID_AVD_HOME="$base/avd"
mkdir -p "$HOME" "$ANDROID_AVD_HOME" "$base/tools" "$base/tmp" "$ANDROID_HOME/system-images/android-35/default"
cleanup(){
 local rc=$? failed=0 pids;trap - EXIT;set +e
 if ((ns_created));then
   pids=$(timeout -k 2 5 sudo ip netns pids "$ns") || failed=1
   if [[ -n "$pids" ]];then
    if [[ "$pids" =~ ^[0-9[:space:]]+$ ]];then
     timeout -k 2 5 sudo kill -TERM $pids >/dev/null 2>&1 || true;sleep 2
     pids=$(timeout -k 2 5 sudo ip netns pids "$ns") || failed=1
     if [[ -n "$pids" && "$pids" =~ ^[0-9[:space:]]+$ ]];then timeout -k 2 5 sudo kill -KILL $pids >/dev/null 2>&1 || true;sleep 2;fi
    else failed=1;fi
   fi
   pids=$(timeout -k 2 5 sudo ip netns pids "$ns") || failed=1;[[ -z "$pids" ]] || failed=1
   if ((failed==0));then timeout -k 2 5 sudo ip netns del "$ns" >/dev/null 2>&1 || failed=1;fi
 fi
 if ((failed==0));then timeout -k 2 10 rm -rf -- "$base" || failed=1;fi
 if ((failed));then echo FIXTURE_WORKFLOW:HOLD_TEARDOWN;exit 1;fi
 echo FIXTURE_WORKFLOW:TEARDOWN_COMPLETE
 if ((rc==0&&qualified==1));then echo FIXTURE_WORKFLOW:PASS;fi
 exit "$rc"
}
trap cleanup EXIT
# Exact serial SDK pins and fixed R4 source assets from reviewed repository, no user input.
python "$repo/experiments/full-journey-debug/download_pinned_sdk.py" "$base" || { echo FIXTURE_WORKFLOW:HOLD_SDK;exit 1; }
echo FIXTURE_WORKFLOW:SDK_PINNED
unzip -q "$base/emulator.zip" -d "$ANDROID_HOME"
unzip -q "$base/platform-tools.zip" -d "$ANDROID_HOME"
unzip -q "$base/image.zip" -d "$ANDROID_HOME/system-images/android-35/default"
mkdir "$base/lab";cp -a "$lane/." "$base/lab/";cp -a "$prior/assets" "$base/lab/assets"
cp "$prior/"{acquire.py,prepare-x86-assets.py,model-manifest.json} "$base/lab/"
mkdir "$base/lab/tools";cp "$base/tools/"{platform.zip,buildtools.zip,ecj.jar} "$base/lab/tools/"
# Preserve only finite stage markers even if private build output is discarded.
set +e
(cd "$base/lab"
  python acquire.py || { echo FIXTURE_BUILD:HOLD_TOOL_ACQUIRE;exit 1; }
  echo FIXTURE_BUILD:TOOL_ACQUIRE:PASS
  python prepare-x86-assets.py --fresh-assets-dir "$base/lab-assets" --fetch-pinned-public-model || { echo FIXTURE_BUILD:HOLD_MODEL_STAGE;exit 1; }
  echo FIXTURE_BUILD:MODEL_STAGE:PASS
  bash build-x86.sh "$repo" "$base/lab-assets" "$base/build"
) 2>&1 | python "$shared/bounded_log.py" "$base/build.log" 1048576
build_status=("${PIPESTATUS[@]}");set -e
grep -E '^FIXTURE_BUILD:((TOOL_ACQUIRE|MODEL_STAGE|ASSETS|TOOLS|EXTRACT|SOURCE_PINS|JAVA_COMPILE|RESOURCE_LINK|DEX|DEX_PACKAGE|ALIGN|SIGN|VERIFY|PERMISSIONS):PASS|HOLD_(SETUP|TOOL_ACQUIRE|MODEL_STAGE|ASSETS|TOOLS|EXTRACT|SOURCE_PINS|JAVA_COMPILE|RESOURCE_LINK|DEX|DEX_PACKAGE|ALIGN|SIGN|VERIFY|PERMISSIONS))$' "$base/build.log" | tail -16 || true
[[ "${build_status[*]}" == "0 0" ]] || { echo FIXTURE_WORKFLOW:HOLD_BUILD;exit 1; }

apk="$base/build/lab-debug.apk";bt="$base/build/buildtools/android-15"
[[ "$("$bt/aapt" dump permissions "$apk")" == 'package: com.inpersonmeetkit.fixtureproductjourneylab' ]] || { echo FIXTURE_WORKFLOW:HOLD_PERMISSION;exit 1; }
"$bt/aapt" dump xmltree "$apk" AndroidManifest.xml >"$base/manifest.txt"
python "$lane/ci/verify-package.py" "$base/manifest.txt" || { echo FIXTURE_WORKFLOW:HOLD_MANIFEST;exit 1; }
digest=$(sha256sum "$apk"|cut -d' ' -f1);echo "FIXTURE_WORKFLOW:PACKAGE_PASS SHA256=$digest"
timeout -k 2 5 sudo ip netns add "$ns" >/dev/null 2>&1;ns_created=1
timeout -k 2 5 sudo ip netns exec "$ns" ip link set lo up
host_links=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o link show)
host4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 route show table all)
host6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 route show table all)
hostaddr4=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -4 address show)
hostaddr6=$(timeout -k 2 5 sudo ip netns exec "$ns" ip -o -6 address show)
PYTHONPATH="$repo/android/tests" python - "$host_links" "$hostaddr4" "$hostaddr6" "$host4" "$host6" <<'PYNET' >/dev/null
import sys
from product_settings_smoke import verify_isolated_network
verify_isolated_network(*sys.argv[1:])
PYNET
echo FIXTURE_WORKFLOW:ISOLATED
set +e
timeout -k 10 950 sudo ip netns exec "$ns" runuser -u "$(id -un)" -- env -i HOME="$HOME" ANDROID_HOME="$ANDROID_HOME" ANDROID_SDK_ROOT="$ANDROID_HOME" ANDROID_USER_HOME="$HOME" ANDROID_AVD_HOME="$ANDROID_AVD_HOME" PATH="$ANDROID_HOME/platform-tools:/usr/local/bin:/usr/bin:/bin" QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetmekit-ui-audio bash "$lane/ci/child.sh" "$repo" "$base" "$ns" "$(command -v python)" 2>&1 | python "$shared/bounded_log.py" "$base/child.log" 1048576
rc=("${PIPESTATUS[@]}");set -e
grep -E '^FIXTURE_DETAIL:(SCRIPTED_(TARGET|PREVIEW|CONSENT|RECEIPT_OBSERVED|RECEIPT_VERIFIED|CHECK_SENT|RESULT_OBSERVED)|MANUAL_(TARGET|PREVIEW|CONSENT)):PASS$' "$base/child.log" | tail -16 || true
grep -E '^FIXTURE_ADMISSION:((BOUNDARY|START_COMMAND|OWN_WINDOW|READY_UI):PASS|HOLD_(GATE|COMMAND|DEVICE_INVENTORY|DEVICE_IDENTITY|PERMISSION|HOST_BOUNDARY|GRPC_ARGV|GRPC_LISTENER|WINDOW_READ|WINDOW_MISSING|WINDOW_DUPLICATE|WINDOW_NONE|WINDOW_FOREIGN|WINDOW_MALFORMED|APP_MISSING|APP_DUPLICATE|APP_NONE|APP_FOREIGN|APP_MALFORMED|UI_DUMP|UI_TREE|UI_STATUS|LAUNCH_COMMAND|LAUNCH_READY_TIMEOUT|STATUS_TIMEOUT|APP_HELD|APP_RESTART_REQUIRED|APP_CANCELED|APP_NO_SPEECH|TARGET|TARGET_AMBIGUOUS|MODAL_PREVIEW|TARGET_BOUNDS|TARGET_CLIPPED|TARGET_UNDERSIZED|TARGET_CHANGED|SCROLL_REGION|INSETS|RECEIPT_ORACLE|JOURNAL_ORACLE|RESULT_VIEW|JOURNAL_CHANGED|MODAL_TARGET))$' "$base/child.log" | tail -16 || true
grep -E '^FIXTURE_(CHILD:(BOOT|INSTALL|HOLD_[A-Z_]{1,32})|JOURNEY:([A-Z_0-9]{1,40}:PASS|HOLD_[A-Z_]{1,32}))$' "$base/child.log" | tail -24 || true
[[ "${rc[*]}" == "0 0" ]] || { echo FIXTURE_WORKFLOW:HOLD_RUNTIME;exit 1; }
python "$lane/ci/receipt.py" "$base/child.log" || { echo FIXTURE_WORKFLOW:HOLD_RECEIPT;exit 1; }
qualified=1
