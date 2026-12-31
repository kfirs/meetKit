#!/usr/bin/env python3
"""Explicit offline source validator and unsigned test-only build plan.

Does not acquire SDK/artifacts, execute Gradle, sign, install or launch.
The plan is a printable argv sequence for an independently approved local
build. Only existing verified Linux API36/BT35 tools and exact source inputs.
"""
import argparse
import hashlib
import json
import pathlib
import re
import xml.etree.ElementTree as ET

ROOT=pathlib.Path(__file__).resolve().parents[2]
PIN_PATH=pathlib.Path(__file__).with_name("permissionless-fixture-pins.json")
A="{http://schemas.android.com/apk/res/android}"
JAVA_PREFIX="com/inpersonmeetkit/app"
EXPECTED={
    "agentreviewlab":("com.meetmekit.agentreviewlab","MeetMeKit synthetic agent review lab","AgentReviewFixtureActivity",29),
    "speakerreviewlab":("com.meetmekit.app.qa44speakerfixture","MeetMeKit Speaker Demo (Synthetic)","SpeakerFixtureActivity",26),
}
TOOL_KEYS={"android.jar","core-for-system-modules.jar","aapt2","zipalign","dexdump","lib/d8.jar"}
def need(ok,code):
    if not ok:raise ValueError(code)
def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(65536),b""):h.update(chunk)
    return h.hexdigest()
def file_at(root,rel):
    p=root/rel
    need(p.is_file() and not p.is_symlink() and p.resolve()==p.absolute(),"fixture_file_missing_or_alias")
    return p
def exact_sha(path,expected):
    need(re.fullmatch("[a-f0-9]{64}",expected) is not None and sha(path)==expected,"fixture_digest_mismatch")
def read_pins():
    d=json.loads(PIN_PATH.read_text(encoding="utf-8"))
    need(d["schema"]==1 and set(d["fixtures"])==set(EXPECTED) and set(d["sdk_tools"])==TOOL_KEYS,"fixture_schema")
    return d
def validate_manifest(path,spec):
    m=ET.parse(path).getroot()
    need(m.tag=="manifest" and m.get("package")==spec["package"],"fixture_package")
    need([x.tag for x in m] in (["application"],["uses-sdk","application"]),"fixture_manifest_scope")
    sdk=m.find("uses-sdk")
    if sdk is not None:
        need(sdk.get(A+"minSdkVersion")==str(spec["min_sdk"]) and sdk.get(A+"targetSdkVersion")=="36","fixture_sdk")
    app=m.find("application")
    need(app.get(A+"label")==spec["label"] and app.get(A+"allowBackup")=="false" and app.get(A+"usesCleartextTraffic")=="false","fixture_application")
    need([x.tag for x in app]==["activity"],"fixture_component")
    act=app.find("activity")
    need(act.get(A+"name")=="com.inpersonmeetkit.app."+spec["activity"] and act.get(A+"exported")=="true","fixture_launcher")
    need([x.tag for x in act]==["intent-filter"],"fixture_filter")
    filt=act.find("intent-filter");need([x.tag for x in filt]==["action","category"],"fixture_filter")
    need(filt[0].get(A+"name")=="android.intent.action.MAIN" and filt[1].get(A+"name")=="android.intent.category.LAUNCHER","fixture_launcher")
def validate_sources(repo,pins,key):
    spec=pins["fixtures"][key]
    need((spec["package"],spec["label"],spec["activity"],spec["min_sdk"])==EXPECTED[key] and spec["target_sdk"]==36,"fixture_identity")
    fixture=repo/"android/tests/fixtures"/key
    paths=[]
    for name,info in sorted(spec["product_sources"].items()):
        need(re.fullmatch("[A-Za-z][A-Za-z0-9]*",name) is not None,"fixture_java_name")
        p=file_at(repo,"android/app/src/main/java/"+JAVA_PREFIX+"/"+name+".java")
        exact_sha(p,info["sha256"])
        b=p.read_bytes();need(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==info["git_blob"],"fixture_git_blob")
        paths.append(p)
    for rel,digest in sorted(spec["overlay_files"].items()):
        need(rel=="AndroidManifest.xml" or re.fullmatch("src/"+JAVA_PREFIX+"/[A-Za-z][A-Za-z0-9]*\\.java",rel) is not None,"fixture_overlay_path")
        p=file_at(fixture,rel);exact_sha(p,digest)
        if rel.endswith(".java"):paths.append(p)
    validate_manifest(file_at(fixture,"AndroidManifest.xml"),spec)
    need(sorted(p.stem for p in paths)==spec["class_families"],"fixture_class_inventory")
    return paths
