#!/usr/bin/env bash
# Explicitly build a separate permission-free, synthetic native UI app.
# No production capture, transport or storage class is included in the DEX.
set -euo pipefail
cd "$(dirname "$0")"
: "${JAVA_HOME:?Set JAVA_HOME to JDK 17}"
: "${ANDROID_HOME:?Set ANDROID_HOME to Android SDK with API 35 and build-tools 35.0.0}"
export PATH="$JAVA_HOME/bin:$PATH"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
bt="$ANDROID_HOME/build-tools/35.0.0"
out=build/living-demo
mkdir -p "$out/classes"
find "$out/classes" -name '*.class' -delete
src=app/src/main/java/com/inpersonmeetkit/app
javac --release 8 -classpath "$sdk" -d "$out/classes" "$src/LivingMeetingDemoState.java" "$src/LivingMeetingDemoGraphics.java" "$src/LivingMeetingDemoActivity.java"
"$bt/aapt2" compile --dir app/src/main/res -o "$out/resources.zip"
"$bt/aapt2" link -I "$sdk" --manifest demo/AndroidManifest.xml --min-sdk-version 26 --target-sdk-version 35 --version-code 2 --version-name 0.3-demo -o "$out/base.apk" "$out/resources.zip"
mapfile -t classes < <(find "$out/classes" -name '*.class')
"$bt/d8" --min-api 26 --lib "$sdk" --output "$out" "${classes[@]}"
(cd "$out" && zip -q base.apk classes.dex)
"$bt/zipalign" -f -p 4 "$out/base.apk" "$out/aligned.apk"
keystore="${MEETKIT_DEMO_DEBUG_KEYSTORE:-$HOME/.android/meetkit-living-demo-debug.jks}"
if [[ ! -f "$keystore" ]]; then
    mkdir -p "$(dirname "$keystore")"
    keytool -genkeypair -keystore "$keystore" -storepass android -alias androiddebugkey -keypass android -dname "CN=Android Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 365
fi
"$bt/apksigner" sign --ks "$keystore" --ks-pass pass:android --key-pass pass:android --out "$out/MeetKit-Living-Demo.apk" "$out/aligned.apk"
"$bt/apksigner" verify --verbose "$out/MeetKit-Living-Demo.apk"
"$bt/zipalign" -c 4 "$out/MeetKit-Living-Demo.apk"
permissions=$("$bt/aapt" dump permissions "$out/MeetKit-Living-Demo.apk")
printf '%s\n' "$permissions"
if grep -q uses-permission <<<"$permissions"; then echo "Unexpected demo permission" >&2; exit 1; fi
sha256sum "$out/MeetKit-Living-Demo.apk"
