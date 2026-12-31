#!/usr/bin/env bash
# Build a debug APK using local official Android tools; no Gradle downloads.
# Default behavior still uses the existing development signer's explicit path.
set -euo pipefail
cd "$(dirname "$0")"
unsigned=false
if (($#)); then
  [[ $# -eq 1 && "$1" == --unsigned ]] || { echo 'Usage: build-debug.sh [--unsigned]' >&2; exit 2; }
  unsigned=true
fi
# Parse the exact same restricted, non-executable data contract as Gradle.
metadata="$(awk -F= '
  { sub(/\r$/, "", $0) }
  NF!=2 || !($1=="versionCode" || $1=="versionName" || $1=="javaRelease") || seen[$1]++ { bad=1; next }
  { value[$1]=$2; count++ }
  END {
    code=value["versionCode"]; name=value["versionName"]; level=value["javaRelease"]
    if (bad || count!=3 || code!~/^[1-9][0-9]*$/ || length(code)>10 || code+0>2100000000 ||
        name!~/^[0-9]+(\.[0-9]+)+([.-][A-Za-z0-9]+)*$/ || level!="8") exit 2
    print code, name, level
  }' build-config.properties)" || { echo 'Invalid or unsupported Android build metadata' >&2; exit 2; }
read -r version_code version_name java_release <<< "$metadata"
# A future debug overlay must not be silently omitted by this main-only path.
[[ ! -d app/src/debug ]] || { echo 'Debug source overlay requires Gradle; direct build not equivalent' >&2; exit 2; }
: "${JAVA_HOME:?Set JAVA_HOME to JDK 17}"
: "${ANDROID_HOME:?Set ANDROID_HOME to Android SDK with API 36 and build-tools 35.0.0}"
export PATH="$JAVA_HOME/bin:$PATH"
sdk="$ANDROID_HOME/platforms/android-36/android.jar"
bt="$ANDROID_HOME/build-tools/35.0.0"
app_id="com.meetmekit.app"
app_namespace="com.inpersonmeetkit.app"
out=build/manual
mkdir -p "$out"
work="$(mktemp -d "$out/work.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/classes" "$work/generated" "$work/dex"

# Generate resource IDs in the Java namespace before compiling while setting the
# Play application ID on the linked manifest. Both source roots belong to this
# invocation only; stale generated or dex classes cannot leak into the APK.
sed -e "s/<manifest /<manifest package=\"${app_id}\" /" -e "s/\${applicationId}/${app_id}/g" app/src/main/AndroidManifest.xml > "$work/AndroidManifest.xml"
"$bt/aapt2" compile --dir app/src/main/res -o "$work/resources.zip"
"$bt/aapt2" link -I "$sdk" --manifest "$work/AndroidManifest.xml" --custom-package "$app_namespace" --min-sdk-version 26 --target-sdk-version 36 --version-code "$version_code" --version-name "$version_name" --java "$work/generated" -o "$work/base.apk" "$work/resources.zip"
# Check discovery pipelines explicitly under pipefail; mapfile process
# substitution alone would hide a failing find/sort and allow partial input.
find app/src/main/java "$work/generated" -name '*.java' -print0 | LC_ALL=C sort -z > "$work/sources.list"
mapfile -d '' -t sources < "$work/sources.list"
[[ -s "$work/generated/com/inpersonmeetkit/app/R.java" && ${#sources[@]} -gt 0 ]]
"$JAVA_HOME/bin/javac" --release "$java_release" -classpath "$sdk" -d "$work/classes" "${sources[@]}"
find "$work/classes" -name '*.class' -print0 | LC_ALL=C sort -z > "$work/classes.list"
mapfile -d '' -t classes < "$work/classes.list"
[[ ${#classes[@]} -gt 0 ]]
"$bt/d8" --min-api 26 --lib "$sdk" --output "$work/dex" "${classes[@]}"
[[ -s "$work/dex/classes.dex" ]]
# API 26 supports multidex; include every produced dex, never a prior run's.
(cd "$work/dex" && zip -q ../base.apk classes*.dex)
"$bt/zipalign" -f -p 4 "$work/base.apk" "$work/aligned.apk"
if "$unsigned"; then
  "$bt/zipalign" -c -v 4 "$work/aligned.apk"
  mv -f "$work/aligned.apk" "$out/inPersonMeetKit-unsigned.apk"
  sha256sum "$out/inPersonMeetKit-unsigned.apk"
  exit 0
fi
keystore="${MEETKIT_DEBUG_KEYSTORE:-$HOME/.android/inpersonmeetkit-debug.jks}"
if [[ ! -f "$keystore" ]]; then
  mkdir -p "$(dirname "$keystore")"
  keytool -genkeypair -keystore "$keystore" -storepass android -alias androiddebugkey -keypass android -dname "CN=Android Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 365
fi
"$bt/apksigner" sign --ks "$keystore" --ks-pass pass:android --key-pass pass:android --out "$work/inPersonMeetKit-debug.apk" "$work/aligned.apk"
"$bt/apksigner" verify --verbose "$work/inPersonMeetKit-debug.apk"
"$bt/zipalign" -c -v 4 "$work/inPersonMeetKit-debug.apk"
mv -f "$work/inPersonMeetKit-debug.apk" "$out/inPersonMeetKit-debug.apk"
sha256sum "$out/inPersonMeetKit-debug.apk"
