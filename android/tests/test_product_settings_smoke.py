#!/usr/bin/env python3
"""Host-only deterministic parsers/selection/fixture checks, not emulator evidence."""
import importlib.util
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
import uuid
spec=importlib.util.spec_from_file_location("product_settings_smoke",Path(__file__).with_name("product_settings_smoke.py"))
smoke=importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)
P=smoke.PACKAGE

class SmokeTest(unittest.TestCase):
    def test_verified_media_fixture_preflight_and_finite_failures(self):
        import contextlib,hashlib,io,json,tempfile
        meeting="synthetic-id";title="Synthetic local media";ids=("a","b","c")
        with tempfile.TemporaryDirectory() as td:
            media=Path(td)/"media-fixture";media.mkdir()
            roles=(("a.m4a","a","audio","audio/mp4"),("b.jpg","b","photo","image/jpeg"),("c.jpg","c","photo","image/jpeg"))
            items=[]
            for name,ident,kind,mime in roles:
                payload=("synthetic-"+name).encode();(media/name).write_bytes(payload)
                items.append({"filename":name,"id":ident,"kind":kind,"mime":mime,"sha256":hashlib.sha256(payload).hexdigest(),"size_bytes":len(payload)})
            manifest={"meeting_id":meeting,"title":title,"state":"finished","consent":True,"automatic_upload":False,"endpoint":"","token_key":"","delivery":"local","items":items}
            path=media/"meeting.json";path.write_text(json.dumps(manifest))
            out=io.StringIO()
            with contextlib.redirect_stdout(out):prepared=smoke.verify_local_fixture(media,meeting,title,*ids)
            self.assertEqual([row[0] for row in prepared],["AUDIO","PHOTO6","PHOTO8","MANIFEST"])
            self.assertEqual(prepared[-1][2],path.read_bytes())
            self.assertTrue(all(hashlib.sha256(row[2]).hexdigest()==row[3] for row in prepared))
            self.assertIn("PRODUCT_UI_MEDIA_STEP:LOCAL_BYTES:PASS",out.getvalue())
            # Bad bytes and extra/foreign fixture are rejected before any guest call.
            (media/"a.m4a").write_bytes(b"PRIVATE-TEXT")
            out=io.StringIO()
            with contextlib.redirect_stdout(out),self.assertRaises(AssertionError):smoke.verify_local_fixture(media,meeting,title,*ids)
            self.assertIn("PRODUCT_UI_MEDIA_STEP_HOLD:LOCAL_BYTES:PREDICATE",out.getvalue())
            self.assertNotIn("PRIVATE-TEXT",out.getvalue())
            (media/"a.m4a").write_bytes(prepared[0][2]);(media/"extra").write_text("PRIVATE-TEXT")
            with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(AssertionError):smoke.verify_local_fixture(media,meeting,title,*ids)
            (media/"extra").unlink();manifest["automatic_upload"]=True;path.write_text(json.dumps(manifest))
            with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(AssertionError):smoke.verify_local_fixture(media,meeting,title,*ids)
    def test_binary_fixture_shell_v2_no_clobber_and_remote_receipts(self):
        import hashlib,types,subprocess
        role="PHOTO8";name=smoke.MEDIA_FIXTURE_NAMES[role];path=smoke.MEDIA_FIXTURE_DIR+"/"+name
        data=b"\x00\xff\r\nABC\x00";digest=hashlib.sha256(data).hexdigest()
        calls=[];scenario="good"
        def runner(args,**kwargs):
            calls.append((args,kwargs))
            self.assertEqual(args[:3],["adb","-s","emulator-5554"])
            self.assertTrue(kwargs["check"]);self.assertEqual(kwargs["timeout"],15)
            cmd=args[3:]
            if cmd==["features"]:
                output=b"shell_v2\ncmd\n" if scenario!="no_v2" else b"cmd\n"
            elif len(cmd)==3 and cmd[:2]==["shell","-T"]:
                self.assertEqual(cmd[2],f"run-as {smoke.PACKAGE} sh -c 'umask 077; set -C; cat > {path}'")
                self.assertEqual(kwargs["input"],data)
                if scenario=="command":raise subprocess.CalledProcessError(1,args)
                output=b"" if scenario!="write_extra" else b"unexpected"
            elif cmd[4:]==["stat","-c","%s",path]:
                output=(b"bad" if scenario=="size_format" else b"1" if scenario=="size" else str(len(data)).encode())+b"\n"
            elif cmd[4:]==["sha256sum",path]:
                output=(b"wrong" if scenario=="hash_format" else (b"0"*64 if scenario=="hash" else digest.encode())+b"  "+path.encode())+b"\n"
            elif cmd[4:]==["head","-c",str(len(data)+1),path]:
                output=b"bad" if scenario=="bytes" else data
            else:self.fail(str(cmd))
            return types.SimpleNamespace(stdout=output,stderr=b"error" if scenario=="stderr" else b"")
        smoke.shell_v2_required("emulator-5554",runner)
        smoke.copy_fixture("emulator-5554",role,name,data,digest,runner)
        smoke.readback_fixture("emulator-5554",role,name,data,digest,runner)
        for scenario,reason in (("size_format","SIZE_FORMAT"),("size","SIZE_MISMATCH"),("hash_format","HASH_FORMAT"),("hash","HASH_MISMATCH"),("bytes","BYTE_MISMATCH"),("stderr","READ_STDERR")):
            with self.assertRaisesRegex(smoke.MediaTransferHold,"^"+reason+"$"):smoke.readback_fixture("emulator-5554",role,name,data,digest,runner)
        scenario="no_v2"
        with self.assertRaisesRegex(smoke.MediaTransferHold,"SHELL_V2_UNAVAILABLE"):smoke.shell_v2_required("emulator-5554",runner)
        scenario="write_extra"
        with self.assertRaisesRegex(smoke.MediaTransferHold,"WRITE_RECEIPT"):smoke.copy_fixture("emulator-5554",role,name,data,digest,runner)
        scenario="command"
        with self.assertRaises(subprocess.CalledProcessError):smoke.copy_fixture("emulator-5554",role,name,data,digest,runner)
        old=len(calls)
        for serial,bad in (("OTHER",name),("emulator-5554","../other.jpg")):
            with self.assertRaisesRegex(smoke.MediaTransferHold,"PATH_SCOPE"):smoke.copy_fixture(serial,role,bad,data,digest,runner)
        self.assertEqual(len(calls),old)
    def test_media_step_exception_is_finite(self):
        import contextlib,io,subprocess
        for exc,expected in ((AssertionError("PRIVATE"),"PREDICATE"),(subprocess.CalledProcessError(1,["PRIVATE"]),"COMMAND"),(OSError("PRIVATE"),"READ"),(ValueError("PRIVATE"),"PARSE"),(ImportError("PRIVATE"),"IMPORT"),(RuntimeError("PRIVATE"),"CONTRACT")):
            out=io.StringIO()
            with contextlib.redirect_stdout(out),self.assertRaises(type(exc)):
                with smoke.media_step("COPY_AUDIO"):raise exc
            self.assertEqual(out.getvalue().splitlines(),["PRODUCT_UI_MEDIA_STEP:COPY_AUDIO:BEGIN","PRODUCT_UI_MEDIA_STEP_HOLD:COPY_AUDIO:"+expected])
    def test_viewport(self):
        self.assertEqual(smoke.viewport("Physical size: 1080x2400\nOverride size: 640x1280","Physical density: 420\nOverride density: 320","2.0"),(640,1280,320,2.0))
        self.assertEqual(smoke.check_profile("narrow-large",640,1280,320,2,False),320)
        self.assertEqual(smoke.check_profile("rtl-large",640,1280,320,1.5,True),320)
        self.assertEqual(smoke.check_profile("phone",1080,2400,440,1,False),1080*160/440)
        for args in [("rtl-large",640,1280,320,2,False),("narrow-large",640,1280,320,1,False),("phone",1280,640,320,1,False),("phone",2000,2400,320,1,False)]:
            with self.assertRaises(AssertionError): smoke.check_profile(*args)
        with self.assertRaises(ValueError): smoke.viewport("no display","Physical density: 320","1.0")

    def test_permission_route(self):
        d=smoke.permissions_from_dump("android.permission.RECORD_AUDIO: granted=false\nandroid.permission.POST_NOTIFICATIONS: granted=false")
        self.assertEqual(d,{"android.permission.RECORD_AUDIO":"false","android.permission.POST_NOTIFICATIONS":"false"})
        with self.assertRaises(ValueError): smoke.permissions_from_dump("android.permission.RECORD_AUDIO: granted=false\nandroid.permission.RECORD_AUDIO: granted=true")
        links="1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 state UNKNOWN mode DEFAULT\n2: eth0: <BROADCAST,MULTICAST> mtu 1500 state DOWN mode DEFAULT"
        a4="1: lo inet 127.0.0.1/8 scope host lo"
        a6="1: lo inet6 ::1/128 scope host"
        r4="local 127.0.0.1 dev lo table local proto kernel scope host\n127.0.0.0/8 dev lo proto kernel"
        r6="local ::1 dev lo table local proto kernel metric 0\nunreachable default dev lo metric 4294967295"
        base=(links,a4,a6,r4,r6)
        smoke.verify_isolated_network(*base)
        for index,extra in [(0,"\n3: tun0: <POINTOPOINT,UP> mtu 1400 state UNKNOWN"),
                            (0,"\n3: eth1: <BROADCAST,LOWER_UP> mtu 1500 state DOWN"),
                            (1,"\n2: eth0 inet 192.168.20.2/24 scope global"),
                            (2,"\n2: eth0 inet6 fe80::1/64 scope link"),
                            (3,"\n192.168.20.0/24 dev eth0 proto kernel scope link"),
                            (3,"\n10.0.0.0/8 dev tun0 table 1050"),
                            (3,"\ndefault via 192.0.2.1 dev eth0"),
                            (4,"\nfd00::/64 dev tun0 table 1002"),
                            (4,"\n2001:db8::/32 dev lo table 201")]:
            changed=list(base);changed[index]+=extra
            with self.subTest(index=index,extra=extra),self.assertRaises(AssertionError):smoke.verify_isolated_network(*changed)
        for index in range(5):
            changed=list(base);changed[index]=""
            with self.subTest(missing=index),self.assertRaises(AssertionError):smoke.verify_isolated_network(*changed)
        changed=list(base);changed[0]="unsupported argument"
        with self.assertRaises(AssertionError):smoke.verify_isolated_network(*changed)

    def test_iproute2_oneline_padding_and_identity(self):
        # iproute2 v6.8.0 ip/ipaddress.c:1520 and :1525 formats index/dev
        # then FOUR spaces before family, unlike some Android variants.
        # Source-format synthetic fixture, NOT retrieved live runner addresses.
        links="1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 state UNKNOWN mode DEFAULT"
        a4=r"1: lo    inet 127.0.0.1/8 scope host lo\       valid_lft forever preferred_lft forever"
        a6=r"1: lo    inet6 ::1/128 scope host\       valid_lft forever preferred_lft forever"
        r4="local 127.0.0.1 dev lo table local proto kernel scope host\n127.0.0.0/8 dev lo proto kernel"
        r6="local ::1 dev lo table local proto kernel metric 0 pref medium"
        import re
        self.assertIsNone(re.match(r"^\d+: ([^ ]+) (inet6?) ([^ ]+)(?:\s|$)",a4))
        self.assertIsNone(re.match(r"^\d+: ([^ ]+) (inet6?) ([^ ]+)(?:\s|$)",a6))
        smoke.verify_isolated_network(links,a4,a6,r4,r6)
        smoke.verify_isolated_network(links,a4.replace("lo    inet","lo	inet"),a6.replace("lo    inet6","lo inet6"),r4,r6)
        smoke.verify_isolated_network(links,a4.replace("scope host","brd 127.255.255.255 scope host"),a6,r4,r6)
        smoke.verify_isolated_network(links,a4,a6.replace("scope host","scope host nodad permanent noprefixroute proto kernel_lo"),r4,r6)
        smoke.verify_isolated_network(links,a4.replace("valid_lft forever preferred_lft forever","valid_lft 7200sec preferred_lft 600sec"),a6,r4,r6)
        smoke.verify_isolated_network(links,"1: lo inet 127.0.0.1/8 scope host lo valid_lft forever preferred_lft 0sec",a6,r4,r6)
        for address in (
            "1: lo    inet 192.168.1.2/24 scope global", "2: lo    inet 127.0.0.1/8 scope host",
            "1: lo@peer    inet 127.0.0.1/8 scope host","1: lo    inet6 ::1/128 scope host",
            "1: lo    inet 127.0.0.1/0 scope host","1: lo    inet 127.0.0.1 scope host",
            "1: lo    inet 127.0.0.1/8", "1: lo    inet 127.0.0.1/8 scope global",
            "1: lo    inet 127.0.0.1/8 peer 192.168.1.1/24 scope host",
            "1: lo    inet 127.0.0.1/8 brd 192.168.1.255 scope host",
            "1: lo    inet 127.0.0.1/8 any 192.168.1.1 scope host",
            "1: lo    inet 127.0.0.1/8 brd 127.255.255.255/32 scope host",
            "1: lo    inet 127.0.0.1/8 scope host lo:unexpected valid_lft forever preferred_lft forever",
            "1: lo    inet 127.0.0.1/8 scope host lo valid_lft nonsense preferred_lft forever",
            "1: lo    inet 127.0.0.1/8 scope host lo valid_lft forever preferred_lft",
            "1: lo    inet 127.0.0.1/8 scope host lo valid_lft 1sec preferred_lft 2sec",
            "1: lo    inet 127.0.0.1/8 scope host lo valid_lft 1sec preferred_lft forever",
            "1: lo    inet 127.0.0.1/8 scope host lo valid_lft forever",
            "1: lo    inet 127.0.0.1/8 scope host rogue",
            "1: lo    inet 127.0.0.1/8 scope host noprefixroute noprefixroute",
            "1: lo    inet 127.0.0.1/8 scope host proto kernel_lo proto kernel_lo",
            "1: lo    inet 127.0.0.1/8 scope host proto other",
            "1: lo    inet 127.0.0.1/8 scope host scope host",
            "1: lo    family 2 127.0.0.1/8 scope host","1: lo    inet", "",
            a4+"\n3: eth0    inet 192.168.1.2/24 scope global"):
            with self.subTest(address=address),self.assertRaises(AssertionError):
                smoke.verify_isolated_network(links,address,a6,r4,r6)
        for address in ("1: lo    inet6 fe80::1/64 scope link","1: lo    inet6 ::1/64 scope host","1: lo    inet6 ::1/128 anycast 2001:db8::1 scope host",""):
            with self.subTest(address=address),self.assertRaises(AssertionError):
                smoke.verify_isolated_network(links,a4,address,r4,r6)
        with self.assertRaises(AssertionError):smoke.verify_isolated_network(links,a4,a6,r4+"\n192.168.1.0/24 dev eth0 table 22",r6)
        with self.assertRaises(AssertionError):smoke.verify_isolated_network(links,a4,a6,r4,r6+"\nfd00::/64 dev tun0 table 44")
        with self.assertRaises(AssertionError):smoke.verify_isolated_network(links+"\n2: eth0: <BROADCAST,UP,LOWER_UP> mtu 1500 state UP",a4,a6,r4,r6)

    def test_guest_virtual_routes_classification(self):
        links="1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 state UNKNOWN"
        a4="1: lo inet 127.0.0.1/8 scope host lo"
        a6="1: lo inet6 ::1/128 scope host"
        r4="local 127.0.0.1 dev lo table local proto kernel scope host"
        r6="local ::1 dev lo table local proto kernel metric 0 pref medium"
        self.assertEqual(smoke.classify_guest_network(links,a4,a6,r4,r6),"GUEST_LOOPBACK_ONLY_HOST_BOUNDARY")
        virtual=(links+"\n2: eth0: <BROADCAST,UP,LOWER_UP> mtu 1500 state UP",a4+"\n2: eth0 inet 10.0.2.15/24 brd 10.0.2.255 scope global dynamic eth0 valid_lft 3600sec preferred_lft 1800sec",a6+"\n2: eth0 inet6 fe80::1/64 scope link",r4+"\ndefault via 10.0.2.2 dev eth0 table 1002",r6+"\nfe80::/64 dev eth0 proto kernel metric 256 pref medium")
        self.assertEqual(smoke.classify_guest_network(*virtual),"GUEST_VIRTUAL_ROUTES_RETAINED")
        with self.assertRaises(AssertionError):smoke.verify_isolated_network(*virtual)
        for i,extra in ((0,"\nmalformed link"),(1,"\n7: eth0 inet 10.0.2.8/24 scope global"),(2,"\n2: eth0 inet6 invalid/64 scope link"),(3,"\ndefault via 10.0.2.2 dev unknown"),(4,"\nfe80::/64 dev eth0 unknown flag")):
            bad=list(virtual);bad[i]+=extra
            with self.subTest(i=i),self.assertRaises(AssertionError):smoke.classify_guest_network(*bad)
        for i in range(5):
            bad=list(virtual);bad[i]=""
            with self.subTest(missing=i),self.assertRaises(AssertionError):smoke.classify_guest_network(*bad)

    def test_host_launch_env_aosp_exec(self):
        sdk=Path('/tmp/synthetic-root/sdk')
        base={'ANDROID_HOME':str(sdk),'ANDROID_SDK_ROOT':str(sdk),'QEMU_AUDIO_DRV':'none','PULSE_SERVER':'unix:/nonexistent-meetmekit-ui-audio','HOME':str(sdk.parent/'home'),'ANDROID_USER_HOME':str(sdk.parent/'home'),'ANDROID_AVD_HOME':str(sdk.parent/'avd'),'TMPDIR':str(sdk.parent/'tmp'),'PATH':str(sdk/'platform-tools')+':/usr/local/bin:/usr/bin:/bin'}
        engine=dict(base,ANDROID_EMULATOR_WRAPPER_PID='73',ANDROID_EMULATOR_LAUNCHER_DIR=str(sdk/'emulator'),MESA_RGB_VISUAL='TrueColor 24',LC_ALL='C',LD_LIBRARY_PATH=str(sdk/'emulator/lib64'),QT_QPA_PLATFORM_PLUGIN_PATH=str(sdk/'emulator/lib64/qt/plugins'),ANDROID_EMU_ENABLE_CRASH_REPORTING='0')
        raw=lambda v:b'\0'.join((k+'='+x).encode() for k,x in v.items())+b'\0'
        self.assertTrue(smoke._host_env(raw(base),73,sdk,False));self.assertTrue(smoke._host_env(raw(engine),73,sdk,False))
        self.assertTrue(smoke._host_env(raw(dict(engine,PULSE_SERVER='unix:/nonexistent-meetkit-ci-audio',PATH=str(sdk/'platform-tools')+':/usr/bin:/bin:/usr/local/bin')),73,sdk,True))
        # Runtime engine-owned metadata may evolve; callers still have exact
        # env-i launch and strict kernel/path/identity/hardware proof.
        self.assertTrue(smoke._host_env(raw(dict(engine,UNRECOGNIZED_FIELD='synthetic-metadata',MESA_RGB_VISUAL='other-benign-value',PWD='/tmp/synthetic-root')),73,sdk,False))
        for key,value in [('ANDROID_EMULATOR_WRAPPER_PID','74'),('ANDROID_EMULATOR_LAUNCHER_DIR','/tmp/alien'),('LD_LIBRARY_PATH','/tmp/alien'),('LD_LIBRARY_PATH',str(sdk/'emulator/lib64')+':'),('LD_PRELOAD','/tmp/injection.so'),('LD_AUDIT','/tmp/audit.so'),('BASH_ENV','/tmp/shell'),('ADB_SERVER_SOCKET','tcp:bad'),('ADB_SERVER_HOST','bad'),('ADB_SERVER_PORT','1234'),('ANDROID_ADB_SERVER_ADDRESS','bad'),('ANDROID_ADB_SERVER_PORT','1234'),('QEMU_AUDIO_DRV','pulse'),('PULSE_SERVER','unix:/tmp/real-audio'),('ANDROID_HOME','/tmp/alien'),('ANDROID_USER_HOME','/tmp/alien'),('HOME','/tmp/alien'),('ANDROID_AVD_HOME','/tmp/alien'),('TMPDIR','/tmp/alien'),('QT_QPA_PLATFORM_PLUGIN_PATH','/tmp/alien'),('VK_DRIVER_FILES','/tmp/alien'),('PATH',base['PATH']+':'),('PATH',base['PATH']+':/tmp/alien'),('PATH','/usr/bin:/bin')]:
            with self.subTest(key=key),self.assertRaises(smoke.HostBoundaryHold):smoke._host_env(raw(dict(engine,**{key:value})),73,sdk,False)
        for essential in base:
            missing=dict(base);del missing[essential]
            with self.subTest(missing=essential),self.assertRaises(smoke.HostBoundaryHold):smoke._host_env(raw(missing),73,sdk,False)
        for key,value,code in [('HOME','/tmp/alien','ENV_PATHS'),('QEMU_AUDIO_DRV','pulse','ENV_AUDIO'),('LD_PRELOAD','bad','ENV_OVERRIDE'),('LD_LIBRARY_PATH','/tmp/alien','ENV_LIBRARY'),('ANDROID_EMULATOR_WRAPPER_PID','74','ENV_ENGINE')]:
            with self.assertRaises(smoke.HostBoundaryHold) as cm:smoke._host_env(raw(dict(engine,**{key:value})),73,sdk,False)
            self.assertEqual(cm.exception.code,code)
        for malformed in (raw(engine)+b'QEMU_AUDIO_DRV=none\0',raw(engine)+b'bad field=test\0',raw(engine)[:-1],b''):
            with self.assertRaises(smoke.HostBoundaryHold):smoke._host_env(malformed,73,sdk,False)

    def test_host_identity_privilege_and_fixed_holds(self):
        sdk=Path('/tmp/synthetic-sdk');uid=1000
        good='Uid: 1000 1000 1000 1000\nCapEff: 0000000000000000\nCapPrm: 0000000000000000\nCapAmb: 0000000000000000\n'
        self.assertTrue(smoke._host_privilege(good,uid))
        for bad in (good.replace('1000 1000 1000 1000','1000 0 1000 1000'),good.replace('CapEff: 0000000000000000','CapEff: 0000000000200000'),good.replace('CapPrm: 0000000000000000','CapPrm: 0000000000200000'),good.replace('CapAmb: 0000000000000000','CapAmb: 0000000000200000'),good.replace('CapAmb: 0000000000000000',''),good+'Uid: 1000 1000 1000 1000\n'):
            with self.assertRaises(AssertionError):smoke._host_privilege(bad,uid)
        with self.assertRaises(AssertionError):smoke._host_privilege(good,0)
        for relative in ('emulator/emulator','emulator/qemu/linux-x86_64/qemu-system-x86_64','emulator/qemu/linux-x86_64/qemu-system-x86_64-headless'):
            self.assertTrue(smoke._host_executable(sdk/relative,sdk))
        for relative in ('emulator/other/qemu-system-x86_64','emulator/qemu/linux-x86_64/qemu-system-aarch64','other/emulator'):
            self.assertFalse(smoke._host_executable(sdk/relative,sdk))
        self.assertTrue(smoke._same_host_namespace((1,2),(1,2),(1,2)))
        self.assertFalse(smoke._same_host_namespace((1,2),(1,3),(1,2)))
        self.assertFalse(smoke._same_host_namespace((1,2),(1,2),(2,2)))
        for pid,netns,avd,serial in ((0,'fake','MeetMeKitUI','emulator-5554'),(73,'../fake','MeetMeKitUI','emulator-5554'),(73,'fake','Other','emulator-5554'),(73,'fake','MeetMeKitUI','device')):
            with self.assertRaises(smoke.HostBoundaryHold) as cm:smoke.verify_host_emulator(pid,netns,avd,serial,sdk)
            self.assertEqual(cm.exception.code,'IDENTITY')
        with self.assertRaises(ValueError):smoke.HostBoundaryHold('SENSITIVE_DETAIL')

    def test_optional_guest_topology_never_substitutes_for_required_proof(self):
        import subprocess
        good={('id','-u'):'2000',('getprop','ro.build.version.sdk'):'35',('getprop','ro.kernel.qemu'):'1',('settings','get','global','airplane_mode_on'):'1',('settings','get','global','wifi_on'):'0',('settings','get','global','mobile_data'):'0'}
        inventory=lambda:'List of devices attached\nemulator-5554\tdevice'
        calls=[]
        def denied(*args):
            calls.append(args);raise subprocess.CalledProcessError(1,'ip')
        host_calls=[]
        def host():host_calls.append(True);return True
        self.assertEqual(smoke.verify_ui_external_boundary(host,inventory,lambda *cmd:good[cmd],denied),('GUEST_TOPOLOGY_UNAVAILABLE','RADIO_UNAVAILABLE'))
        self.assertEqual(len(host_calls),2);self.assertEqual(len(calls),2)
        for key,value in ((('id','-u'),'0'),(('getprop','ro.build.version.sdk'),'34'),(('getprop','ro.kernel.qemu'),'0')):
            bad=dict(good);bad[key]=value
            with self.subTest(key=key),self.assertRaises(AssertionError):smoke.verify_ui_external_boundary(host,inventory,lambda *cmd:bad[cmd],denied)
        for before_after in ((False,True),(True,False)):
            states=iter(before_after)
            with self.assertRaises(AssertionError):smoke.verify_ui_external_boundary(lambda:next(states),inventory,lambda *cmd:good[cmd],denied)
        # A UID change during an optional command denies final gate.
        current=dict(good)
        def denied_change(*args):
            current[('id','-u')]='0';return denied(*args)
        with self.assertRaises(AssertionError):smoke.verify_ui_external_boundary(host,inventory,lambda *cmd:current[cmd],denied_change)
        with self.assertRaises(AssertionError):smoke.verify_ui_external_boundary(host,lambda:'List of devices attached',lambda *cmd:good[cmd],denied)
        with self.assertRaises(smoke.HostBoundaryHold):smoke.verify_ui_external_boundary(lambda:(_ for _ in ()).throw(smoke.HostBoundaryHold('HOST_NETWORK')),inventory,lambda *cmd:good[cmd],denied)
        self.assertEqual(smoke.observe_guest_topology(lambda *cmd:'permission denied'),'GUEST_TOPOLOGY_UNAVAILABLE')
        class ExpectedCommandHold(Exception):pass
        self.assertEqual(smoke.observe_guest_topology(lambda *cmd:(_ for _ in ()).throw(ExpectedCommandHold()),failure_types=(ExpectedCommandHold,)),'GUEST_TOPOLOGY_UNAVAILABLE')
        with self.assertRaises(TypeError):smoke.observe_guest_topology(lambda *cmd:(_ for _ in ()).throw(TypeError()))
        rows=iter(('1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 state UNKNOWN','1: lo inet 127.0.0.1/8 scope host lo','1: lo inet6 ::1/128 scope host','local 127.0.0.1 dev lo table local proto kernel scope host','local ::1 dev lo table local proto kernel metric 0 pref medium'))
        self.assertEqual(smoke.observe_guest_topology(lambda *cmd:next(rows)),'GUEST_LOOPBACK_ONLY_HOST_BOUNDARY')

    def test_optional_radio_observations_do_not_make_guest_or_host_pass(self):
        import subprocess
        identity={('id','-u'):'2000',('getprop','ro.build.version.sdk'):'35',('getprop','ro.kernel.qemu'):'1'}
        inventory=lambda:'List of devices attached\nemulator-5554\tdevice'
        for values,expected in ((('1','0','0'),'RADIO_OFF_VERIFIED'),(('0','0','1'),'RADIO_OTHER'),(('1','null','0'),'RADIO_UNAVAILABLE'),(('1','','0'),'RADIO_UNAVAILABLE'),(('1','unknown','0'),'RADIO_UNAVAILABLE')):
            radio=dict(zip(('airplane_mode_on','wifi_on','mobile_data'),values))
            def probe(*cmd):
                if cmd[0]=='ip':raise subprocess.CalledProcessError(1,'ip')
                return radio[cmd[-1]]
            self.assertEqual(smoke.verify_ui_external_boundary(lambda:True,inventory,lambda *cmd:identity[cmd],probe),('GUEST_TOPOLOGY_UNAVAILABLE',expected))
            with self.assertRaises(AssertionError):smoke.verify_ui_external_boundary(lambda:False,inventory,lambda *cmd:identity[cmd],probe)
            with self.assertRaises(AssertionError):smoke.verify_ui_external_boundary(lambda:True,inventory,lambda *cmd:'0',probe)
        with self.assertRaises(TypeError):smoke.observe_guest_radios(lambda *cmd:(_ for _ in ()).throw(TypeError()))
        class ExpectedHold(Exception):pass
        self.assertEqual(smoke.observe_guest_radios(lambda *cmd:(_ for _ in ()).throw(ExpectedHold()),failure_types=(ExpectedHold,)),'RADIO_UNAVAILABLE')

    def test_fresh_install_exact_bytes_not_human_stdout(self):
        import hashlib,subprocess,tempfile
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as td:
            apk=Path(td)/'candidate.apk';apk.write_bytes(b'synthetic exact APK fixture')
            digest=hashlib.sha256(apk.read_bytes()).hexdigest()
            installed='/data/app/~~test/com.inpersonmeetkit.app-test/base.apk'
            good_path=('package:'+installed+'\n').encode()
            good_hash=(digest+'  '+installed+'\n').encode()
            completed=lambda code=0,stdout=b'',stderr=b'':SimpleNamespace(returncode=code,stdout=stdout,stderr=stderr)
            known=(completed(stdout=b'Performing Streamed Install\r\nSuccess\r\n'),completed(stdout=good_path),completed(stdout=good_hash))
            for first,label in ((known[0],'INSTALL_KNOWN_RECEIPT'),(completed(stdout=b'Other benign tool output\n'),'INSTALL_EXACT_BYTES_RECEIPT'),(completed(),'INSTALL_EXACT_BYTES_RECEIPT')):
                events=iter((first,*known[1:]));calls=[]
                def runner(command,**kwargs):calls.append(command);return next(events)
                self.assertEqual(smoke.install_exact_ui_apk('emulator-5554',apk,runner),label)
                self.assertEqual(calls[0],['adb','-s','emulator-5554','install','--streaming','--no-incremental',str(apk)])
                self.assertEqual(calls[1],['adb','-s','emulator-5554','shell','pm','path',P]);self.assertEqual(calls[2][-2:],['sha256sum',installed])
                self.assertEqual(len(calls),3)
            cases=((completed(1,b'Success'),known[1],known[2],'INSTALL_EXIT'),(completed(1,stderr=b'adb: failed to install (private path): Failure [INSTALL_FAILED_INVALID_APK]'),known[1],known[2],'INSTALL_PACKAGE_REJECTED'),(completed(0,stderr=b'Failure [INSTALL_FAILED_INVALID_APK]'),known[1],known[2],'INSTALL_RECEIPT_REJECTED'),(known[0],completed(3),known[2],'INSTALL_PACKAGE_QUERY'),(known[0],completed(stdout=b'package:/elsewhere/base.apk\n'),known[2],'INSTALL_PACKAGE_PATH'),(known[0],completed(stdout=good_path+good_path),known[2],'INSTALL_PACKAGE_PATH'),(known[0],known[1],completed(1),'INSTALL_HASH_QUERY'),(completed(stdout=b'Unknown'),known[1],completed(stdout=b'0'*64+b'  '+installed.encode()),'INSTALL_HASH_MISMATCH'))
            for first,second,third,code in cases:
                events=iter((first,second,third))
                with self.subTest(code=code),self.assertRaises(smoke.InstallHold) as e:smoke.install_exact_ui_apk('emulator-5554',apk,lambda *_a,**_kw:next(events))
                self.assertEqual(e.exception.code,code)
            with self.assertRaises(smoke.InstallHold) as e:smoke.install_exact_ui_apk('emulator-5554',apk,lambda *_a,**_kw:(_ for _ in ()).throw(subprocess.TimeoutExpired('adb',45)))
            self.assertEqual(e.exception.code,'INSTALL_TIMEOUT')
            with self.assertRaises(smoke.InstallHold) as e:smoke.install_exact_ui_apk('user-phone',apk,lambda *_a,**_kw:(_ for _ in ()).throw(TypeError()))
            self.assertEqual(e.exception.code,'INSTALL_EXEC')

    def test_editable_target_and_focus_are_not_button_usability(self):
        label='Add agent display name';width,height,dpi=720,1280,320
        node=lambda text,desc,extra='':ET.fromstring(f'<hierarchy><node package="{P}" class="android.widget.EditText" content-desc="{desc}" text="{text}" visible-to-user="true" enabled="true" clickable="true" focusable="true" focused="true" bounds="[20,80][700,160]" {extra}/></hierarchy>')
        tree=node(label,label)
        self.assertTrue(smoke.verify_editable_focus(tree,label,None,width,height,dpi))
        self.assertIsNone(smoke.find_control(tree,label,width,height,action=True,min_height=96))
        self.assertTrue(smoke.verify_editable_focus(node('FixtureAgent',label),label,'FixtureAgent',width,height,dpi))
        with self.assertRaises(AssertionError):smoke.verify_editable_focus(node('wrong',label),label,'FixtureAgent',width,height,dpi)
        tree.find('node').set('focused','false')
        with self.assertRaises(AssertionError):smoke.verify_editable_focus(tree,label,None,width,height,dpi)
        tree.find('node').set('bounds','[20,80][700,130]');self.assertIsNone(smoke.exact_editable(tree,label,width,height,dpi))
        secret='Writer token (never displayed or sent except to this server)'
        self.assertTrue(smoke.verify_editable_focus(node(secret,secret,'password="true"'),secret,None,width,height,dpi))
        self.assertTrue(smoke.verify_editable_focus(node('••••',secret,'password="true"'),secret,'fake',width,height,dpi))
        with self.assertRaises(AssertionError):smoke.verify_editable_focus(node('fake',secret,'password="true"'),secret,'fake',width,height,dpi)
        with self.assertRaises(AssertionError):smoke.verify_editable_focus(node('••••',secret,'password="false"'),secret,'fake',width,height,dpi)
        d=node(label,label);ET.SubElement(d,'node',d.find('node').attrib)
        with self.assertRaises(AssertionError):smoke.exact_editable(d,label,width,height,dpi)
        scroll=ET.fromstring(f'<hierarchy><node package="{P}" class="android.widget.ScrollView" scrollable="true" bounds="[0,200][720,1120]"/></hierarchy>')
        self.assertEqual(smoke.scroll_region(scroll,width,height,dpi),(0,200,720,1120))
        scroll.find('node').set('package','other');self.assertIsNone(smoke.scroll_region(scroll,width,height,dpi))
        self.assertEqual(smoke.focus_package(f'mCurrentFocus=Window{{12abc u0 {P}/.MainActivity}}'),P)
        self.assertIsNone(smoke.focus_package('mCurrentFocus=null'))
        with self.assertRaises(AssertionError):smoke.emit_ui_stage('PRIVATE_TEXT','BEGIN')

    def test_exact_clipped_field_direction(self):
        label='Add agent display name';dims=(720,1280,320)
        tree=ET.Element('hierarchy');parent=ET.SubElement(tree,'node',{'package':P,'class':'android.widget.ScrollView','scrollable':'true','bounds':'[0,100][720,1200]'})
        row=ET.SubElement(parent,'node',{'package':P,'class':'android.widget.EditText','content-desc':label,'visible-to-user':'true','enabled':'true','clickable':'true','focusable':'true','bounds':'[20,1160][700,1200]'})
        self.assertEqual(smoke.editable_clip_direction(tree,label,*dims),'up');self.assertIsNone(smoke.editable_action_target(tree,label,*dims))
        row.set('bounds','[20,100][700,140]');self.assertEqual(smoke.editable_clip_direction(tree,label,*dims),'down')
        row.set('bounds','[20,500][700,540]')
        with self.assertRaises(smoke.FieldHold) as exc:smoke.editable_clip_direction(tree,label,*dims)
        self.assertEqual(exc.exception.code,'TARGET_INTERIOR_UNDERSIZED')
        row.set('bounds','[20,500][700,596]');self.assertIsNotNone(smoke.editable_action_target(tree,label,*dims))
        row.set('package','other');self.assertIsNone(smoke.editable_clip_direction(tree,label,*dims))
        row.set('package',P);ET.SubElement(parent,'node',row.attrib)
        with self.assertRaises(smoke.FieldHold) as exc:smoke.editable_clip_direction(tree,label,*dims)
        self.assertEqual(exc.exception.code,'FIELD_AMBIGUOUS')

    def test_field_confirmation_observation_only_and_private_markers(self):
        import io,contextlib,re,subprocess
        label='Add agent display name';token='Writer token (never displayed or sent except to this server)';dims=(720,1280,320);ime='com.android.inputmethod.latin'
        hidden=lambda:('HIDDEN',None);shown=lambda:('OWN_SHOWN',ime);own=lambda:smoke.OWN_SETTINGS_WINDOW
        app='mFocusedApp=ActivityRecord{def u0 '+P+'/.MainActivity t15}'
        own_raw='mCurrentFocus=Window{abc u0 '+P+'/.MainActivity}\n'+app
        bare_raw='mCurrentFocus=Window{abc u0 InputMethod}\n'+app
        ime_raw='mCurrentFocus=Window{abc u0 '+ime+'/.LatinIME}\n'+app
        bare=smoke.settings_window_evidence(bare_raw);component=smoke.settings_window_evidence(ime_raw)
        self.assertEqual(smoke.settings_window_evidence(own_raw),own());self.assertEqual(bare,('IME_WINDOW','OWN',None));self.assertEqual(component,('IME_COMPONENT','OWN',ime))
        def tree(text,desc=label,focused=True,password=False,bounds='[20,80][700,176]'):
            root=ET.Element('hierarchy');panel=ET.SubElement(root,'node',{'package':P,'class':'android.widget.ScrollView','scrollable':'true','visible-to-user':'true','bounds':'[0,40][720,1200]'});ET.SubElement(panel,'node',{'package':P,'class':'android.widget.EditText','content-desc':desc,'text':text,'visible-to-user':'true','enabled':'true','clickable':'true','focusable':'true','focused':str(focused).lower(),'bounds':bounds,'password':str(password).lower()});return root
        confirm=lambda read,target,expected,sleep,focus=own,read_ime=hidden:smoke.wait_settings_own_focus(focus,read_ime,read,target,expected,*dims,sleep=sleep)
        full=tree(label);clipped=tree(label,bounds='[20,1199][700,1200]')
        self.assertIsNotNone(smoke.editable_action_target(full,label,*dims));self.assertIsNone(smoke.editable_action_target(clipped,label,*dims));self.assertIsNone(smoke.editable_action_target(tree(label,bounds='[20,1170][700,1266]'),label,*dims))
        self.assertTrue(confirm(lambda:clipped,label,None,lambda _:self.fail('should read'),read_ime=shown))
        with self.assertRaises(smoke.FieldHold) as exc:confirm(lambda:clipped,label,None,lambda _:None)
        self.assertEqual(exc.exception.code,'FIELD_NO_VISIBLE')
        calls=[];states=iter([tree(label,focused=False),tree(label),tree('FixtureAgent')])
        self.assertTrue(confirm(lambda:next(states),label,'FixtureAgent',calls.append));self.assertEqual(calls,[.3,.3])
        self.assertTrue(confirm(lambda:tree(label),label,None,lambda _:self.fail('unexpected retry')))
        for bad,code,target in [(tree('x','HTTPS server origin (optional)'),'FIELD_WRONG_FOCUS',label),(tree('x'),'FIELD_EXISTING_VALUE',label),(tree(token,token,password=False),'FIELD_NOT_PROTECTED',token)]:
            with self.assertRaises(smoke.FieldHold) as exc:confirm(lambda:bad,target,None,lambda _:self.fail('must fail immediately'))
            self.assertEqual(exc.exception.code,code)
        for pkg,keyboard,code in [(('FOREIGN','OWN',None),shown,'WINDOW_FOREIGN'),(('NONE','OWN',None),shown,'WINDOW_UNKNOWN'),(component,hidden,'IME_RELATION'),(own(),lambda:('UNKNOWN',None),'IME_UNKNOWN'),(smoke.settings_window_evidence(bare_raw.replace(app,'mFocusedApp=null')),shown,'WINDOW_UNKNOWN'),(smoke.settings_window_evidence(bare_raw.replace(P,'other.app')),shown,'WINDOW_FOREIGN'),(component,lambda:('OWN_SHOWN','com.google.android.inputmethod.latin'),'IME_RELATION')]:
            with self.assertRaises(smoke.FieldHold) as exc:confirm(lambda:self.fail('unexpected dump'),label,None,lambda _:self.fail('unsafe retry'),focus=lambda:pkg,read_ime=keyboard)
            self.assertEqual(exc.exception.code,code)
        focus_values=iter([bare,component,own(),own()]);calls=[]
        self.assertTrue(confirm(lambda:clipped,label,None,calls.append,focus=lambda:next(focus_values),read_ime=shown));self.assertEqual(calls,[.3,.3])
        focus_values=iter([own(),('FOREIGN','OWN',None)])
        with self.assertRaises(smoke.FieldHold) as exc:confirm(lambda:full,label,None,lambda _:self.fail('unsafe retry'),focus=lambda:next(focus_values),read_ime=shown)
        self.assertEqual(exc.exception.code,'WINDOW_FOREIGN')
        pending=[]
        with self.assertRaises(smoke.FieldHold) as exc:confirm(lambda:tree('partial'),label,'FixtureAgent',pending.append)
        self.assertEqual(exc.exception.code,'FIELD_UNCONFIRMED_VALUE');self.assertEqual(pending,[.3]*4)
        states=iter([tree('•••x',token,password=True),tree('••••',token,password=True)])
        self.assertTrue(confirm(lambda:next(states),token,'fake',lambda _:None))
        bad=tree(label);ET.SubElement(bad,'node',{'package':'com.android.permissioncontroller'})
        with self.assertRaises(smoke.FieldHold) as exc:confirm(lambda:bad,label,None,lambda _:self.fail('unsafe retry'))
        self.assertEqual(exc.exception.code,'PERMISSION_OVERLAY')
        failed=[]
        def transient():
            if not failed:failed.append(True);raise subprocess.TimeoutExpired('synthetic',1)
            return full
        self.assertTrue(confirm(transient,label,None,lambda _:None))
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            with smoke.field_step(token,'READBACK'):pass
            with self.assertRaises(smoke.FieldHold):
                with smoke.field_step(token,'FOCUS'):raise smoke.FieldHold('IME_RELATION')
            with self.assertRaises(ValueError):
                with smoke.settings_detail_step('AGENT_SPINNER'):raise ValueError('private synthetic value')
        self.assertEqual(output.getvalue().splitlines(),['PRODUCT_UI_FIELD:SERVER_TOKEN:READBACK:BEGIN','PRODUCT_UI_FIELD:SERVER_TOKEN:READBACK:PASS','PRODUCT_UI_FIELD:SERVER_TOKEN:FOCUS:BEGIN','PRODUCT_UI_FIELD_HOLD:SERVER_TOKEN:IME_RELATION','PRODUCT_UI_FIELD:SERVER_TOKEN:FOCUS:HOLD','PRODUCT_UI_SETTINGS:AGENT_SPINNER:BEGIN','PRODUCT_UI_SETTINGS:AGENT_SPINNER:HOLD'])
        with self.assertRaises(AssertionError):
            with smoke.field_step('PRIVATE','TAP'):pass
        with self.assertRaises(AssertionError):
            with smoke.settings_detail_step('PRIVATE'):pass
        for name in ('ci-product-ui-once.sh','run-in-namespace.sh'):
            runner=Path(__file__).resolve().parents[2]/'experiments/product-ui-smoke'/name
            expr=next(line.split("'")[1] for line in runner.read_text().splitlines() if "grep -E '^PRODUCT_UI_(POPUP_HOLD:" in line)
            self.assertTrue(all(re.fullmatch(expr,line) for line in output.getvalue().splitlines()))
            for reason in smoke.FIELD_HOLD_CODES:self.assertIsNotNone(re.fullmatch(expr,'PRODUCT_UI_FIELD_HOLD:AGENT_NAME:'+reason))
            for bad in ('PRODUCT_UI_FIELD:SERVER_TOKEN:READBACK:PASS private','PRODUCT_UI_FIELD:OTHER:INPUT:PASS','PRODUCT_UI_FIELD_HOLD:SERVER_TOKEN:PRIVATE','PRODUCT_UI_SETTINGS:PRIVATE:PASS','prefix PRODUCT_UI_SETTINGS:OPEN:PASS'):
                self.assertIsNone(re.fullmatch(expr,bad))

    def test_exact_settings_current_editor_hint_parameter(self):
        from product_capture_smoke import note_ime_evidence
        name="com.android.inputmethod.latin";cls=name+".LatinIME"
        stock=" mShowRequested=true mShowExplicitlyRequested=true mShowForced=false mInputShown=true"
        def receipt(field):return ("Current Input Method Manager state:\n mCurMethodId="+name+"/.LatinIME\n"+stock+"\n"
            "Input method service state for "+cls+"@abc:\n"
            " mInputStarted=true mInputViewStarted=true mCandidatesViewStarted=false\n"
            " mInputEditorInfo:\n  inputType=0x1 imeOptions=0x0 privateImeOptions=null\n"
            "  hintText="+field+" label=null\n  packageName="+P+" autofillId=1 fieldId=-1 fieldName=null\n"
            " mIsInputViewShown=true mStatusIcon=0\n")
        for field in smoke.EDITABLE_FIELDS:
            with self.subTest(field=field):
                correct=receipt(field)
                self.assertEqual(smoke.settings_ime_evidence(correct,field),("OWN_SHOWN",name))
                self.assertEqual(note_ime_evidence(correct),("UNKNOWN",None)) # default remains Quick note
                for wrong in ("Quick note", *(x for x in smoke.EDITABLE_FIELDS if x!=field), "Unknown field"):
                    self.assertEqual(smoke.settings_ime_evidence(receipt(wrong),field),("UNKNOWN",None))
                for bad in (correct.replace(P,"foreign.app"),correct.replace("mInputEditorInfo:","mHistoricalEditor:"),correct.replace("mInputViewStarted=true","mInputViewStarted=false"),correct+"mInputShown=false\n",correct.replace("  hintText=", "  hintText=Other label=null\n  hintText=")):
                    self.assertEqual(smoke.settings_ime_evidence(bad,field),("UNKNOWN",None))
        self.assertEqual(note_ime_evidence(receipt("Quick note")),("OWN_SHOWN",name))
        with self.assertRaises(AssertionError):smoke.settings_ime_evidence(receipt("Quick note"),"Quick note")
        with self.assertRaises(AssertionError):smoke.settings_ime_evidence(receipt("Unknown field"),"Unknown field")

    def test_no_mic_permission_convergence_and_preflight_markers(self):
        import contextlib,io,subprocess
        from product_capture_smoke import Hold
        record='android.permission.RECORD_AUDIO: granted=false'
        notify='android.permission.POST_NOTIFICATIONS : granted = false, flags=[ USER_SET ]'
        complete=record+'\n'+notify
        receipts=iter((record,notify,complete));sleeps=[]
        self.assertEqual(smoke.ui_denied_permissions(lambda:next(receipts),sleep=sleeps.append),{
            'android.permission.RECORD_AUDIO':'false','android.permission.POST_NOTIFICATIONS':'false'})
        self.assertEqual(sleeps,[.5,.5])
        for receipt,code in ((record+'\n'+notify.replace('false','true'),'PERMISSION_NOTIFY_UNEXPECTED_GRANTED'),(record+'\nandroid.permission.POST_NOTIFICATIONS: granted=unknown','PERMISSION_NOTIFY_INVALID'),(record+'\n'+record.replace('false','true')+'\n'+notify,'PERMISSION_RECORD_AMBIGUOUS')):
            # Unexpected grant, malformed and contradiction never retry.
            calls=[];out=io.StringIO()
            def read():calls.append(True);return receipt
            with contextlib.redirect_stdout(out),self.assertRaises(Hold):smoke.ui_denied_permissions(read,sleep=lambda _:self.fail('unsafe retry'))
            self.assertEqual(len(calls),1);self.assertIn('PRODUCT_UI_PERMISSION_HOLD:',out.getvalue());self.assertNotIn(receipt,out.getvalue())
        calls=[];out=io.StringIO()
        def missing():calls.append(True);raise subprocess.TimeoutExpired('synthetic',4)
        with contextlib.redirect_stdout(out),self.assertRaises(Hold):smoke.ui_denied_permissions(missing,sleep=lambda _:None)
        self.assertEqual(len(calls),8);self.assertEqual(out.getvalue(),'PRODUCT_UI_PERMISSION_HOLD:PERMISSION_READ_UNAVAILABLE\n')
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            with smoke.ui_preflight_step('APK'):pass
            with self.assertRaises(ValueError):
                with smoke.ui_preflight_step('FRESHNESS'):raise ValueError('private path')
        self.assertEqual(out.getvalue(),'PRODUCT_UI_PREFLIGHT:APK:BEGIN\nPRODUCT_UI_PREFLIGHT:APK:PASS\nPRODUCT_UI_PREFLIGHT:FRESHNESS:BEGIN\nPRODUCT_UI_PREFLIGHT:FRESHNESS:HOLD\n')
        with self.assertRaises(AssertionError):
            with smoke.ui_preflight_step('PRIVATE_VALUE'):pass

    def test_history_fixture_readiness_and_note_exactness(self):
        import contextlib,io
        tree=ET.Element('hierarchy')
        def add(label,rect='[0,0][720,80]'):
            return ET.SubElement(tree,'node',{'package':P,'text':label,'bounds':rect,'visible-to-user':'true'})
        add('Synthetic prior meeting')
        self.assertFalse(smoke.selected_fixture_ready(tree,720,1280)) # list title alone
        add('Finished local record\nStarted: 2026-12-29T10:00:00Z','[0,80][720,230]')
        self.assertTrue(smoke.selected_fixture_ready(tree,720,1280))
        zone=smoke.fixture_locale_and_timezone("config: mcc310-mnc260-en-rUS-ldltr", "en-US", "UTC")
        self.assertEqual(zone,"UTC")
        self.assertEqual(smoke.fixture_note_label(1,zone),"Saved note · Dec 29, 2026, 10:00 AM\nSynthetic note 1")
        self.assertEqual(smoke.fixture_note_label(12,"Asia/Jerusalem"),"Saved note · Dec 29, 2026, 12:00 PM\nSynthetic note 12")
        self.assertEqual(smoke.fixture_note_label(12,"America/Los_Angeles"),"Saved note · Dec 29, 2026, 2:00 AM\nSynthetic note 12")
        for cfg,locale,tz in (("config: de-rDE-ldltr","de-DE","UTC"),("config: en-rUS-ldltr","fr-FR","UTC"),("config: en-rUS-ldltr","en-US",""),("config: en-rUS-ldltr","en-US","Not/A_Zone")):
            with self.assertRaises(AssertionError):smoke.fixture_locale_and_timezone(cfg,locale,tz)
        note=smoke.fixture_note_label(1,zone)
        first=add(note.replace('\n',' '),'[0,240][720,340]') # XML attribute whitespace normalization
        add(note+'0','[0,350][720,450]')
        self.assertIs(smoke.find_control(tree,note,720,1280,match='normalized'),first)
        tree.remove(first)
        self.assertIsNone(smoke.find_control(tree,note,720,1280,match='normalized'))
        add('Selected meeting unavailable','[0,460][720,560]')
        with self.assertRaises(AssertionError):smoke.selected_fixture_ready(tree,720,1280)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            with smoke.history_detail_step('OPEN'):pass
            with self.assertRaises(ValueError):
                with smoke.history_detail_step('READY'):raise ValueError('private UI')
        self.assertEqual(out.getvalue(),'PRODUCT_UI_HISTORY:OPEN:BEGIN\nPRODUCT_UI_HISTORY:OPEN:PASS\nPRODUCT_UI_HISTORY:READY:BEGIN\nPRODUCT_UI_HISTORY:READY:HOLD\n')
        with self.assertRaises(AssertionError):
            with smoke.history_detail_step('PRIVATE_UI'):pass

    def test_history_back_list_is_not_selected_title(self):
        tree=ET.Element('hierarchy')
        def add(text,desc='',bounds='[0,0][720,100]',enabled='true',clickable='false'):
            return ET.SubElement(tree,'node',{'package':P,'text':text,'content-desc':desc,'bounds':bounds,'visible-to-user':'true','enabled':enabled,'clickable':clickable})
        add('Synthetic prior meeting')
        detail=add('Finished local record','',bounds='[0,100][720,220]')
        self.assertFalse(smoke.history_list_fixture_ready(tree,720,1280,320))
        tree.remove(detail);add('Previous meetings','',bounds='[0,100][720,220]')
        self.assertFalse(smoke.history_list_fixture_ready(tree,720,1280,320))
        button=add('Open meeting','Open meeting: Synthetic prior meeting',bounds='[0,240][720,340]',clickable='true',enabled='false')
        self.assertFalse(smoke.history_list_fixture_ready(tree,720,1280,320))
        button.set('enabled','true');button.set('bounds','[0,240][720,300]')
        self.assertFalse(smoke.history_list_fixture_ready(tree,720,1280,320))
        button.set('bounds','[0,240][720,340]')
        self.assertTrue(smoke.history_list_fixture_ready(tree,720,1280,320))
        button.set('content-desc','Open meeting: other fixture')
        self.assertFalse(smoke.history_list_fixture_ready(tree,720,1280,320))

    def test_control(self):
        x=f'''<hierarchy><node package="{P}" bounds="[0,0][320,640]" clickable="true" enabled="true">
                    <node package="{P}" bounds="[0,20][320,80]" text="Preferred agent" enabled="true"/>
                    <node package="{P}" bounds="[0,100][320,160]" content-desc="Preferred transcript language" enabled="true" clickable="true"/>
                    <node package="{P}" bounds="[0,170][320,230]" text="Evidence\nSynthetic note 10" enabled="true"/>
                    <node package="{P}" bounds="[0,240][320,300]" text="Evidence&#10;Synthetic note 1" enabled="true"/>
                    <node package="{P}" bounds="[0,310][320,370]" text="Send to agent" enabled="false" clickable="true"/>
                    <node package="{P}" bounds="[0,400][320,420]" text="Tiny" enabled="true" clickable="true"/>
                    <node package="{P}" bounds="[0,430][320,490]" text="Hidden" visible-to-user="false" enabled="true" clickable="true"/>
                    <node package="com.example.other" bounds="[0,500][320,560]" text="Other package" enabled="true" clickable="true"/>
                  </node></hierarchy>'''
        root=ET.fromstring(x)
        fn=lambda name,**kw: smoke.find_control(root,name,320,640,**kw)
        self.assertEqual(smoke.rect(fn("Preferred agent",action=True,min_height=48)),(0,20,320,80))
        self.assertEqual(smoke.rect(fn("Preferred transcript language",action=True,min_height=48)),(0,100,320,160))
        self.assertIsNotNone(fn("\nSynthetic note 1",match="suffix"))
        self.assertIsNone(fn("Send to agent",action=True,min_height=48))
        self.assertEqual(fn("Send to agent").get("enabled"),"false")
        self.assertIsNone(fn("Tiny",action=True,min_height=48));self.assertIsNone(fn("Hidden",action=True));self.assertIsNone(fn("Other package"))
        duplicate=ET.SubElement(root,"node",{"package":P,"bounds":"[0,570][320,630]","text":"Preferred agent","enabled":"true","clickable":"true"})
        with self.assertRaises(AssertionError): fn("Preferred agent",action=True,min_height=48)
        root.remove(duplicate)
        self.assertIsNone(smoke.visible_rect(ET.fromstring('<node bounds="[-1,0][100,60]"/>'),320,640,48))

    def test_popup_diagnostics_and_strict_scroll(self):
        field="Preferred agent";dims=(720,1280,320);safe=(0,48,720,1200)
        def tree(target=False):
            root=ET.Element('hierarchy');lst=ET.SubElement(root,'node',{'package':P,'class':'android.widget.ListView','enabled':'true','clickable':'false','scrollable':'true','bounds':'[20,200][700,700]'})
            ET.SubElement(lst,'node',{'package':P,'class':'android.widget.CheckedTextView','resource-id':'android:id/text1','text':'No default (local only)','enabled':'true','clickable':'true','bounds':'[20,200][700,296]'})
            if target:ET.SubElement(lst,'node',{'package':P,'class':'android.widget.CheckedTextView','resource-id':'android:id/text1','text':'FixtureAgent','enabled':'true','clickable':'true','bounds':'[20,300][700,396]'})
            return root
        self.assertEqual(smoke.popup_row_evidence(tree(),field,*dims,safe),(None,'ROW_MISSING'))
        self.assertIsNotNone(smoke.exact_popup_scroll(tree(),field,*dims,safe));self.assertIsNone(smoke.exact_popup_scroll(tree(True),field,*dims,safe))
        for key,bad,reason in (('resource-id','other:id/text1','ROW_IDENTITY'),('visible-to-user','false','ROW_HIDDEN'),('enabled','false','ROW_DISABLED'),('clickable','false','ROW_NOT_ACTIONABLE'),('bounds','[20,300][700,395]','ROW_UNDERSIZED'),('bounds','[20,650][700,746]','ROW_CLIPPED')):
            t=tree(True);t[0][1].set(key,bad);self.assertEqual(smoke.popup_row_evidence(t,field,*dims,safe),(None,reason))
        self.assertEqual(smoke.popup_row_evidence(tree(True),field,*dims,(0,350,720,1200)),(None,'ROW_OUTSIDE_SAFE'))
        for key,bad in (('scrollable','false'),('bounds','[20,1180][700,1279]')):
            t=tree();t[0].set(key,bad);self.assertIsNone(smoke.exact_popup_scroll(t,field,*dims,safe))
        t=tree();t[0][0].set('text','wrong list');self.assertIsNone(smoke.exact_popup_scroll(t,field,*dims,safe))
        # Nonfocusable foreign overlays are unsafe even if the own popup remains focused.
        for rect in ('[100,300][300,400]','[0,0][720,1280]',None):
            t=tree(True);attrs={'package':'foreign','visible-to-user':'true','clickable':'false'}
            if rect is not None:attrs['bounds']=rect
            ET.SubElement(t,'node',attrs)
            with self.assertRaisesRegex(smoke.PopupHold,'FOREIGN_OVERLAY'):smoke.popup_row_evidence(t,field,*dims,safe)
            t=tree();ET.SubElement(t,'node',attrs)
            with self.assertRaisesRegex(smoke.PopupHold,'FOREIGN_OVERLAY'):smoke.exact_popup_scroll(t,field,*dims,safe)
        t=tree(True);ET.SubElement(t,'node',{'package':'com.android.systemui','bounds':'[0,0][720,48]'})
        self.assertEqual(smoke.popup_row_evidence(t,field,*dims,safe)[0],(20,300,700,396))
        t=tree();ET.SubElement(t,'node',{'package':'foreign','visible-to-user':'false','bounds':'[0,0][720,1280]'})
        self.assertIsNotNone(smoke.exact_popup_scroll(t,field,*dims,safe))
        t=tree();ET.SubElement(t,'node',dict(t[0].attrib));self.assertIsNone(smoke.exact_popup_scroll(t,field,*dims,safe))
        state={'scrolled':False,'tapped':False};touch=[]
        readback=ET.Element('hierarchy');spin=ET.SubElement(readback,'node',{'package':P,'class':'android.widget.Spinner','content-desc':field,'enabled':'true','bounds':'[20,200][700,296]'})
        ET.SubElement(spin,'node',{'package':P,'text':'FixtureAgent','bounds':'[20,200][700,296]'})
        def window():return ('ACTIVITY',None) if state['tapped'] else ('POPUP','exact')
        def read():return readback if state['tapped'] else tree(state['scrolled'])
        def scroll(x,start,end):touch.append(('scroll',x,start,end));state['scrolled']=True
        def tap(x,y):touch.append(('tap',x,y));state['tapped']=True
        smoke.select_owned_spinner(window,read,tap,field,*dims,read_safe=lambda:safe,scroll_once=scroll,clock=lambda:0,sleep=lambda _:None)
        self.assertEqual([row[0] for row in touch],['scroll','tap']);self.assertEqual(touch[-1],('tap',360,348))
        with self.assertRaisesRegex(smoke.PopupHold,'POPUP_NOT_OPEN'):
            smoke.select_owned_spinner(lambda:('ACTIVITY',None),lambda:self.fail('no popup read'),lambda *_:self.fail('no touch'),field,*dims,read_safe=lambda:safe,scroll_once=lambda *_:self.fail('no scroll'),clock=lambda:0,sleep=lambda _:None)
        with self.assertRaisesRegex(smoke.PopupHold,'ROW_OUTSIDE_SAFE'):
            smoke.select_owned_spinner(lambda:('POPUP','exact'),lambda:tree(True),lambda *_:self.fail('no touch'),field,*dims,read_safe=lambda:None,scroll_once=lambda *_:self.fail('no scroll'),clock=lambda:0,sleep=lambda _:None)

    def test_owned_native_spinner_popup_selection(self):
        import re,io,contextlib
        uid=10123;title='Window{abc u0 PopupWindow:2def}';app='mFocusedApp=ActivityRecord{def u0 '+P+'/.MainActivity t15}'
        owner='    mOwnerUid='+str(uid)+' showForAllUsers=false package='+P+' appop=NONE'
        popup='mCurrentFocus='+title+'\n'+app+'\n  Window #0 '+title+':\n'+owner+'\n  Window #1 Window{123 u0 another.app/.Other}:\n    mOwnerUid=10124 showForAllUsers=false package=another.app appop=NONE\n'
        own='mCurrentFocus=Window{def u0 '+P+'/.MainActivity}\n'+app
        expected=('POPUP',title);activity=('ACTIVITY',None)
        self.assertEqual(smoke.spinner_window_evidence(popup,uid),expected)
        self.assertEqual(smoke.spinner_window_evidence(own,uid),activity)
        for bad in (popup.replace(owner,owner.replace(P,'another.app')),popup.replace(owner,owner.replace(str(uid),'10124')),popup.replace(owner,owner.replace('false','true')),popup.replace(owner,'    unrelated=true'),popup.replace('Window #0 '+title,'Window #0 Window{333 u0 PopupWindow:2def}'),popup.replace(app,'mFocusedApp=null'),popup.replace(app,app.replace(P,'other.app')),popup+"mCurrentFocus=null\n",popup.replace('PopupWindow:2def','OtherWindow:2def'),popup.replace(owner,owner+'\n'+owner)):
            with self.subTest(bad=bad),self.assertRaises(smoke.PopupHold):smoke.spinner_window_evidence(bad,uid)
        for field,value in smoke.SPINNER_FIXTURES.items():
            dims=(720,1280,320);tree=ET.Element('hierarchy');lst=ET.SubElement(tree,'node',{'package':P,'class':'android.widget.ListView','enabled':'true','clickable':'false','bounds':'[20,200][700,700]'})
            row=ET.SubElement(lst,'node',{'package':P,'class':'android.widget.CheckedTextView','resource-id':'android:id/text1','text':value,'visible-to-user':'true','enabled':'true','clickable':'true','bounds':'[20,300][700,396]'})
            self.assertEqual(smoke.popup_spinner_row(tree,field,*dims),(20,300,700,396))
            for key,invalid in [('resource-id','other:id/text1'),('class','android.widget.TextView'),('text',value+' extra'),('enabled','false'),('bounds','[20,300][700,395]'),('bounds','[20,650][700,746]')]:
                old=row.get(key);row.set(key,invalid);self.assertIsNone(smoke.popup_spinner_row(tree,field,*dims));row.set(key,old)
            old=row.get('package');row.set('package','another.app')
            with self.assertRaisesRegex(smoke.PopupHold,'FOREIGN_OVERLAY'):smoke.popup_spinner_row(tree,field,*dims)
            row.set('package',old)
            duplicate=ET.SubElement(lst,'node',row.attrib)
            with self.assertRaises(smoke.PopupHold):smoke.popup_spinner_row(tree,field,*dims)
            lst.remove(duplicate)
            permission=ET.SubElement(tree,'node',{'package':'com.android.permissioncontroller'})
            with self.assertRaises(smoke.PopupHold):smoke.popup_spinner_row(tree,field,*dims)
            tree.remove(permission)
            readback=ET.Element('hierarchy');spinner=ET.SubElement(readback,'node',{'package':P,'class':'android.widget.Spinner','content-desc':field,'enabled':'true','bounds':'[20,200][700,296]'})
            value_node=ET.SubElement(spinner,'node',{'package':P,'text':value,'bounds':'[20,200][700,296]'})
            self.assertTrue(smoke.selected_spinner_value(readback,field,*dims));value_node.set('text','wrong');self.assertFalse(smoke.selected_spinner_value(readback,field,*dims));value_node.set('text',value)
            windows=iter([activity,expected,expected,expected,expected,expected,activity,activity]);reads=iter([tree,tree,readback]);taps=[]
            smoke.select_owned_spinner(lambda:next(windows),lambda:next(reads),lambda x,y:taps.append((x,y)),field,*dims,clock=lambda:0,sleep=lambda _:None)
            self.assertEqual(taps,[(360,348)])
            taps=[];windows=iter([expected,expected,expected,expected,expected]+[activity]*10);value_node.set('text','wrong')
            trees=iter([tree,tree]+[readback]*5)
            with self.assertRaises(smoke.PopupHold) as exc:smoke.select_owned_spinner(lambda:next(windows),lambda:next(trees),lambda x,y:taps.append((x,y)),field,*dims,clock=lambda:0,sleep=lambda _:None)
            self.assertEqual(exc.exception.code,'READBACK_UNCONFIRMED');self.assertEqual(len(taps),1)
            with self.assertRaises(smoke.PopupHold):smoke.select_owned_spinner(lambda:activity,lambda:self.fail('no popup tree'),lambda *_:self.fail('never tap'),field,*dims,clock=lambda:0,sleep=lambda _:None)
        output=io.StringIO()
        with contextlib.redirect_stdout(output),self.assertRaises(smoke.PopupHold):
            with smoke.settings_detail_step('AGENT_SELECT'):raise smoke.PopupHold('OWNER_MISMATCH')
        self.assertEqual(output.getvalue().splitlines(),['PRODUCT_UI_SETTINGS:AGENT_SELECT:BEGIN','PRODUCT_UI_POPUP_HOLD:AGENT_SELECT:OWNER_MISMATCH','PRODUCT_UI_SETTINGS:AGENT_SELECT:HOLD'])
        for name in ('ci-product-ui-once.sh','run-in-namespace.sh'):
            runner=Path(__file__).resolve().parents[2]/'experiments/product-ui-smoke'/name
            expr=next(line.split("'")[1] for line in runner.read_text().splitlines() if "grep -E '^PRODUCT_UI_(POPUP_HOLD:" in line)
            self.assertTrue(all(re.fullmatch(expr,line) for line in output.getvalue().splitlines()))
            for code in smoke.POPUP_CODES:self.assertIsNotNone(re.fullmatch(expr,'PRODUCT_UI_POPUP_HOLD:LANGUAGE_SELECT:'+code))
            for bad in ('PRODUCT_UI_POPUP_HOLD:AGENT_SELECT:PRIVATE','PRODUCT_UI_POPUP_HOLD:OTHER:OWNER_MISMATCH','PRODUCT_UI_POPUP_HOLD:AGENT_SELECT:OWNER_MISMATCH private'):
                self.assertIsNone(re.fullmatch(expr,bad))

    def test_brand_fixture(self):
        good=f"package: name='{P}' versionCode='1'\napplication-label:'MeetMeKit'\napplication: label='MeetMeKit' icon='res/drawable/meetmekit_launcher.xml'\nlaunchable-activity: name='{P}.MainActivity' label='' icon=''\n"
        smoke.apk_identity(good)
        for old,new in [("MeetMeKit","Other"),("meetmekit_launcher.xml","other.xml"),(".MainActivity",".DemoActivity"),(P,"com.example.other")]:
            with self.assertRaises(AssertionError): smoke.apk_identity(good.replace(old,new))
        f=smoke.fixture();self.assertFalse(f["automatic_upload"]);self.assertEqual(f["state"],"finished");self.assertEqual(f["delivery"],"local")
        self.assertEqual(f["endpoint"],"");self.assertEqual(f["token_key"],"")
        self.assertEqual(len(f["items"]),12);self.assertEqual(len({str(uuid.UUID(i["id"])) for i in f["items"]}),12)
        self.assertTrue(all(i["kind"]=="note" and "filename" not in i for i in f["items"]))
        self.assertEqual(str(uuid.UUID(f["meeting_id"])),smoke.FIXTURE_ID)

if __name__=="__main__":
    unittest.main()
