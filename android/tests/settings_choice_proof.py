"""Exact synthetic explicit local-preferences controls. Source-only observer; no actual ADB here."""
import re
from product_usability_observer import box,inside
PACKAGE='com.inpersonmeetkit.app'
FIELDS={"agent":("settings_agent_choice","Preferred agent","Choose preferred agent","settings_agent_option","No default (local only)","FixtureAgent"),"language":("settings_language","Preferred transcript language","Choose transcript language","settings_language_option","Choose manually","Hebrew")}
class Hold(RuntimeError):pass
def need(ok,code):
 if not ok:raise Hold(code)
def nodes(tree,safe):
 owned=[]
 for n in tree.iter('node'):
  if n.get('visible-to-user')=='false':continue
  if n.get('package')==PACKAGE:owned.append(n);continue
  b=box(n.get('bounds',''));need(b is not None and b[0]<=b[2] and b[1]<=b[3],'FOREIGN_OVERLAY')
  need(not(max(b[0],safe[0])<min(b[2],safe[2]) and max(b[1],safe[1])<min(b[3],safe[3])),'FOREIGN_OVERLAY')
 return owned
def exact_id(name):return PACKAGE+':id/'+name
def one(owned,resource):
 xs=[n for n in owned if n.get('resource-id')==resource];need(len(xs)==1,'IDENTITY');return xs[0]
