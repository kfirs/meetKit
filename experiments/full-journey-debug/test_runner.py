"""Static wrapper and receipt fixtures only, never invoke emulator/capture."""
import importlib.util
from pathlib import Path
import re
import subprocess
import unittest

ROOT=Path(__file__).resolve().parent;REPO=ROOT.parent.parent
spec=importlib.util.spec_from_file_location("receipt_filter",ROOT/"receipt_filter.py")
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)

def passing(scope="core"):
    lines=[r.FULL_SCOPE if scope=="full" else r.SCOPE]
    for stage in r.STAGES:
        if scope=="core" and stage=="NOTE":continue
        lines.append(f"PRODUCT_CAPTURE:{stage}:BEGIN")
        if stage=="FINISH":lines.extend(r.FINISH_UI)
        if stage=="MEDIA":lines.extend(["PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:10240","PRODUCT_MEDIA:VALIDATED_SEGMENT_MS:12288"])
        if stage=="COMPLETE":lines.append("PRODUCT_CAPTURE_CLEANUP:INACTIVE")
        lines.append(f"PRODUCT_CAPTURE:{stage}:PASS")
    return lines

class CaptureRunnerTest(unittest.TestCase):
    def test_exact_complete_receipt_and_privacy(self):
        good=passing()
        safe,bad=r.collect("\n".join(["private unrecognized content",*good,"ignored UI dump"]))
        self.assertEqual(safe,good);self.assertFalse(bad);self.assertTrue(r.verified(safe,bad))
        for lines in (good[1:],good+[r.SCOPE],good+["PRODUCT_CAPTURE:NOTE:PASS"],good[:-1],[x for x in good if x!=r.FINISH_UI[0]],good+["PRODUCT_CAPTURE_CLEANUP:UNKNOWN"],[x for x in good if "SEGMENT_MS:10240" not in x],
                      [x.replace("SEGMENT_MS:10240","SEGMENT_MS:180001") for x in good],good+["PRODUCT_CAPTURE:BAD:PASS"],
                      [x.replace("ACTIVE:PASS","ACTIVE:HOLD") for x in good],good+["PRODUCT_CAPTURE_HOLD:LOCK:UNKNOWN"]):
            with self.subTest(lines=lines[-3:]):
                safe,bad=r.collect("\n".join(lines));self.assertFalse(r.verified(safe,bad))
        safe,bad=r.collect("\n".join(good*4));self.assertTrue(bad);self.assertLessEqual(len(safe),r.MAX_MARKERS)

    def test_recovered_command_diagnostic_does_not_mask_terminal_hold(self):
        good=passing("full");insert=good.index("PRODUCT_CAPTURE:RESUME:PASS")
        transient="PRODUCT_CAPTURE_RECOVERED_COMMAND:RESUME:OTHER"
        good.insert(insert,transient)
        safe,bad=r.collect("\n".join(good));self.assertTrue(r.verified(safe,bad,"full"))
        for lines in (good+["PRODUCT_CAPTURE_HOLD:RESUME:COMMAND_OTHER"],
                      [x.replace("PRODUCT_CAPTURE:RESUME:PASS","PRODUCT_CAPTURE:RESUME:HOLD") for x in good],
                      [x for x in good if x!="PRODUCT_CAPTURE:FINISH:PASS"],
                      good+["PRODUCT_CAPTURE_CLEANUP:UNKNOWN"]):
            safe,bad=r.collect("\n".join(lines));self.assertFalse(r.verified(safe,bad,"full"))
        # Guard against classifying a command recovered before required
        # boundary/actual stage completion or dropping fatal details.
        source=(ROOT/"runner/product_capture_smoke.py").read_text()
        self.assertIn('assert_offline();command_diagnostics(True);emit(stage,"PASS")',source)
        self.assertIn('command_diagnostics(False);emit(stage,"HOLD")',source)
        self.assertIn('else:pending_command_diagnostics.add(kind)',source)
    def test_exact_full_and_core_scopes_cannot_mix(self):
        for scope in ("core","full"):
            good=passing(scope);safe,bad=r.collect("\n".join(good))
            self.assertTrue(r.verified(safe,bad,scope))
            self.assertFalse(r.verified(safe,bad,"full" if scope=="core" else "core"))
            for invalid in (good[1:],good+["PRODUCT_CAPTURE_SCOPE:UNKNOWN"],good+[r.SCOPE if scope=="full" else r.FULL_SCOPE]):
                safe,bad=r.collect("\n".join(invalid));self.assertFalse(r.verified(safe,bad,scope))
        full=passing("full");safe,bad=r.collect("\n".join(x for x in full if ":NOTE:" not in x));self.assertFalse(r.verified(safe,bad,"full"))
    def test_signer(self):
        sha="a"*64
        self.assertEqual(r.signer_digest("Signer #1 certificate SHA-256 digest: "+sha),sha)
        for bad in ("","Signer #2 certificate SHA-256 digest: "+sha,"Signer #1 certificate SHA-256 digest: "+sha+"\nSigner #2 certificate SHA-256 digest: "+sha):
            with self.assertRaises(ValueError):r.signer_digest(bad)

    def test_decoder_provenance_complete_status_and_exact_version(self):
        # Shell function mocks; never install packages locally or access network.
        shell=ROOT/"decoder_preflight.sh"
        prelude=r"""
set -euo pipefail
source "$1"
decoder_executable(){ [[ "${MODE:-}" != missing ]]; }
decoder_owner_output(){ printf 'ffmpeg: /usr/bin/%s\n' "$1"; }
decoder_status_output(){ printf 'install ok installed\t7:6.1.1-3ubuntu5'; }
decoder_version_output(){
  printf '%s version 6.1.1-3ubuntu5 Copyright\nconfiguration: fixture\n' "$1"
  [[ "${MODE:-}" != failed_version ]]
}
"""
        def run(body,mode=""):
            import os
            return subprocess.run(["bash","-c",prelude+"\n"+body,"_",str(shell)],env=dict(os.environ,MODE=mode),capture_output=True,text=True,timeout=5)
        ok=run('decoder_check PRODUCT_VIRTUAL_CAPTURE "7:6.1.1-3ubuntu5"')
        self.assertEqual(ok.returncode,0);self.assertIn("DECODER_READY",ok.stdout);self.assertIn("DECODER_VERSION:7:6.1.1-3ubuntu5",ok.stdout)
        for mode,marker in [("missing","HOLD_DECODER_BINARY"),("failed_version","HOLD_DECODER_VERSION")]:
            result=run('decoder_check PRODUCT_VIRTUAL_CAPTURE',mode)
            self.assertNotEqual(result.returncode,0);self.assertIn(marker,result.stdout);self.assertNotIn("DECODER_READY",result.stdout)
        self.assertNotEqual(run('decoder_check PRODUCT_VIRTUAL_CAPTURE_CHILD "7:6.1.1-3ubuntu6"').returncode,0)
        body=r"""
decoder_policy(){ printf 'ffmpeg:\n  Candidate: 7:6.1.1-3ubuntu5\n'; }
decoder_madison(){ printf ' ffmpeg | 7:6.1.1-3ubuntu5 | https://archive.ubuntu.com/ubuntu/ noble/universe amd64 Packages\n'; }
decoder_candidate /unused
"""
        self.assertEqual(run(body).stdout.strip(),"7:6.1.1-3ubuntu5")
        self.assertNotEqual(run(body.replace("archive.ubuntu.com","example.invalid")).returncode,0)
        self.assertNotEqual(run(body.replace("noble/universe","jammy/universe")).returncode,0)
        self.assertNotEqual(run(body.replace("noble/universe","noble/universe").replace(" | 7:6.1.1-3ubuntu5 |"," | 7:6.1.1-3ubuntu6 |")).returncode,0)
        # Full fallback mock: initial missing tools, pinned signed metadata and
        # exact package version installed; failed stage never reports READY.
        fallback=r"""
installed=0
decoder_executable(){ [[ "$installed" == 1 ]]; }
decoder_write_official_source(){ :; }
decoder_update(){ [[ "${MODE:-}" != bad_update ]]; }
decoder_candidate(){ printf '7:6.1.1-3ubuntu5\n'; }
decoder_install(){ [[ "$2" == 7:6.1.1-3ubuntu5 ]] || return 1; installed=1; }
decoder_setup_host /unused
"""
        result=run(fallback);self.assertEqual(result.returncode,0);self.assertIn("DECODER_INSTALL_REQUIRED",result.stdout);self.assertIn("DECODER_READY",result.stdout)
        result=run(fallback,"bad_update");self.assertNotEqual(result.returncode,0);self.assertIn("HOLD_DECODER_UPDATE",result.stdout);self.assertNotIn("DECODER_READY",result.stdout)

    def test_static_guard_scope(self):
        outer=(ROOT/"ci-product-capture-once.sh").read_text()
        inner=(ROOT/"run-in-namespace.sh").read_text()
        for f in ("ci-product-capture-once.sh","run-in-namespace.sh","decoder_preflight.sh"):subprocess.run(["bash","-n",str(ROOT/f)],check=True)
        for text in ("MEETKIT_CAPTURE_APPROVED_PARENT","MEETKIT_CAPTURE_LAB_RUN_ID","MEETKIT_CAPTURE_LAB_SHA","git show -s --format=%P","ip netns add","verify_isolated_network","env -i","runuser","lane/build-journeytest-overlay.sh","shared/bounded_log.py","HOLD_TEARDOWN","--require-pass","bt/apksigner","bt/aapt","$ns","$signer"):
            self.assertIn(text,outer)
        for text in ("hw.audioInput=yes","hw.audioOutput=no","hw.camera.back=none","hw.camera.front=none","QEMU_AUDIO_DRV=none","PULSE_SERVER=unix:/nonexistent-meetkit-ci-audio","env -i","guest_rootless_setup","observe_guest_topology","--emulator-pid","--netns","--sha256","--signer-sha256","--virtual-silence-host-mic-disabled","700","ffmpeg","ffprobe"):
            self.assertIn(text,inner)
        self.assertNotRegex(inner,r"(?m)^\s*adb_local shell pm (?:grant|revoke)\b|^\s*adb_local install\b|\bulimit\s+-f")
        self.assertNotIn("-no-audio",inner)
        self.assertNotIn("upload-artifact",outer)
        helper=(ROOT/"decoder_preflight.sh").read_text()
        self.assertIn('decoder_setup_host "$base/decoder-ubuntu.sources"',outer)
        self.assertLess(outer.index("decoder_setup_host"),outer.index("sudo ip netns add"))
        self.assertLess(inner.index("decoder_check PRODUCT_VIRTUAL_CAPTURE_CHILD"),inner.index("env -i"))
        self.assertNotIn("decoder_setup_host",inner)
        for t in ('MEETKIT_SETUP_MARKER_PREFIX=PRODUCT_VIRTUAL_CAPTURE_CHILD','source "$shared/guest_setup.sh"','guest_rootless_setup','setup_capture PROOF_NETWORK','verify_host_emulator','GUEST_VIRTUAL_ROUTES_RETAINED'):
            self.assertIn(t,inner)
        self.assertNotRegex(inner,r"(?m)^adb_local (?:root|unroot|wait-for-device)\b")
        self.assertNotIn("guest_adbd_transition",inner)
        self.assertNotRegex(inner,r"adb_local shell ip.*(?:flush|link set)")
        self.assertNotIn("GUEST_ISOLATED",inner)
        self.assertIn("sudo ip netns pids",outer)
        self.assertIn("GUEST_VIRTUAL_ROUTES_RETAINED",outer)
        self.assertIn("GUEST_TOPOLOGY_UNAVAILABLE",outer)
        self.assertIn("GUEST_TOPOLOGY_UNAVAILABLE",inner)
        self.assertIn("observe_guest_topology(sh)",inner)
        self.assertIn("observe_guest_radios(sh)",inner)
        self.assertIn("guest_rootless_setup",inner)
        self.assertNotIn("HOLD_GUEST_SETTINGS",inner)
        self.assertNotIn("setup_receipt PROOF_AIRPLANE",inner)
        for code in ("RADIO_OFF_VERIFIED","RADIO_UNAVAILABLE","RADIO_OTHER"):
            self.assertIn(code,inner);self.assertIn(code,outer)
        self.assertIn('mapfile -t guest_diagnostics',inner)
        self.assertIn('PRODUCT_CAPTURE_GUEST_RADIO:(RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)',outer)
        self.assertIn('PRODUCT_CAPTURE_GUEST_RADIO:(RADIO_OFF_VERIFIED|RADIO_UNAVAILABLE|RADIO_OTHER)',inner)
        self.assertIn("verify_capture_boundary(host_and_sole",inner)
        self.assertNotRegex(inner,r"(?m)^setup_capture PROOF_(?:LINK|ADDR4|ADDR6|ROUTE4|ROUTE6)")
        self.assertIn('grep -Fx "PRODUCT_CAPTURE_GUEST_TOPOLOGY:GUEST_TOPOLOGY_UNAVAILABLE"',outer)
        self.assertIn('grep -Fx "PRODUCT_CAPTURE_GUEST_TOPOLOGY:GUEST_TOPOLOGY_UNAVAILABLE"',inner)
        self.assertIn("HOST_LOOPBACK_ONLY_AFTER",outer)
        self.assertIn('[[ "$guest_markers" == 1 && "$radio_markers" == 1 ]]',outer)
        self.assertIn("SETUP_[A-Z_]{1,32}",outer)
        self.assertRegex(outer,r"(?m)^capture_scope=(?:core|full)$")
        self.assertIn('--scope "$capture_scope"',inner)
        self.assertIn('--require-pass --scope "$capture_scope"',outer)
        self.assertIn('--require-pass --scope "$capture_scope"',inner)
        self.assertEqual(inner.count('audio_capture=True'),2)
        self.assertEqual(inner.count('print("HOST_BOUNDARY_HOLD:"+exc.code,file=sys.stderr)'),2)
        self.assertIn("HOST_BOUNDARY_HOLD:(IDENTITY|NAMESPACE|PRIVILEGE|EXECUTABLE|ARGV|MEDIA|ENVIRONMENT|ENV_FORMAT|ENV_PATHS|ENV_AUDIO|ENV_OVERRIDE|ENV_LIBRARY|ENV_ENGINE|ADB_OVERRIDE|HOST_NETWORK|CONSOLE_LISTENER_ABSENT|CONSOLE_LISTENER_DUPLICATE|CONSOLE_LISTENER_LOOPBACK|CONSOLE_LISTENER_OWNER|CONSOLE_LISTENER_READ|ADB_LISTENER_ABSENT|ADB_LISTENER_DUPLICATE|ADB_LISTENER_LOOPBACK|ADB_LISTENER_OWNER|ADB_LISTENER_READ|GRPC_QUERY_FAILED|GRPC_UNEXPECTED)",outer)
        host_reason_filter=next(line.split("'")[1] for line in outer.splitlines() if "grep -E" in line and "HOST_BOUNDARY_HOLD:" in line)
        host_codes=("IDENTITY","NAMESPACE","PRIVILEGE","EXECUTABLE","ARGV","MEDIA","ENVIRONMENT","ADB_OVERRIDE","HOST_NETWORK","CONSOLE_LISTENER_ABSENT","CONSOLE_LISTENER_DUPLICATE","CONSOLE_LISTENER_LOOPBACK","CONSOLE_LISTENER_OWNER","CONSOLE_LISTENER_READ","ADB_LISTENER_ABSENT","ADB_LISTENER_DUPLICATE","ADB_LISTENER_LOOPBACK","ADB_LISTENER_OWNER","ADB_LISTENER_READ","GRPC_QUERY_FAILED","GRPC_UNEXPECTED")
        finite=["HOST_BOUNDARY_HOLD:"+code for code in host_codes]
        malformed=["HOST_BOUNDARY_HOLD:UNRECOGNIZED","HOST_BOUNDARY_HOLD:NAMESPACE extra","prefix HOST_BOUNDARY_HOLD:ARGV","HOST_BOUNDARY_HOLD:ENVIRONMENT=/private","raw host detail"]
        output=subprocess.run(["grep","-E",host_reason_filter],input="\n".join(finite+malformed)+"\n",capture_output=True,text=True,check=True,timeout=5)
        self.assertEqual(output.stdout.splitlines(),finite)
        console_filter=next(line.split("'")[1] for line in outer.splitlines() if "grep -E" in line and "HOST_(CONSOLE|ADB)_LISTENERS:" in line)
        finite_console=["HOST_CONSOLE_LISTENERS:V4_1:V6_1:OTHER_0:OWNER_MATCH","HOST_CONSOLE_LISTENERS:V4_0:V6_2:OTHER_MANY:OWNER_INVALID","HOST_ADB_LISTENERS:V4_1:V6_1:OTHER_0:OWNER_MATCH"]
        console_bad=[finite_console[0]+" pid=123","HOST_CONSOLE_LISTENERS:V4_3:V6_1:OTHER_0:OWNER_MATCH","HOST_CONSOLE_LISTENERS:V4_1:V6_1:OTHER_0:OWNER_qemu","HOST_CONSOLE_LISTENERS:V4_1:V6_1:OTHER_0:OWNER_MATCH /private", "users:((raw,token=SECRET))"]
        observed=subprocess.run(["grep","-E",console_filter],input="\n".join(finite_console+console_bad)+"\n",capture_output=True,text=True,check=True,timeout=5)
        self.assertEqual(observed.stdout.splitlines(),finite_console)
        for required in ('https://archive.ubuntu.com/ubuntu/','https://security.ubuntu.com/ubuntu/','Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg','noble-updates','noble-security','APT::Get::AllowUnauthenticated=false','ffmpeg=$version','--no-upgrade'):
            self.assertIn(required,helper)
        pins=lambda s:set(re.findall(r"^download (https://\S+).*?\b([0-9a-f]{40})\b",s,re.M))
        from download_pinned_sdk import PINNED
        self.assertEqual({(a.url,a.digest) for a in PINNED},pins((REPO/"experiments/product-ui-smoke/ci-product-ui-once.sh").read_text()))
        self.assertEqual(len(PINNED),6)
        self.assertIn('python "$lane/download_pinned_sdk.py" "$base"',outer)
        self.assertNotRegex(outer,r"(?m)^download ")
        t=(ROOT/"workflow.template.yml").read_text()
        for token in ("REPLACE_WITH_APPROVED_EXACT_40_HEX_PARENT","REPLACE_WITH_APPROVED_PASS_RUN_ID","REPLACE_WITH_APPROVED_LAB_EXACT_40_HEX","timeout-minutes: 30","persist-credentials: false","contents: read"):
            self.assertIn(token,t)
        self.assertNotIn("workflow_dispatch",t);self.assertNotIn("upload-artifact",t)
        active=REPO/".github/workflows/meetmekit-d1-composite-once.yml"
        if active.exists():
            # The only active workflow allowed for this lane is the inert
            # template with exact approved SHA/run substitutions. No artifacts.
            actual=active.read_text()
            parent=re.findall(r"^      MEETKIT_CAPTURE_APPROVED_PARENT: ([0-9a-f]{40})$",actual,re.M)
            run=re.findall(r"^      MEETKIT_CAPTURE_LAB_RUN_ID: ([0-9]+)$",actual,re.M)
            lab=re.findall(r"^      MEETKIT_CAPTURE_LAB_SHA: ([0-9a-f]{40})$",actual,re.M)
            self.assertEqual((len(parent),len(run),len(lab)),(1,1,1))
            expected=t.replace("REPLACE_WITH_APPROVED_EXACT_40_HEX_PARENT",parent[0]).replace("REPLACE_WITH_APPROVED_PASS_RUN_ID",run[0]).replace("REPLACE_WITH_APPROVED_LAB_EXACT_40_HEX",lab[0])
            self.assertEqual(actual, "\n".join(expected.split("\n")[2:]))
        exact="refs/heads/codex/meetkit-d1-composite"
        self.assertEqual(outer.count(exact),2)
        self.assertEqual((ROOT/"runner/product_capture_smoke.py").read_text().count(exact),1)
        self.assertIn('capture_scope=core',outer);self.assertIn('animation_proof=0',outer)
        self.assertIn('-camera-front none -port 5554',inner)
        self.assertNotRegex(inner,r'(?m)(?:^|\s)-(?:ports|grpc[^=\s]*)(?:[=\s])')
        self.assertNotIn('-grpc 8554',inner)
        self.assertNotIn('grpc-pinned',inner);self.assertNotIn('grpcio-',outer)
        self.assertIn('GITHUB_RUN_ATTEMPT:-',outer);self.assertIn('GITHUB_RUN_ATTEMPT:-',inner)
        self.assertIn('github.run_attempt == 1',t)
        self.assertIn('D1_NORMAL_FINISH_PASS',outer)
        self.assertNotIn('FULL_SYNTHETIC_FIXTURE_PASS',outer)
        self.assertIn('journey_receipt.py',outer);self.assertIn('journey_receipt.py',inner)
        self.assertNotIn('legacy-audio-installation-v1',inner)

if __name__=="__main__":unittest.main()
