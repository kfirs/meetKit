"""Own-window, geometry-safe D1 model install and normal-recorder controls.
Source-defined labels/resource identities only. No camera, agent, uploads,
permission grants, inferred coordinates, or generic external action fallback.
"""
import re,time
from normal_finish_oracle import Hold,need

P="com.inpersonmeetkit.app.journeytest"; RID=P+":id/"
SCREEN=(0,0,720,1280)
TITLE="Install Hebrew offline model?"
MESSAGE="Verify and install the bundled 72.3 MB Hebrew model on this device. No network transfer. This is an isolated test build; existing recordings have no retroactive completion proof."
MODEL_BUTTON="Install Hebrew offline model (72.3 MB)"
MODEL_READY="Hebrew offline model verified. Record a new meeting."
ACTION_IDS={
 "Upload options":"capture_upload_options","Start meeting":"capture_start",
 "Everyone agrees to recording and photos":"capture_consent","Meeting title (optional)":"capture_title",
 "Meetings":"nav_meetings","Add note":"capture_add_note","Quick note":"capture_note","Save note":"capture_save_note",
 "Mark important moment":"capture_mark","Pause microphone":"capture_pause","Resume recording":"capture_pause",
 "Finish meeting":"capture_finish"
}
READ_REASONS={
 "Everyone agrees to recording and photos":"CONSENT","Allow automatic upload for this meeting":"UPLOAD_CONSENT",
 "Upload options":"UPLOAD_OPTIONS","Finished local record":"HISTORY_LOCAL","Evidence 1–2 of 2":"HISTORY_EVIDENCE",
 "Evidence 1–4 of 4":"HISTORY_EVIDENCE","Send to agent":"AGENT_DISABLED"
}

def box(raw):
    m=re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",raw or "")
    if m is None:return None
    x,y,X,Y=map(int,m.groups())
    return (x,y,X,Y) if 0<=x<X<=720 and 0<=y<Y<=1280 else None
def inside(rect,outer):
    return rect is not None and outer is not None and outer[0]<=rect[0]<rect[2]<=outer[2] and outer[1]<=rect[1]<rect[3]<=outer[3]
def intersect(a,b):
    c=(max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3]))
    need(inside(c,SCREEN),"VIEWPORT_EMPTY");return c
def own_nodes(tree,predicate):
    need(not any(n.get("package","").endswith("permissioncontroller") for n in tree.iter("node")),"FOREIGN_PERMISSION_OVERLAY")
    return [n for n in tree.iter("node") if n.get("package")==P and predicate(n)]
def scroll_rect(tree,safe,*,required=False):
    nodes=own_nodes(tree,lambda n:n.get("class")=="android.widget.ScrollView" and n.get("visible-to-user")!="false")
    need(len(nodes)<=1,"SCROLL_AMBIGUOUS")
    if not nodes or nodes[0].get("scrollable")!="true":
        need(not required,"SCROLL_MISSING");return None
    b=box(nodes[0].get("bounds"));need(b is not None,"SCROLL_BOUNDS")
    r=intersect(b,safe);need(r[2]-r[0]>=192 and r[3]-r[1]>=384,"SCROLL_BOUNDS")
    return r
def body_region(tree):
    nodes=own_nodes(tree,lambda n:n.get("class")=="android.widget.ScrollView" and n.get("visible-to-user")!="false")
    need(len(nodes)==1,"VIEWPORT_MISSING_OR_AMBIGUOUS")
    return nodes[0]
def body_rect(tree,safe):
    b=box(body_region(tree).get("bounds"));need(b is not None,"VIEWPORT_BOUNDS")
    return intersect(b,safe)
def owned_body_target(tree,node):
    if node is not None:need(any(n is node for n in body_region(tree).iter("node")),"TARGET_NOT_IN_BODY")
    return node
def target_rect(node,viewport,*,minimum=96,allow_scroll=False):
    if node is None or node.get("visible-to-user")=="false":return None,None
    b=box(node.get("bounds"));need(b is not None,"TARGET_BOUNDS")
    if not inside(b,viewport):
        direction="up" if b[1]<viewport[1] else "down" if b[3]>viewport[3] else "blocked"
        return None,direction if allow_scroll else "blocked"
    if b[2]-b[0]<minimum or b[3]-b[1]<minimum:
        if allow_scroll and b[2]-b[0]>=minimum and b[3]-b[1]<minimum:
            if b[1]<=viewport[1]+2:return None,"up"
            if b[3]>=viewport[3]-2:return None,"down"
        raise Hold("TARGET_UNDERSIZED")
    return b,None

def exact_one(nodes,reason):
    need(len(nodes)<=1,reason)
    return nodes[0] if nodes else None
def action_node(tree,label,*,editable=False):
    # All ordinary recorded controls in the exact MainActivity have semantic IDs.
    resource=ACTION_IDS.get(label)
    if resource is None and label.startswith("Open meeting: "):resource="history_row"
    need(resource is not None,"TARGET_SCOPE")
    nodes=own_nodes(tree,lambda n:n.get("resource-id")==RID+resource and label in (n.get("text",""),n.get("content-desc","")))
    n=exact_one(nodes,"TARGET_AMBIGUOUS")
    if n is None or n.get("visible-to-user")=="false":return None
    cls="android.widget.EditText" if editable else "android.widget.CheckBox" if label=="Everyone agrees to recording and photos" else "android.widget.Button"
    need(n.get("class")==cls,"TARGET_CLASS")
    if n.get("enabled")!="true" or n.get("clickable")!="true":return None
    if editable:need(n.get("focusable")=="true","TARGET_FOCUSABLE")
    return n

