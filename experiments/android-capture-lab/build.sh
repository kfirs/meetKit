#!/usr/bin/env bash
# Separate lab only. No Gradle plugins, network, models or media bundled.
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
core=../../android/app/src/main/java/com/inpersonmeetkit/app
lab=src/com/inpersonmeetkit/app
mkdir -p "$stage/classes" "$stage/apk"
java -jar "$tools/ecj.jar" -source 1.8 -target 1.8 -proc:none -nowarn -classpath "$sdk" -d "$stage/classes" \
 "$core"/{CanonicalCaptureLifecycle,CanonicalMeetingStore,CaptureOwnership,NativeTimeline,MeetingStore,FoundationPolicy,CanonicalPhotoStaging,CanonicalStageReview,SelectedMeetingCompanion}.java \
 "$lab"/{CaptureLabActivity,CaptureLabService,CaptureLabSession,CaptureLabRecorder,CaptureLabValidator,CaptureLabPacketTimeline,CaptureLabInputSignals,CaptureLabDiagnostics,CaptureLabDiagnosticReceipt,CaptureLabProvisioningSelfTest,CaptureLabRecorderTeardown}.java
"$bt/aapt2" link -I "$sdk" --manifest AndroidManifest.xml --min-sdk-version 29 --target-sdk-version 35 --version-code 5 --version-name 0.5-recorder-check -o "$stage/apk/base.apk"
mapfile -t classes < <(find "$stage/classes" -name '*.class' -type f)
"$bt/d8" --min-api 29 --lib "$sdk" --output "$stage/apk" "${classes[@]}"
(cd "$stage/apk" && zip -q base.apk classes.dex)
"$bt/zipalign" -f -P 16 4 "$stage/apk/base.apk" "$stage/apk/aligned.apk"
# Debug key is ephemeral and never published. New builds cannot replace this
# installation; explicitly preserve/inspect any prior local test media first.
keytool -genkeypair -keystore "$stage/lab.jks" -storepass android -alias androiddebugkey -keypass android -dname "CN=MeetKit Audio Capture Lab Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 365
mkdir -p build
"$bt/apksigner" sign --ks "$stage/lab.jks" --ks-pass pass:android --key-pass pass:android --out build/MeetKit-Capture-Recorder-Check.apk "$stage/apk/aligned.apk"
"$bt/apksigner" verify --verbose build/MeetKit-Capture-Recorder-Check.apk
"$bt/zipalign" -c -P 16 4 build/MeetKit-Capture-Recorder-Check.apk
"$bt/aapt" dump permissions build/MeetKit-Capture-Recorder-Check.apk
"$bt/aapt" dump badging build/MeetKit-Capture-Recorder-Check.apk | head -12
sha256sum build/MeetKit-Capture-Recorder-Check.apk
