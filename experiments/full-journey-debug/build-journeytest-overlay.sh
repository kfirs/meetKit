#!/usr/bin/env bash
# Explicit disposable x86_64 test overlay, not a release build or user APK.
set -euo pipefail
repo=$(realpath "$1");base=$(realpath "$2")
lane="$repo/experiments/product-transcription-smoke"; shared="$repo/experiments/product-ui-smoke"
sdk="$base/platform/android-35/android.jar";bt="$base/bt/android-15";app="$repo/android/app/src/main"
[[ "$repo" != / && "$base" != / && ! -e "$base/apk" && -f "$sdk" && -x "$bt/aapt2" ]] || exit 1
cd "$lane"
# Exact previously pinned official source acquisition; never invoked from app.
mkdir -p tools
cp "$base/tools/platform.zip" tools/platform.zip
cp "$base/tools/buildtools.zip" tools/buildtools.zip
cp "$base/tools/ecj.jar" tools/ecj.jar
python acquire.py
python prepare-x86-assets.py --fresh-assets-dir "$base/transcript-lab-assets" --fetch-pinned-public-model
mkdir -p "$base/product-transcript-assets" "$base/classes" "$base/apk/lib/x86_64"
# Only model/license files in test APK; no fixture audio bundled in product.
cp -a "$base/transcript-lab-assets/models" "$base/product-transcript-assets/models"
cp -a "$base/transcript-lab-assets/licenses" "$base/product-transcript-assets/licenses"
cp "$base/transcript-lab-assets/NOTICES.txt" "$base/product-transcript-assets/NOTICES.txt"
unzip -p tools/sherpa.aar classes.jar > "$base/sherpa-classes.jar"
for lib in libsherpa-onnx-jni.so libonnxruntime.so;do unzip -p tools/sherpa.aar "jni/x86_64/$lib" > "$base/apk/lib/x86_64/$lib";done
sha256sum -c - <<SUM
9a265f3a7f9e3c28aaa2f7922f4725d33b4b0b7e72f565851b841e0333dfd4b3  $base/sherpa-classes.jar
cb12a3815a347ab7b2f36a9d2fcbd5f328ee2726af841903a699e3f855368b85  $base/apk/lib/x86_64/libsherpa-onnx-jni.so
087e84297cad64acb823c3d901d6e0cc934e91add7cdb20da802cd1c0bea5c3e  $base/apk/lib/x86_64/libonnxruntime.so
SUM
mapfile -t sources < <(find "$app/java" -name '*.java' -type f | sort)
java -jar "$base/tools/ecj.jar" -1.8 -proc:none -bootclasspath "$sdk:$base/platform/android-35/core-for-system-modules.jar" -classpath "$base/sherpa-classes.jar:tools/kotlin-stdlib.jar" -d "$base/classes" "${sources[@]}" "$lane/src/com/inpersonmeetkit/app/LegacyPinnedRuntimeSpike.java"
cp "$app/AndroidManifest.xml" "$base/AndroidManifest.xml"
"$bt/aapt2" compile --dir "$app/res" -o "$base/resources.zip"
"$bt/aapt2" link -I "$sdk" --manifest "$base/AndroidManifest.xml" --debug-mode --min-sdk-version 26 --target-sdk-version 35 --version-code 3 --version-name 0.1 -A "$base/product-transcript-assets" -0 onnx -o "$base/apk/base.apk" "$base/resources.zip"
mapfile -t classes < <(find "$base/classes" -name '*.class' -type f | sort)
"$bt/d8" --min-api 26 --lib "$sdk" --output "$base/apk" "${classes[@]}" "$base/sherpa-classes.jar" tools/kotlin-stdlib.jar tools/kotlin-stdlib-jdk7.jar tools/kotlin-stdlib-jdk8.jar
(cd "$base/apk" && zip -q base.apk classes*.dex lib/x86_64/libsherpa-onnx-jni.so lib/x86_64/libonnxruntime.so)
"$bt/zipalign" -f -P 16 4 "$base/apk/base.apk" "$base/apk/aligned.apk"
keytool -genkeypair -keystore "$base/ephemeral-ui.jks" -storepass android -alias androiddebugkey -keypass android -dname "CN=MeetMeKit Disposable Synthetic Journey Debug" -keyalg RSA -keysize 2048 -validity 2
"$bt/apksigner" sign --ks "$base/ephemeral-ui.jks" --ks-pass pass:android --key-pass pass:android --out "$base/apk/journeytest-debug.apk" "$base/apk/aligned.apk"
"$bt/apksigner" verify "$base/apk/journeytest-debug.apk"
"$bt/zipalign" -c -P 16 4 "$base/apk/journeytest-debug.apk"
"$bt/aapt" dump permissions "$base/apk/journeytest-debug.apk" >"$base/permissions.txt"
"$bt/aapt" dump xmltree "$base/apk/journeytest-debug.apk" AndroidManifest.xml >"$base/manifest.txt"
"$bt/aapt" dump xmltree "$base/apk/journeytest-debug.apk" res/xml/journeytest_network_security.xml >"$base/network-security.txt"
"$bt/aapt" dump badging "$base/apk/journeytest-debug.apk" >"$base/badging.txt"
python "$repo/experiments/full-journey-debug/verify_journeytest_package.py" "$app/AndroidManifest.xml" "$app/res/xml/journeytest_network_security.xml" "$base/permissions.txt" "$base/manifest.txt" "$base/network-security.txt" "$base/badging.txt"
echo "JOURNEYTEST_DEBUG_OVERLAY:PACKAGE_VERIFIED"