def nav_node(tree,tab,selected):
    resource,label,desc={"settings":("nav_settings","Settings","Settings, Agents"),"capture":("nav_capture","Capture","Capture")}[tab]
    n=exact_one(own_nodes(tree,lambda n:n.get("resource-id")==RID+resource),"NAV_AMBIGUOUS")
    if n is None or n.get("visible-to-user")=="false":return None
    need(n.get("class")=="android.widget.Button" and n.get("text")==label
         and n.get("content-desc")==desc+(", selected" if selected else "")
         and n.get("selected")==("true" if selected else "false")
         and n.get("enabled")=="true" and n.get("clickable")=="true","NAV_IDENTITY")
    return n

def model_node(tree):
    need(nav_node(tree,"settings",True) is not None,"SETTINGS_STATE")
    n=exact_one(own_nodes(tree,lambda n:n.get("text")==MODEL_BUTTON),"MODEL_AMBIGUOUS")
    if n is None or n.get("visible-to-user")=="false":return None
    need(n.get("class")=="android.widget.Button","MODEL_CLASS")
    return n if n.get("enabled")=="true" and n.get("clickable")=="true" else None

def modal_node(tree):
    visible=own_nodes(tree,lambda n:n.get("visible-to-user")!="false")
    titles=[n for n in visible if n.get("text")==TITLE]
    messages=[n for n in visible if n.get("text")==MESSAGE]
    if not titles and not messages:return None
    need(len(titles)==len(messages)==1,"MODAL_DISCLOSURE")
    # Exact native button role: Android stock style may transform case.
    n=exact_one([n for n in visible if n.get("resource-id")=="android:id/button1"],"MODAL_AMBIGUOUS")
    if n is None:return None
    need(n.get("class")=="android.widget.Button" and n.get("text") in {"Install","INSTALL"} and n.get("enabled")=="true" and n.get("clickable")=="true","MODAL_ACTION_IDENTITY")
    return n

class ModelUi:
    def __init__(self,*,boundary,own_window,read_tree,safe_rect,touch,scroll,sleep=time.sleep):
        self.boundary=boundary;self.own=own_window;self.read=read_tree;self.safe=safe_rect;self.touch=touch;self.scroll=scroll;self.sleep=sleep
    def snapshot(self):
        self.boundary();need(self.own() is True,"WINDOW")
        tree=self.read();need(self.own() is True,"WINDOW")
        safe=self.safe();need(self.own() is True,"WINDOW")
        return tree,safe
    def phase(self,code,work):
        try:return work()
        except Exception as exc:
            reason=str(exc)
            if not re.fullmatch("[A-Z_]{1,40}",reason):reason="UNKNOWN"
            raise Hold("D1_MODEL_"+code+"_"+reason) from None
    def select(self,selector,*,body=False,seek=False,transition=False):
        for attempt in range(8 if seek else 6 if transition else 2):
            t,s=self.snapshot();view=body_rect(t,s) if body else s
            node=selector(t);node=owned_body_target(t,node) if body else node;b,direction=target_rect(node,view,allow_scroll=seek)
            if b is not None:
                fresh,fs=self.snapshot();fview=body_rect(fresh,fs) if body else fs
                fn=selector(fresh);fn=owned_body_target(fresh,fn) if body else fn
                rb,rd=target_rect(fn,fview,allow_scroll=seek)
                need(rb==b and rd is None and fs==s,"TARGET_CHANGED")
                need(self.own() is True,"WINDOW");self.touch((b[0]+b[2])//2,(b[1]+b[3])//2);return
            if direction=="blocked":raise Hold("TARGET_CLIPPED")
            if seek and attempt<7:
                need(self.scroll(t,(direction=="up") if direction is not None else attempt>=4),"SCROLL_MISSING")
            else:self.sleep(.4)
        raise Hold("TARGET_NOT_VISIBLE")
    def wait_nav(self,tab):
        for _ in range(8):
            t,_=self.snapshot()
            try:
                if nav_node(t,tab,True) is not None:return
            except Hold as exc:
                if str(exc)!="NAV_IDENTITY":raise
            self.sleep(.4)
        raise Hold("NAV_STATE_TIMEOUT")
    def open_settings(self):
        def work():
            self.select(lambda t:nav_node(t,"settings",False));self.wait_nav("settings")
        self.phase("SETTINGS",work)
    def open_install(self):
        self.phase("BUTTON",lambda:self.select(model_node,body=True,seek=True))
    def confirm_install(self):
        # Deliberate one touch only after exact disclosed modal on two snapshots.
        self.phase("CONSENT",lambda:self.select(modal_node,transition=True))
    def wait_verified(self):
        def work():
            end=time.monotonic()+120;scrolls=0
            while time.monotonic()<end:
                t,s=self.snapshot();need(nav_node(t,"settings",True) is not None,"SETTINGS_STATE")
                ready=exact_one(own_nodes(t,lambda n:n.get("text")==MODEL_READY),"STATUS_AMBIGUOUS")
                if ready is not None and ready.get("visible-to-user")!="false" and owned_body_target(t,ready) is ready and inside(box(ready.get("bounds")),body_rect(t,s)):return
                failed=own_nodes(t,lambda n:n.get("visible-to-user")!="false" and n.get("text")=="Model install not verified. Retry explicitly.")
                if failed:raise Hold("INSTALL_NOT_VERIFIED")
                working=own_nodes(t,lambda n:n.get("visible-to-user")!="false" and n.get("text")=="Verifying model files…")
                if not working and scrolls<6:
                    direction=scrolls>=3;scrolls+=1
                    if self.scroll(t,direction):continue
                self.sleep(1)
            raise Hold("STATUS_TIMEOUT")
        self.phase("VERIFY",work)
    def return_capture(self):
        def work():
            self.select(lambda t:nav_node(t,"capture",False));self.wait_nav("capture")
        self.phase("CAPTURE",work)
