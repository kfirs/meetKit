#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 && "${GITHUB_REPOSITORY:-}" == kfirs/meetKit && "${GITHUB_REF:-}" == refs/heads/codex/meetkit-wave2-3-adapters ]] || { echo "HOLD: unauthorized runner context"; exit 1; }
[[ -c /dev/kvm && ! -e /dev/snd ]] || { echo "HOLD: KVM unavailable or host sound device present"; exit 1; }
# Ephemeral runner's KVM only, grant runner identity access if needed.
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
  if command -v setfacl >/dev/null; then sudo setfacl -m "u:$(id -un):rw" /dev/kvm
  else sudo chgrp "$(id -gn)" /dev/kvm; sudo chmod g+rw /dev/kvm; fi
fi
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo "HOLD: KVM access failed"; exit 1; }
base=$(mktemp -d "${RUNNER_TEMP:?}/meetkit-emulator.XXXXXX")
lab="$PWD/experiments/android-capture-lab"
export HOME="$base/home" ANDROID_USER_HOME="$base/home" ANDROID_HOME="$base/sdk" ANDROID_SDK_ROOT="$base/sdk" ANDROID_AVD_HOME="$base/avd"
export PATH="$ANDROID_HOME/platform-tools:$PATH"
# No hardware audio device or PulseAudio server, virtual silence backend.
export QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetkit-ci-audio
mkdir -p "$base/tools" "$base/home" "$base/sdk/system-images/android-35/default" "$base/avd"
epid=""
cleanup(){
  if [[ -n "$epid" ]]; then
    adb -s emulator-5554 emu kill >/dev/null 2>&1 || true
    kill "$epid" 2>/dev/null || true
    wait "$epid" 2>/dev/null || true
  fi
  if [[ -x "$ANDROID_HOME/platform-tools/adb" ]]; then adb kill-server >/dev/null 2>&1 || true; fi
  rm -rf -- "$base" "$lab/build"
}
trap cleanup EXIT
download(){
  local url=$1 out=$2 pin=$3
  curl --silent --show-error --fail --location --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 20 --max-time 280 "$url" -o "$out"
  printf '%s  %s\n' "$pin" "$out" | sha1sum -c --status
}
# Official fixed manifest SHA1 pins checked; no mutable SDK manager.
download https://dl.google.com/android/repository/platform-35_r02.zip "$base/tools/platform.zip" 0bb560a90a7a2cbd0dd8348224d518b638fe7949 & p1=$!
download https://dl.google.com/android/repository/build-tools_r35_linux.zip "$base/tools/buildtools.zip" 2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc & p2=$!
download https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.39.0/ecj-3.39.0.jar "$base/tools/ecj.jar" da787c5669578ffd5324bf29c18b361904a5a1bb & p3=$!
download https://dl.google.com/android/repository/emulator-linux_x64-17302827.zip "$base/emulator.zip" 353722f5ea175d007df3dab42df06b362f51bead & p4=$!
download https://dl.google.com/android/repository/platform-tools_r37.0.4-linux.zip "$base/platform-tools.zip" ea47cb02c83c6194957d618fe62c3d68bccd7f38 & p5=$!
download https://dl.google.com/android/repository/sys-img/android/x86_64-35_r02.zip "$base/image.zip" 2d857d170c0d1b827149565da34b3383e5306f7f & p6=$!
ok=1; for p in "$p1" "$p2" "$p3" "$p4" "$p5" "$p6"; do wait "$p" || ok=0; done
((ok==1)) || { echo "HOLD: official SDK checksum/download failed"; exit 1; }
echo "Official SDK checksums verified."
unzip -q "$base/emulator.zip" -d "$ANDROID_HOME"
unzip -q "$base/platform-tools.zip" -d "$ANDROID_HOME"
unzip -q "$base/image.zip" -d "$ANDROID_HOME/system-images/android-35/default"
unzip -q "$base/tools/buildtools.zip" -d "$base/build-tools"
aapt="$base/build-tools/android-15/aapt"
if ! "$ANDROID_HOME/emulator/emulator" -accel-check >"$base/accel.log" 2>&1 || ! grep -qi 'KVM.*usable' "$base/accel.log"; then echo "HOLD: KVM acceleration unavailable"; exit 1; fi
echo "KVM hardware acceleration usable."
python "$lab/tests/test_source_boundaries.py"
python "$lab/tests/test_emulator_journey_parser.py"
python "$lab/tests/test_codec_probe.py"
python "$lab/tests/test_ci_route_control.py"
mkdir -p "$base/packet-timeline-host"
java -jar "$base/tools/ecj.jar" -source 1.8 -target 1.8 -proc:none -nowarn -d "$base/packet-timeline-host" "$lab/src/com/inpersonmeetkit/app/CaptureLabPacketTimeline.java" "$lab/tests/CaptureLabPacketTimelineTest.java"
java -cp "$base/packet-timeline-host" com.inpersonmeetkit.app.CaptureLabPacketTimelineTest
if ! MEETKIT_CAPTURE_LAB_TOOLS="$base/tools" bash "$lab/build.sh" >"$base/build.log" 2>&1; then echo "HOLD: source APK build failed"; exit 1; fi
if ! MEETKIT_CAPTURE_LAB_TOOLS="$base/tools" bash "$lab/codec/build.sh" >"$base/codec-build.log" 2>&1; then echo "HOLD: isolated codec probe build failed"; exit 1; fi
codec_apk="$lab/build/MeetKit-Synthetic-AAC-Probe.apk"
codec_digest=$(sha256sum "$codec_apk" | cut -d' ' -f1)
"$base/build-tools/android-15/apksigner" verify "$codec_apk" >/dev/null
"$base/build-tools/android-15/zipalign" -c -P 16 4 "$codec_apk"
[[ "$("$aapt" dump permissions "$codec_apk")" == "package: com.inpersonmeetkit.capturetest.codecprobe" ]] || exit 1
"$aapt" dump xmltree "$codec_apk" AndroidManifest.xml > "$base/codec-manifest.txt"
python - "$base/codec-manifest.txt" <<'VERIFY_CODEC'
import pathlib,re,sys
m=pathlib.Path(sys.argv[1]).read_text()
if re.findall(r"^      E: (activity|service|provider|receiver)\b",m,re.M)!=["activity"]:raise SystemExit(1)
VERIFY_CODEC
printf 'Codec probe APK SHA256 %s; bytes %s\n' "$codec_digest" "$(stat -c '%s' "$codec_apk")"
apk="$lab/build/MeetKit-Capture-Recorder-Check.apk"
digest=$(sha256sum "$apk" | cut -d' ' -f1)
"$base/build-tools/android-15/apksigner" verify "$apk" >/dev/null
"$base/build-tools/android-15/zipalign" -c -P 16 4 "$apk"
"$aapt" dump permissions "$apk" >"$base/permissions.txt"
"$aapt" dump xmltree "$apk" AndroidManifest.xml >"$base/manifest.txt"
python - "$base/permissions.txt" "$base/manifest.txt" <<'PY'
import pathlib,re,sys
p=pathlib.Path(sys.argv[1]).read_text();m=pathlib.Path(sys.argv[2]).read_text()
assert "package: com.inpersonmeetkit.capturetest.recordercheck" in p.splitlines()
assert set(re.findall(r"uses-permission: name='([^']+)'",p))=={"android.permission.RECORD_AUDIO","android.permission.FOREGROUND_SERVICE","android.permission.FOREGROUND_SERVICE_MICROPHONE","android.permission.POST_NOTIFICATIONS"}
assert re.findall(r"^      E: (activity|service|provider|receiver)\b",m,re.M)==["activity","service"]
assert re.search(r"E: service[^\n]*\n(?:[^\n]*\n){0,5}[^\n]*android:exported[^\n]*0x0\b",m)
assert 'android:foregroundServiceType' in m
PY
printf 'Source commit %s; fresh signed APK SHA256 %s; bytes %s\n' "$(git rev-parse HEAD)" "$digest" "$(stat -c '%s' "$apk")"
mkdir -p "$ANDROID_AVD_HOME/MeetKitCI.avd"
cat >"$ANDROID_AVD_HOME/MeetKitCI.ini" <<AVD
avd.ini.encoding=UTF-8
path=$ANDROID_AVD_HOME/MeetKitCI.avd
path.rel=avd/MeetKitCI.avd
target=android-35
AVD
cat >"$ANDROID_AVD_HOME/MeetKitCI.avd/config.ini" <<'AVD'
AvdId=MeetKitCI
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
adb start-server >/dev/null
[[ -z "$(adb devices | sed '1d' | grep -v '^$')" ]] || { echo "HOLD: unexpected existing Android device"; exit 1; }
"$ANDROID_HOME/emulator/emulator" -avd MeetKitCI -no-metrics -no-window -accel on -gpu swiftshader_indirect -no-snapshot -no-boot-anim -camera-back none -camera-front none -port 5554 >"$base/emulator.log" 2>&1 &
epid=$!
boot=0
for _ in $(seq 1 50); do
  kill -0 "$epid" 2>/dev/null || { echo "HOLD: emulator exited before boot"; exit 1; }
  if timeout 5 adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null | grep -qx 1; then boot=1; break; fi
  sleep 5
