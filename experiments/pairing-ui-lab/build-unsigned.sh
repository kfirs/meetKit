#!/usr/bin/env bash
# Scoped source subset, no signing, tools acquisition, ADB or network.
set -euo pipefail
[[ $# == 4 ]] || { echo "Usage: build-unsigned.sh SDK_ANDROID_JAR SDK_CORE_JAR BUILD_TOOLS ECJ_JAR" >&2; exit 2; }
sdk=$(realpath "$1"); core=$(realpath "$2"); bt=$(realpath "$3"); ecj=$(realpath "$4")
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/meetmekit-pairing-ui.XXXXXXXX")
mkdir "$out/classes" "$out/dex"
base="$repo/android/app/src/main/java/com/inpersonmeetkit/app"
sources=()
for name in PairingPanelSession PairingSettingsPanel PairingSettingsController PairingSettingsClientAdapter AgentTranscriptHandoff NativeTimeline ServerOrigin ConfiguredAgentEnrollment ConfiguredAgentPairingStatus ConfiguredAgentTransport SelectedTranscriptDispatchFence BoundedAgentCall AndroidSelectedTranscriptDirectorySync; do sources+=("$base/$name.java"); done
for name in PairingFixtureActivity PairingFixtureBinding PairingFixtureDb FixtureActorGate; do sources+=("$here/src/com/inpersonmeetkit/app/$name.java"); done
"$bt/aapt2" link -I "$sdk" --manifest "$here/AndroidManifest.xml" --min-sdk-version 29 --target-sdk-version 35 --version-code 1 --version-name 0.1 -o "$out/base.apk"
java -jar "$ecj" -1.8 -proc:none -warn:none -bootclasspath "$sdk:$core" -d "$out/classes" "${sources[@]}"
find "$out/classes" -name '*.class' -print0 | LC_ALL=C sort -z > "$out/classes.list"
mapfile -d '' -t classes < "$out/classes.list"; [[ "${#classes[@]}" -gt 0 ]]
"$bt/d8" --min-api 29 --lib "$sdk" --output "$out/dex" "${classes[@]}"
(cd "$out/dex" && zip -q ../base.apk classes*.dex)
"$bt/zipalign" -f -p 4 "$out/base.apk" "$out/pairing-lab-unsigned.apk"
"$bt/zipalign" -c 4 "$out/pairing-lab-unsigned.apk"
"$bt/aapt" dump badging "$out/pairing-lab-unsigned.apk" | grep -E "^(package:|sdkVersion|targetSdkVersion|launchable-activity)"
if "$bt/aapt" dump permissions "$out/pairing-lab-unsigned.apk" | grep -q 'uses-permission'; then echo "Fixture permissions held";exit 2;fi
if "$bt/apksigner" verify "$out/pairing-lab-unsigned.apk" >/dev/null 2>&1; then echo "Unexpected signing";exit 2;fi
sha256sum "$out/pairing-lab-unsigned.apk"
