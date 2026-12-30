#!/usr/bin/env bash
# Build and sign a debug APK using local official Android tools; no Gradle downloads.
set -euo pipefail
cd "$(dirname "$0")"
: "${JAVA_HOME:?Set JAVA_HOME to JDK 17}"
: "${ANDROID_HOME:?Set ANDROID_HOME to Android SDK with API 35 and build-tools 35.0.0}"
export PATH="$JAVA_HOME/bin:$PATH"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
bt="$ANDROID_HOME/build-tools/35.0.0"
out=build/manual
mkdir -p "$out/classes"
find "$out/classes" -name '*.class' -delete
mapfile -t sources < <(find app/src/main/java -name '*.java')
javac --release 8 -classpath "$sdk" -d "$out/classes" "${sources[@]}"
sed 's/<manifest /<manifest package="com.inpersonmeetkit.app" /' app/src/main/AndroidManifest.xml > "$out/AndroidManifest.xml"
"$bt/aapt2" compile --dir app/src/main/res -o "$out/resources.zip"
"$bt/aapt2" link -I "$sdk" --manifest "$out/AndroidManifest.xml" --min-sdk-version 26 --target-sdk-version 35 --version-code 2 --version-name 0.1 --java "$out" -o "$out/base.apk" "$out/resources.zip"
mapfile -t classes < <(find "$out/classes" -name '*.class')
"$bt/d8" --min-api 26 --lib "$sdk" --output "$out" "${classes[@]}"
(cd "$out" && zip -q base.apk classes.dex)
"$bt/zipalign" -f -p 4 "$out/base.apk" "$out/aligned.apk"
keystore="${MEETKIT_DEBUG_KEYSTORE:-$HOME/.android/inpersonmeetkit-debug.jks}"
if [[ ! -f "$keystore" ]]; then
  mkdir -p "$(dirname "$keystore")"
  keytool -genkeypair -keystore "$keystore" -storepass android -alias androiddebugkey -keypass android -dname "CN=Android Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 365
fi
"$bt/apksigner" sign --ks "$keystore" --ks-pass pass:android --key-pass pass:android --out "$out/inPersonMeetKit-debug.apk" "$out/aligned.apk"
"$bt/apksigner" verify --verbose "$out/inPersonMeetKit-debug.apk"
"$bt/zipalign" -c -v 4 "$out/inPersonMeetKit-debug.apk"
sha256sum "$out/inPersonMeetKit-debug.apk"
