#!/usr/bin/env bash
# Build separate debug experiment after explicitly preparing verified local assets.
set -euo pipefail
cd "$(dirname "$0")"
asset_stage=$(mktemp -d)
trap 'rm -rf -- "$asset_stage"' EXIT
python verify-assets.py --stage "$asset_stage"
python acquire.py
unzip -qo tools/platform.zip -d tools/platform
unzip -qo tools/buildtools.zip -d tools/buildtools
unzip -p tools/sherpa.aar classes.jar > tools/classes.jar
rm -rf build/classes; mkdir -p build/classes build/lib/arm64-v8a
for lib in libsherpa-onnx-jni.so libonnxruntime.so; do unzip -p tools/sherpa.aar "jni/arm64-v8a/$lib" > "build/lib/arm64-v8a/$lib"; done
sdk=tools/platform/android-35/android.jar; bt=tools/buildtools/android-15
java -jar tools/ecj.jar -source 1.8 -target 1.8 -proc:none -classpath "$sdk:tools/classes.jar:tools/kotlin-stdlib.jar" -d build/classes src/com/inpersonmeetkit/asrtest/BenchmarkActivity.java
"$bt/aapt2" link -I "$sdk" --manifest AndroidManifest.xml --min-sdk-version 26 --target-sdk-version 35 --version-code 1 --version-name 0.1-lab -A "$asset_stage" -0 onnx -0 wav -o build/base.apk
"$bt/d8" --min-api 26 --lib "$sdk" --output build build/classes/com/inpersonmeetkit/asrtest/*.class tools/classes.jar tools/kotlin-stdlib.jar tools/kotlin-stdlib-jdk7.jar tools/kotlin-stdlib-jdk8.jar
(cd build && zip -q base.apk classes.dex lib/arm64-v8a/libsherpa-onnx-jni.so lib/arm64-v8a/libonnxruntime.so)
"$bt/zipalign" -f -P 16 4 build/base.apk build/aligned.apk
if [[ ! -f build/lab-debug.jks ]]; then keytool -genkeypair -keystore build/lab-debug.jks -storepass android -alias androiddebugkey -keypass android -dname "CN=MeetKit Offline ASR Lab Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 365; fi
"$bt/apksigner" sign --ks build/lab-debug.jks --ks-pass pass:android --key-pass pass:android --out build/MeetKit-ASR-Lab-arm64.apk build/aligned.apk
"$bt/apksigner" verify --verbose build/MeetKit-ASR-Lab-arm64.apk
"$bt/zipalign" -c -P 16 4 build/MeetKit-ASR-Lab-arm64.apk
"$bt/aapt" dump permissions build/MeetKit-ASR-Lab-arm64.apk
sha256sum build/MeetKit-ASR-Lab-arm64.apk
