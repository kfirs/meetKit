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
