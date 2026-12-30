"""Pure host tests for product capture qualification; no Android or network."""
import json
import unittest
import uuid
import xml.etree.ElementTree as ET
from product_capture_smoke import (PACKAGE,TITLE,NOTE,Hold,valid_id,exact_action,focus_package,appops,
 permissions,verify_offline,verify_manifest,media_facts,notification_present,parse_screen,verify_capture_boundary,verify_avd_media_config,verify_virtual_audio_environment,verify_unconsented,strict_media_command,validate_audio,no_service,RECORD,NOTIFY)

def ident(n):return str(uuid.UUID(int=n))
def audio(n):
 return {"id":ident(n),"kind":"audio","filename":ident(n)+".m4a","mime":"audio/mp4","size_bytes":200,"sha256":"a"*64}
def note(n,kind,text):return {"id":ident(n),"kind":kind,"text":text}
def journal(state="finished"):
 items=[note(1,"note",NOTE),note(2,"highlight","Important moment"),audio(3),note(4,"break","Pause")]
 if state=="finished":items += [note(5,"break","Resume"),audio(6)]
 return {"meeting_id":ident(98),"title":TITLE,"state":state,"consent":True,"automatic_upload":False,"endpoint":"","token_key":"","delivery":"local","ended_at":"2026-12-29T12:00:00Z","items":items}
def manifest(j):return json.dumps(j).encode()