def target(node,safe,dpi):
 need(node.get('class')=='android.widget.Button' and node.get('enabled')=='true' and node.get('clickable')=='true','ACTIONABLE')
 b=box(node.get('bounds',''));need(inside(b,safe) and (b[2]-b[0])*160>=48*dpi and (b[3]-b[1])*160>=48*dpi,'TARGET_48DP');return ((b[0]+b[2])//2,(b[1]+b[3])//2),b
def title(owned,expected,safe):
 node=one(owned,'android:id/alertTitle');need(node.get('class')=='android.widget.TextView' and node.get('text')==expected and inside(box(node.get('bounds','')),safe),'DIALOG_TITLE')
DIALOG_MARKERS=frozenset(("android:id/alertTitle","android:id/button1","android:id/button2","android:id/button3","android:id/buttonPanel","android:id/parentPanel",exact_id("settings_choice_list"),exact_id("settings_choice_cancel")))
def no_modal(owned):
    # Visible title-less own dialogs can retain underlying Activity nodes.
    need(not any(n.get('resource-id') in DIALOG_MARKERS for n in owned),'DIALOG_PRESENT')
def launcher(tree,field,current,safe,dpi):
 need(field in FIELDS,'FIELD');ident,desc,_,_,old,new=FIELDS[field];need(current in (old,new),'VALUE');owned=nodes(tree,safe)
 no_modal(owned)
 n=one(owned,exact_id(ident));need(n.get('text')==current and n.get('content-desc')==desc+': '+current,'LABEL');return target(n,safe,dpi)
def choice(tree,field,action,current,safe,dpi):
 need(field in FIELDS and action in ('cancel','choose'),'FIELD');_,_,heading,ident,old,new=FIELDS[field];need(current==old,'VALUE');owned=nodes(tree,safe);title(owned,heading,safe)
 options=[n for n in owned if n.get('resource-id')==exact_id(ident)]
 previous=[n for n in options if n.get('text')==current];need(len(previous)==1 and previous[0].get('content-desc')==current+', selected','CURRENT_OPTION')
 target(previous[0],safe,dpi)
 if action=='cancel':
  n=one(owned,exact_id('settings_choice_cancel'));need(n.get('text')=='Cancel' and n.get('content-desc')=='Cancel','LABEL');return target(n,safe,dpi)
 selected=[n for n in options if n.get('text')==new];need(len(selected)==1 and selected[0].get('content-desc')==new,'OPTION_IDENTITY');return target(selected[0],safe,dpi)
SETTINGS_ORDER=("settings_agent_name","settings_agent_add","settings_agent_choice","settings_agent_remove","settings_language","settings_save_preferences","settings_origin","settings_token","settings_save_server")
SCROLL_TARGETS={"agent":"settings_agent_choice","language":"settings_language","save":"settings_save_preferences"}
def settings_scroll_proof(tree,which,safe,dpi):
 """Only a selected own Settings tab, no dialog, one native ScrollView and
 positive exact relative position. Return one bounded safe reveal direction."""
 need(which in SCROLL_TARGETS,'FIELD');owned=nodes(tree,safe)
 no_modal(owned)
 nav=one(owned,exact_id('nav_settings'));need(nav.get('text')=='Settings' and nav.get('content-desc')=='Settings, Agents, selected' and nav.get('selected')=='true' and inside(box(nav.get('bounds','')),safe),'SETTINGS_SCOPE')
 scroll=[n for n in owned if n.get('class')=='android.widget.ScrollView' and n.get('scrollable')=='true'];need(len(scroll)==1,'SETTINGS_SCROLL_SCOPE')
 b=box(scroll[0].get('bounds',''));need(b is not None,'SETTINGS_SCROLL_SCOPE')
 x1,y1,x2,y2=max(b[0],safe[0]),max(b[1],safe[1]),min(b[2],safe[2]),min(b[3],safe[3]);region=(x1,y1,x2,y2)
 need(inside(region,safe) and min(x2-x1,y2-y1)*160>=100*dpi,'SETTINGS_SCROLL_SCOPE')
 desired=SCROLL_TARGETS[which];nodes_by={}
 for ident in SETTINGS_ORDER:
  matches=[n for n in scroll[0].iter('node') if n.get('package')==PACKAGE and n.get('resource-id')==exact_id(ident) and n.get('visible-to-user')!='false']
  need(len(matches)<=1,'IDENTITY')
  if matches:
   q=box(matches[0].get('bounds',''))
   if q is not None and max(q[0],region[0])<min(q[2],region[2]) and max(q[1],region[1])<min(q[3],region[3]):nodes_by[ident]=q
 if desired in nodes_by:
  q=nodes_by[desired];need(q[2]-q[0]>=round(dpi*48/160),'TARGET_48DP')
  # Scroll only when clipped at a viewport edge; an undersized interior button is a product issue.
  if q[1]<=y1 and (q[1]<y1 or (q[3]-q[1])*160<48*dpi):direction='EARLIER'
  elif q[3]>=y2 and (q[3]>y2 or (q[3]-q[1])*160<48*dpi):direction='LATER'
  else:raise Hold('TARGET_48DP')
 else:
  indices=[SETTINGS_ORDER.index(i) for i in nodes_by];want=SETTINGS_ORDER.index(desired)
  need(indices and (all(i<want for i in indices) or all(i>want for i in indices)),'SETTINGS_SCROLL_SCOPE')
  direction='LATER' if all(i<want for i in indices) else 'EARLIER'
 x=(x1+x2)//2;first=y1+(y2-y1)//4;last=y1+3*(y2-y1)//4
 if direction=='LATER':first,last=last,first
 return (x,first,last,region,tuple((i,nodes_by[i]) for i in SETTINGS_ORDER if i in nodes_by))
def save_launcher(tree,safe,dpi):
 owned=nodes(tree,safe);no_modal(owned)
 n=one(owned,exact_id('settings_save_preferences'));need(n.get('text')=='Save agent and language preferences','LABEL');return target(n,safe,dpi)
def confirm_save(tree,action,safe,dpi):
 need(action in ('save','cancel'),'FIELD');owned=nodes(tree,safe);title(owned,'Save local preferences?',safe)
 expected='Preferred agent: FixtureAgent Transcript language: Hebrew These choices do not connect an agent, change past meetings, grant access, download a model or send any data.'
 msg=one(owned,'android:id/message');need(' '.join((msg.get('text') or '').split())==expected and inside(box(msg.get('bounds','')),safe),'PREFERENCES_CONFIRMATION')
 positive=one(owned,'android:id/button1');negative=one(owned,'android:id/button2');need(positive.get('text')=='SAVE' and negative.get('text')=='CANCEL','LABEL')
 a=target(positive,safe,dpi);b=target(negative,safe,dpi);return a if action=='save' else b