done
((boot==1)) || { echo "HOLD: emulator boot timed out"; exit 1; }
[[ "$(adb -s emulator-5554 shell getprop ro.kernel.qemu | tr -d '\r')" == 1 && "$(adb -s emulator-5554 shell getprop ro.build.version.sdk | tr -d '\r')" == 35 ]] || { echo "HOLD: unexpected Android runtime"; exit 1; }
adb -s emulator-5554 shell wm dismiss-keyguard >/dev/null 2>&1 || true
echo "Official isolated API35 emulator booted; starting file-only codec preflight."
if timeout 190 python "$lab/codec/verify.py" --serial emulator-5554 --apk "$codec_apk" --sha256 "$codec_digest" --aapt "$aapt" 2>"$base/codec-probe.err"; then
  echo "LAB_CODEC_PREFLIGHT:PASS"
  printf 'Independent synthetic file-only AAC preflight PASS; no microphone. APK SHA256 %s.\n' "$codec_digest" >>"${GITHUB_STEP_SUMMARY:?}"
else
  echo "LAB_CODEC_PREFLIGHT:HOLD"
  printf 'Independent synthetic file-only AAC preflight HOLD; capture not attempted.\n' >>"${GITHUB_STEP_SUMMARY:?}"
  exit 1
fi
# Prevent an uncontrolled screen-timeout from conflating foreground
# action qualification with deliberate KEYCODE_SLEEP qualification.
adb -s emulator-5554 shell settings put system screen_off_timeout 600000 >/dev/null
[[ "$(adb -s emulator-5554 shell settings get system screen_off_timeout | tr -d '\r')" == 600000 ]] || exit 1
echo "Starting consented virtual silence journey after independent codec preflight."
# Each journey owns a fresh install and independent evidence. A lock
# failure must not erase the prior affirmative foreground seal.
run_journey(){
  local mode=$1
  echo "LAB_JOURNEY:$mode:BEGIN"
  set +e
  timeout 240 python "$lab/tests/emulator_journey.py" --serial emulator-5554 --journey "$mode" --apk "$apk" --expected-apk-sha256 "$digest" --aapt "$aapt" --out "$base/evidence-$mode" --virtual-silence-host-mic-disabled 2>&1 \
   | tee "$base/journey-$mode.log" \
   | PYTHONPATH="$lab/tests" python -c 'import sys; from emulator_journey import safe_progress,STAGES; n=0
for line in sys.stdin:
    for marker in safe_progress([line]):
        if n<200: print(marker,flush=True); n+=1'
  local journey_statuses=("${PIPESTATUS[@]}")
  set -e
  if [[ "${journey_statuses[*]}" == "0 0 0" ]]; then
    echo "LAB_JOURNEY:$mode:PASS"
    printf 'Synthetic emulator %s journey PASS. Source: %s. APK SHA256: %s. Two verified nonempty segments and affirmative AppOps; no physical-device claim.\n' "$mode" "$(git rev-parse HEAD)" "$digest" >>"${GITHUB_STEP_SUMMARY:?}"
    return 0
  fi
  echo "LAB_JOURNEY:$mode:HOLD"
  printf 'Synthetic emulator %s journey HOLD. See fixed stage markers; not qualified.\n' "$mode" >>"${GITHUB_STEP_SUMMARY:?}"
  if grep -q 'Lab reported HOLD' "$base/journey-$mode.log"; then echo "HOLD: app reported interrupted/review/unknown state."
  elif grep -q 'RECORD_AUDIO operation evidence' "$base/journey-$mode.log"; then echo "HOLD: AppOps evidence unavailable or unexpected."
  elif grep -q 'Screen-off evidence\|Screen-on control\|Screen-off dwell' "$base/journey-$mode.log"; then echo "HOLD: exact internal display proof unavailable."
  elif grep -q 'Timed out waiting' "$base/journey-$mode.log"; then echo "HOLD: exact UI/receipt timed out."
  else echo "HOLD: synthetic emulator journey did not establish all gates."; fi
  return 1
}
# The emulator is newly created by this job. Do not adopt or delete a
# pre-existing package: prove absence before the first journey.
pkg=com.inpersonmeetkit.capturetest.recordercheck
sole_emulator(){
  [[ "$(adb -s emulator-5554 shell getprop ro.kernel.qemu | tr -d '\r')" == 1 ]] || return 1
  [[ "$(adb -s emulator-5554 shell getprop ro.build.version.sdk | tr -d '\r')" == 35 ]] || return 1
  [[ "$(adb devices | awk 'NR>1 && NF {print $1 " " $2}')" == "emulator-5554 device" ]] || return 1
}
sole_emulator || exit 1
initial_packages=$(adb -s emulator-5554 shell pm list packages "$pkg" | tr -d '\r') || exit 1
[[ -z "$initial_packages" ]] || exit 1
fresh_lab(){
  # A failing route is recorded first. Clean only its own synthetic install,
  # and require affirmative inactive AppOps twice after force-stop; unknown,
  # absent history on an installed package, or still running means HOLD.
  sole_emulator || return 1
  local packages status
  packages=$(adb -s emulator-5554 shell pm list packages "$pkg" | tr -d '\r') || return 1
  if [[ -z "$packages" ]]; then
    echo "LAB_CLEANUP:ABSENT"
    return 0
  fi
  [[ "$packages" == "package:$pkg" ]] || return 1
  adb -s emulator-5554 shell am force-stop "$pkg" >/dev/null 2>"$base/cleanup-stop.err" || return 1
  for _ in 1 2; do
    status=$(timeout 5 adb -s emulator-5554 shell cmd appops get "$pkg" RECORD_AUDIO 2>"$base/cleanup-ops.err" | PYTHONPATH="$lab/tests" python -c 'import sys; from emulator_journey import appops_running; print("INACTIVE" if appops_running(sys.stdin.buffer.read()) is False else "UNCONFIRMED")') || return 1
    [[ "$status" == INACTIVE ]] || return 1
    sleep 1
  done
  echo "LAB_CLEANUP:INACTIVE"
  [[ "$(adb -s emulator-5554 uninstall "$pkg" 2>"$base/cleanup-uninstall.err" | tr -d '\r')" == Success ]] || return 1
  packages=$(adb -s emulator-5554 shell pm list packages "$pkg" | tr -d '\r') || return 1
  [[ -z "$packages" ]] || return 1
  timeout 5 adb -s emulator-5554 shell cmd statusbar collapse >/dev/null 2>&1 || return 1
  timeout 5 adb -s emulator-5554 shell input keyevent 224 >/dev/null 2>&1 || return 1
  timeout 5 adb -s emulator-5554 shell wm dismiss-keyguard >/dev/null 2>&1 || return 1
  echo "LAB_JOURNEY:fresh_synthetic_install:PASS"
}
record_skip(){
  local mode=$1
  echo "LAB_JOURNEY:$mode:SKIPPED"
  printf 'Synthetic emulator %s journey SKIPPED: safety prerequisite or independent control proof unavailable.\n' "$mode" >>"${GITHUB_STEP_SUMMARY:?}"
}
foreground_ok=0;notification_ok=0;lock_ok=0
if run_journey foreground; then foreground_ok=1; fi
# Notification route is independent even when foreground is HOLD. Never
# treat its success as proof of in-app control delivery.
if ! fresh_lab; then
  echo "LAB_CLEANUP:HOLD"
  record_skip notification;record_skip lock;exit 1
fi
if run_journey notification; then notification_ok=1; fi
if ((foreground_ok==0 && notification_ok==0)); then record_skip lock;exit 1; fi
# For a separate lock run, at least one recording/control journey must
# have sealed successfully, and the immediately preceding synthetic
# package must again be proved cleanly stopped and removed.
if ! fresh_lab; then echo "LAB_CLEANUP:HOLD";record_skip lock;exit 1;fi
if run_journey lock; then lock_ok=1;fi
if ((foreground_ok==1 && notification_ok==1 && lock_ok==1)); then
  echo "PASS: independent foreground, notification and screen-off synthetic qualification; no physical-device claim."
else
  echo "HOLD: one or more independent synthetic journeys unqualified."
  exit 1
fi
