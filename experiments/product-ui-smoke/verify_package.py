"""Static validation of actual product APK reports. No app execution."""
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

PACKAGE="com.inpersonmeetkit.app"
PERMISSIONS={"android.permission."+n for n in (
    "RECORD_AUDIO","FOREGROUND_SERVICE","FOREGROUND_SERVICE_MICROPHONE",
    "POST_NOTIFICATIONS","INTERNET","ACCESS_NETWORK_STATE","RECEIVE_BOOT_COMPLETED")}
COMPONENTS={".MainActivity":"activity",".LivingMeetingDemoActivity":"activity",
            ".CaptureService":"service",".UploadJob":"service",
            ".CanonicalPhotoProvider":"provider",".PhotoProvider":"provider"}
NS="{http://schemas.android.com/apk/res/android}"

def require(condition,message):
    if not condition:raise ValueError(message)

def verify_source(path):
    root=ET.parse(path).getroot();app=root.find("application")
    require({x.get(NS+"name") for x in root.findall("uses-permission")}==PERMISSIONS,"permission set changed")
    require(app is not None,"missing application")
    require(app.get(NS+"label")=="MeetMeKit" and app.get(NS+"icon")==app.get(NS+"roundIcon")=="@drawable/meetmekit_launcher","branding changed")
    require(app.get(NS+"debuggable") in (None,"false") and app.get(NS+"allowBackup")=="false" and app.get(NS+"usesCleartextTraffic")=="false","source security boundary changed")
    actual={c.get(NS+"name"):c.tag for c in app if c.tag in ("activity","service","provider","receiver")}
    require(actual==COMPONENTS,"unexpected component")
    require(all(c.get(NS+"exported")==("true" if c.get(NS+"name")==".MainActivity" else "false") for c in app if c.tag in ("activity","service","provider","receiver")),"unexpected export status")

def verify_reports(permissions,tree):
    require("package: "+PACKAGE in permissions.splitlines(),"unexpected APK package")
    require(set(re.findall(r"uses-permission: name='([^']+)'",permissions))==PERMISSIONS,"unexpected APK permission set")
    # Parse AAPT tree blocks by indentation; direct attributes only.
    blocks=[];stack=[]
    for line in tree.splitlines():
        element=re.match(r"^(\s*)E: ([\w-]+)\b",line)
        attribute=re.match(r"^(\s*)A: (?:android:)?([\w-]+)(?:\(0x[0-9a-f]+\))?=(.*)$",line)
        if element:
            depth=len(element[1])
            while stack and stack[-1][0]>=depth:stack.pop()
            block=(depth,element[2],{})
            stack.append(block);blocks.append(block)
        elif attribute and stack:
            stack[-1][2][attribute[2]]=attribute[3]
    app=[attrs for _,tag,attrs in blocks if tag=="application"]
    require(len(app)==1,"application evidence missing");app=app[0]
    def boolean(attrs,key,expected):
        value=attrs.get(key,"")
        # aapt typed bool: (type 0x12)0xffffffff / 0x0
        return bool(re.fullmatch(r"\(type 0x12\)"+("0xffffffff" if expected else "0x0"),value.strip()))
    require(boolean(app,"debuggable",True) and boolean(app,"allowBackup",False) and boolean(app,"usesCleartextTraffic",False),"APK not explicitly isolated debug package")
    require(app.get("icon") and app.get("roundIcon")==app.get("icon"),"APK icon mismatch")
    actual={}
    for _,tag,attrs in blocks:
        if tag not in ("activity","service","provider","receiver"):continue
        name=re.match(r'^"([^"]+)"',attrs.get("name",""));require(name is not None,"missing component name")
        name=name[1].removeprefix(PACKAGE)
        require(name not in actual,"duplicate component")
        actual[name]=tag
        require(boolean(attrs,"exported",name==".MainActivity"),"unexpected APK export status")
    require(actual==COMPONENTS,"unexpected APK components")

if __name__=="__main__":
    verify_source(Path(sys.argv[1]))
    verify_reports(Path(sys.argv[2]).read_text(),Path(sys.argv[3]).read_text())
    print("PRODUCT_PACKAGE:PASS")
