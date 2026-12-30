#!/usr/bin/env bash
# Build separately signed ephemeral test-only responder; never packaged in MeetMeKit.
set -euo pipefail
repo=$1;base=$2
lane="$repo/experiments/product-camera-provider-smoke/fixture"
sdk="$base/platform/android-35/android.jar";bt="$base/bt/android-15"
mkdir "$base/camera-fixture-classes" "$base/camera-fixture-dex"
java -jar "$base/tools/ecj.jar" -1.8 -proc:none -bootclasspath "$sdk:$base/platform/android-35/core-for-system-modules.jar" -d "$base/camera-fixture-classes" "$lane/SyntheticCameraActivity.java" "$lane/FixtureLiveness.java"
"$bt/d8" --min-api 35 --lib "$sdk" --output "$base/camera-fixture-dex" "$base/camera-fixture-classes/com/meetmekit/syntheticcamera/"*.class
"$bt/aapt2" link -I "$sdk" --manifest "$lane/AndroidManifest.xml" --debug-mode --min-sdk-version 35 --target-sdk-version 35 --version-code 1 --version-name 1 -o "$base/camera-fixture-dex/base.apk"
(cd "$base/camera-fixture-dex" && zip -q base.apk classes.dex)
"$bt/zipalign" -f -P 16 4 "$base/camera-fixture-dex/base.apk" "$base/camera-fixture-dex/aligned.apk"
keytool -genkeypair -keystore "$base/ephemeral-camera-fixture.jks" -storepass android -alias disposablefixture -keypass android -dname "CN=Disposable synthetic camera fixture" -keyalg RSA -keysize 2048 -validity 2
"$bt/apksigner" sign --ks "$base/ephemeral-camera-fixture.jks" --ks-pass pass:android --key-pass pass:android --out "$base/apk/camera-fixture-debug.apk" "$base/camera-fixture-dex/aligned.apk"
"$bt/apksigner" verify "$base/apk/camera-fixture-debug.apk"
"$bt/zipalign" -c -P 16 4 "$base/apk/camera-fixture-debug.apk"
"$bt/aapt" dump permissions "$base/apk/camera-fixture-debug.apk" >"$base/camera-fixture-permissions.txt"
# No CAMERA/RECORD_AUDIO/INTERNET or any requested permission.
[[ "$(cat "$base/camera-fixture-permissions.txt")" == "package: com.meetmekit.syntheticcamera" ]]
"$bt/aapt" dump badging "$base/apk/camera-fixture-debug.apk" >"$base/camera-fixture-badging.txt"
"$bt/aapt" dump xmltree "$base/apk/camera-fixture-debug.apk" AndroidManifest.xml >"$base/camera-fixture-manifest.txt"
grep -Eq '^ +A: android:label\(0x[0-9a-f]+\)="MeetMeKit synthetic camera fixture" \(Raw: "MeetMeKit synthetic camera fixture"\)$' "$base/camera-fixture-manifest.txt"
grep -Eq '^ +A: android:name\(0x[0-9a-f]+\)="android.media.action.IMAGE_CAPTURE" \(Raw: "android.media.action.IMAGE_CAPTURE"\)$' "$base/camera-fixture-manifest.txt"
[[ $(grep -c '^      E: activity ' "$base/camera-fixture-manifest.txt") == 1 ]]
[[ $(grep -c '^    E: instrumentation ' "$base/camera-fixture-manifest.txt") == 1 ]]
grep -Eq '^ +A: android:targetPackage\(0x[0-9a-f]+\)="com.meetmekit.syntheticcamera" \(Raw: "com.meetmekit.syntheticcamera"\)$' "$base/camera-fixture-manifest.txt"
grep -Eq '^ +A: android:name\(0x[0-9a-f]+\)=".FixtureLiveness" \(Raw: ".FixtureLiveness"\)$' "$base/camera-fixture-manifest.txt"
grep -qx 'application-debuggable' "$base/camera-fixture-badging.txt"
echo CAMERA_FIXTURE_PACKAGE:PASS
