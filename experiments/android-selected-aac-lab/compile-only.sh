#!/usr/bin/env bash
# Explicit existing pinned artifacts; compile source only. No downloads/model/APK/device.
set -euo pipefail
cd "$(dirname "$0")"
repo=${1:?exact reviewed repository};aar=${2:?pinned Sherpa AAR};sdkzip=${3:?pinned API35 platform zip};ecj=${4:?pinned ECJ};kotlin=${5:?pinned stdlib}
[[ $# == 5 ]] || exit 1
[[ "$(git -C "$repo" rev-parse HEAD)" == 7f7ebf03ab52b85793911acd12ece3414c829c9c ]] || exit 1
sha256sum -c - <<<"1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc  $aar"
sha1sum -c - <<SUM
0bb560a90a7a2cbd0dd8348224d518b638fe7949  $sdkzip
da787c5669578ffd5324bf29c18b361904a5a1bb  $ecj
726594ea9ba2beb2ee113647fefa9a10f9fabe52  $kotlin
SUM
tmp=$(mktemp -d);trap 'rm -rf -- "$tmp"' EXIT
unzip -q "$sdkzip" -d "$tmp/platform";unzip -p "$aar" classes.jar > "$tmp/sherpa.jar"
sha256sum -c - <<<"9a265f3a7f9e3c28aaa2f7922f4725d33b4b0b7e72f565851b841e0333dfd4b3  $tmp/sherpa.jar"
mkdir "$tmp/core" "$tmp/classes"
for row in \
"LocalHebrewModelPack bb4678ca11b7c4da87beaeb5164c1a4fde9da94d" \
"LocalTranscriptLab 50e5929afc703813ab45a67b7a96664bc21d10d0" \
"LocalTranscriptVersions 75cafb07392764c5fe1c66c96984e3ccce180254" \
"LocalInstalledHebrewJob 259e745c1203f555027f7318b88adc7334d2a686" \
"OfflineProcessingOptions 867896a7ed63ae9d2a12d5eb0f5877d203547117" \
"SealedAacPcm 35b3c3edef3aa6995c50ae9fa82b46e3a70883ba" \
"NativeTimeline 5db63bf79f2fb8b9af40fa7da264d72173497eea" \
"LegacyAacPacketTimeline 7d15b39df3b45257b1b38a810789670d63de33d1";do
 read -r name hash <<<"$row"
 src="$repo/android/app/src/main/java/com/inpersonmeetkit/app/$name.java"
 [[ -f "$src" && ! -L "$src" && "$(git hash-object "$src")" == "$hash" ]] || exit 1
 cp "$src" "$tmp/core/$name.java"
done
java -jar "$ecj" -1.8 -proc:none -bootclasspath "$tmp/platform/android-35/android.jar:$tmp/platform/android-35/core-for-system-modules.jar" -classpath "$tmp/sherpa.jar:$kotlin" -d "$tmp/classes" "$tmp/core/"*.java src/com/inpersonmeetkit/app/*.java
printf 'TYPED_SOURCE_COMPILE:PASS %s classes; no actual native inference or APK.\n' "$(find "$tmp/classes/com/inpersonmeetkit/app" -type f -name '*.class' | wc -l)"