def validate_tools(platform,bt,pins):
    tools={}
    for name,expected in sorted(pins["sdk_tools"].items()):
        parent=platform if name in {"android.jar","core-for-system-modules.jar"} else bt
        path=file_at(parent,name);exact_sha(path,expected);tools[name]=path
    return tools
def build_plan(repo,key,spec,paths,tools,work):
    """Plan only. No shell interpolation or operations executed here.
    The operator must use a fresh owned disposable directory and verify
    generated class descriptors/manifest before retaining any artifact."""
    need(work.is_absolute() and not work.exists() and repo not in work.parents and work not in repo.parents,"fixture_work_not_fresh_private")
    classes=work/"classes";dex=work/"dex";base=work/"base.apk";out=work/"fixture-UNSIGNED.apk"
    src_manifest=repo/"android/tests/fixtures"/key/"AndroidManifest.xml"
    android=tools["android.jar"];core=tools["core-for-system-modules.jar"]
    return {
      "state":"VERIFIED_INPUTS_PLAN_ONLY","fixture":key,"package":spec["package"],
      "create_empty_directories":[str(classes),str(dex)],
      "compile":["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","8","-target","8","-proc:none","-bootclasspath",str(android)+":"+str(core),"-d",str(classes)]+[str(p) for p in paths],
      "dex_prefix":["java","-cp",str(tools["lib/d8.jar"]),"com.android.tools.r8.D8","--min-api",str(spec["min_sdk"]),"--lib",str(android),"--output",str(dex)],
      "dex_class_inventory":{"directory":str(classes/JAVA_PREFIX),"class_families":spec["class_families"],"require_exact_families":True,"previous_dex_descriptor_counts":spec["previous_dex_descriptor_counts"]},
      "link":[str(tools["aapt2"]),"link","-I",str(android),"--manifest",str(src_manifest),"--min-sdk-version",str(spec["min_sdk"]),"--target-sdk-version","36","-o",str(base)],
      "append_zip":{"apk":str(base),"file":str(dex/"classes.dex"),"entry":"classes.dex"},
      "align":[str(tools["zipalign"]),"-f","4",str(base),str(out)],
      "verify_alignment":[str(tools["zipalign"]),"-c","4",str(out)],
      "verify_manifest":[str(tools["aapt2"]),"dump","xmltree",str(out),"--file","AndroidManifest.xml"],
      "verify_permissions":[str(tools["aapt2"]),"dump","permissions",str(out)],
      "verify_dex":[str(tools["dexdump"]),str(dex/"classes.dex")],
      "expected_output":str(out),"no_signature":True,
    }
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo",type=pathlib.Path,default=ROOT)
    cli.add_argument("--fixture",choices=tuple(EXPECTED),required=True)
    cli.add_argument("--platform",type=pathlib.Path)
    cli.add_argument("--build-tools",type=pathlib.Path)
    cli.add_argument("--fresh-work",type=pathlib.Path)
    a=cli.parse_args()
    pins=read_pins();repo=a.repo.resolve()
    paths=validate_sources(repo,pins,a.fixture)
    supplied=(a.platform is not None,a.build_tools is not None,a.fresh_work is not None)
    if any(supplied):
        need(all(supplied),"fixture_plan_requires_all_paths")
        tools=validate_tools(a.platform.resolve(),a.build_tools.resolve(),pins)
        print(json.dumps(build_plan(repo,a.fixture,pins["fixtures"][a.fixture],paths,tools,a.fresh_work.absolute()),indent=2))
    else:
        print(json.dumps({"state":"FIXTURE_SOURCES_VERIFIED_ONLY","fixture":a.fixture,"source_count":len(paths)}))
if __name__=="__main__":main()
