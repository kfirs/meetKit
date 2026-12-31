"""Reject any package other than disposable journeytest and any cleartext scope other than literal loopback."""
import re,sys
from pathlib import Path
from xml.etree import ElementTree as ET
PACKAGE='com.inpersonmeetkit.app.journeytest';SOURCE='com.inpersonmeetkit.app';NS='{http://schemas.android.com/apk/res/android}'
PERMS={'android.permission.'+x for x in ('RECORD_AUDIO','FOREGROUND_SERVICE','FOREGROUND_SERVICE_MICROPHONE','POST_NOTIFICATIONS','INTERNET','ACCESS_NETWORK_STATE','RECEIVE_BOOT_COMPLETED','WAKE_LOCK')}
COMPONENTS={SOURCE+'.'+x:k for x,k in [('MainActivity','activity'),('LivingMeetingDemoActivity','activity'),('CaptureService','service'),('UploadJob','service'),('CanonicalPhotoProvider','provider'),('PhotoProvider','provider')]}
def require(ok,why):
    if not ok:raise ValueError(why)
def tree_blocks(tree):
    blocks=[];stack=[]
    for line in tree.splitlines():
        e=re.match(r'^(\s*)E: ([\w-]+)\b',line);a=re.match(r'^(\s*)A: (?:android:)?([\w-]+)(?:\(0x[0-9a-f]+\))?=(.*)$',line)
        if e:
            depth=len(e[1]);
            while stack and stack[-1][0]>=depth:stack.pop()
            b=(depth,e[2],{});stack.append(b);blocks.append(b)
        elif a and stack:stack[-1][2][a[2]]=a[3]
    return blocks
def flag(a,key,truth):return a.get(key,'').strip()=='(type 0x12)'+('0xffffffff' if truth else '0x0')
def literal(a,key):return a.get(key,'').split('"')[1] if '"' in a.get(key,'') else ''
root=ET.parse(sys.argv[1]).getroot();app=root.find('application');net=ET.parse(sys.argv[2]).getroot()
require(root.get('package')==PACKAGE and app is not None,'source package')
require({x.get(NS+'name') for x in root.findall('uses-permission')}==PERMS,'source permissions')
require(app.get(NS+'allowBackup')=='false' and app.get(NS+'usesCleartextTraffic')=='false' and app.get(NS+'networkSecurityConfig')=='@xml/journeytest_network_security','source security flags')
require(app.get(NS+'fullBackupContent')=='@xml/backup_rules' and app.get(NS+'dataExtractionRules')=='@xml/data_extraction_rules','source backup flags')
require(app.get(NS+'label')=='MeetMeKit Synthetic Journey Test','source test label')
require({x.get(NS+'name'):x.tag for x in app if x.tag in ('activity','service','provider','receiver')}==COMPONENTS,'source component set')
require(all(x.get(NS+'exported')==('true' if x.get(NS+'name')==SOURCE+'.MainActivity' else 'false') for x in app if x.tag in ('activity','service','provider','receiver')),'source component exports')
require([x.tag for x in net]==['base-config','domain-config'] and net[0].attrib=={'cleartextTrafficPermitted':'false'} and net[1].attrib=={'cleartextTrafficPermitted':'true'} and len(net[1])==1 and net[1][0].tag=='domain' and net[1][0].attrib=={'includeSubdomains':'false'} and net[1][0].text=='127.0.0.1','exact loopback source config')
perm=Path(sys.argv[3]).read_text();tree=Path(sys.argv[4]).read_text();network=Path(sys.argv[5]).read_text();badging=Path(sys.argv[6]).read_text()
require('package: '+PACKAGE in perm.splitlines() and set(re.findall(r"uses-permission: name='([^']+)'",perm))==PERMS,'actual APK identity/permissions')
blocks=tree_blocks(tree);apps=[attrs for _,tag,attrs in blocks if tag=='application'];require(len(apps)==1,'actual app count');a=apps[0]
require(flag(a,'debuggable',True) and flag(a,'allowBackup',False) and flag(a,'usesCleartextTraffic',False) and 'networkSecurityConfig' in a,'actual flags')
actual={};providers={}
for _,tag,a in blocks:
    if tag in ('activity','service','provider','receiver'):
        name=literal(a,'name');require(name and name not in actual,'actual duplicate');actual[name]=tag;require(flag(a,'exported',name==SOURCE+'.MainActivity'),'actual exported')
        if name==SOURCE+'.MainActivity':require(flag(a,'enableOnBackInvokedCallback',True),'actual main Back flag')
        if tag=='provider':providers[name]=literal(a,'authorities')
require(actual==COMPONENTS,'actual component set');require(providers=={SOURCE+'.CanonicalPhotoProvider':PACKAGE+'.canonical-photos',SOURCE+'.PhotoProvider':PACKAGE+'.photos'},'actual private provider authorities')
nb=tree_blocks(network);require([tag for _,tag,_ in nb]==['network-security-config','base-config','domain-config','domain'],'actual network tree')
# aapt prints unnamespaced booleans as typed values; ensure exact literal domain only.
require(flag(nb[1][2],'cleartextTrafficPermitted',False) and flag(nb[2][2],'cleartextTrafficPermitted',True) and flag(nb[3][2],'includeSubdomains',False),'actual network flags')
require(bool(re.search(r'C:\s*"127\.0\.0\.1"',network)),'actual literal loopback')
require(re.search(r"^package: name='"+re.escape(PACKAGE)+r"'",badging,re.M) and re.search(r"^application-label:'MeetMeKit Synthetic Journey Test'$",badging,re.M) and re.search(r"^launchable-activity: name='"+re.escape(SOURCE)+r"\.MainActivity'",badging,re.M),'actual launch/badging')
print('JOURNEYTEST_PACKAGE:PASS')
