"""Exact source and compiled APK backup-resource identity, no Android data."""
import re,sys
from pathlib import Path
from xml.etree import ElementTree as ET
DOMAINS={"root","file","database","sharedpref","external","device_root","device_file","device_database","device_sharedpref"}
PACKAGE="com.inpersonmeetkit.app.journeytest"
def need(ok,code):
    if not ok:raise ValueError(code)
def check_group(node):
    need(node.attrib=={} and len(node)==9,"BACKUP_GROUP")
    need({n.get("domain") for n in node}==DOMAINS and all(n.tag=="exclude" and n.attrib=={"domain":n.get("domain"),"path":"."} and len(n)==0 and not (n.text or "").strip() for n in node),"BACKUP_EXCLUSIONS")
def check_xml(legacy,modern):
    need(legacy.tag=="full-backup-content","BACKUP_LEGACY")
    check_group(legacy)
    need(modern.tag=="data-extraction-rules" and modern.attrib=={} and [n.tag for n in modern]==["cloud-backup","device-transfer"],"BACKUP_MODERN")
    for n in modern:check_group(n)
def compiled_xml(text):
    root=None;stack=[]
    for line in text.splitlines():
        e=re.fullmatch(r"(\s*)E: ([\w-]+) \(line=\d+\)",line)
        a=re.fullmatch(r"\s*A: (domain|path)=\"([^\"]+)\" \(Raw: \"([^\"]+)\"\)",line)
        if e:
            depth=len(e[1])
            while stack and stack[-1][0]>=depth:stack.pop()
            n=ET.Element(e[2])
            if stack:stack[-1][1].append(n)
            else:
                need(root is None,"BACKUP_COMPILED_ROOT");root=n
            stack.append((depth,n))
        elif a:
            need(stack and a[2]==a[3] and a[1] not in stack[-1][1].attrib,"BACKUP_COMPILED_ATTR")
            stack[-1][1].set(a[1],a[2])
        else:need(not line.strip(),"BACKUP_COMPILED_LINE")
    need(root is not None,"BACKUP_COMPILED_EMPTY")
    return root
def check_refs(manifest,resources):
    for attr,name in [("fullBackupContent","backup_rules"),("dataExtractionRules","data_extraction_rules")]:
        ids=re.findall(r"(?m)^\s*spec resource (0x[0-9a-f]{8}) "+re.escape(PACKAGE)+r":xml/"+name+r": flags=0x[0-9a-f]+\s*$",resources)
        refs=re.findall(r"(?m)^\s*A: android:"+attr+r"\(0x[0-9a-f]+\)=@(0x[0-9a-f]{8})\s*$",manifest)
        need(len(ids)==1 and refs==ids,"BACKUP_RESOURCE_IDENTITY")
def verify(source_legacy,source_modern,manifest,compiled_legacy,compiled_modern,resources):
    check_xml(ET.fromstring(source_legacy),ET.fromstring(source_modern))
    check_xml(compiled_xml(compiled_legacy),compiled_xml(compiled_modern))
    check_refs(manifest,resources)
if __name__=="__main__":
    try:verify(*(Path(x).read_text() for x in sys.argv[1:]))
    except (OSError,ValueError,ET.ParseError,TypeError):raise SystemExit("COMPOSITE_PRIVACY_PACKAGE:HOLD")
    print("COMPOSITE_PRIVACY_PACKAGE:PASS")
