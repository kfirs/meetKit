#!/usr/bin/env bash
# Offline build after explicit developer acquisition and exact asset staging.
set -euo pipefail
stage=SETUP
trap 'rc=$?; if ((rc!=0));then printf "FIXTURE_BUILD:HOLD_%s\n" "$stage";fi' EXIT
mark(){ printf "FIXTURE_BUILD:%s:PASS\n" "$stage"; }
cd "$(dirname "$0")"
repo=${1:?reviewed MeetKit checkout}; assets=${2:?exact prepared assets}; out=${3:?fresh output directory}
[[ ! -e "$out" && ! -L "$out" ]] || exit 1
mkdir "$out"
out=$(realpath "$out"); assets=$(realpath "$assets"); repo=$(realpath "$repo")
stage=ASSETS
# Reverify every input from explicit preparation. No downloads in this script.
python - "$assets" <<'PY'
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1]);m=json.loads(pathlib.Path('model-manifest.json').read_text())
expected=dict(m['source_assets']);expected.update({'models/'+k:v for k,v in m['models'].items()})
if {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()}!=set(expected): raise SystemExit('Asset inventory mismatch')
for name,v in expected.items():
 p=root/name
 if not (p.is_file() and not p.is_symlink() and p.stat().st_size==v['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==v['sha256']): raise SystemExit('Exact asset mismatch')
if any(p.is_symlink() for p in root.rglob('*')): raise SystemExit('Asset symlink')
PY
mark;stage=TOOLS
sha256sum -c - <<<"1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc  tools/sherpa.aar"
sha1sum -c - <<'SUM'
0bb560a90a7a2cbd0dd8348224d518b638fe7949  tools/platform.zip
2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc  tools/buildtools.zip
da787c5669578ffd5324bf29c18b361904a5a1bb  tools/ecj.jar
726594ea9ba2beb2ee113647fefa9a10f9fabe52  tools/kotlin-stdlib.jar
2a729aa8763306368e665e2b747abd1dfd29b9d5  tools/kotlin-stdlib-jdk7.jar
0eac6656981d9d7156e838467d2d8d79093b1570  tools/kotlin-stdlib-jdk8.jar
SUM
mark;stage=EXTRACT
unzip -q tools/platform.zip -d "$out/platform"
unzip -q tools/buildtools.zip -d "$out/buildtools"
sdk="$out/platform/android-35/android.jar"; bt="$out/buildtools/android-15"
unzip -p tools/sherpa.aar classes.jar > "$out/sherpa-classes.jar"
mkdir -p "$out/classes" "$out/core" "$out/lib/x86_64"
for lib in libsherpa-onnx-jni.so libonnxruntime.so; do unzip -p tools/sherpa.aar "jni/x86_64/$lib" > "$out/lib/x86_64/$lib";done
sha256sum -c - <<SUM
9a265f3a7f9e3c28aaa2f7922f4725d33b4b0b7e72f565851b841e0333dfd4b3  $out/sherpa-classes.jar
cb12a3815a347ab7b2f36a9d2fcbd5f328ee2726af841903a699e3f855368b85  $out/lib/x86_64/libsherpa-onnx-jni.so
087e84297cad64acb823c3d901d6e0cc934e91add7cdb20da802cd1c0bea5c3e  $out/lib/x86_64/libonnxruntime.so
SUM
mark;stage=SOURCE_PINS
# Compile exact product Java, unmodified, with test-only lab classes.
python - "$repo/android/app/src/main/java/com/inpersonmeetkit/app" "$out/core" <<'PYCORE'
import hashlib,json,pathlib,sys,shutil
root=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
pins=json.loads(pathlib.Path("product-java-pins.json").read_text())
assert {p.name for p in root.glob("*.java")}==set(pins)
for name,hash in pins.items():
 p=root/name
 assert p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==hash
 shutil.copyfile(p,out/name)
PYCORE
mark;stage=JAVA_COMPILE
# Prefer exact current product implementations rather than older duplicated
# R4 lab copies. Only lab-exclusive classes join the isolated compilation.
mapfile -t extras < <(for f in src/com/inpersonmeetkit/app/*.java; do [[ -f "$out/core/${f##*/}" ]] || printf '%s\n' "$f"; done)
java -jar tools/ecj.jar -1.8 -proc:none -bootclasspath "$sdk:$out/platform/android-35/core-for-system-modules.jar" -classpath "$out/sherpa-classes.jar:tools/kotlin-stdlib.jar" -d "$out/classes" "$out/core/"*.java "${extras[@]}"
mark;stage=RESOURCE_LINK
"$bt/aapt2" link -I "$sdk" --manifest AndroidManifest.xml --debug-mode --min-sdk-version 26 --target-sdk-version 35 --version-code 1 --version-name 0.5-x86-synthetic-product-workflow -A "$assets" -0 onnx -0 m4a -o "$out/base.apk"
mark;stage=DEX
"$bt/d8" --min-api 26 --lib "$sdk" --output "$out" "$out/classes/com/inpersonmeetkit/app/"*.class "$out/sherpa-classes.jar" tools/kotlin-stdlib.jar tools/kotlin-stdlib-jdk7.jar tools/kotlin-stdlib-jdk8.jar
mark;stage=DEX_PACKAGE
(cd "$out"; shopt -s nullglob; dex=(classes*.dex); [[ ${#dex[@]} -ge 1 && ${#dex[@]} -le 16 && -f classes.dex ]]; for ((i=2;i<=${#dex[@]};i++));do [[ -f "classes$i.dex" ]];done; for f in "${dex[@]}"; do [[ "$f" =~ ^classes([2-9]|1[0-6])?\.dex$ ]]; done; zip -q base.apk "${dex[@]}" lib/x86_64/libsherpa-onnx-jni.so lib/x86_64/libonnxruntime.so)
mark;stage=ALIGN
"$bt/zipalign" -f -P 16 4 "$out/base.apk" "$out/aligned.apk"
mark;stage=SIGN
keytool -genkeypair -keystore "$out/ephemeral-debug.jks" -storepass android -alias androiddebugkey -keypass android -dname "CN=MeetMeKit Synthetic Selected AAC Debug" -keyalg RSA -keysize 2048 -validity 30
"$bt/apksigner" sign --ks "$out/ephemeral-debug.jks" --ks-pass pass:android --key-pass pass:android --out "$out/lab-debug.apk" "$out/aligned.apk"
mark;stage=VERIFY
"$bt/apksigner" verify --verbose "$out/lab-debug.apk"
"$bt/zipalign" -c -P 16 4 "$out/lab-debug.apk"
mark;stage=PERMISSIONS
permissions=$("$bt/aapt" dump permissions "$out/lab-debug.apk")
[[ "$permissions" == "package: com.inpersonmeetkit.fixtureproductjourneylab" ]] || { echo "LAB_HOLD_PERMISSION";exit 1; }
mark
sha256sum "$out/lab-debug.apk"
echo "LAB_BUILD:PASS_X86_64_FIXTURE_JOURNEY_PERMISSIONLESS"
