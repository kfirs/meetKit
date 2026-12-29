#!/usr/bin/env bash
# Source-only local host and Android stub checks. No downloads, no APK/device.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${ECJ_JAR:?Supply existing ECJ jar}" "${JSON_JAR:?Supply existing org.json jar}" "${ANDROID_JAR:?Supply existing Android API35 jar}"
pkg=android/app/src/main/java/com/inpersonmeetkit/app
out=$(mktemp -d);trap 'rm -rf -- "$out"' EXIT
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -proc:none -warn:none -classpath "$JSON_JAR" -d "$out/host" \
 "$pkg/NativeTimeline.java" "$pkg/SealedAacPcm.java" "$pkg/LocalTranscriptLab.java" "$pkg/LocalTranscriptVersions.java" \
 "$pkg/OfflineProcessingOptions.java" "$pkg/LocalHebrewModelPack.java" "$pkg/LocalInstalledHebrewJob.java" \
 android/tests/LocalTranscriptLabTest.java android/tests/OfflineProcessingJobTest.java android/tests/LocalHebrewModelPackTest.java android/tests/LocalInstalledHebrewJobTest.java
for test in LocalTranscriptLabTest OfflineProcessingJobTest LocalHebrewModelPackTest LocalInstalledHebrewJobTest; do
 java -cp "$out/host:$JSON_JAR" com.inpersonmeetkit.app."$test"
done
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -proc:none -warn:none -classpath "$ANDROID_JAR" -d "$out/android" \
 "$pkg/NativeTimeline.java" "$pkg/SealedAacPcm.java" "$pkg/AndroidSealedAacDecoder.java" "$pkg/LocalTranscriptLab.java" "$pkg/LocalTranscriptVersions.java" "$pkg/AndroidPinnedHebrewAsr.java" \
 "$pkg/OfflineProcessingOptions.java" "$pkg/LocalHebrewModelPack.java" "$pkg/LocalInstalledHebrewJob.java"
echo Android-API35-source-compile-PASS
