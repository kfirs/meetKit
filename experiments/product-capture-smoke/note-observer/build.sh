#!/usr/bin/env bash
# Test-only separate self-targeted instrumentation APK. Never part of product.
set -euo pipefail
repo=$1;base=$2
lane="$repo/experiments/product-capture-smoke/note-observer"
sdk="$base/platform/android-35/android.jar";bt="$base/bt/android-15"
mkdir "$base/observer-classes" "$base/observer-dex"
java -jar "$base/tools/ecj.jar" -1.8 -proc:none -bootclasspath "$sdk:$base/platform/android-35/core-for-system-modules.jar" -d "$base/observer-classes" "$lane/NoteSnapshot.java"
"$bt/d8" --min-api 35 --lib "$sdk" --output "$base/observer-dex" "$base/observer-classes/com/meetmekit/syntheticnote/NoteSnapshot.class"
"$bt/aapt2" link -I "$sdk" --manifest "$lane/AndroidManifest.xml" --debug-mode --min-sdk-version 35 --target-sdk-version 35 --version-code 1 --version-name 1 -o "$base/observer-dex/base.apk"
(cd "$base/observer-dex" && zip -q base.apk classes.dex)
"$bt/zipalign" -f -P 16 4 "$base/observer-dex/base.apk" "$base/observer-dex/aligned.apk"
# Fresh separate test-only signer, never user's key or product candidate signer.
keytool -genkeypair -keystore "$base/ephemeral-observer.jks" -storepass android -alias disposableobserver -keypass android -dname "CN=Disposable synthetic observer" -keyalg RSA -keysize 2048 -validity 2
"$bt/apksigner" sign --ks "$base/ephemeral-observer.jks" --ks-pass pass:android --key-pass pass:android --out "$base/apk/note-observer-debug.apk" "$base/observer-dex/aligned.apk"
"$bt/apksigner" verify "$base/apk/note-observer-debug.apk"
"$bt/zipalign" -c -P 16 4 "$base/apk/note-observer-debug.apk"
"$bt/aapt" dump permissions "$base/apk/note-observer-debug.apk" >"$base/observer-permissions.txt"
"$bt/aapt" dump xmltree "$base/apk/note-observer-debug.apk" AndroidManifest.xml >"$base/observer-manifest.txt"
python "$lane/verify.py" "$lane/AndroidManifest.xml" "$base/observer-permissions.txt" "$base/observer-manifest.txt"
