"""Direct-build orchestration tests with inert fake compiler/tools, no signer or APK distribution."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ANDROID=Path(__file__).resolve().parents[1]
FAKE=r'''
import os,sys,zipfile,pathlib
from pathlib import Path
name=Path(sys.argv[0]).name; args=sys.argv[1:]
log=Path(os.environ["TEST_TOOL_LOG"])
def val(x):return args[args.index(x)+1]
with log.open("a") as f:f.write(name+" "+(" ".join(args))+"\n")
if name=="aapt2":
    if args[0]=="compile":Path(val("-o")).write_bytes(b"fixture")
    elif args[0]=="link":
        assert val("--version-code")==os.environ["TEST_CODE"]
        assert val("--version-name")==os.environ["TEST_NAME"]
        assert 'package="com.meetmekit.app"' in Path(val("--manifest")).read_text()
        assert val("--custom-package")=="com.inpersonmeetkit.app"
        assert val("--min-sdk-version")=="26" and val("--target-sdk-version")=="36"
        r=Path(val("--java"))/"com/inpersonmeetkit/app/R.java";r.parent.mkdir(parents=True);r.write_text("class R {}")
        with zipfile.ZipFile(val("-o"),"w") as z:z.writestr("AndroidManifest.xml","fixture")
    else:raise AssertionError("unexpected aapt2 invocation")
elif name=="javac":
    if os.environ.get("TEST_FAIL_JAVAC")=="yes":sys.exit(73)
    assert val("--release")=="8"
    assert any(a.endswith("/R.java") and Path(a).is_file() for a in args)
    assert any(a.endswith("/Demo.java") for a in args)
    root=Path(val("-d"));(root/"Demo.class").write_bytes(b"fixture");(root/"R.class").write_bytes(b"fixture")
elif name=="d8":
    assert val("--min-api")=="26"
    root=Path(val("--output"));(root/"classes.dex").write_bytes(b"fixture")
    if os.environ.get("TEST_MULTIDEX")=="yes":(root/"classes2.dex").write_bytes(b"fixture2")
elif name=="zipalign":
    if args[0]=="-f":Path(args[-1]).write_bytes(Path(args[-2]).read_bytes())
    elif args[0]=="-c":assert Path(args[-1]).is_file()
    else:raise AssertionError("unexpected align")
else:raise AssertionError("signer or key tool must never be invoked")
'''
class DirectBuild(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.project=self.root/"android";self.project.mkdir()
        shutil.copy2(ANDROID/"build-debug.sh",self.project/"build-debug.sh")
        shutil.copy2(ANDROID/"build-config.properties",self.project/"build-config.properties")
        res=self.project/"app/src/main/res";res.mkdir(parents=True)
        (res.parent/"AndroidManifest.xml").write_text('<manifest xmlns:android="http://schemas.android.com/apk/res/android"/>\n')
        java=res.parent/"java";java.mkdir();(java/"Demo.java").write_text("class Demo {}")
        self.jdk=self.root/"jdk";self.sdk=self.root/"sdk";bt=self.sdk/"build-tools/35.0.0";bt.mkdir(parents=True);(self.jdk/"bin").mkdir(parents=True)
        platform=self.sdk/"platforms/android-36";platform.mkdir(parents=True);(platform/"android.jar").write_bytes(b"fixture")
        for name in ("aapt2","d8","zipalign","apksigner"):
            self.fake(bt/name)
        for name in ("javac","keytool"):self.fake(self.jdk/"bin"/name)
        self.log=self.root/"tool.log"
        self.env=dict(os.environ,JAVA_HOME=str(self.jdk),ANDROID_HOME=str(self.sdk),HOME=str(self.root/"home"),
                      MEETKIT_DEBUG_KEYSTORE=str(self.root/"never-sign.jks"),TEST_TOOL_LOG=str(self.log),TEST_CODE="3",TEST_NAME="0.1")
    def fake(self,path):
        path.write_text("#!/usr/bin/env python3\n"+FAKE);path.chmod(0o755)
    def run_build(self,*args):
        return subprocess.run(["bash","build-debug.sh",*args],cwd=self.project,env=self.env,capture_output=True,text=True,timeout=20)
    def good(self):
        r=self.run_build("--unsigned"); self.assertEqual(r.returncode,0,r.stderr)
        out=self.project/"build/manual/inPersonMeetKit-unsigned.apk"
        self.assertTrue(out.is_file()); self.assertFalse((out.parent/"inPersonMeetKit-debug.apk").exists())
        self.assertFalse((self.root/"never-sign.jks").exists())
        self.assertEqual(list(out.parent.glob("work.*")),[])
        return out
    def test_resources_before_compile_and_unsigned_no_signer(self):
        out=self.good()
        names=[line.split()[0] for line in self.log.read_text().splitlines()]
        self.assertEqual(names,["aapt2","aapt2","javac","d8","zipalign","zipalign"])
        with zipfile.ZipFile(out) as z:self.assertEqual(set(z.namelist()),{"AndroidManifest.xml","classes.dex"})
    def test_whole_metadata_change_and_clean_multidex_repeat(self):
        cfg=self.project/"build-config.properties"
        cfg.write_bytes(b"versionCode=17\r\nversionName=1.2-test\r\njavaRelease=8\r\n")
        self.env.update(TEST_CODE="17",TEST_NAME="1.2-test",TEST_MULTIDEX="yes")
        out=self.good()
        with zipfile.ZipFile(out) as z:self.assertIn("classes2.dex",z.namelist())
        self.env["TEST_MULTIDEX"]="no"
        out=self.good()
        with zipfile.ZipFile(out) as z:self.assertNotIn("classes2.dex",z.namelist())
    def test_metadata_rejects_duplicate_unknown_injection_out_of_range_and_java_drift(self):
        cfg=self.project/"build-config.properties"
        for value in (
            "versionCode=3\nversionCode=4\nversionName=0.1\njavaRelease=8\n",
            "versionCode=3\nversionName=0.1\njavaRelease=8\nextra=1\n",
            "versionCode=3\nversionName=$(touch /tmp/nope)\njavaRelease=8\n",
            "versionCode=2100000001\nversionName=0.1\njavaRelease=8\n",
            "versionCode=03\nversionName=0.1\njavaRelease=8\n",
            "versionCode=3\nversionName=0.1\njavaRelease=17\n",
            "versionCode=3\nversionName=0.1\n",
            "versionCode=3\nversionName=0.1\njavaRelease=8\n\n",
        ):
            with self.subTest(value=value):
                cfg.write_text(value);r=self.run_build("--unsigned");self.assertEqual(r.returncode,2)
                self.assertFalse(self.log.exists());self.assertFalse((self.project/"build").exists())
    def test_failed_discovery_is_not_partial_success(self):
        find=self.jdk/"bin"/"find"
        find.write_text('#!/usr/bin/env bash\nif [[ "$1" == app/src/main/java ]]; then printf "app/src/main/java/Demo.java\\0"; exit 71; fi\nexec /usr/bin/find "$@"\n');find.chmod(0o755)
        r=self.run_build("--unsigned");self.assertNotEqual(r.returncode,0)
        self.assertNotIn("javac ",self.log.read_text())
        self.assertFalse((self.project/"build/manual/inPersonMeetKit-unsigned.apk").exists())
        self.assertEqual(list((self.project/"build/manual").glob("work.*")),[])
        find.write_text('#!/usr/bin/env bash\nif [[ "$1" == *"/classes" ]]; then printf "%s\\0" "$1/Demo.class"; exit 71; fi\nexec /usr/bin/find "$@"\n')
        self.log.unlink();r=self.run_build("--unsigned");self.assertNotEqual(r.returncode,0)
        self.assertIn("javac ",self.log.read_text());self.assertNotIn("d8 ",self.log.read_text())
    def test_failed_build_preserves_prior_verified_output_without_success_receipt(self):
        out=self.good();prior=out.read_bytes();self.env["TEST_FAIL_JAVAC"]="yes"
        r=self.run_build("--unsigned");self.assertEqual(r.returncode,73)
        self.assertEqual(out.read_bytes(),prior);self.assertNotIn("inPersonMeetKit-unsigned.apk",r.stdout)
        self.assertEqual(list(out.parent.glob("work.*")),[])
    def test_debug_overlay_fails_closed_in_main_only_manual_path(self):
        (self.project/"app/src/debug").mkdir()
        self.assertEqual(self.run_build("--unsigned").returncode,2);self.assertFalse(self.log.exists())
    def test_unknown_option_rejects_before_tools(self):
        self.assertEqual(self.run_build("--release").returncode,2);self.assertFalse(self.log.exists())
    def test_gradle_uses_same_metadata_and_keeps_id_sdk(self):
        s=(ANDROID/"app/build.gradle").read_text()
        self.assertIn("rootProject.file('build-config.properties')",s)
        self.assertIn("versionCode appVersionCode",s);self.assertIn("versionName appVersionName",s)
        self.assertIn("metadata.javaRelease != '8'",s)
        self.assertIn("sourceCompatibility sourceLevel; targetCompatibility sourceLevel",s)
        self.assertIn("namespace 'com.inpersonmeetkit.app'",s)
        self.assertIn("applicationId 'com.meetmekit.app'",s)
        self.assertIn("compileSdk 36",s);self.assertIn("minSdk 26",s);self.assertIn("targetSdk 36",s)
        self.assertNotIn("minifyEnabled",s)
if __name__=="__main__":unittest.main()
