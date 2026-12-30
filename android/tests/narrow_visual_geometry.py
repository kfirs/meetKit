"""Pure strict 320dp/large-font geometry; no device operations."""
from product_usability_observer import app_semantic_node,box,inside,valid,need
NAV=(("nav_capture","Capture"),("nav_meetings","Meetings"),("nav_settings","Settings"))
def minimum(rect,dpi,dp=48):
    return valid(rect) and min(rect[2]-rect[0],rect[3]-rect[1])*160>=dp*dpi
def foreign_guard(tree,safe):
    need(valid(safe),"NARROW_SAFE")
    for node in tree.iter("node"):
        if node.get("visible-to-user")=="false" or node.get("package")=="com.inpersonmeetkit.app":continue
        b=box(node.get("bounds",""))
        need(valid(b),"NARROW_FOREIGN_BOUNDS")
        need(b[2]<=safe[0] or b[0]>=safe[2] or b[3]<=safe[1] or b[1]>=safe[3],"NARROW_FOREIGN_OVERLAY")
    return True
def nav_region(tree,safe,dpi):
    foreign_guard(tree,safe)
    rows=[]
    for rid,label in NAV:
        node=app_semantic_node(tree,rid,label,action=True)
        need(node is not None,"NARROW_NAV")
        r=box(node.get("bounds",""));need(inside(r,safe) and minimum(r,dpi),"NARROW_NAV")
        rows.append(r)
    need(rows[0][2]<=rows[1][0] and rows[1][2]<=rows[2][0],"NARROW_NAV")
    content=(safe[0],safe[1],safe[2],min(x[1] for x in rows))
    need(valid(content),"NARROW_NAV");return content
def reachable(tree,content,dpi,rid,label,*,description=False,action=True,minimum_dp=48,expected_checked=None,expected_description=None):
    node=app_semantic_node(tree,rid,label,description=description,action=action)
    if node is None:return None
    r=box(node.get("bounds",""))
    if not inside(r,content) or not minimum(r,dpi,minimum_dp):return None
    if expected_checked is not None:need(node.get("checked")==expected_checked,"NARROW_CONSENT")
    if expected_description is not None:need(node.get("content-desc")==expected_description,"NARROW_LABEL")
    if rid=="settings_agent_name":need(node.get("class")=="android.widget.EditText" and node.get("enabled")=="true","NARROW_FIELD")
    return r
def scroll_points(tree,content,dpi,direction):
    found=[n for n in tree.iter("node") if n.get("package")=="com.inpersonmeetkit.app" and n.get("class")=="android.widget.ScrollView" and n.get("scrollable")=="true" and n.get("visible-to-user")!="false"]
    if len(found)!=1:return None
    b=box(found[0].get("bounds",""))
    if not valid(b):return None
    r=(max(b[0],content[0]),max(b[1],content[1]),min(b[2],content[2]),min(b[3],content[3]))
    if not inside(r,content) or not minimum(r,dpi,100):return None
    x=(r[0]+r[2])//2;y1=r[1]+(r[3]-r[1])//4;y2=r[3]-(r[3]-r[1])//4
    need(direction in ("up","down"),"NARROW_DIRECTION")
    return (x,y2,x,y1) if direction=="up" else (x,y1,x,y2)