class ProductCaptureHostTests(unittest.TestCase):
 def test_history_timing_uses_raw_sealed_bytes(self):
  from product_capture_smoke import verify_history_timing
  raw=manifest(dict(journal(),started_at="2026-12-29T11:58:43.300Z",ended_at="2026-12-29T12:00:00.700Z"))
  text="Finished local record\nStarted: Dec 29, 2026, 11:58 AM\nFinished: Dec 29, 2026, 12:00 PM\nElapsed: 1m 17s (includes breaks)\nStored locally"
  self.assertTrue(verify_history_timing(raw,text))
  for bad in (text.replace("1m 17s","1m 16s"),text.replace(" (includes breaks)",""),text.replace("Stored locally","Uploaded"),text.replace("Dec 29, 2026, 11:58 AM","Time not verified")):
   with self.assertRaises(Hold):verify_history_timing(raw,bad)
  with self.assertRaisesRegex(Hold,"HISTORY_JOURNAL_TIMING"):verify_history_timing(b"{}",text)
 def test_audio_lower_bounds_use_immediate_real_footer_tap(self):
  from pathlib import Path
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  footer=source.split("def active_footer_touch(",1)[1].split("def tap_add_note(",1)[0]
  self.assertIn('started=time.monotonic();sh("input","tap",str(point[0]),str(point[1]),timeout=5);return started',footer)
  self.assertIn('first_last=active_footer_touch("capture_pause","recording",meeting,2 if include_notes else 0)',source)
  self.assertIn('second_last=active_footer_touch("capture_finish","recording",meeting,paused=first_manifest)',source)
  self.assertNotIn('first_last=time.monotonic()',source);self.assertNotIn('second_last=time.monotonic()',source)
 def test_resume_preserves_prior_items_and_owner(self):
  from product_capture_smoke import verify_resumed_recording
  for include in (False,True):
   before=journal("paused")
   if not include:before["items"]=before["items"][2:]
   current=dict(before,state="recording",items=before["items"]+[note(5,"break","Resume")],open_segment={"id":ident(9),"filename":ident(9)+".m4a","captured_at":"fixture"})
   self.assertTrue(verify_resumed_recording(manifest(current),ident(98),manifest(before),include_notes=include))
   for bad in (dict(current,meeting_id=ident(99)),dict(current,title="other"),dict(current,automatic_upload=True),dict(current,items=current["items"][:-1]),dict(current,items=current["items"][:-1]+[note(4,"break","Resume")]),dict(current,open_segment={"id":ident(3),"filename":ident(3)+".m4a","captured_at":"fixture"}),dict(current,items=current["items"][1:]),dict(current,recovery_required=True)):
    with self.assertRaises(Hold):verify_resumed_recording(manifest(bad),ident(98),manifest(before),include_notes=include)
 def test_fitting_non_scrollable_note_has_no_swipe_fallback(self):
  from product_capture_smoke import note_action_geometry
  root=ET.Element("root");region=ET.SubElement(root,"node",{"package":PACKAGE,"class":"android.widget.ScrollView","scrollable":"false","bounds":"[20,100][700,1100]"})
  note=ET.SubElement(region,"node",{"package":PACKAGE,"class":"android.widget.EditText","text":"Quick note","content-desc":"Quick note","enabled":"true","clickable":"true","focusable":"true","bounds":"[40,300][680,420]"})
  self.assertEqual(note_action_geometry(root),((40,300,680,420),(20,100,700,1100)))
  note.set("bounds","[40,1040][680,1100]");self.assertIsNone(note_action_geometry(root))
 def test_exact_action_scope_and_bounds(self):
  root=ET.Element("root")
  button=ET.SubElement(root,"node",{"package":PACKAGE,"text":"Start meeting","clickable":"true","enabled":"true","bounds":"[0,100][600,220]"})
  self.assertEqual(exact_action(root,"Start meeting"),(300,160))
  button.set("package","external.app");self.assertIsNone(exact_action(root,"Start meeting"))
  button.set("package",PACKAGE);button.set("bounds","[0,100][600,180]");self.assertIsNone(exact_action(root,"Start meeting"))
  button.set("bounds","[0,100][600,220]");root.append(ET.fromstring(ET.tostring(button)))
  with self.assertRaises(Hold):exact_action(root,"Start meeting")
 def test_native_editable_field_scope_and_readback(self):
  from product_capture_smoke import exact_editable_action,verify_editable_focus
  from pathlib import Path
  root=ET.Element("root");label="Meeting title (optional)"
  attrs={"package":PACKAGE,"class":"android.widget.EditText","content-desc":label,"text":label,"visible-to-user":"true","enabled":"true","clickable":"true","focusable":"true","focused":"true","bounds":"[20,100][700,184]"}
  field=ET.SubElement(root,"node",attrs)
  # 42dp single-line edit field is permitted, 48dp action gate unchanged.
  self.assertEqual(exact_editable_action(root,label),(360,142))
  self.assertIsNone(exact_action(root,label))
  self.assertIs(verify_editable_focus(root,label,None),True)
  field.set("text",TITLE);self.assertIs(verify_editable_focus(root,label,TITLE),True)
  with self.assertRaisesRegex(Hold,"EDITABLE_VALUE_TITLE"):verify_editable_focus(root,label,None)
  with self.assertRaisesRegex(Hold,"EDITABLE_VALUE_TITLE"):verify_editable_focus(root,label,"other")
  field.set("focused","false")
  with self.assertRaisesRegex(Hold,"EDITABLE_FOCUS_TITLE"):verify_editable_focus(root,label,TITLE)
  field.set("focused","true")
  for key,value in [("package","other.app"),("class","android.widget.Button"),("focusable","false"),("clickable","false"),("enabled","false"),("visible-to-user","false"),("bounds","[20,100][700,160]"),("bounds","[20,1250][700,1400]")]:
   prior=field.get(key);field.set(key,value)
   self.assertIsNone(exact_editable_action(root,label))
   field.set(key,prior)
  second=ET.SubElement(root,"node",dict(attrs))
  with self.assertRaisesRegex(Hold,"AMBIGUOUS_CONTROL_TITLE"):exact_editable_action(root,label)
  second.set("content-desc","Other");second.set("text","Other")
  with self.assertRaisesRegex(Hold,"EDITABLE_FOCUS_TITLE"):verify_editable_focus(root,label,TITLE)
  with self.assertRaisesRegex(Hold,"ACTION_SCOPE"):exact_editable_action(root,"Start meeting")
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  self.assertIn('tap(field,editable=True)',source)
  self.assertIn("verify_editable_focus(tree,field,None)",source)
  self.assertIn('verify_editable_focus(tree,field,content)',source)
  self.assertIn('CONTROL_MISSING_"+CONTROL_REASON',source)
 def test_focus_and_permission(self):
  self.assertEqual(focus_package("mCurrentFocus=Window{abc u0 "+PACKAGE+"/.MainActivity}"),PACKAGE)
  self.assertIsNone(focus_package("mCurrentFocus=Window{abc u0 "+PACKAGE+"/.MainActivity}\nmCurrentFocus=null"))
  self.assertEqual(permissions(RECORD+": granted=false\n"+NOTIFY+": granted=true"),{RECORD:False,NOTIFY:True})
  with self.assertRaises(Hold):permissions(RECORD+": granted=true")
 def test_exact_native_permission_dialog_scope(self):
  from product_capture_smoke import permission_dialog_focus,permission_dialog_action,stable_permission_dialog_action
  from pathlib import Path
  pkg="com.google.android.permissioncontroller";rid="com.android.permissioncontroller"
  window="mCurrentFocus=Window{abc u0 "+pkg+"/com.android.permissioncontroller.permission.ui.GrantPermissionsActivity}"
  self.assertTrue(permission_dialog_focus(window,pkg))
  for bad in (window.replace("GrantPermissionsActivity","OtherActivity"),window.replace("u0","u10"),window+"\nmCurrentFocus=null",window.replace(pkg,PACKAGE)):
   self.assertFalse(permission_dialog_focus(bad,pkg))
  def fixture(permission):
   tree=ET.Element("root")
   msg="Allow MeetMeKit to record audio?" if permission==RECORD else "Allow MeetMeKit to send you notifications?"
   button="permission_allow_foreground_only_button" if permission==RECORD else "permission_allow_button"
   title="While using the app" if permission==RECORD else "Allow"
   ET.SubElement(tree,"node",{"package":pkg,"resource-id":rid+":id/permission_message","text":msg,"class":"android.widget.TextView","bounds":"[40,100][680,210]"})
   ET.SubElement(tree,"node",{"package":pkg,"resource-id":rid+":id/"+button,"text":title,"class":"android.widget.Button","enabled":"true","clickable":"true","bounds":"[100,220][620,304]"})
   return tree
  for permission in (RECORD,NOTIFY):
   tree=fixture(permission)
   self.assertEqual(permission_dialog_action(tree,pkg,permission),(100,220,620,304))
   self.assertEqual(stable_permission_dialog_action(lambda:tree,lambda:window,pkg,permission,sleep=lambda _:None),(100,220,620,304))
   # Native OS 42dp button allowed here, product button threshold unchanged.
   self.assertIsNone(exact_action(tree,tree[1].get("text"),pkg))
   for i,k,v in [(0,"text","Allow OtherApp to record audio?"),(0,"resource-id",rid+":id/detail_message"),(0,"visible-to-user","false"),(1,"resource-id",rid+":id/permission_allow_one_time_button"),(1,"text","Only this time"),(1,"class","android.widget.TextView"),(1,"enabled","false"),(1,"clickable","false"),(1,"bounds","[100,220][620,280]"),(1,"package",PACKAGE),(1,"visible-to-user","false")]:
    original=tree[i].get(k);tree[i].set(k,v)
    with self.assertRaises(Hold):permission_dialog_action(tree,pkg,permission)
    if original is None:del tree[i].attrib[k]
    else:tree[i].set(k,original)
   copy=ET.fromstring(ET.tostring(tree[1]));tree.append(copy)
   with self.assertRaisesRegex(Hold,"BUTTON_AMBIGUOUS"):permission_dialog_action(tree,pkg,permission)
   tree.remove(copy)
   absent=ET.Element("root");samples=iter([absent,tree,tree])
   self.assertEqual(stable_permission_dialog_action(lambda:next(samples),lambda:window,pkg,permission,sleep=lambda _:None),(100,220,620,304))
   with self.assertRaisesRegex(Hold,"WINDOW_SCOPE"):stable_permission_dialog_action(lambda:tree,lambda:window.replace("GrantPermissionsActivity","Settings"),pkg,permission,sleep=lambda _:None)
   shifted=fixture(permission);shifted[1].set("bounds","[80,210][640,314]") # changed rectangle, identical center
   samples=iter([tree,shifted]*4)
   with self.assertRaisesRegex(Hold,"BUTTON_UNSTABLE"):stable_permission_dialog_action(lambda:next(samples),lambda:window,pkg,permission,sleep=lambda _:None)
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  self.assertIn("for requested in (RECORD,NOTIFY,None)",source)
  self.assertIn("tap_permission_dialog(pkg,requested)",source)
  self.assertIn('perm()[permission] is False',source)
  self.assertIn('perm()[permission] is True',source)
  self.assertNotIn('tap("While using the app",pkg)',source)
 def test_bounded_explicit_permission_receipts(self):
  from product_capture_smoke import wait_permission_evidence,PERMISSION_READ_ATTEMPTS
  from pathlib import Path
  denied=RECORD+": granted=false, flags=[ USER_SENSITIVE_WHEN_GRANTED|USER_SENSITIVE_WHEN_DENIED]\n"+NOTIFY+": granted=false, flags=[ ]"
  granted=" \t"+RECORD+" : \tgranted = true , flags = [ USER_SET ]\n"+NOTIFY+": granted=false"
  self.assertEqual(permissions(denied),{RECORD:False,NOTIFY:False})
  self.assertEqual(permissions(granted),{RECORD:True,NOTIFY:False})
  for raw,code in [(RECORD+"\n"+NOTIFY,"PERMISSION_BOTH_MISSING"),(RECORD+": granted=false","PERMISSION_NOTIFY_MISSING"),(NOTIFY+": granted=false","PERMISSION_RECORD_MISSING"),(denied+"\n"+RECORD+": granted=true","PERMISSION_RECORD_AMBIGUOUS"),(denied+"\n"+NOTIFY+": granted=true","PERMISSION_NOTIFY_AMBIGUOUS"),(RECORD+": granted=falseish\n"+NOTIFY+": granted=false","PERMISSION_RECORD_INVALID"),(RECORD+": granted=false\n"+NOTIFY+": granted = unknown","PERMISSION_NOTIFY_INVALID"),(denied+"\n"+NOTIFY+": granted=false, malicious=1","PERMISSION_NOTIFY_INVALID")]:
   with self.assertRaisesRegex(Hold,code):permissions(raw)
  def execute(sequence,expect_denied=False):
   calls=[];pauses=[];it=iter(sequence)
   def read():
    calls.append(1);item=next(it)
    if isinstance(item,Exception):raise item
    return item
   try:result=wait_permission_evidence(read,pauses.append,expect_denied=expect_denied)
   except Hold as exc:result=str(exc)
   return result,len(calls),pauses
  self.assertEqual(execute(["",RECORD+": granted=false",Hold("COMMAND_HOLD"),denied]),({RECORD:False,NOTIFY:False},4,[.5]*3))
  # Sequential partial snapshots are not merged to invent a positive proof.
  partials=[RECORD+": granted=false",NOTIFY+": granted=false"]*(PERMISSION_READ_ATTEMPTS//2)
  self.assertEqual(execute(partials),("PERMISSION_RECORD_MISSING",PERMISSION_READ_ATTEMPTS,[.5]*(PERMISSION_READ_ATTEMPTS-1)))
  self.assertEqual(execute([Hold("COMMAND_HOLD")]*PERMISSION_READ_ATTEMPTS),("PERMISSION_READ_UNAVAILABLE",PERMISSION_READ_ATTEMPTS,[.5]*(PERMISSION_READ_ATTEMPTS-1)))
  self.assertEqual(execute([denied+"\n"+RECORD+": granted=true",denied]),("PERMISSION_RECORD_AMBIGUOUS",1,[]))
  self.assertEqual(execute([RECORD+": granted=maybe",denied]),("PERMISSION_RECORD_INVALID",1,[]))
  self.assertEqual(execute([RECORD+": granted: false",denied]),("PERMISSION_RECORD_INVALID",1,[]))
  self.assertEqual(execute([Hold("HOST_NAMESPACE"),denied]),("HOST_NAMESPACE",1,[]))
  self.assertEqual(execute([granted]),({RECORD:True,NOTIFY:False},1,[]))
  self.assertEqual(execute([RECORD+": granted=true",denied],True),("PERMISSION_RECORD_UNEXPECTED_GRANTED",1,[]))
  self.assertEqual(execute([NOTIFY+": granted=true",denied],True),("PERMISSION_NOTIFY_UNEXPECTED_GRANTED",1,[]))
  self.assertEqual(execute([granted,denied],True),("PERMISSION_RECORD_UNEXPECTED_GRANTED",1,[]))
  self.assertEqual(execute(["",denied],True),({RECORD:False,NOTIFY:False},2,[.5]))
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  self.assertIn('wait_permission_evidence(lambda:sh("dumpsys","package",PACKAGE,timeout=4),expect_denied=expect_denied)',source)
  self.assertIn('require(fresh_permission()=={RECORD:False,NOTIFY:False},"FRESH_PERMISSION")',source)
 def test_fresh_permission_retry_exact_package_identity_and_no_grant_inference(self):
  from product_capture_smoke import wait_fresh_permission_evidence,exact_fresh_package_identity,fresh_user0_denied,FRESH_PERMISSION_READ_ATTEMPTS,FRESH_PERMISSION_DEADLINE
  path="/data/app/~~x/com.inpersonmeetkit.app-y/base.apk";digest="a"*64
  self.assertEqual(exact_fresh_package_identity("package:"+path,lambda p:digest+"  "+p,digest),path)
  for bad in ("", "package:/other/base.apk","package:"+path+"\npackage:"+path):
   with self.assertRaisesRegex(Hold,"FRESH_PACKAGE_PATH"):exact_fresh_package_identity(bad,lambda p:digest+"  "+p,digest)
  with self.assertRaisesRegex(Hold,"FRESH_PACKAGE_HASH"):exact_fresh_package_identity("package:"+path,lambda p:"b"*64+"  "+p,digest)
  def scoped(states=None,pkg=PACKAGE,user=0,installed="true"):
   head="Packages:\n  Package ["+pkg+"] (abc012):\n    userId=10123\n    requested permissions:\n      "+RECORD+"\n      "+NOTIFY+"\n    User "+str(user)+": ceDataInode=1 installed="+installed+" hidden=false"
   return head if states is None else head+"\n      runtime permissions:\n"+"\n".join("        "+x for x in states)
  both=[RECORD+": granted=false, flags=[ USER_SENSITIVE_WHEN_DENIED ]",NOTIFY+": granted=false, flags=[ ]"]
  denied=scoped(both);requested=scoped()
  self.assertEqual(fresh_user0_denied(denied),{RECORD:False,NOTIFY:False})
  def trial(sequence,*,path_value=path,elapsed=0,identity_delay=0):
   iterator=iter(sequence);events=[];clock=[0.];budgets=[]
   def read(budget):
    budgets.append(budget);x=next(iterator);events.append("read");clock[0]+=min(elapsed,budget)
    if elapsed>=budget:raise Hold("COMMAND_HOLD")
    if isinstance(x,Exception):raise x
    return x
   def path_check(budget):budgets.append(budget);events.append("path");return path_value
   def identity(budget):budgets.append(budget);events.append("hash");clock[0]+=min(identity_delay,budget);return path
   def sleep(sec):events.append("wait");clock[0]+=sec
   try:result=wait_fresh_permission_evidence(read,path_check,identity,events.append,sleep,lambda:clock[0])
   except Hold as e:result=str(e)
   self.assertTrue(all(0<x<=FRESH_PERMISSION_DEADLINE for x in budgets))
   self.assertLessEqual(clock[0],FRESH_PERMISSION_DEADLINE+0.000001)
   return result,events
  result,ev=trial([requested,denied]);self.assertEqual(result,{RECORD:False,NOTIFY:False});self.assertEqual(ev.count("hash"),2);self.assertIn("EXPLICIT_AFTER_RETRY",ev)
  result,ev=trial([denied]);self.assertEqual(result,{RECORD:False,NOTIFY:False});self.assertIn("EXPLICIT_FIRST",ev)
  result,ev=trial([requested]*FRESH_PERMISSION_READ_ATTEMPTS);self.assertEqual(result,"FRESH_PERMISSION_SCOPE_MISSING");self.assertIn("HOLD_REQUESTED_ONLY",ev);self.assertEqual(ev.count("read"),FRESH_PERMISSION_READ_ATTEMPTS)
  result,ev=trial([requested]*FRESH_PERMISSION_READ_ATTEMPTS,elapsed=8);self.assertEqual(result,"PERMISSION_READ_UNAVAILABLE");self.assertLess(ev.count("read"),FRESH_PERMISSION_READ_ATTEMPTS)
  result,ev=trial([denied],identity_delay=FRESH_PERMISSION_DEADLINE/2+1);self.assertEqual(result,"FRESH_PERMISSION_TIMEOUT");self.assertNotIn("EXPLICIT_FIRST",ev)
  for raw,reason,category in (("","FRESH_PERMISSION_SCOPE_MISSING","HOLD_EMPTY"),("Packages:\n  Package ["+PACKAGE+"] (abc012):","FRESH_PERMISSION_SCOPE_MISSING","HOLD_PACKAGE_NO_STATE"),(scoped([both[0]]),"PERMISSION_NOTIFY_MISSING","HOLD_PARTIAL"),("unrecognized package receipt","FRESH_PERMISSION_SCOPE_MISSING","HOLD_NO_STATE"),(Hold("COMMAND_HOLD"),"PERMISSION_READ_UNAVAILABLE","HOLD_READ_UNAVAILABLE")):
   result,ev=trial([raw]*FRESH_PERMISSION_READ_ATTEMPTS);self.assertEqual(result,reason);self.assertIn(category,ev)
  result,ev=trial([denied],path_value=path+"other");self.assertEqual(result,"FRESH_PACKAGE_CHANGED");self.assertNotIn("read",ev)
  bad_cases=[
   (scoped([RECORD+": granted=true"]),"PERMISSION_RECORD_UNEXPECTED_GRANTED"),
   (scoped(both+[NOTIFY+": granted=true"]),"FRESH_PERMISSION_DUPLICATE"),
   (scoped(both+[NOTIFY+": granted=false"]),"FRESH_PERMISSION_DUPLICATE"),
   (scoped([RECORD+": granted=unknown"]),"PERMISSION_RECORD_INVALID"),
   (scoped([RECORD+" granted=false"]),"PERMISSION_RECORD_INVALID"),
   (scoped(both,pkg="com.example.foreign"),"FRESH_PERMISSION_PACKAGE_SCOPE"),
   (denied+"\n  Package [com.example.foreign] (abcd):","FRESH_PERMISSION_PACKAGE_SCOPE"),
   (denied+"\n  Package ["+PACKAGE+"] (abcd):","FRESH_PERMISSION_PACKAGE_SCOPE"),
   ("Hidden system packages:\n"+denied.split("\n",1)[1],"FRESH_PERMISSION_PACKAGE_SCOPE"),
   (scoped(both,user=10),"FRESH_PERMISSION_USER_SCOPE"),
   ("User 10: installed=true","FRESH_PERMISSION_USER_SCOPE"),
   ("User 0: installed=true","FRESH_PERMISSION_PACKAGE_SCOPE"),
   ("runtime permissions:","FRESH_PERMISSION_PACKAGE_SCOPE"),
   (denied+"\n    User 10: installed=true","FRESH_PERMISSION_USER_SCOPE"),
   (scoped(both,installed="false"),"FRESH_PERMISSION_USER_SCOPE"),
   (denied+"\n    install permissions:\n      "+RECORD+": granted=false","FRESH_PERMISSION_RUNTIME_SCOPE"),
   (denied.replace("runtime permissions:","install permissions:"),"FRESH_PERMISSION_RUNTIME_SCOPE"),
   (denied+"\n      runtime permissions:","FRESH_PERMISSION_RUNTIME_SCOPE"),
   (RECORD+": granted=false\n"+NOTIFY+": granted=false","FRESH_PERMISSION_PACKAGE_SCOPE")]
  for raw,reason in bad_cases:
   result,ev=trial([raw,denied]);self.assertEqual(result,reason,raw);self.assertEqual(ev.count("read"),1)
 def test_fresh_direct_permission_is_exact_user0_and_two_denials_per_permission(self):
  import hashlib,subprocess
  from product_capture_smoke import query_fresh_permission_evidence
  raw=b"neutral synthetic apk bytes";digest=hashlib.sha256(raw).hexdigest()
  class FakeApk:
   def read_bytes(self):return raw
   def __str__(self):return "/synthetic.apk"
  path="/data/app/~~a/"+PACKAGE+"-b/base.apk"
  manifest=("package: "+PACKAGE+"\nuses-permission: name='"+RECORD+"'\nuses-permission: name='"+NOTIFY+"'\n").encode()
  def execute(mode):
   calls=[];events=[];queries=[];snapshots=[]
   def runner(args,**kw):
    calls.append(args);self.assertTrue(kw["check"]);self.assertGreater(kw["timeout"],0)
    if args[:3]==["aapt","dump","permissions"]:
     out=manifest if mode!="manifest_missing" else manifest.replace(NOTIFY.encode(),b"other")
    else:
     self.assertEqual(args[:3],["adb","-s","emulator-5554"]);cmd=args[3:]
     if cmd==["features"]:out=b"shell_v2\ncmd\n" if mode!="feature_missing" else b"cmd\n"
     else:
      self.assertEqual(cmd[:2],["shell","-T"]);cmd=cmd[2:]
      if cmd==["am","get-current-user"]:out=b"0\n" if mode!="other_current_user" else b"10\n"
      elif cmd==["pm","list","users"]:out=b"Users:\n  UserInfo{0:Owner:13} running\n" if mode!="extra_user" else b"Users:\n  UserInfo{0:Owner:13} running\n  UserInfo{10:Other:13}\n"
      elif cmd==["pm","path","--user","0",PACKAGE]:
       out=("package:"+path+"\n").encode() if mode!="foreign_package" else b"package:/data/app/foreign-x/base.apk\n"
      elif cmd==["sha256sum",path]:
       out=(digest+"  "+path+"\n").encode() if mode!="wrong_hash" and not(mode=="late_hash" and len(queries)>=2) else ("b"*64+"  "+path+"\n").encode()
      elif cmd==["dumpsys","package",PACKAGE]:
       snapshots.append(1)
       if mode=="snapshot_granted" or (mode=="late_snapshot_granted" and len(snapshots)>1):out=(RECORD+": granted=true\n").encode()
       elif mode=="snapshot_other_user":out=b"User 10: installed=true\n"
       elif mode=="snapshot_conflict":out=(RECORD+": granted=false\n"+RECORD+": granted=true\n").encode()
       elif mode=="snapshot_error":out=b"Error: denied\n"
       else:out=b"Packages:\n"
      elif cmd[:3]==["dumpsys","package","check-permission"]:
       self.assertEqual(cmd[4:],[PACKAGE,"0"]);self.assertIn(cmd[3],{RECORD,NOTIFY});queries.append(cmd[3])
       if mode=="query_failure":raise subprocess.CalledProcessError(1,args)
       if mode=="query_stderr":return subprocess.CompletedProcess(args,0,b"-1\n",b"error")
       out=b"0\n" if mode=="granted" or (mode=="late_granted" and len(queries)==4) else b"Unknown\n" if mode=="unknown" else b"-1\n"
      else:self.fail(str(cmd))
    return subprocess.CompletedProcess(args,0,out,b"")
   try:result=query_fresh_permission_evidence("emulator-5554",FakeApk(),"aapt",digest,events.append,runner,lambda:0)
   except Hold as e:result=str(e)
   return result,events,queries,calls
  result,events,queries,calls=execute("ok");self.assertEqual(result,{RECORD:False,NOTIFY:False});self.assertEqual(events,["EXPLICIT_CHECK_PERMISSION"]);self.assertEqual(queries,[RECORD,NOTIFY,RECORD,NOTIFY])
  self.assertEqual(sum(c[:3]==["aapt","dump","permissions"] for c in calls),3)
  for scenario in ("manifest_missing","feature_missing","other_current_user","extra_user","foreign_package","wrong_hash","late_hash","snapshot_granted","late_snapshot_granted","snapshot_other_user","snapshot_conflict","snapshot_error","query_failure","query_stderr","granted","late_granted","unknown"):
   result,events,queries,calls=execute(scenario);self.assertIsInstance(result,str,scenario);self.assertFalse(events,scenario)
   self.assertNotIn("grant",sum(calls,[]));self.assertNotIn("install",sum(calls,[]))
 def test_documented_preparing_state_only_and_terminal_diagnostics(self):
  from product_capture_smoke import capture_ui_evidence,startup_journal_evidence,wait_preparing_ui,wait_recording_journal,wait_finished_notification
  def ui(text,pkg=PACKAGE):
   root=ET.Element("root");ET.SubElement(root,"node",{"package":pkg,"class":"android.widget.TextView","text":text});return root
  line="Microphone status unconfirmed · Pause available"
  starting=capture_ui_evidence(ui(line+"\nSTARTING • "+TITLE+" • 0 saved items"))
  self.assertEqual(starting,("UNCONFIRMED","NONE",True,"UNAVAILABLE"))
  active=capture_ui_evidence(ui("Microphone recording\nRECORDING • "+TITLE+" • 0 saved items"))
  self.assertEqual(active,("RECORDING","NONE",False,"UNAVAILABLE"))
  self.assertEqual(capture_ui_evidence(ui(line+"\nSTARTING • "+TITLE+" • 0 saved items\nRecorder input interrupted. Local evidence will be retained for review.")),("UNCONFIRMED","INPUT_INTERRUPTED",False,"UNAVAILABLE"))
  self.assertEqual(capture_ui_evidence(ui("Interrupted · review local evidence\nINTERRUPTED • "+TITLE+" • 0 saved items"))[0],"INTERRUPTED")
  self.assertEqual(capture_ui_evidence(ui("Capture status unavailable\nMeeting data unavailable."))[0],"UNAVAILABLE")
  self.assertEqual(capture_ui_evidence(ui(line+"\nSTARTING • "+TITLE+" • 0 saved items","other.app"))[0],"UNKNOWN")
  mid=ident(98);seg=ident(99)
  j={"meeting_id":mid,"title":TITLE,"state":"starting","items":[],"consent":True,"automatic_upload":False,"endpoint":"","token_key":"","open_segment":{"id":seg,"filename":seg+".m4a","captured_at":"fixture"}}
  self.assertEqual(startup_journal_evidence(mid,manifest(j)),"STARTING_OPEN")
  self.assertEqual(startup_journal_evidence(mid,manifest(dict(j,state="recording"))),"RECORDING_OPEN")
  self.assertEqual(startup_journal_evidence(mid,manifest(dict(j,state="interrupted"))),"INTERRUPTED_OPEN")
  no_seg=dict(j,state="interrupted");no_seg.pop("open_segment")
  self.assertEqual(startup_journal_evidence(mid,manifest(no_seg)),"INTERRUPTED_NO_SEGMENT")
  self.assertEqual(startup_journal_evidence(mid,manifest(dict(j,state="interrupted",open_segment={"id":seg,"filename":"../other"}))),"INVALID")
  for bad in (dict(j,automatic_upload=True),dict(j,title="foreign"),dict(j,consent=False),dict(j,open_segment={"id":seg,"filename":"../other"})):
   self.assertEqual(startup_journal_evidence(mid,manifest(bad)),"INVALID")
  wait_preparing_ui(starting,lambda:active,lambda:"STARTING_OPEN",lambda:True,clock=lambda:0,sleep=lambda _:None)
  for state in (("UNCONFIRMED","INPUT_INTERRUPTED",False,"UNAVAILABLE"),("UNAVAILABLE","NONE",False,"UNAVAILABLE"),("INTERRUPTED","NONE",False,"UNAVAILABLE"),("UNKNOWN","UNKNOWN",False,"UNAVAILABLE")):
   with self.assertRaises(Hold):wait_preparing_ui(state,lambda:active,lambda:"STARTING_OPEN",lambda:True,clock=lambda:0,sleep=lambda _:None)
  for journal in ("UNAVAILABLE","INVALID","INTERRUPTED_OPEN","INTERRUPTED_NO_SEGMENT","RECORDING_OPEN","STARTING_NO_SEGMENT"):
   with self.assertRaisesRegex(Hold,"UI_UNCONFIRMED_JOURNAL"):wait_preparing_ui(starting,lambda:active,lambda:journal,lambda:True,clock=lambda:0,sleep=lambda _:None)
  for notice in (False,None):
   with self.assertRaisesRegex(Hold,"UI_UNCONFIRMED_NOTIFICATION"):wait_preparing_ui(starting,lambda:active,lambda:"STARTING_OPEN",lambda:notice,clock=lambda:0,sleep=lambda _:None)
  with self.assertRaisesRegex(Hold,"UI_UNCONFIRMED_TIMEOUT"):wait_preparing_ui(starting,lambda:starting,lambda:"STARTING_OPEN",lambda:True,clock=lambda:0,sleep=lambda _:None)
  times=iter((0,0,0,0,11))
  with self.assertRaisesRegex(Hold,"UI_UNCONFIRMED_TIMEOUT"):wait_preparing_ui(starting,lambda:active,lambda:"STARTING_OPEN",lambda:True,clock=lambda:next(times),sleep=lambda _:None)
  states=iter(("STARTING_OPEN","RECORDING_OPEN"))
  wait_recording_journal(lambda:next(states),clock=lambda:0,sleep=lambda _:None)
  with self.assertRaises(Hold):wait_recording_journal(lambda:"INTERRUPTED",clock=lambda:0,sleep=lambda _:None)
  notices=iter((True,False));wait_finished_notification(lambda:True,lambda:False,lambda:next(notices),clock=lambda:0,sleep=lambda _:None)
  for op,notice in ((True,False),(None,False),(False,None),(False,True)):
   with self.assertRaises(Hold):wait_finished_notification(lambda:True,lambda:op,lambda:notice,clock=lambda:0,sleep=lambda _:None)
 def test_finite_native_failure_diagnostic_only(self):
  from product_capture_smoke import capture_ui_evidence,CAPTURE_DIAGNOSTIC_CODES,wait_preparing_ui
  line="Interrupted · review local evidence\nINTERRUPTED • "+TITLE+" • 0 saved items\nCapture interrupted. Review the retained local files; no automatic upload."
  def ui(value,pkg=PACKAGE):
   root=ET.Element("root");ET.SubElement(root,"node",{"package":pkg,"class":"android.widget.TextView","text":value});return root
  self.assertEqual(capture_ui_evidence(ui(line)),("INTERRUPTED","INTERRUPTED",False,"UNAVAILABLE"))
  for code in CAPTURE_DIAGNOSTIC_CODES:
   self.assertEqual(capture_ui_evidence(ui(line+"\nCapture diagnostic: "+code)),("INTERRUPTED","INTERRUPTED",False,code))
  for raw in ("private filename","NATIVE_START_FAILED extra","OWN_INPUT_SILENCED/secret","NONE"):
   result=capture_ui_evidence(ui(line+"\nCapture diagnostic: "+raw))
   self.assertEqual(result[3],"UNKNOWN");self.assertNotIn(raw,result)
  self.assertEqual(capture_ui_evidence(ui(line+"\nCapture diagnostic: NATIVE_ERROR\nCapture diagnostic: NOTICE_LOST"))[3],"AMBIGUOUS")
  self.assertEqual(capture_ui_evidence(ui(line+"\nCapture diagnostic: NATIVE_ERROR","foreign.app"))[3],"UNAVAILABLE")
  starting="Microphone status unconfirmed · Pause available\nSTARTING • "+TITLE+" • 0 saved items"
  for suffix in ("NATIVE_ERROR","/private/path"):
   evidence=capture_ui_evidence(ui(starting+"\nCapture diagnostic: "+suffix))
   self.assertFalse(evidence[2])
   with self.assertRaises(Hold):wait_preparing_ui(evidence,lambda:("RECORDING","NONE",False,"UNAVAILABLE"),lambda:"STARTING_OPEN",lambda:True,clock=lambda:0,sleep=lambda _:None)
 def test_all_accepted_capture_statuses_reject_any_failure_diagnostic(self):
  from product_capture_smoke import capture_ui_evidence,accepted_capture_ui
  from pathlib import Path
  for label,kind,detail in [("Microphone recording","RECORDING","RECORDING • "+TITLE+" • 0 saved items"),("Paused · microphone off","PAUSED","PAUSED • "+TITLE+" • 1 saved items"),("Microphone not observed","NOT_OBSERVED","Ready")]:
   def ui(value,pkg=PACKAGE):
    root=ET.Element("root");ET.SubElement(root,"node",{"package":pkg,"class":"android.widget.TextView","text":value});return root
   clean=label+"\n"+detail
   self.assertTrue(accepted_capture_ui(capture_ui_evidence(ui(clean)),label))
   for suffix in ("\nCapture diagnostic: NATIVE_ERROR","\nCapture diagnostic: unknown/path","\nCapture diagnostic:NATIVE_ERROR","\nCapture diagnostic: NATIVE_ERROR\nCapture diagnostic: NOTICE_LOST","\nCapture interrupted. Review the retained local files; no automatic upload."):
    with self.assertRaisesRegex(Hold,"UI_"+kind+"_FAILURE"):accepted_capture_ui(capture_ui_evidence(ui(clean+suffix)),label)
   self.assertFalse(accepted_capture_ui(capture_ui_evidence(ui(clean,"other.app")),label))
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  self.assertIn("try:return accepted_capture_ui(evidence,label)",source)
  self.assertNotIn("return status(tree,label)",source)
 def test_friendly_idle_requires_exact_single_clean_line(self):
  from product_capture_smoke import capture_ui_evidence,accepted_capture_ui
  def ui(value,pkg=PACKAGE):
   root=ET.Element("root");ET.SubElement(root,"node",{"package":pkg,"class":"android.widget.TextView","text":value});return root
  ready="Ready · no meeting recording"
  self.assertTrue(accepted_capture_ui(capture_ui_evidence(ui(ready)),"Microphone not observed"))
  self.assertFalse(accepted_capture_ui(capture_ui_evidence(ui(ready,"other.app")),"Microphone not observed"))
  for suffix in ("\nunexpected","\nCapture diagnostic: NATIVE_ERROR","\nCapture diagnostic: broken"):
   with self.assertRaises(Hold):accepted_capture_ui(capture_ui_evidence(ui(ready+suffix)),"Microphone not observed")
 def test_note_ime_owned_focus_and_exact_readback(self):
  from product_capture_smoke import note_ime_evidence,note_ime_details,note_window_evidence,note_own_window,wait_note_own_focus
  name="com.android.inputmethod.latin";cls=name+".LatinIME"
  stock=" mShowRequested=true mShowExplicitlyRequested=true mShowForced=false mInputShown=true"
  receipt=("Current Input Method Manager state:\n mCurMethodId="+name+"/.LatinIME\n"+stock+"\n"
   "Input method service state for "+cls+"@abc:\n"
   " mInputStarted=true mInputViewStarted=true mCandidatesViewStarted=false\n"
   " mInputEditorInfo:\n  inputType=0x1 imeOptions=0x0 privateImeOptions=null\n"
   "  hintText=Quick note label=null\n  packageName="+PACKAGE+" autofillId=1 fieldId=-1 fieldName=null\n"
   " mIsInputViewShown=true mStatusIcon=0\n")
  self.assertEqual(note_ime_details(receipt),("OWN_SHOWN",name,"EDITOR_OWN"))
  self.assertEqual(note_ime_evidence(receipt),("OWN_SHOWN",name))
  self.assertEqual(note_ime_evidence(stock.replace("mInputShown=true","mInputShown=false")),("HIDDEN",None))
  self.assertEqual(note_ime_evidence("mInputShown=false"),("HIDDEN",None))
  for bad in (receipt.replace(PACKAGE,"foreign.app"),receipt.replace(name,"third.party.ime"),
   receipt.replace("mInputEditorInfo:","mHistoricalEditor:"),receipt+"mInputShown=false\n",
   receipt.replace("packageName="+PACKAGE,"packageName="+PACKAGE+".other"),
   receipt.replace("Quick note","Meeting title (optional)"),receipt.replace("mInputViewStarted=true","mInputViewStarted=false"),
   receipt.replace("mIsInputViewShown=true","mIsInputViewShown=false"),receipt.replace(cls+"@abc","other.Service@abc"),
   receipt.replace("  packageName="+PACKAGE,"  packageName=other.app\n  packageName="+PACKAGE),
   receipt.replace("Input method service state for","Historical service state for")):
   self.assertEqual(note_ime_evidence(bad),("UNKNOWN",None))
  # The separate settings runner supplies its exact selected field. No
  # other hint or cross-field current EditorInfo can satisfy this gate.
  settings_fields=("Add agent display name","HTTPS server origin (optional)","Writer token (never displayed or sent except to this server)")
  for label in settings_fields:
   exact=receipt.replace("hintText=Quick note","hintText="+label)
   self.assertEqual(note_ime_evidence(exact,label),("OWN_SHOWN",name))
   self.assertEqual(note_ime_details(exact,label),("OWN_SHOWN",name,"EDITOR_OWN"))
   self.assertEqual(note_ime_evidence(exact),("UNKNOWN",None))
   self.assertEqual(note_ime_evidence(receipt,label),("UNKNOWN",None))
   for other in settings_fields:
    if other!=label:self.assertEqual(note_ime_evidence(exact,other),("UNKNOWN",None))
  self.assertEqual(note_ime_evidence(receipt.replace("Quick note","Unknown editor"),"Unknown editor"),("UNKNOWN",None))
  self.assertEqual(note_ime_evidence("mInputShown=false","Unknown editor"),("UNKNOWN",None))
  app="mFocusedApp=ActivityRecord{def u0 "+PACKAGE+"/.MainActivity t15}"
  own="mCurrentFocus=Window{abc u0 "+PACKAGE+"/.MainActivity}\n"+app
  ime="mCurrentFocus=Window{abc u0 InputMethod}\n"+app
  foreign="mCurrentFocus=Window{abc u0 other.app/.Activity}\n"+app
  unknown="mCurrentFocus=null\n"+app
  self.assertEqual(note_window_evidence(own),("OWN","OWN"));self.assertTrue(note_own_window(own))
  self.assertEqual(note_window_evidence(ime),("IME_WINDOW","OWN"))
  self.assertEqual(note_window_evidence(ime.replace("InputMethod",name+"/.LatinIME")),("IME_COMPONENT","OWN"))
  self.assertEqual(note_window_evidence(foreign),("FOREIGN","OWN"))
  self.assertEqual(note_window_evidence(unknown),("NONE","OWN"))
  for bad in (own.replace(" u0 "," u10 "),own+"\nmCurrentFocus=null",own.replace(app,"mFocusedApp=null"),
   own.replace(app,app.replace(PACKAGE,"other.app")),own.replace(".MainActivity",".OtherActivity")):
   self.assertFalse(note_own_window(bad))
  tree=ET.Element("root");node=ET.SubElement(tree,"node",{"package":PACKAGE,"class":"android.widget.EditText","content-desc":"Quick note","text":NOTE,"visible-to-user":"true","enabled":"true","clickable":"true","focusable":"true","focused":"true","bounds":"[0,100][600,220]"})
  sequence=iter((unknown,foreign,ime,own,own));reads=[]
  wait_note_own_focus(lambda:next(sequence),lambda:note_ime_details(receipt),lambda:reads.append("own") or tree,NOTE,"AFTER_TEXT",clock=lambda:0,sleep=lambda _:None)
  self.assertEqual(reads,["own"])
  for window in (foreign,unknown,ime,own.replace(app,"mFocusedApp=null")):
   diagnostics=[]
   with self.assertRaisesRegex(Hold,"NOTE_AFTER_TEXT_FOCUS_TIMEOUT"):
    wait_note_own_focus(lambda:window,lambda:note_ime_details(receipt),lambda:self.fail("foreign focused hierarchy"),NOTE,"AFTER_TEXT",clock=lambda:0,sleep=lambda _:None,diagnose=lambda *v:diagnostics.append(v))
   self.assertEqual(diagnostics,[(*note_window_evidence(window),"EDITOR_OWN")])
  # Changing focus while reading the app hierarchy must not qualify.
  seq=iter((own,foreign,own,own));reads=[]
  wait_note_own_focus(lambda:next(seq),lambda:note_ime_details(receipt),lambda:reads.append("own") or tree,NOTE,"AFTER_TEXT",clock=lambda:0,sleep=lambda _:None)
  self.assertEqual(reads,["own","own"])
  node.set("focused","false")
  wait_note_own_focus(lambda:own,lambda:("HIDDEN",None,"NOT_SHOWN"),lambda:tree,NOTE,"AFTER_IME_DISMISS",focused=False,clock=lambda:0,sleep=lambda _:None)
  with self.assertRaisesRegex(Hold,"EDITABLE_FOCUS_NOTE"):
   wait_note_own_focus(lambda:own,lambda:("HIDDEN",None,"NOT_SHOWN"),lambda:tree,NOTE,"AFTER_TEXT",clock=lambda:0,sleep=lambda _:None)
  node.set("text","other")
  with self.assertRaisesRegex(Hold,"NOTE_AFTER_IME_DISMISS_VALUE"):
   wait_note_own_focus(lambda:own,lambda:("HIDDEN",None,"NOT_SHOWN"),lambda:tree,NOTE,"AFTER_IME_DISMISS",focused=False,clock=lambda:0,sleep=lambda _:None)
  times=iter((0,0,13))
  with self.assertRaisesRegex(Hold,"NOTE_AFTER_TEXT_FOCUS_TIMEOUT"):
   wait_note_own_focus(lambda:foreign,lambda:("UNKNOWN",None,"UNKNOWN"),lambda:self.fail("foreign focused hierarchy"),NOTE,"AFTER_TEXT",clock=lambda:next(times,13),sleep=lambda _:None)
 def test_note_touch_requires_full_owned_scroll_viewport(self):
  from product_capture_smoke import note_action_geometry,touch_note_field,note_window_evidence
  own="mCurrentFocus=Window{abc u0 "+PACKAGE+"/.MainActivity}\nmFocusedApp=ActivityRecord{def u0 "+PACKAGE+"/.MainActivity t15}"
  launcher=own.replace(PACKAGE+"/.MainActivity","com.android.launcher3/.Launcher")
  systemui=own.replace(PACKAGE+"/.MainActivity","com.android.systemui/.SystemUI")
  controller=own.replace(PACKAGE+"/.MainActivity","com.android.permissioncontroller/.permission.ui.GrantPermissionsActivity")
  ime=own.replace(PACKAGE+"/.MainActivity","com.android.inputmethod.latin/.LatinIME")
  self.assertEqual(note_window_evidence(launcher),("LAUNCHER","LAUNCHER"))
  self.assertEqual(note_window_evidence(systemui),("SYSTEM_UI","SYSTEM_UI"))
  self.assertEqual(note_window_evidence(controller),("CONTROLLER","CONTROLLER"))
  self.assertEqual(note_window_evidence(ime),("IME_COMPONENT","IME_COMPONENT"))
  def tree(bounds,parent=True,scroll_bounds="[0,80][720,1160]",duplicate=False):
   t=ET.Element("root")
   r=ET.SubElement(t,"node",{"package":PACKAGE,"class":"android.widget.ScrollView","scrollable":"true","visible-to-user":"true","bounds":scroll_bounds})
   if duplicate:ET.SubElement(t,"node",r.attrib)
   ET.SubElement(r if parent else t,"node",{"package":PACKAGE,"class":"android.widget.EditText","content-desc":"Quick note","text":"Quick note","visible-to-user":"true","enabled":"true","clickable":"true","focusable":"true","bounds":bounds})
   return t
  full=tree("[20,600][700,720]")
  self.assertEqual(note_action_geometry(full),((20,600,700,720),(0,80,720,1160)))
  for bad in (tree("[20,1080][700,1160]"),tree("[20,1080][700,1190]"),tree("[20,1060][700,1160]"),
   tree("[20,80][700,184]"),tree("[20,600][700,720]",parent=False),tree("[20,600][700,720]",duplicate=True),
   tree("[20,600][700,720]",scroll_bounds="[0,80][720,600]")):
   self.assertIsNone(note_action_geometry(bad))
  clipped=tree("[20,1100][700,1160]")
  # Two own snapshots before a bounded viewport swipe, then two fresh
  # matching full field snapshots before the sole touch.
  seq=iter((clipped,clipped,full,full));acts=[]
  touch_note_field(lambda:next(seq),lambda:own,lambda *v:acts.append(("swipe",v)),lambda *v:acts.append(("tap",v)),clock=lambda:0,sleep=lambda _:None)
  self.assertEqual(acts,[("swipe",(360,350,890)),("tap",(360,660))])
  acts=[];seq=iter((full,tree("[20,640][700,760]"),full,full))
  touch_note_field(lambda:next(seq),lambda:own,lambda *v:acts.append(("swipe",v)),lambda *v:acts.append(("tap",v)),clock=lambda:0,sleep=lambda _:None)
  self.assertEqual(acts,[("tap",(360,660))])
  for foreign_at in (0,1,2,3,4):
   calls=[];diagnostics=[];windows=iter([own]*foreign_at+[launcher])
   with self.assertRaisesRegex(Hold,"NOTE_FIELD_TAP_FOCUS"):
    touch_note_field(lambda:full,lambda:next(windows),lambda *v:calls.append(v),lambda *v:calls.append(v),clock=lambda:0,sleep=lambda _:None,diagnose=lambda *v:diagnostics.append(v))
   self.assertEqual(calls,[]);self.assertEqual(diagnostics,[("LAUNCHER","LAUNCHER","NOT_INSPECTED")])
  calls=[]
  with self.assertRaisesRegex(Hold,"NOTE_FIELD_TARGET_48DP"):
   touch_note_field(lambda:clipped,lambda:own,lambda *v:calls.append(("swipe",v)),lambda *v:calls.append(("tap",v)),clock=lambda:0,sleep=lambda _:None)
  self.assertTrue(calls);self.assertTrue(all(c[0]=="swipe" for c in calls))
 def test_full_active_note_journal_exact_order(self):
  from product_capture_smoke import live_note_evidence,wait_live_note
  mid=ident(98);seg=ident(99)
  j={"meeting_id":mid,"title":TITLE,"state":"recording","items":[],"consent":True,"automatic_upload":False,"endpoint":"","token_key":"","open_segment":{"id":seg,"filename":seg+".m4a"}}
  self.assertEqual(live_note_evidence(mid,manifest(j),1),"WAIT")
  one=dict(j,items=[note(1,"note",NOTE)])
  two=dict(j,items=[note(1,"note",NOTE),note(2,"highlight","Important moment")])
  self.assertEqual(live_note_evidence(mid,manifest(one),1),"READY")
  self.assertEqual(live_note_evidence(mid,manifest(one),2),"WAIT")
  self.assertEqual(live_note_evidence(mid,manifest(two),2),"READY")
  for changed in (dict(j,items=[note(1,"highlight","Important moment")]),dict(j,items=[note(1,"note","wrong")]),dict(j,items=[note(1,"note",NOTE),note(1,"highlight","Important moment")]),dict(two,automatic_upload=True),dict(two,state="paused")):
   self.assertEqual(live_note_evidence(mid,manifest(changed),2),"INVALID")
  seq=iter(("WAIT","READY"));wait_live_note(lambda:next(seq),clock=lambda:0,sleep=lambda _:None)
  for value in ("INVALID","WAIT"):
   with self.assertRaises(Hold):wait_live_note(lambda:value,clock=lambda:0,sleep=lambda _:None)
 def test_appops_and_notification(self):
  self.assertIs(appops("RECORD_AUDIO: allow; time=+1s ago; running"),True)
  self.assertIs(appops("RECORD_AUDIO: allow; duration=+10s"),False)
  self.assertIsNone(appops("No operations."))
  self.assertIsNone(appops("RECORD_AUDIO: deny"))
  self.assertTrue(notification_present("0|"+PACKAGE+"|50|null|10002"))
  self.assertFalse(notification_present("0|android|3|null|1000"))
  self.assertFalse(notification_present(""))
  with self.assertRaises(Hold):notification_present("0|"+PACKAGE+"|51|null|10002")
 def test_offline_affirmative_loopback(self):
  links="1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 state UNKNOWN\n2: eth0: <BROADCAST,MULTICAST> mtu 1500 state DOWN"
  a4="1: lo inet 127.0.0.1/8 scope host lo";a6="1: lo inet6 ::1/128 scope host"
  r4="local 127.0.0.1 dev lo";r6="local ::1 dev lo\nunreachable default"
  verify_offline(links,a4,a6,r4,r6)
  # Realistic padded iproute2 -o columns and escaped multiline lifetime suffix,
  # distinct link index/name/family remain required.
  padded="1: lo    inet 127.0.0.1/8 scope host lo\\       valid_lft forever preferred_lft forever"
  padded6="1: lo    inet6 ::1/128 scope host\\       valid_lft forever preferred_lft forever"
  verify_offline(links,padded,padded6,r4,r6)
  verify_offline(links,padded,padded6.replace("scope host","scope host nodad permanent noprefixroute proto kernel_lo"),r4,r6)
  verify_offline(links,padded.replace(" scope host"," brd 127.255.255.255 scope host"),padded6,r4,r6)
  verify_offline(links,padded.replace("valid_lft forever preferred_lft forever","valid_lft 600sec preferred_lft 300sec"),padded6,r4,r6)
  verify_offline(links,padded,padded6.replace("lo    inet6","lo\t  inet6"),r4,r6)
  verify_offline(links.replace("1: lo:","1:   lo:"),padded,padded6,r4,r6)
  for bad4,bad6 in [
      (padded.replace("1: lo","2: lo"),padded6),
      (padded.replace("lo    inet","lo@eth0    inet"),padded6),
      (padded.replace("lo    inet","eth0    inet"),padded6),
      (padded.replace("127.0.0.1/8","10.0.2.15/24"),padded6),
      (padded+" peer 10.0.2.2",padded6),
      (padded+" peer 127.0.0.2",padded6),
      (padded+" anycast 127.0.0.2",padded6),
      (padded.replace("/8",""),padded6),
      (padded,padded6+" brd ::1"),
      (padded+" inet 10.0.2.2/24",padded6),
      (padded,padded6.replace("inet6","inet")),
      (padded,padded6.replace("scope host","scope global")),
      (padded.replace("scope host","scope link"),padded6),
      (padded+" unknown",padded6),
      (padded,padded6.replace("scope host","scope host proto kernel_ra")),
      (padded,padded6.replace("scope host","scope host noprefixroute noprefixroute")),
      (padded,padded6.replace("scope host","scope host dynamic")),
      (padded.replace("scope host lo","scope host lo:alias"),padded6),
      (padded.replace("scope host lo","scope host lo eth0"),padded6),
      (padded.replace("scope host lo","scope host lo scope host"),padded6),
      (padded.replace("valid_lft forever","valid_lft garbage"),padded6),
      (padded.replace(" preferred_lft forever",""),padded6),
      (padded.replace("valid_lft forever preferred_lft forever","valid_lft 10sec preferred_lft 20sec"),padded6),
      (padded.replace("valid_lft forever","valid_lft 10"),padded6),
      (padded.replace("valid_lft forever","valid_lft 10sec"),padded6),
      (padded+" valid_lft forever preferred_lft forever",padded6),
      (padded.replace(" scope host"," brd 127.0.0.1/8 scope host"),padded6),
      (padded.replace(" scope host"," brd 10.0.2.2 scope host"),padded6),
      (padded,padded6.replace(" scope host"," brd ::1 scope host")),
      (padded,""),
      ("unrecognized",padded6)]:
   with self.assertRaises(Hold):verify_offline(links,bad4,bad6,r4,r6)
  with self.assertRaises(Hold):verify_offline(links.replace("2: eth0:","1: eth0:"),padded,padded6,r4,r6)
  with self.assertRaises(Hold):verify_offline(links.replace("lo:","lo@eth0:"),padded,padded6,r4,r6)

  for args in [(links.replace("state DOWN","state UP"),a4,a6,r4,r6),(links,a4+"\n2: eth0 inet 10.0.2.15/24",a6,r4,r6),(links,a4,a6,r4+"\ndefault via 10.0.2.2 dev eth0",r6),(links,a4,a6,r4,""),(links,a4,a6,r4,r6+"\n2001:db8::/64 dev eth0")]:
   with self.assertRaises(Hold):verify_offline(*args)
 def test_paused_finished_journal(self):
  for state,count in [("paused",1),("finished",2)]:
   j=journal(state);self.assertEqual(len(verify_manifest(manifest(j),ident(98),state,count)),count)
  self.assertFalse(valid_id("../../../other"))
 def test_core_only_manifest_excludes_notes_and_highlights(self):
  for state,count in (("paused",1),("finished",2)):
   j=journal(state)
   with self.assertRaises(Hold):verify_manifest(manifest(j),ident(98),state,count,include_notes=False)
   j["items"]=[i for i in j["items"] if i["kind"] not in {"note","highlight"}]
   self.assertEqual(len(verify_manifest(manifest(j),ident(98),state,count,include_notes=False)),count)
   with self.assertRaises(Hold):verify_manifest(manifest(j),ident(98),state,count)
  from pathlib import Path
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  self.assertIn("CORE_ONLY_NOTE_NOT_EXERCISED",source)
  self.assertIn('if include_notes:\n            stage_begin("NOTE")',source)
  self.assertIn('parser.add_argument("--scope",choices=("core","full"),required=True)',source)
 def test_journal_guards(self):
  for change in [lambda j:j.update({"meeting_id":ident(99)}),lambda j:j.update({"automatic_upload":True}),lambda j:j.update({"open_segment":{}}),lambda j:j.update({"token_key":"invalid"}),lambda j:j.update({"recovery_required":True}),lambda j:j["items"][2].update({"filename":"../other.m4a"}),lambda j:j["items"][2].update({"size_bytes":2**30}),lambda j:j["items"][3].update({"text":"Resume"}),lambda j:j["items"].append(j["items"][0]),lambda j:j["items"].reverse()]:
   j=journal();change(j)
   with self.assertRaises(Hold):verify_manifest(manifest(j),ident(98),"finished",2)
 def test_shared_screen_parser(self):
  def display(state):
   return (f"Display States: size=1\n  Display Id=0\n  Display State={state}\nDisplay Devices: size=1\n  DisplayDeviceInfo{{private id, type INTERNAL, state {state}, committedState {state}, other}}\n"
           f"Display Power State:\n  mScreenState={state}\n  mScreenReady=true\nPhotonic Modulator State:\n  mActualState={state}\n  mPendingState={state}\n  mStateChangeInProgress=false\n")
  self.assertEqual(parse_screen("",display("OFF")),"OFF")
  self.assertEqual(parse_screen("",display("ON")),"ON")
  self.assertEqual(parse_screen("mInteractive=true",display("OFF")),"CONFLICT")
  self.assertNotEqual(parse_screen("",display("OFF").replace("Display Id=0","Display Id=1")),"OFF")
 def test_no_hidden_capture_or_external_routes(self):
  from pathlib import Path
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  for forbidden in ('"startservice"','"start-foreground-service"','"grant"','"Take photo"','"Export local ZIP"','requests.post','urllib.request'):
   self.assertNotIn(forbidden,source)
  self.assertIn('if journey_complete:emit("COMPLETE","HOLD")',source)
  self.assertIn("except Exception:clean=False",source)
  self.assertIn('stage_begin("COMPLETE");journey_complete=True;return 0',source)
 def test_unconsented_requires_explicit_negative_proof(self):
  tree=ET.Element("root")
  for label in ("Everyone agrees to recording and photos","Allow automatic upload for this meeting"):
   ET.SubElement(tree,"node",{"package":PACKAGE,"class":"android.widget.CheckBox","text":label,"checked":"false","enabled":"false"})
  empty="ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)\n"
  verify_unconsented(tree,PACKAGE,{RECORD:False,NOTIFY:False},None,empty,False)
  self.assertFalse(no_service(""));self.assertFalse(no_service("ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  ServiceRecord{private}"))
  for focus,perms,op,services,notice in [
      ("com.android.permissioncontroller",{RECORD:False,NOTIFY:False},None,empty,False),
      (PACKAGE,{RECORD:True,NOTIFY:False},None,empty,False),
      (PACKAGE,{RECORD:False,NOTIFY:False},True,empty,False),
      (PACKAGE,{RECORD:False,NOTIFY:False},None,"",False),
      (PACKAGE,{RECORD:False,NOTIFY:False},None,empty,True)]:
   with self.assertRaises(Hold):verify_unconsented(tree,focus,perms,op,services,notice)
  tree[0].set("checked","true")
  with self.assertRaises(Hold):verify_unconsented(tree,PACKAGE,{RECORD:False,NOTIFY:False},None,empty,False)
 def media_probe(self):
  samples=12*44100;count=(samples+1023)//1024
  frames=[{"nb_samples":1024} for _ in range(count-1)]+[{"nb_samples":samples-(count-1)*1024}]
  return {"streams":[{"codec_name":"aac","codec_type":"audio","channels":1,"sample_rate":"44100","duration":"12.0","duration_ts":samples,"time_base":"1/44100","nb_read_frames":str(count),"nb_read_packets":str(count+1)}],"format":{"format_name":"mov,mp4,m4a","duration":"12.0"},"frames":frames}
 def test_media_contract(self):
  p=self.media_probe()
  self.assertEqual(media_facts(p,12*88200,audio(3),10,14),12000)
  for bad in [0,1,100,12*88200-2048,60*88200]:
   with self.assertRaises(Hold):media_facts(p,bad,audio(3),10,14)
  with self.assertRaises(Hold):media_facts(p,12*88200,audio(3),25,30)
  p["frames"].pop()
  with self.assertRaises(Hold):media_facts(p,12*88200,audio(3),10,14)
  p=self.media_probe();p["streams"][0]["duration_ts"]-=100
  with self.assertRaises(Hold):media_facts(p,12*88200,audio(3),10,14)
  p=self.media_probe();p["streams"].append({"codec_name":"h264"})
  with self.assertRaises(Hold):media_facts(p,12*88200,audio(3),10,14)
 def test_decoder_stderr_is_hold_even_exit_zero(self):
  from pathlib import Path
  import tempfile,subprocess
  with tempfile.TemporaryDirectory() as d:
   target=Path(d)/"out"
   for code,err in [(0,b"decoder tail corrupt"),(1,b"")]:
    def fake(args,**kwargs):return subprocess.CompletedProcess(args,code,b"",err)
    with self.assertRaises(Hold):strict_media_command(["fixture-decoder"],1024,target,fake)
   strict_media_command(["fixture-decoder"],1024,target,lambda args,**kw:subprocess.CompletedProcess(args,0,b"",b""))
 def test_actual_synthetic_tail_truncation(self):
  # Generated synthetic silence is local, disposable, and not a microphone recording.
  import tempfile,subprocess
  from pathlib import Path
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);src=root/"fixture.m4a"
   subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","2","-c:a","aac","-b:a","64000","-movflags","+faststart",str(src)],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
   self.assertEqual(validate_audio(src,audio(3),1,3,root),2000)
   damaged=root/"truncated.m4a";damaged.write_bytes(src.read_bytes()[:-37])
   with self.assertRaises(Hold):validate_audio(damaged,audio(3),1,3,root)
 def test_rootless_boundary_requires_positive_host_and_guest_controls(self):
  host=lambda:True;guest=lambda:"2000";off=lambda:"RADIO_OFF_VERIFIED"
  known=("GUEST_VIRTUAL_ROUTES_RETAINED","GUEST_LOOPBACK_ONLY_HOST_BOUNDARY","GUEST_TOPOLOGY_UNAVAILABLE")
  for radio in ("RADIO_OFF_VERIFIED","RADIO_UNAVAILABLE","RADIO_OTHER"):
   for state in known:
    diag=lambda:state;radios=lambda:radio
    self.assertEqual(verify_capture_boundary(host,guest,radios,diag),(radio,state))
    # Identity and host must pass even with affirmative or unavailable diagnostics.
    for inputs in [(lambda:False,guest),(lambda:None,guest),(host,lambda:"0"),(host,lambda:"null")]:
     with self.assertRaises(Hold):verify_capture_boundary(*inputs,radios,diag)
    for i,stale in enumerate((False,"0")):
     args=[host,guest]
     first=args[i]();sequence=iter((first,stale))
     args[i]=lambda:next(sequence)
     with self.assertRaises(Hold):verify_capture_boundary(*args,radios,diag)
  with self.assertRaises(Hold):verify_capture_boundary(host,guest,off,lambda:"UNKNOWN")
  with self.assertRaises(Hold):verify_capture_boundary(host,guest,lambda:"UNKNOWN",lambda:known[0])
  def should_not_run():self.fail("Diagnostic must not run before mandatory proof")
  with self.assertRaises(Hold):verify_capture_boundary(lambda:False,guest,should_not_run,should_not_run)
  with self.assertRaises(Hold):verify_capture_boundary(host,lambda:"0",should_not_run,should_not_run)
  from product_settings_smoke import observe_guest_topology
  outputs={
   ("ip","-o","link","show"):"1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 state UNKNOWN\n2: eth0: <BROADCAST,UP,LOWER_UP> mtu 1500 state UP",
   ("ip","-o","-4","address","show"):"1: lo inet 127.0.0.1/8 scope host lo\n2: eth0 inet 10.0.2.15/24 scope global eth0",
   ("ip","-o","-6","address","show"):"1: lo inet6 ::1/128 scope host",
   ("ip","-o","-4","route","show","table","all"):"local 127.0.0.1 dev lo\ndefault via 10.0.2.2 dev eth0",
   ("ip","-o","-6","route","show","table","all"):"local ::1 dev lo"}
  self.assertEqual(verify_capture_boundary(host,guest,off,lambda:observe_guest_topology(lambda *a:outputs[a],failure_types=(Hold,))),("RADIO_OFF_VERIFIED","GUEST_VIRTUAL_ROUTES_RETAINED"))
  def denied(*args):raise Hold("COMMAND_HOLD")
  self.assertEqual(verify_capture_boundary(host,guest,off,lambda:observe_guest_topology(denied,failure_types=(Hold,))),("RADIO_OFF_VERIFIED","GUEST_TOPOLOGY_UNAVAILABLE"))
  self.assertEqual(verify_capture_boundary(host,guest,off,lambda:observe_guest_topology(lambda *a:"unknown",failure_types=(Hold,))),("RADIO_OFF_VERIFIED","GUEST_TOPOLOGY_UNAVAILABLE"))
 def test_capture_optional_radio_observation(self):
  from product_settings_smoke import observe_guest_radios
  cases=[(("1","0","0"),"RADIO_OFF_VERIFIED"),(("1","0","null"),"RADIO_UNAVAILABLE"),(("0","0","0"),"RADIO_OTHER"),(("1","1","0"),"RADIO_OTHER"),(("1","0","1"),"RADIO_OTHER"),(("","0","0"),"RADIO_UNAVAILABLE")]
  for values,expected in cases:
   readings=iter(values)
   result=verify_capture_boundary(lambda:True,lambda:"2000",lambda:observe_guest_radios(lambda *args:next(readings),failure_types=(Hold,)),lambda:"GUEST_TOPOLOGY_UNAVAILABLE")
   self.assertEqual(result,(expected,"GUEST_TOPOLOGY_UNAVAILABLE"))
  def denied(*args):raise Hold("COMMAND_HOLD")
  self.assertEqual(observe_guest_radios(denied,failure_types=(Hold,)),"RADIO_UNAVAILABLE")
 def test_actual_avd_ini_media_scope(self):
  fields={"hw.audioInput":"yes","hw.audioOutput":"no","hw.camera.back":"none","hw.camera.front":"none"}
  simple="\n".join(k+"="+v for k,v in fields.items())
  padded="\r\n".join(" \t"+k+" \t= \t"+v+" \t" for k,v in fields.items())
  self.assertIs(verify_avd_media_config(simple),True)
  self.assertIs(verify_avd_media_config("# comment\n"+padded+"\r\nhw.audioInput.extra=no"),True)
  labels=("AUDIO_INPUT","AUDIO_OUTPUT","CAMERA_BACK","CAMERA_FRONT")
  for i,(key,val) in enumerate(fields.items()):
   field=labels[i]
   for modified,reason in [
    (simple.replace(key+"="+val,"# omitted"),"MISSING"),
    (simple+"\n "+key+" = "+val,"DUPLICATE"),
    (simple+"\n"+key+" : "+val,"DUPLICATE"),
    (simple.replace(key+"="+val,key+"="+("no" if val!="no" else "yes")),"VALUE"),
    (simple.replace(key+"="+val,key+"="+val+" # comment"),"FORMAT"),
    (simple.replace(key+"="+val,key+" : "+val),"FORMAT"),
    (simple.replace(key+"="+val,"\u00a0"+key+"="+val),"FORMAT"),
    (simple.replace(key+"="+val,key+"="),"FORMAT")]:
    with self.assertRaisesRegex(Hold,"AVD_MEDIA_SCOPE_"+field+"_"+reason):
     verify_avd_media_config(modified)
  for invalid in (None,simple+"\0",simple+"x"*262144):
   with self.assertRaisesRegex(Hold,"AVD_MEDIA_SCOPE_FORMAT"):verify_avd_media_config(invalid)
  from pathlib import Path
  self.assertIn("verify_avd_media_config(config.decode",Path(__file__).with_name("product_capture_smoke.py").read_text())
 def test_capture_installs_through_shared_exact_package_proof(self):
  from pathlib import Path
  from unittest.mock import patch
  from product_capture_smoke import install_capture_apk
  from product_settings_smoke import InstallHold,INSTALL_CODES
  args=("emulator-5554",Path("/fixture/exact.apk"))
  for receipt in ("INSTALL_KNOWN_RECEIPT","INSTALL_EXACT_BYTES_RECEIPT"):
   with patch("product_settings_smoke.install_exact_ui_apk",return_value=receipt) as shared:
    self.assertEqual(install_capture_apk(*args),receipt)
    shared.assert_called_once_with(*args)
  for code in INSTALL_CODES:
   with patch("product_settings_smoke.install_exact_ui_apk",side_effect=InstallHold(code)):
    with self.assertRaisesRegex(Hold,code):install_capture_apk(*args)
  with patch("product_settings_smoke.install_exact_ui_apk",return_value=None):
   with self.assertRaisesRegex(Hold,"INSTALL_HOLD"):install_capture_apk(*args)
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  self.assertIn("install_capture_apk(a.serial,a.apk);installed=True",source)
  self.assertNotIn('adb("install"',source)
 def test_actual_virtual_audio_entry_preflight(self):
  from pathlib import Path
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  self.assertIn("verify_virtual_audio_environment(os.environ)",source)
  verify_virtual_audio_environment({"QEMU_AUDIO_DRV":"none","PULSE_SERVER":"unix:/nonexistent-meetkit-ci-audio"})
  for env in ({},{"QEMU_AUDIO_DRV":"none"},{"PULSE_SERVER":"unix:/nonexistent-meetkit-ci-audio"},{"QEMU_AUDIO_DRV":"alsa","PULSE_SERVER":"unix:/nonexistent-meetkit-ci-audio"},{"QEMU_AUDIO_DRV":"none","PULSE_SERVER":"unix:/nonexistent-meetmekit-ui-audio"}):
   with self.assertRaisesRegex(Hold,"HOST_AUDIO"):verify_virtual_audio_environment(env)
 def test_actual_host_namespace_contract_is_shared_capture_only(self):
  from pathlib import Path
  from unittest.mock import patch
  from product_capture_smoke import verify_host_process
  from product_settings_smoke import HostBoundaryHold
  source=Path(__file__).with_name("product_capture_smoke.py").read_text()
  self.assertIn("verify_host_emulator(pid,netns,avd,serial,sdk,audio_capture=True)",source)
  self.assertIn("verify_host_process(a.emulator_pid",source)
  args=(42,"fixture","MeetMeKitVirtualCapture","emulator-5554",Path("/fixture/sdk"))
  with patch("product_settings_smoke.verify_host_emulator",return_value=True) as shared:
   self.assertIs(verify_host_process(*args),True)
   shared.assert_called_once_with(*args,audio_capture=True)
  with patch("product_settings_smoke.verify_host_emulator",return_value=None):
   with self.assertRaisesRegex(Hold,"HOST_BOUNDARY_IDENTITY"):verify_host_process(*args)
  for detail in ("IDENTITY","NAMESPACE","PRIVILEGE","EXECUTABLE","ARGV","MEDIA","ENVIRONMENT","ADB_OVERRIDE","HOST_NETWORK"):
   with patch("product_settings_smoke.verify_host_emulator",side_effect=HostBoundaryHold(detail)):
    with self.assertRaisesRegex(Hold,"HOST_BOUNDARY_"+detail):verify_host_process(*args)
if __name__=="__main__":unittest.main()
