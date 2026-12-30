#!/usr/bin/env bash
# Separate strict shell process: parent pipeline checks both producer and log sink.
set -euo pipefail
repo=$1;base=$2
cd "$repo"
lane="$repo/experiments/product-ui-smoke"
sdk="$base/platform/android-35/android.jar";bt="$base/bt/android-15";app="$repo/android/app/src/main"
mkdir -p "$base/classes" "$base/apk"
python -m unittest discover -s android/tests -p test_product_settings_smoke.py
find "$app/java" -name '*.java' -type f | sort >"$base/sources.txt"
mapfile -t sources <"$base/sources.txt"
(("${#sources[@]}" > 0))
java -jar "$base/tools/ecj.jar" -1.8 -proc:none -bootclasspath "$sdk:$base/platform/android-35/core-for-system-modules.jar" -d "$base/classes" "${sources[@]}"
# Stage a temporary package declaration for direct build only. No app
# source edits; --debug-mode is solely for run-as on this disposable emulator.
sed 's/<manifest /<manifest package="com.inpersonmeetkit.app" /' "$app/AndroidManifest.xml" >"$base/AndroidManifest.xml"
"$bt/aapt2" compile --dir "$app/res" -o "$base/resources.zip"
"$bt/aapt2" link -I "$sdk" --manifest "$base/AndroidManifest.xml" --debug-mode --min-sdk-version 26 --target-sdk-version 35 --version-code 3 --version-name 0.1 -o "$base/apk/base.apk" "$base/resources.zip"
find "$base/classes" -name '*.class' -type f | sort >"$base/classes.txt"
mapfile -t classes <"$base/classes.txt"
(("${#classes[@]}" > 0))
"$bt/d8" --min-api 26 --lib "$sdk" --output "$base/apk" "${classes[@]}"
(cd "$base/apk" && zip -q base.apk classes.dex)
"$bt/zipalign" -f -P 16 4 "$base/apk/base.apk" "$base/apk/aligned.apk"
keytool -genkeypair -keystore "$base/ephemeral-ui.jks" -storepass android -alias androiddebugkey -keypass android -dname "CN=MeetMeKit Disposable UI Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 2
"$bt/apksigner" sign --ks "$base/ephemeral-ui.jks" --ks-pass pass:android --key-pass pass:android --out "$base/apk/product-debug.apk" "$base/apk/aligned.apk"
"$bt/apksigner" verify "$base/apk/product-debug.apk"
"$bt/zipalign" -c -P 16 4 "$base/apk/product-debug.apk"
"$bt/aapt" dump permissions "$base/apk/product-debug.apk" >"$base/permissions.txt"
"$bt/aapt" dump xmltree "$base/apk/product-debug.apk" AndroidManifest.xml >"$base/manifest.txt"
python "$lane/verify_package.py" "$app/AndroidManifest.xml" "$base/permissions.txt" "$base/manifest.txt"
"$bt/aapt2" dump badging "$base/apk/product-debug.apk" >"$base/badging.txt"
PYTHONPATH="$repo/android/tests" python - "$base/badging.txt" <<'PY'
import sys,pathlib
from product_settings_smoke import apk_identity
apk_identity(pathlib.Path(sys.argv[1]).read_text())
PY
