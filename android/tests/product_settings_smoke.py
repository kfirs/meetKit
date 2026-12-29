#!/usr/bin/env python3
"""No-mic smoke for an explicitly fresh, disposable, already-installed emulator.
Never installs, grants permissions, checks capture consent or authorizes upload.
Prepare narrow/RTL/large-font profiles in separate disposable emulators.
"""
import argparse
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = "com.inpersonmeetkit.app"
FIXTURE_ORIGIN = "https://fixture.invalid"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--fresh-disposable-emulator", action="store_true", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"emulator-\d+", args.serial):
        raise SystemExit("Only disposable emulator serials are accepted.")

    def sh(*cmd):
        return subprocess.check_output(["adb", "-s", args.serial, "shell", *cmd], text=True, timeout=30)

    def permissions():
        return dict(re.findall(r"(android\.permission\.(?:RECORD_AUDIO|POST_NOTIFICATIONS)): granted=(true|false)", sh("dumpsys", "package", PACKAGE)))

    def xml():
        sh("uiautomator", "dump", "/data/local/tmp/meetkit-settings-smoke.xml")
        return ET.fromstring(sh("cat", "/data/local/tmp/meetkit-settings-smoke.xml"))

    width,height=map(int,re.findall(r"(\d+)x(\d+)", sh("wm","size"))[-1])
    print("Viewport:",width,height,sh("wm","density").strip(),"font",sh("settings","get","system","font_scale").strip(),"RTL",sh("settings","get","global","debug.force_rtl").strip())

    def reveal(text, partial=False):
        for direction in ("down","up"):
            for _ in range(9):
                for node in xml().iter("node"):
                    if any((text in node.get(a,"") if partial else text==node.get(a,"")) for a in ("text","content-desc")):
                        return node
                first,last=(height//3,height*3//4) if direction=="down" else (height*3//4,height//3)
                sh("input","swipe",str(width//2),str(first),str(width//2),str(last),"240")
        raise AssertionError("Control missing: "+text)

    def tap(text):
        node=reveal(text)
        assert node.get("enabled")=="true",text
        x1,y1,x2,y2=map(int,re.findall(r"\d+",node.get("bounds")))
        assert 0<=x1<x2<=width and 0<=y1<y2<=height,text
        sh("input","tap",str((x1+x2)//2),str((y1+y2)//2))
        time.sleep(.4)

    def type_text(field,value):
        tap(field)
        sh("input","text",value)
        sh("input","keyevent","4")

    initial=permissions()
    assert initial.get("android.permission.RECORD_AUDIO")=="false","Fresh denied mic permission required"
    try:
        sh("am","start","-W","-n",PACKAGE+"/.MainActivity");time.sleep(2)
        reveal("Agent preference: No default (local only)",True)
        reveal("No matching verified private server",True)
        assert reveal("Allow automatic upload for this meeting").get("enabled")=="false"
        assert reveal("Everyone agrees to recording and photos").get("checked")=="false"
        tap("Start meeting") # deliberate negative path, never check consent
        assert permissions()==initial
        reveal("Microphone not observed",True)
        tap("Meetings")
        reveal("No finished meetings in the loaded local list.",True)
        tap("Refresh local meetings")
        reveal("No finished meetings in the loaded local list.",True)
        # Create only a bounded synthetic notes-only legacy manifest in this
        # confirmed empty disposable debug app. No media, credentials, or upload.
        fixture_id="9f564a10-46bc-4cde-8ce1-004aa0000001"
        timestamp="2026-12-29T10:00:00Z"
        fixture={"meeting_id":fixture_id,"title":"Synthetic prior meeting","state":"finished",
                 "started_at":timestamp,"ended_at":timestamp,"consent":True,
                 "automatic_upload":False,"delivery":"local","endpoint":"","token_key":"",
                 "items":[{"id":f"9f564a10-46bc-4cde-8ce1-004aa000{i:04d}","kind":"note",
                           "captured_at":timestamp,"text":f"Synthetic note {i}"} for i in range(1,13)]}
        folder="files/meetings/"+fixture_id
        sh("run-as",PACKAGE,"mkdir",folder) # MUST fail if fixture already exists
        subprocess.run(["adb","-s",args.serial,"exec-in",f"run-as {PACKAGE} sh -c 'cat > {folder}/meeting.json'"],
                       input=json.dumps(fixture).encode(),check=True,timeout=15)
        tap("Refresh local meetings")
        reveal("Synthetic prior meeting")
        tap("Open meeting: Synthetic prior meeting")
        reveal("Finished local record",True)
        reveal("Evidence 1–10 of 12",True)
        reveal("Synthetic note 1",True)
        tap("Next evidence page")
        reveal("Evidence 11–12 of 12",True)
        reveal("Synthetic note 12",True)
        reveal("Unavailable — no verified transcript for this legacy record.",True)
        assert reveal("Send to agent").get("enabled")=="false"
        tap("Refresh selected meeting")
        reveal("Synthetic prior meeting")
        tap("Back to previous meetings")
        reveal("Synthetic prior meeting")
        tap("Settings · Agents")
        type_text("Add agent display name","FixtureAgent")
        tap("Add named agent");tap("Preferred agent");tap("FixtureAgent")
        tap("Preferred transcript language");tap("Hebrew")
        reveal("Hebrew offline model requires device and app qualification.",True)
        tap("Save agent and language preferences");tap("Save")
        time.sleep(1);tap("Capture")
        reveal("Agent preference: FixtureAgent (not connected)",True)
        reveal("Transcript language preference: Hebrew",True)
        sh("am","force-stop",PACKAGE);sh("am","start","-W","-n",PACKAGE+"/.MainActivity");time.sleep(2)
        reveal("Agent preference: FixtureAgent (not connected)",True)
        reveal("Transcript language preference: Hebrew",True)
        tap("Settings · Agents")
        type_text("HTTPS server origin (optional)",FIXTURE_ORIGIN)
        type_text("Writer token (never displayed or sent except to this server)","synthetic-fixture-only")
        tap("Save private server setup");tap("Save");time.sleep(2);tap("Capture")
        reveal("Automatic upload destination: "+FIXTURE_ORIGIN,True)
        assert reveal("Allow automatic upload for this meeting").get("checked")=="false"
        assert permissions()==initial
        print("PASS: unconsented Start, empty history/refresh, preferences save/reopen, private origin display; no capture or upload authorized")
    finally:
        sh("rm","-f","/data/local/tmp/meetkit-settings-smoke.xml")

if __name__=="__main__":
    main()
