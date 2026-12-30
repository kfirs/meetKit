#!/usr/bin/env bash
# Source-only, no-permission synthetic codec probe. No capture entry points.
set -euo pipefail
cd "$(dirname "$0")"
: "${MEETKIT_CAPTURE_LAB_TOOLS:?Directory with verified platform.zip, buildtools.zip and ecj.jar}"
tools=$(cd "$MEETKIT_CAPTURE_LAB_TOOLS" && pwd)
(cd "$tools" && sha1sum -c <<'PINS'
0bb560a90a7a2cbd0dd8348224d518b638fe7949  platform.zip
2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc  buildtools.zip
da787c5669578ffd5324bf29c18b361904a5a1bb  ecj.jar
PINS
)
stage=$(mktemp -d);trap 'rm -rf -- "$stage"' EXIT
unzip -q "$tools/platform.zip" -d "$stage/platform"
unzip -q "$tools/buildtools.zip" -d "$stage/bt"
sdk="$stage/platform/android-35/android.jar";bt="$stage/bt/android-15"
core=../../../android/app/src/main/java/com/inpersonmeetkit/app
lab=../src/com/inpersonmeetkit/app
mkdir -p "$stage/classes" "$stage/apk" "$stage/assets"
base64 -d synthetic-silence.m4a.b64 > "$stage/assets/synthetic-silence.m4a"
(cd "$stage/assets" && printf '%s  synthetic-silence.m4a\n' 43a585b6d5adc0aadb5f75a8f7315f3eca82528dc38d47eba901dd3cbd3e1e77 | sha256sum -c)
java -jar "$tools/ecj.jar" -source 1.8 -target 1.8 -proc:none -nowarn -classpath "$sdk" -d "$stage/classes" \
 "$core"/{CanonicalCaptureLifecycle,CanonicalMeetingStore,CaptureOwnership,NativeTimeline,MeetingStore,FoundationPolicy,CanonicalPhotoStaging,CanonicalStageReview,SelectedMeetingCompanion}.java \
 "$lab"/{CaptureLabValidator,CaptureLabPacketTimeline,CaptureLabDiagnostics}.java \
 src/com/inpersonmeetkit/app/CodecProbeActivity.java
"$bt/aapt2" link -I "$sdk" --manifest AndroidManifest.xml --min-sdk-version 29 --target-sdk-version 35 --version-code 1 --version-name 0.1-probe -A "$stage/assets" -o "$stage/apk/base.apk"
mapfile -t classes < <(find "$stage/classes" -name '*.class' -type f)
"$bt/d8" --min-api 29 --lib "$sdk" --output "$stage/apk" "${classes[@]}"
(cd "$stage/apk" && zip -q base.apk classes.dex)
"$bt/zipalign" -f -P 16 4 "$stage/apk/base.apk" "$stage/apk/aligned.apk"
keytool -genkeypair -keystore "$stage/probe.jks" -storepass android -alias androiddebugkey -keypass android -dname "CN=MeetKit Synthetic AAC Probe Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 365
mkdir -p ../build
"$bt/apksigner" sign --ks "$stage/probe.jks" --ks-pass pass:android --key-pass pass:android --out ../build/MeetKit-Synthetic-AAC-Probe.apk "$stage/apk/aligned.apk"
"$bt/apksigner" verify --verbose ../build/MeetKit-Synthetic-AAC-Probe.apk
"$bt/zipalign" -c -P 16 4 ../build/MeetKit-Synthetic-AAC-Probe.apk
"$bt/aapt" dump permissions ../build/MeetKit-Synthetic-AAC-Probe.apk
