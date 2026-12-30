"""Native active-layout first-viewport contract, independent of capture authority.

Only the reviewed disposable synthetic runner may call this helper; its caller
must establish exact current recorder owner, own Activity, journal, notification,
AppOps, and real system safe insets before/after observation. No actions or
scroll here, no fixture pretending to be a real successful layout.
"""
from dataclasses import dataclass
import re
from product_usability_observer import box,valid,inside,need,Hold

PACKAGE="com.inpersonmeetkit.app"
PREFIX=PACKAGE+":id/"
CONTROL_IDS=("capture_photo","capture_add_note","capture_mark","capture_pause","capture_finish")
LABELS=("Take photo","Add note","Mark important moment","Pause microphone","Finish meeting")

@dataclass(frozen=True)
class ActiveViewport:
    phase:str
    safe:tuple
    ring:tuple
    controls:tuple  # ordered (stable semantic resource, exact bounds)

def overlap(a,b):
    return max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3])

def owned_node(tree,resource,cls):
    nodes=[n for n in tree.iter("node") if n.get("resource-id")==PREFIX+resource]
    need(len(nodes)==1,"ACTIVE_TARGET_UNIQUE")
    n=nodes[0]
    need(n.get("package")==PACKAGE and n.get("class")==cls and n.get("visible-to-user")!="false","ACTIVE_TARGET_IDENTITY")
    return n

def verify_active_view(tree,safe,dpi,phase,ring_dp,expected_title="Synthetic product capture A"):
    """Observe the naturally settled active/paused *first viewport* without scroll.

    Ring dp is an exact reviewed-source constant, never inferred from a measured
    screenshot to pass a clipped ring. Width/height are expected physical pixels
    derived from the runtime density. Caller acquires observed insets (not guessed).
    """
    need(phase in {"recording","paused"} and type(dpi) is int and 160<=dpi<=640
         and type(ring_dp) is int and ring_dp in {160,192} and valid(safe),"ACTIVE_SCOPE")
    need(not any(n.get("package","").endswith("permissioncontroller") for n in tree.iter("node")),"ACTIVE_OVERLAY")
    status=owned_node(tree,"capture_status","android.widget.TextView")
    need(status.get("text")==("Microphone recording" if phase=="recording" else "Paused · microphone off")+"\n"+expected_title,"ACTIVE_STATUS")
    need(inside(box(status.get("bounds","")),safe),"ACTIVE_STATUS_OCCLUDED")
    ring=owned_node(tree,"capture_elapsed","android.widget.TextView")
    ring_bounds=box(ring.get("bounds",""));need(inside(ring_bounds,safe),"ACTIVE_RING_OCCLUDED")
    expected=(ring_dp*dpi+80)//160
    need(ring_bounds[2]-ring_bounds[0]==ring_bounds[3]-ring_bounds[1]==expected,"ACTIVE_RING_GEOMETRY")
    if ring_dp==192:
        caption=[n for n in tree.iter("node") if n.get("package")==PACKAGE and n.get("class")=="android.widget.TextView" and n.get("text")=="Meeting elapsed (includes breaks)" and n.get("visible-to-user")!="false"]
        need(len(caption)==1,"ACTIVE_CAPTION")
        caption_bounds=box(caption[0].get("bounds",""))
        need(inside(caption_bounds,safe) and not overlap(caption_bounds,ring_bounds) and caption_bounds[1]>=ring_bounds[3] and box(status.get("bounds",""))[1]>=caption_bounds[3],"ACTIVE_CAPTION_OVERLAP")
    elapsed=ring.get("text","")
    need(re.fullmatch(r"(?:[0-9]{2,}:)?[0-5][0-9]:[0-5][0-9]",elapsed) is not None,"ACTIVE_ELAPSED")
    need(ring.get("content-desc")=="Meeting elapsed (includes breaks): "+elapsed,"ACTIVE_ELAPSED_DESCRIPTION")
    ordered=[]
    for i,(resource,label) in enumerate(zip(CONTROL_IDS,LABELS)):
        if i==3 and phase=="paused":label="Resume recording"
        node=owned_node(tree,resource,"android.widget.Button");need(node.get("text")==label,"ACTIVE_TARGET_LABEL")
        # A real enabled action during recording; during break the three
        # moment actions are explicitly disabled by reviewed product policy.
        enabled=phase=="recording" or i>=3
        need(node.get("enabled")==("true" if enabled else "false"),"ACTIVE_TARGET_ENABLED")
        if enabled:need(node.get("clickable")=="true","ACTIVE_TARGET_CLICKABLE")
        b=box(node.get("bounds",""));need(inside(b,safe),"ACTIVE_TARGET_OCCLUDED")
        need((b[2]-b[0])*160>=48*dpi and (b[3]-b[1])*160>=48*dpi,"ACTIVE_TARGET_48DP")
        if i>=3:need((b[3]-b[1])*160>=60*dpi,"ACTIVE_FOOTER_60DP")
        need(not overlap(b,ring_bounds) and not any(overlap(b,other) for _,other in ordered),"ACTIVE_TARGET_OVERLAP")
        ordered.append((resource,b))
    # The moment row must be above the fixed critical footer, not behind it.
    moment_bottom=max(b[3] for _,b in ordered[:3])
    footer_top=min(b[1] for _,b in ordered[3:])
    need(moment_bottom<=footer_top,"ACTIVE_FOOTER_OCCLUSION")
    if ring_dp==192:need((footer_top-moment_bottom)*160>=16*dpi,"ACTIVE_EXPANSION_RESERVE")
    return ActiveViewport(phase,safe,ring_bounds,tuple(ordered))

def stable_action(first,second,resource):
    """No ancestor/center guessing and no scroll fallback. Caller rechecks own
    window immediately before a single real visible tap and verifies outcome."""
    need(type(first) is ActiveViewport and first==second and resource in {"capture_pause","capture_finish"},"ACTIVE_TARGET_CHANGED")
    b=dict(second.controls)[resource]
    return ((b[0]+b[2])//2,(b[1]+b[3])//2)
