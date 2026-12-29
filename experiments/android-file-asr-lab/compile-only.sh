#!/usr/bin/env bash
# No downloads. A verified pinned AAR and SDK supplied explicitly; no APK creation here.
set -euo pipefail
cd "$(dirname "$0")"
: "${MEETKIT_REPO:?Exact known reviewed MeetKit checkout required}"
: "${SHERPA_AAR:?Exact official Sherpa 2.0.4 AAR required}"
: "${ECJ_JAR:?Exact ECJ 3.39.0 jar required}"
: "${KOTLIN_STDLIB:?Exact Kotlin 1.7.20 stdlib required}"
: "${SDK_ANDROID_JAR:?Verified official API35 android.jar required}"
sha256sum -c - <<<"1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc  $SHERPA_AAR"
sha1sum -c - <<<"da787c5669578ffd5324bf29c18b361904a5a1bb  $ECJ_JAR"
sha1sum -c - <<<"726594ea9ba2beb2ee113647fefa9a10f9fabe52  $KOTLIN_STDLIB"
tmp=$(mktemp -d);trap 'rm -rf -- "$tmp"' EXIT
unzip -p "$SHERPA_AAR" classes.jar > "$tmp/sherpa-classes.jar"
core="$MEETKIT_REPO/android/app/src/main/java/com/inpersonmeetkit/app"
mkdir "$tmp/core" "$tmp/classes"
# Each core file must come from the exact reviewed revision, never a mutable current working copy.
for name in LocalHebrewModelPack LocalTranscriptLab LocalTranscriptVersions LocalInstalledHebrewJob OfflineProcessingOptions SealedAacPcm NativeTimeline; do
    git -C "$MEETKIT_REPO" show "08a29670fdb719846b3adb0081511dd816a6a105:android/app/src/main/java/com/inpersonmeetkit/app/$name.java" > "$tmp/core/$name.java"
done
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -proc:none -classpath "$SDK_ANDROID_JAR:$tmp/sherpa-classes.jar:$KOTLIN_STDLIB" -d "$tmp/classes" "$tmp/core/"*.java src/com/inpersonmeetkit/app/*.java
printf '%s\n' 'Source compile only. No runtime/device/quality qualification.'
