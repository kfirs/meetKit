"""Independent exact persisted-entry/geometry observation; no file/media reads or UI actions."""
from datetime import datetime, timezone
import json,re,uuid
from product_active_ergonomics import PACKAGE,overlap,ActiveViewport
from product_usability_observer import box,inside,need
def instant(v):
    if not isinstance(v,str):return None
    try:
        x=datetime.fromisoformat(v.replace("Z","+00:00"))
        return x if x.tzinfo is not None else None
    except ValueError:return None
def expected_markers(raw,meeting,expected_count,now=None):
    need(type(raw) is bytes and 0<len(raw)<=65536 and expected_count in {0,2},"ORBIT_JOURNAL")
    try:j=json.loads(raw)
    except (ValueError,UnicodeError):need(False,"ORBIT_JOURNAL")
    need(isinstance(j,dict) and j.get("meeting_id")==meeting,"ORBIT_OWNER")
    items=j.get("items");need(isinstance(items,list) and len(items)<=8,"ORBIT_JOURNAL")
    start=instant(j.get("started_at"));now=now or datetime.now(timezone.utc);out=[]
    for item in items:
        need(isinstance(item,dict),"ORBIT_JOURNAL")
        kind=item.get("kind")
        if kind not in {"note","highlight","photo"}:continue
        identifier=item.get("id")
        try:need(isinstance(identifier,str) and str(uuid.UUID(identifier))==identifier,"ORBIT_ID")
        except (ValueError,AttributeError):need(False,"ORBIT_ID")
        label={"note":"Note","highlight":"Mark","photo":"Photo"}[kind]
        at=instant(item.get("captured_at"));seconds=None
        if start is not None and at is not None and start<=at<=now:
            n=int((at-start).total_seconds())
            if 0<=n<360000:seconds=n
        if seconds is None:text=label+"\nTime ?";desc="Persisted "+kind+" entry, meeting elapsed unavailable"
        else:
            offset=f"{seconds//60:02d}:{seconds%60:02d}" if seconds<3600 else f"{seconds//3600}h{seconds%3600//60:02d}m"
            text=label+"\n+"+offset;desc=f"Persisted {kind} entry, meeting elapsed {seconds} seconds including breaks"
        out.append((text,desc))
    need(len(out)==expected_count,"ORBIT_JOURNAL_COUNT")
    # Full approved journey explicitly saves one note and one highlight; camera not here.
    if expected_count==2:need([x[0].split("\n")[0] for x in out]==["Note","Mark"],"ORBIT_KINDS")
    return tuple(out)
def verify_orbit(tree,view,raw,meeting,expected_count,now=None):
    need(type(view) is ActiveViewport,"ORBIT_VIEW")
    expected=expected_markers(raw,meeting,expected_count,now=now)
    nodes=[n for n in tree.iter("node") if n.get("content-desc","").startswith("Persisted ") and " entry, meeting elapsed " in n.get("content-desc","")]
    need(len(nodes)<=len(expected),"ORBIT_MARKERS_EXTRA")
    if len(nodes)<len(expected):
        # Bounded settling only for exact valid *subset*, never wrong/foreign badge.
        for n in nodes:need((n.get("text"),n.get("content-desc")) in expected and n.get("package")==PACKAGE,"ORBIT_MARKER_IDENTITY")
        need(False,"ORBIT_MARKERS_MISSING")
    actual=[];bounds=[]
    controls=[b for _,b in view.controls]
    for n in nodes:
        need(n.get("package")==PACKAGE and n.get("class")=="android.widget.TextView" and n.get("visible-to-user")!="false" and n.get("clickable")=="false","ORBIT_MARKER_IDENTITY")
        value=(n.get("text"),n.get("content-desc"));need(value in expected and value not in actual,"ORBIT_MARKER_VALUE")
        b=box(n.get("bounds",""));need(inside(b,view.safe) and not overlap(b,view.ring) and not any(overlap(b,x) for x in controls+bounds),"ORBIT_MARKER_OVERLAP")
        need(view.ring[1]<=b[1]<b[3]<=view.ring[3],"ORBIT_MARKER_VERTICAL")
        actual.append(value);bounds.append(b)
    need(set(actual)==set(expected),"ORBIT_MARKER_VALUE")
