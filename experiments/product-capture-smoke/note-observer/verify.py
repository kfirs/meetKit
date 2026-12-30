"""Verify observer source and actual APK: no permissions/components except self instrumentation."""
import re,sys
from pathlib import Path
import xml.etree.ElementTree as ET
PKG="com.meetmekit.syntheticnote"
NS="{http://schemas.android.com/apk/res/android}"
def need(x):
    if not x:raise ValueError("NOTE_OBSERVER_PACKAGE")
def verify(source,permissions,tree):
    root=ET.fromstring(source)
    need(root.get("package")==PKG and [x.tag for x in root]==["uses-sdk","queries","application","instrumentation"])
    queries=root.find("queries");need(len(queries)==1 and queries[0].tag=="package" and queries[0].get(NS+"name")=="com.inpersonmeetkit.app" and len(queries[0])==0)
    app=root.find("application");ins=root.find("instrumentation")
    need(len(app)==len(ins)==0 and app.get(NS+"allowBackup")=="false" and app.get(NS+"usesCleartextTraffic")=="false" and app.get(NS+"testOnly")=="true")
    need(ins.get(NS+"targetPackage")==PKG and ins.get(NS+"name")==".NoteSnapshot")
    need(permissions.strip()=="package: "+PKG)
    blocks=[];stack=[]
    for line in tree.splitlines():
        element=re.match(r"^(\s*)E: ([\w-]+)\b",line)
        attr=re.match(r"^(\s*)A: (?:android:)?([\w-]+)(?:\(0x[0-9a-f]+\))?=(.*)$",line)
        if element:
            depth=len(element[1])
            while stack and stack[-1][0]>=depth:stack.pop()
            block=(depth,element[2],{});stack.append(block);blocks.append(block)
        elif attr and stack:stack[-1][2][attr[2]]=attr[3]
    need([x[1] for x in blocks]==["manifest","uses-sdk","queries","package","application","instrumentation"])
    manifest,app,ins=blocks[0][2],blocks[4][2],blocks[5][2]
    def string(attrs,key,value):return re.match(r'^"'+re.escape(value)+r'"(?: \(Raw: ".*"\))?$',attrs.get(key,"")) is not None
    def boolean(attrs,key,expected):return attrs.get(key,"").strip()=="(type 0x12)"+("0xffffffff" if expected else "0x0")
    need(string(blocks[3][2],"name","com.inpersonmeetkit.app"))
    need(string(manifest,"package",PKG) and string(ins,"targetPackage",PKG))
    need(string(ins,"name",".NoteSnapshot") or string(ins,"name",PKG+".NoteSnapshot"))
    need(boolean(app,"debuggable",True) and boolean(app,"testOnly",True) and boolean(app,"usesCleartextTraffic",False) and boolean(app,"allowBackup",False))
if __name__=="__main__":
    verify(*(Path(x).read_text() for x in sys.argv[1:]));print("NOTE_OBSERVER_PACKAGE:PASS")
