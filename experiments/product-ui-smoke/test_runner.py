"""Static and deterministic APK manifest verifier tests. No runner/device invocation."""
import importlib.util
import io
import os
import tempfile
from pathlib import Path
import re
import subprocess
import unittest
ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent.parent
spec=importlib.util.spec_from_file_location("verify_package",ROOT/"verify_package.py")
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

def reports():
    perms="package: "+v.PACKAGE+"\n"+"\n".join("uses-permission: name='"+p+"'" for p in sorted(v.PERMISSIONS))
    app="""E: manifest
  E: application
    A: android:debuggable(0x0101000f)=(type 0x12)0xffffffff
    A: android:allowBackup(0x01010280)=(type 0x12)0x0
    A: android:usesCleartextTraffic(0x010104ec)=(type 0x12)0x0
    A: android:icon(0x01010002)=@0x7f010000
    A: android:roundIcon(0x0101052c)=@0x7f010000
"""
    for name,kind in v.COMPONENTS.items():
        app+=f'    E: {kind}\n      A: android:name(0x01010003)="{name}" (Raw: "{name}")\n      A: android:exported(0x01010010)=(type 0x12)'+("0xffffffff" if name==".MainActivity" else "0x0")+"\n"
    return perms,app

class RunnerTest(unittest.TestCase):
    def test_playback_diagnostics_survive_both_filters(self):
        patterns=[]
        for file in ("run-in-namespace.sh","ci-product-ui-once.sh"):
            raw=(ROOT/file).read_text()
            pattern=next(line.split("'")[1] for line in raw.splitlines() if line.startswith("grep -E '^PRODUCT_UI_(POPUP_HOLD:"))
            patterns.append(pattern)
        for start,end in (("|OBSERVED_CHECKPOINT_HOLD:","|OBSERVED_COMMAND_HOLD:"),("|PLAYBACK_READY_HOLD:","|MEDIA_PROOF:")):
            self.assertEqual(patterns[0][patterns[0].index(start):patterns[0].index(end)],patterns[1][patterns[1].index(start):patterns[1].index(end)])
        lines=["PRODUCT_UI_OBSERVED_CHECKPOINT_HOLD:MEDIA_PLAY:REVEAL:INSTRUMENT:TYPE",
               "PRODUCT_UI_PLAYBACK_READY_HOLD:MEDIA_PLAY:PLAYBACK_TARGET_DISABLED",
               "PRODUCT_UI_PLAYBACK_SNAPSHOT_RETRY:MEDIA_PAUSE:AFTER:SNAPSHOT_HELPER_ROOT_NOT_READY",
               "PRODUCT_UI_PLAYBACK_SNAPSHOT_HOLD:MEDIA_PLAY:BEFORE:SNAPSHOT_STDERR",
               "PRODUCT_UI_PLAYBACK_SNAPSHOT_HOLD:PROGRESS:AFTER:SNAPSHOT_HELPER_NODES_MISSING",
               "PRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PLAY:PASS"]
        data="\n".join(lines+["PRODUCT_UI_PLAYBACK_READY_HOLD:MEDIA_PLAY:PRIVATE","PRODUCT_UI_OBSERVED_CHECKPOINT_HOLD:MEDIA_PLAY:REVEAL:INSTRUMENT:PRIVATE"])+"\n"
        for pattern in patterns:
            r=subprocess.run(["grep","-E",pattern],input=data,text=True,capture_output=True,check=True)
            self.assertEqual(r.stdout.splitlines(),lines);data=r.stdout
    def test_reports(self):
        p,m=reports();v.verify_reports(p,m)
        v.verify_source(REPO/"android/app/src/main/AndroidManifest.xml")
        for wrong in (p.replace(v.PACKAGE,"wrong"),p+"\nuses-permission: name='android.permission.CAMERA'",p.replace("android.permission.INTERNET","wrong")):
            with self.assertRaises(ValueError):v.verify_reports(wrong,m)
        for wrong in (m.replace("debuggable(0x0101000f)=(type 0x12)0xffffffff","debuggable(0x0101000f)=(type 0x12)0x0"),m.replace("roundIcon(0x0101052c)=@0x7f010000","roundIcon(0x0101052c)=@0x7f020000"),m.replace(".CaptureService",".Wrong"),m.replace("exported(0x01010010)=(type 0x12)0x0","exported(0x01010010)=(type 0x12)0xffffffff")):
            with self.assertRaises(ValueError):v.verify_reports(p,wrong)

    def test_scripts_static(self):
        outer=(ROOT/"ci-product-ui-once.sh").read_text()
        inner=(ROOT/"run-in-namespace.sh").read_text()
        for f in ("ci-product-ui-once.sh","run-in-namespace.sh","build-product-package.sh","guest_setup.sh"):
            subprocess.run(["bash","-n",str(ROOT/f)],check=True)
        for text in ("GITHUB_EVENT_NAME","GITHUB_SHA","MEETKIT_APPROVED_PARENT","ip netns add","ip netns exec","verify_isolated_network","env -i","runuser","PRODUCT_UI:HOLD_TEARDOWN","build-product-package.sh","build_status=","child_status=","PIPESTATUS"):
            self.assertIn(text,outer)
        for text in ("hw.audioInput=no","hw.audioOutput=no","hw.camera.back=none","hw.camera.front=none","-no-audio","guest_rootless_setup","ui_emulator_exec -avd MeetMeKitUI","verify_ui_host_boundary","verify_ui_external_boundary","GUEST_TOPOLOGY_UNAVAILABLE","pm revoke","--fresh-disposable-emulator","--profile phone","PRODUCT_UI_CHILD:OBSERVED_HISTORY_MEDIA_PASS","--observe-history","observed_receipt.py"):
            self.assertIn(text,inner)
        self.assertNotRegex(inner,r"\bpm grant\b|\binstall -[rg]\b|\bulimit\s+-f|adb_local (?:root|unroot)|ip link set dev|ip -[46] (?:address|route) flush")
        build=(ROOT/"build-product-package.sh").read_text()
        self.assertIn("set -euo pipefail",build);self.assertIn("--debug-mode",build);self.assertIn("apksigner",build)
        self.assertIn("smoke_status=",inner);self.assertIn("PIPESTATUS",inner)
        self.assertIn("inventory=$(read_receipt timeout -k 2 5 adb devices",inner)
        self.assertIn("packages=$(read_receipt adb_local shell pm list packages",inner)
        self.assertNotIn("adb devices|awk",inner)
        self.assertIn("install_receipt=",inner);self.assertNotIn("|tail -1",inner)
        self.assertNotIn("upload-artifact",outer)
        self.assertNotIn("cat \"$base/smoke.log\"",inner)
        lab=(REPO/"experiments/android-capture-lab/ci-emulator-once.sh").read_text()
        pins=lambda s:set(re.findall(r"^download (https://\S+).*?\b([0-9a-f]{40})\b",s,re.M))
        self.assertEqual(len(pins(outer)),6);self.assertEqual(pins(outer),pins(lab))

    def test_pillow_preflight_pinned_official_package_and_distinct_failure(self):
        src=ROOT/"pillow_preflight.sh"
        runner=(ROOT/"ci-product-ui-once.sh").read_text()
        self.assertIn("fixture_python=/usr/bin/python3",runner)
        self.assertIn('"$fixture_python" -I "$repo/android/tests/local_media_fixture.py"',runner)
        self.assertIn('"$fixture_python" "$ns"',runner)
        self.assertLess(runner.index('pillow_setup_host "$base/pillow-ubuntu.sources"'),runner.index('sudo ip netns add'))
        script=r"""
set -euo pipefail
source "$1"
scenario=$2
decoder_write_official_source(){ [[ "$scenario" != source_bad ]]; }
decoder_update(){ [[ "$scenario" != update_bad ]]; }
timeout(){
  case "$*" in
    *'policy python3-pil') printf '  Candidate: 10.2.0-1ubuntu1.8\n';;
    *'madison python3-pil') if [[ "$scenario" == foreign ]];then printf 'python3-pil | 10.2.0-1ubuntu1.8 | https://example.invalid/ubuntu noble/main amd64 Packages\n';else printf 'python3-pil | 10.2.0-1ubuntu1.8 | https://archive.ubuntu.com/ubuntu/ noble-updates/main amd64 Packages\n';fi;;
    *'dpkg-query -W'*) if [[ "$scenario" == verify_bad ]];then return 1;fi; printf 'install ok installed\t10.2.0-1ubuntu1.8';;
    *'dpkg-query -S'*) printf 'python3-pil: /usr/lib/python3/dist-packages/PIL/Image.py';;
    *'/usr/bin/python3 -I'*) return 0;;
    *'install python3-pil=10.2.0-1ubuntu1.8'*) [[ "$scenario" != install_bad ]];;
    *) return 9;;
  esac
}
pillow_setup_host "/fixture/official.sources"
"""
        for scenario,marker in (("good","PILLOW_READY:10.2.0-1ubuntu1.8"),("foreign","HOLD_PILLOW_METADATA"),("source_bad","HOLD_PILLOW_SOURCE"),("update_bad","HOLD_PILLOW_UPDATE"),("verify_bad","HOLD_PILLOW_VERIFY")):
            with self.subTest(scenario=scenario):
                r=subprocess.run(["bash","-c",script,"_",str(src),scenario],capture_output=True,text=True,timeout=5)
                self.assertEqual(r.returncode==0,scenario=="good")
                self.assertIn("PRODUCT_UI:"+marker,r.stdout)
                self.assertEqual(r.stderr,"")

    def test_observed_receipt_exact_sequence(self):
        from observed_receipt import receipts,STAGES,PROOFS
        import json
        def row(stage):return 'PRODUCT_UI_OBSERVATION:'+json.dumps({'stage':stage,'safe':[0,48,720,1184],'target':[30,100,600,220],'point':[457 if stage=='MEDIA_SEEK' else 315,160],'before_png':'a'*64,'after_png':'b'*64})
        photo=[line for o in (6,8) for line in ("PRODUCT_UI_PHOTO_CLOSE_DIAG:PHOTO"+str(o)+"_CLOSE:READY","PRODUCT_UI_PHOTO_RETURN_DIAG:PHOTO"+str(o)+"_CLOSE:ROW_VISIBLE","PRODUCT_UI_MEDIA_STEP:PHOTO"+str(o)+"_RETURN:BEGIN","PRODUCT_UI_MEDIA_STEP:PHOTO"+str(o)+"_RETURN:PASS")]
        good='\n'.join([row(x) for x in STAGES]+photo+['PRODUCT_UI_MEDIA_PROOF:'+x for x in PROOFS]+['PRODUCT_UI_SCOPE:OBSERVED_HISTORY_MEDIA_PASS','PRODUCT_UI_STAGE:CLEANUP:PASS'])
        self.assertEqual(receipts(good),STAGES)
        for bad in (good.replace(row('BACK')+'\n',''),good+'\n'+row('BACK'),good.replace('"point": [315, 160]','"point": [1, 1]',1),good.replace('b'*64,'a'*64,1),good.replace('PRODUCT_UI_STAGE:CLEANUP:PASS','PRODUCT_UI_STAGE:CLEANUP:HOLD'),good+'\nPRODUCT_UI_OBSERVED_HOLD:OPEN:TARGET'):
            with self.assertRaises(ValueError):receipts(bad)

    def test_media_only_receipt_never_promotes_history(self):
        from observed_receipt import receipts,MEDIA_ONLY_STAGES,TRANSFER_STEPS,PROOFS
        import json
        def row(stage):return 'PRODUCT_UI_OBSERVATION:'+json.dumps({'stage':stage,'safe':[0,48,720,1184],'target':[30,100,600,220],'point':[457 if stage=='MEDIA_SEEK' else 315,160],'before_png':'a'*64,'after_png':'b'*64})
        steps=['PRODUCT_UI_MEDIA_STEP:'+x+':'+y for x in TRANSFER_STEPS for y in ('BEGIN','PASS')]
        preflight=['PRODUCT_UI_STAGE:'+x+':PASS' for x in ('PREFLIGHT','LAUNCH','INITIAL_CAPTURE','UNCONSENTED_START','HISTORY_EMPTY','FIXTURE','HISTORY_DETAIL','FINAL')]
        photo=[line for o in (6,8) for line in ("PRODUCT_UI_PHOTO_CLOSE_DIAG:PHOTO"+str(o)+"_CLOSE:READY","PRODUCT_UI_PHOTO_RETURN_DIAG:PHOTO"+str(o)+"_CLOSE:ROW_VISIBLE","PRODUCT_UI_MEDIA_STEP:PHOTO"+str(o)+"_RETURN:BEGIN","PRODUCT_UI_MEDIA_STEP:PHOTO"+str(o)+"_RETURN:PASS")]
        good='\n'.join([row(x) for x in MEDIA_ONLY_STAGES]+photo+steps+preflight+['PRODUCT_UI_OBSERVED_ACTION:'+x+':TAP_SENT' for x in MEDIA_ONLY_STAGES]+['PRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PLAY:PASS','PRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PAUSE:PASS']+['PRODUCT_UI_PLAYBACK_SNAPSHOT:PROGRESS:PASS']*4+['PRODUCT_UI_MEDIA_PROOF:'+x for x in PROOFS]+['PRODUCT_UI_SCOPE:OBSERVED_MEDIA_ONLY_PASS','PRODUCT_UI_STAGE:CLEANUP:PASS'])
        self.assertEqual(receipts(good,media_only=True),MEDIA_ONLY_STAGES)
        for bad in (good.replace('PRODUCT_UI_MEDIA_STEP:READ_PHOTO8:PASS',''),good.replace("PRODUCT_UI_PHOTO_RETURN_DIAG:PHOTO6_CLOSE:ROW_VISIBLE","PRODUCT_UI_PHOTO_RETURN_DIAG:PHOTO6_CLOSE:DETAIL_NOT_VISIBLE"),good.replace("PRODUCT_UI_MEDIA_STEP:PHOTO8_RETURN:PASS",""),good+'\n'+row('REOPEN'),good.replace('PRODUCT_UI_SCOPE:OBSERVED_MEDIA_ONLY_PASS','PRODUCT_UI_SCOPE:OBSERVED_HISTORY_MEDIA_PASS'),good+'\nPRODUCT_UI_SCOPE:OBSERVED_HISTORY_MEDIA_PASS',good+'\nPRODUCT_UI_MEDIA_STEP_HOLD:READ_PHOTO8:HASH_MISMATCH',good+'\nPRODUCT_UI_OBSERVED_CHECKPOINT_HOLD:MEDIA_PLAY:AFTER_TREE:INSTRUMENT:TYPE',good.replace('PRODUCT_UI_MEDIA_PROOF:EXIF8',''),good.replace('PRODUCT_UI_STAGE:PREFLIGHT:PASS',''),good.replace('PRODUCT_UI_OBSERVED_ACTION:MEDIA_PLAY:TAP_SENT',''),good+'\nPRODUCT_UI_OBSERVED_ACTION:MEDIA_PLAY:TAP_SENT',good.replace('PRODUCT_UI_PLAYBACK_SNAPSHOT:MEDIA_PAUSE:PASS','')):
            with self.assertRaises(ValueError):receipts(bad,media_only=True)
        with self.assertRaises(ValueError):receipts(good)
    def test_strict_build_fails_early(self):
        # Invoke actual standalone build script only with fake tools; ensure
        # early failure cannot continue to Java/signing stages.
        for failing in ("python","aapt2","signature"):
            with self.subTest(failing=failing),tempfile.TemporaryDirectory() as td:
                root=Path(td);tools=root/"mock-bin";tools.mkdir()
                base=root/"base";bt=base/"bt/android-15";bt.mkdir(parents=True)
                marker=root/"later-stage"
                def command(path,body):
                    path.write_text("#!/bin/sh\n"+body+"\n");path.chmod(0o700)
                command(tools/"python","exit 91" if failing=="python" else "exit 0")
                command(tools/"java",f"touch '{marker}'; exit 0" if failing=="python" else f"touch '{base}/classes/mock.class'; exit 0")
                command(bt/"aapt2","exit 92" if failing=="aapt2" else "exit 0")
                command(tools/"keytool",f"touch '{marker}'; exit 0" if failing!="signature" else "exit 0")
                command(bt/"d8","exit 0")
                command(tools/"zip","exit 0")
                command(bt/"zipalign",f'if [ "$1" = "-c" ]; then touch "{marker}"; fi; exit 0')
                command(bt/"apksigner",'if [ "$1" = "verify" ]; then exit 93; fi; exit 0')
                env=dict(os.environ,PATH=str(tools)+":"+os.environ["PATH"])
                completed=subprocess.run(["bash",str(ROOT/"build-product-package.sh"),str(REPO),str(base)],env=env,capture_output=True,timeout=15)
                self.assertEqual(completed.returncode,{"python":91,"aapt2":92,"signature":93}[failing])
                self.assertFalse(marker.exists(),"failed build continued to later stage")

    def test_bounded_sink(self):
        sp=importlib.util.spec_from_file_location("bounded_log",ROOT/"bounded_log.py")
        log=importlib.util.module_from_spec(sp);sp.loader.exec_module(log)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"out"
            source=io.BytesIO(b"x"*200000)
            self.assertEqual(log.consume(source,path,1024),1024)
            self.assertEqual(source.tell(),200000)
            self.assertEqual(path.stat().st_size,1024)
            with self.assertRaises(FileExistsError):log.consume(io.BytesIO(b"a"),path,1024)
            with self.assertRaises(ValueError):log.consume(io.BytesIO(b"a"),Path(td)/"bad",0)

    def test_failed_partial_receipt_not_accepted(self):
        helper=str(ROOT/"receipt_helpers.sh")
        for payload in ("", "List of devices attached", "List of devices attached\nemulator-5554\tdevice", "Success"):
            with self.subTest(payload=payload):
                err=subprocess.run(["bash","-c",'source "$1"; broken(){ printf "%s" "$1"; return 7; }; read_receipt broken "$2"',"_",helper,payload],capture_output=True,timeout=5)
                self.assertEqual(err.returncode,1)
                self.assertEqual(err.stdout,b"")
        good=subprocess.run(["bash","-c",'source "$1"; read_receipt printf "List of devices attached\\r\\nemulator-5554\\tdevice\\r\\n"',"_",helper],capture_output=True,timeout=5)
        self.assertEqual(good.returncode,0)
        self.assertEqual(good.stdout,b"List of devices attached\nemulator-5554\tdevice\n")

    def test_ui_emulator_inner_environment(self):
        # Execute only a synthetic tiny mock that prints inherited keys. Use
        # the actual launcher function and its async exec PID semantics.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);mock=root/"sdk"/"emulator"/"emulator";mock.parent.mkdir(parents=True)
            mock.write_text("#!/usr/bin/python3\nimport os,json\nprint(json.dumps({'pid':os.getpid(),'keys':sorted(os.environ),'audio':os.environ['QEMU_AUDIO_DRV'],'pulse':os.environ['PULSE_SERVER']}))\n");mock.chmod(0o700)
            script=r"""
set -euo pipefail
source "$1"
base=$2; export HOME="$base/home" ANDROID_HOME="$base/sdk" ANDROID_AVD_HOME="$base/avd"
export UNEXPECTED_TEST_FIELD=synthetic PWD=wrong OLDPWD=wrong SHLVL=99
ui_emulator_exec -avd MeetMeKitUI >"$base/out" &
child=$!;wait "$child";printf '%s' "$child"
"""
            result=subprocess.run(["bash","-c",script,"_",str(ROOT/"guest_setup.sh"),td],capture_output=True,text=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr)
            import json
            data=json.loads((root/"out").read_text())
            self.assertEqual(data["pid"],int(result.stdout))
            self.assertEqual(set(data["keys"]),{"HOME","PATH","ANDROID_HOME","ANDROID_SDK_ROOT","ANDROID_USER_HOME","ANDROID_AVD_HOME","QEMU_AUDIO_DRV","PULSE_SERVER","LANG","TMPDIR"})
            self.assertEqual(data["audio"],"none");self.assertEqual(data["pulse"],"unix:/nonexistent-meetmekit-ui-audio")

    def test_guest_rootless_setup(self):
        script=r"""
set -euo pipefail
source "$1";source "$2"
scenario=$3
sole(){ [[ "$scenario" != identity_bad ]]; }
adb_probe(){ [[ "$*" == "shell id -u" ]] || return 1; if [[ "$scenario" == uid_bad ]];then printf '0';else printf '2000';fi; }
adb_local(){
  case "$*" in
    'shell cmd connectivity airplane-mode enable'|'shell svc wifi disable'|'shell svc data disable') [[ "$scenario" != radio_bad ]];;
    *) return 9;;
  esac
}
guest_rootless_setup
"""
        for scenario in ("good","identity_bad","uid_bad","radio_bad"):
            with self.subTest(scenario=scenario):
                result=subprocess.run(["bash","-c",script,"_",str(ROOT/"receipt_helpers.sh"),str(ROOT/"guest_setup.sh"),scenario],capture_output=True,text=True,timeout=5)
                if scenario=="good":
                    self.assertEqual(result.returncode,0);self.assertEqual(result.stdout.count("SETUP_SHELL_UID"),2)
                    self.assertIn("SETUP_DATA",result.stdout)
                else:
                    self.assertNotEqual(result.returncode,0);self.assertIn("HOLD_",result.stderr);self.assertNotIn("SETUP_DATA",result.stdout)

    def test_exact_ui_navigation_setup_stage(self):
        runner=(ROOT/"run-in-namespace.sh").read_text()
        self.assertIn("setup_step NAVIGATION adb_local shell cmd overlay enable-exclusive --category com.android.internal.systemui.navbar.threebutton",runner)
        self.assertIn('[[ "$(read_receipt adb_local shell settings get secure navigation_mode)" == 0 ]]',runner)
        script=r"""
set -euo pipefail
source "$1"
command_fixture(){
  [[ "$*" == 'shell cmd overlay enable-exclusive --category com.android.internal.systemui.navbar.threebutton' ]] || return 9
  [[ "$2" == cmd && "$scenario" == good ]]
}
scenario=$2
setup_step NAVIGATION command_fixture shell cmd overlay enable-exclusive --category com.android.internal.systemui.navbar.threebutton
printf 'completed'
"""
        for scenario in ("good","failed"):
            r=subprocess.run(["bash","-c",script,"_",str(ROOT/"guest_setup.sh"),scenario],capture_output=True,text=True,timeout=5)
            self.assertIn("PRODUCT_UI_CHILD:SETUP_NAVIGATION",r.stdout)
            self.assertEqual(r.returncode==0,scenario=="good")
            self.assertEqual("completed" in r.stdout,scenario=="good")
            self.assertEqual("PRODUCT_UI_CHILD:HOLD_NAVIGATION" in r.stderr,scenario=="failed")
        capture=subprocess.run(["bash","-c",'source "$1"; MEETKIT_SETUP_MARKER_PREFIX=PRODUCT_VIRTUAL_CAPTURE_CHILD setup_marker NAVIGATION',"_",str(ROOT/"guest_setup.sh")],capture_output=True,text=True,timeout=5)
        self.assertNotEqual(capture.returncode,0);self.assertEqual(capture.stdout,"")

    def test_failed_setup_command_has_marker_and_stops(self):
        script=r"""
set -euo pipefail
source "$1";source "$2"
failing(){ printf 'raw output must not be public';return 7; }
setup_step "$3" failing
printf 'unexpected continuation'
"""
        for stage in ("AIRPLANE","WIFI","DATA","HOST_BOUNDARY","SHELL_UID","PROOF_NETWORK","REVOKE_MIC"):
            with self.subTest(stage=stage):
                r=subprocess.run(["bash","-c",script,"_",str(ROOT/"receipt_helpers.sh"),str(ROOT/"guest_setup.sh"),stage],capture_output=True,text=True,timeout=5)
                self.assertNotEqual(r.returncode,0)
                self.assertIn("PRODUCT_UI_CHILD:SETUP_"+stage,r.stdout)
                self.assertIn("PRODUCT_UI_CHILD:HOLD_"+stage,r.stderr)
                self.assertNotIn("raw output",r.stdout+r.stderr);self.assertNotIn("unexpected continuation",r.stdout)
        prefix=subprocess.run(["bash","-c",'source "$1"; MEETKIT_SETUP_MARKER_PREFIX=PRODUCT_VIRTUAL_CAPTURE_CHILD setup_marker SHELL_UID',"_",str(ROOT/"guest_setup.sh")],capture_output=True,text=True,timeout=5)
        self.assertEqual(prefix.stdout,"PRODUCT_VIRTUAL_CAPTURE_CHILD:SETUP_SHELL_UID\n")
        invalid=subprocess.run(["bash","-c",'source "$1"; MEETKIT_SETUP_MARKER_PREFIX=VIOLATION setup_marker SHELL_UID',"_",str(ROOT/"guest_setup.sh")],capture_output=True,text=True,timeout=5)
        self.assertNotEqual(invalid.returncode,0);self.assertEqual(invalid.stdout,"")

    def test_inert_workflow(self):
        t=ROOT/"workflow.template.yml"
        self.assertNotIn(".github/workflows",str(t.parent))
        s=t.read_text()
        for x in ("REPLACE_WITH_APPROVED_EXACT_40_HEX_PARENT","github.event.before","timeout-minutes: 20","contents: read","persist-credentials: false","fetch-depth: 2","actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"):
            self.assertIn(x,s)
        self.assertNotIn("workflow_dispatch",s)
        self.assertNotIn("schedule:",s)
        self.assertNotIn("upload-artifact",s)

    def test_settings_export_receipt_spinner_scope(self):
        from observed_receipt import settings_export_receipts,SETTINGS_EXPORT_STAGES,DIALOG_PHASES
        rows=["PRODUCT_UI_SETTINGS_EXPORT:"+name+":"+state for name in SETTINGS_EXPORT_STAGES for state in ("BEGIN","PASS")]
        rows += ["PRODUCT_UI_SCOPE:SETTINGS_EXPORT_PASS"]
        rows += ["PRODUCT_UI_STAGE:"+name+":PASS" for name in ("PREFLIGHT","LAUNCH","INITIAL_CAPTURE","UNCONSENTED_START","SETTINGS_AGENT","SETTINGS_LANGUAGE","PREFERENCE_SAVE","REOPEN","FINAL","CLEANUP")]
        rows += ["PRODUCT_UI_FIELD:AGENT_NAME:"+name+":"+state for name in ("TAP","FOCUS","INPUT","READBACK","IME_DISMISS") for state in ("BEGIN","PASS")]
        rows += ["PRODUCT_UI_SETTINGS:"+name+":"+state for name in ("AGENT_SPINNER","AGENT_SELECT","LANGUAGE_SPINNER","LANGUAGE_SELECT") for state in ("BEGIN","PASS")]
        rows += ["PRODUCT_UI_EXPORT_DIALOG:"+a+":"+phase+":"+state for a,phase in DIALOG_PHASES for state in ("BEGIN","PASS")]
        self.assertEqual(settings_export_receipts("\n".join(rows)),SETTINGS_EXPORT_STAGES)
        for bad in (rows[:-1],rows+[rows[-1]],rows+["PRODUCT_UI_POPUP_HOLD:AGENT_SELECT:ROW_CHANGED"]):
            with self.assertRaises(ValueError):settings_export_receipts("\n".join(bad))

    def test_settings_export_dedicated_one_shot(self):
        active=ROOT.parent.parent/".github/workflows/meetmekit-settings-export-v5-once.yml"
        s=active.read_text();outer=(ROOT/"ci-product-ui-once.sh").read_text()
        branch="codex/meetkit-settings-export-v5-qualification";parent="7f7ebf03ab52b85793911acd12ece3414c829c9c"
        self.assertIn("branches: ["+branch+"]",s)
        self.assertIn("paths: ['.github/workflows/meetmekit-settings-export-v5-once.yml']",s)
        self.assertIn("github.repository == 'kfirs/meetKit' && github.ref == 'refs/heads/"+branch+"' && github.event.before == '"+parent+"'",s)
        self.assertEqual(s.count(parent),2)
        self.assertIn("MEETKIT_APPROVED_PARENT: "+parent,s)
        self.assertIn("group: meetmekit-settings-export-v5-one-shot",s)
        self.assertIn("ci-product-ui-once.sh settings-export",s)
        for term in ("contents: read","cancel-in-progress: false","timeout-minutes: 20","persist-credentials: false","fetch-depth: 2","actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"):
            self.assertIn(term,s)
        for term in ("workflow_dispatch","schedule:","upload-artifact","codex/meetkit-wave2-3-adapters"):
            self.assertNotIn(term,s)
        self.assertIn('if [[ "$mode" == settings-export ]];then expected_ref=refs/heads/'+branch+';fi',outer)
        self.assertIn('if [[ "$mode" == settings-export ]];then [[ "$MEETKIT_APPROVED_PARENT" == '+parent,outer)
    def test_local_export_only_receipt_excludes_preferences(self):
        from observed_receipt import local_export_only_receipts,SETTINGS_EXPORT_STAGES,DIALOG_PHASES,LOCAL_EXPORT_ISOLATION_STAGES
        export=SETTINGS_EXPORT_STAGES[9:];self.assertEqual(export[0],"EXPORT_OPEN")
        rows=["PRODUCT_UI_LOCAL_EXPORT:"+name+":"+state for name in export for state in ("BEGIN","PASS")]
        rows += ["PRODUCT_UI_SCOPE:LOCAL_EXPORT_ONLY_PASS"]
        rows += ["PRODUCT_UI_STAGE:"+name+":PASS" for name in ("PREFLIGHT","LAUNCH","INITIAL_CAPTURE","UNCONSENTED_START","HISTORY_EMPTY","FIXTURE","HISTORY_DETAIL","FINAL","CLEANUP")]
        rows += ["PRODUCT_UI_EXPORT_DIALOG:"+a+":"+phase+":"+state for a,phase in DIALOG_PHASES for state in ("BEGIN","PASS")]
        isolation=["OFFLINE verified: "+stage+" GUEST_TOPOLOGY_UNAVAILABLE RADIO_OTHER" for stage in LOCAL_EXPORT_ISOLATION_STAGES]
        rows += isolation
        self.assertEqual(local_export_only_receipts("\n".join(rows)),export)
        for bad_isolation in (isolation[:-1],isolation+[isolation[0]],list(reversed(isolation)),isolation[:3]+[isolation[2]]+isolation[4:],isolation[:3]+[isolation[3].replace("RADIO_OTHER","UNKNOWN")]+isolation[4:]):
            with self.assertRaises(ValueError):local_export_only_receipts("\n".join(rows[:-6]+bad_isolation))
        source=(REPO/"android/tests/product_settings_smoke.py").read_text()
        self.assertIn('advance("FIXTURE");offline("before synthetic fixture")\n        else:\n            with step("SETTINGS_OPEN")',source)
        self.assertIn('expected_offline=6; [[ "$mode" != settings-export ]] || expected_offline=5',(ROOT/"run-in-namespace.sh").read_text())
        for bad in (rows[:-1],rows+[rows[0]],rows+["PRODUCT_UI_STAGE:SETTINGS_AGENT:PASS"],rows+["PRODUCT_UI_FIELD:AGENT_NAME:TAP:PASS"],rows+["PRODUCT_UI_SCOPE:SETTINGS_EXPORT_PASS"],rows+["PRODUCT_UI_SETTINGS_EXPORT:AGENT_ADD:PASS"]):
            with self.assertRaises(ValueError):local_export_only_receipts("\n".join(bad))
    def test_local_export_only_one_shot(self):
        path=".github/workflows/meetmekit-local-export-v5-once.yml";s=(REPO/path).read_text();outer=(ROOT/"ci-product-ui-once.sh").read_text();inner=(ROOT/"run-in-namespace.sh").read_text()
        branch="codex/meetkit-local-export-v5-qualification";parent="33c96ef6210bbc01f145ff8778d7d08279bba7ff"
        self.assertIn("branches: ["+branch+"]",s);self.assertIn("paths: ['"+path+"']",s);self.assertEqual(s.count(parent),2)
        self.assertIn("github.repository == 'kfirs/meetKit' && github.ref == 'refs/heads/"+branch+"' && github.event.before == '"+parent+"'",s)
        for x in ("contents: read","cancel-in-progress: false","timeout-minutes: 20","persist-credentials: false","fetch-depth: 2","actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1","ci-product-ui-once.sh local-export-only"):
            self.assertIn(x,s)
        for x in ("workflow_dispatch","schedule:","upload-artifact","codex/meetkit-wave2-3-adapters"):
            self.assertNotIn(x,s)
        self.assertIn('if [[ "$mode" == local-export-only ]];then expected_ref=refs/heads/'+branch+';fi',outer)
        self.assertIn('if [[ "$mode" == local-export-only ]];then [[ "$MEETKIT_APPROVED_PARENT" == '+parent,outer)
        self.assertIn('journey=--local-export-only;receipt_mode=(--local-export-only);scope_marker=PRODUCT_UI_CHILD:LOCAL_EXPORT_ONLY_PASS',inner)
if __name__=="__main__":unittest.main()
