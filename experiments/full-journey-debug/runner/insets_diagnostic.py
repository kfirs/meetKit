"""Synthetic fresh-emulator geometry diagnostics, never an inset authority."""
import re
from product_usability_observer import Hold,source_safe,box
PREFIX="PRODUCT_UI_INSETS_DIAG:"
KINDS=("statusBars","navigationBars","displayCutout","ime","systemGestures","mandatorySystemGestures","tappableElement","captionBar","windowDecor","systemOverlays")
HEADER=("DISPLAY_ZERO","DISPLAY_OTHER","CONTROLLER","STATE","CONTROL_MAP","PROVIDERS","FRAME","SOURCE","BLANK","OTHER")
SHORT=r"\[-?\d{1,5},-?\d{1,5}\]\[-?\d{1,5},-?\d{1,5}\]"
LONG=r"Rect\((-?\d{1,5}), (-?\d{1,5}) - (-?\d{1,5}), (-?\d{1,5})\)"
REASONS=("INSETS_BOUNDED","INSETS_DISPLAY","INSETS_SCREEN","INSETS_SCREEN_MISSING_OR_DUPLICATE","INSETS_SCREEN_FORMAT","INSETS_CONTROLLER","INSETS_STATE_HEADER","INSETS_STATE_END","INSETS_SOURCE_ROW","INSETS_FORMAT","INSETS_FRAME","INSETS_CONFLICT","INSETS_BARS_MISSING","INSETS_NONEDGE","INSETS_SAFE")

def geometry(value):
    long=re.fullmatch(LONG,value)
    short=box(value) if re.fullmatch(SHORT,value) else None
    coords=tuple(map(int,long.groups())) if long else short
    if coords is None or any(abs(x)>10000 for x in coords):return "UNKNOWN"
    return ("RECT" if long else "SHORT")+":"+":".join(map(str,coords))

def category(line):
    s=line.strip()
    if re.match(r"^Display: mDisplayId=0\b",s):return "DISPLAY_ZERO"
    if s.startswith("Display: mDisplayId="):return "DISPLAY_OTHER"
    if s=="WindowInsetsStateController":return "CONTROLLER"
    if s=="InsetsState":return "STATE"
    if s=="Control map:":return "CONTROL_MAP"
    if s=="InsetsSourceProviders:":return "PROVIDERS"
    if s.startswith("mDisplayFrame="):return "FRAME"
    if s.startswith(("InsetsSource id=","InsetsSource: {")):return "SOURCE"
    return "BLANK" if not s else "OTHER"

def report(raw,width,height):
    if not isinstance(raw,str) or not 0<len(raw)<=2_000_000:raise ValueError("RAW_BOUND")
    lines=raw.splitlines()
    if not 0<len(lines)<=99999:raise ValueError("LINE_BOUND")
    rows=[];categories=[category(l) for l in lines]
    def add(value):
        if len(rows)>=96:raise ValueError("ROW_BOUND")
        rows.append(PREFIX+value)
    def indent(line):return min(99,len(line)-len(line.lstrip(" ")))
    if not (type(width) is int and type(height) is int and 1<=width<=10000 and 1<=height<=10000):raise ValueError("VIEWPORT")
    add(f"VIEWPORT:{width}:{height}")
    for cat in HEADER[:-2]:
        add(f"COUNT:{cat}:{min(categories.count(cat),99999)}")
    for i,(line,cat) in enumerate(zip(lines,categories)):
        if cat in {"DISPLAY_ZERO","DISPLAY_OTHER","CONTROLLER","STATE","CONTROL_MAP","PROVIDERS"}:add(f"HEADER:{i}:{indent(line)}:{cat}")
        elif cat=="FRAME":add(f"FRAME:{i}:{indent(line)}:"+geometry(line.strip().removeprefix("mDisplayFrame=")))
        elif cat=="SOURCE":
            s=line.strip()
            # Only strict recognized tokens; do not return ids or any raw field.
            style="ID" if s.startswith("InsetsSource id=") else "BRACE"
            types=re.findall(r"(?:^| )m?[tT]ype=([A-Za-z]+)(?: |$)",s)
            kind=types[0] if len(types)==1 and types[0] in KINDS else "UNKNOWN"
            frames=re.findall(r"(?:^| )m?[fF]rame=("+SHORT+r")(?= |$)",s)
            visibility=re.findall(r"(?:^| )m?[vV]isible=(true|false)(?= |\}|$)",s)
            visible="VISIBLE" if visibility==["true"] else "HIDDEN" if visibility==["false"] else "UNKNOWN"
            g=geometry(frames[0]) if len(frames)==1 else "UNKNOWN"
            add(f"SOURCE:{i}:{indent(line)}:{style}:{kind}:{visible}:{g}")
    for index in (i for i,c in enumerate(categories) if c=="CONTROLLER"):
        for offset in range(1,9):
            if index+offset<len(lines):add(f"NEXT:{offset}:{indent(lines[index+offset])}:{categories[index+offset]}")
    try:
        safe=source_safe(raw,width,height)
    except Hold as exc:
        reason=str(exc)
        add("PARSER_HOLD:"+(reason if reason in REASONS else "OTHER"))
    else:
        if not all(type(n) is int and 0<=n<=10000 for n in safe):raise ValueError("SAFE_SCOPE")
        add("PARSER_SAFE:"+":".join(map(str,safe)))
    return tuple(rows)
