package com.inpersonmeetkit.app;
import org.json.*;
import java.time.Instant;
import java.util.*;
import java.nio.file.*;
final class NativeTimelineTest {
 static int checks;
 static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
 interface Task{void run()throws Exception;}
 static void reject(Task t)throws Exception{try{t.run();throw new AssertionError("accepted");}catch(IllegalStateException expected){checks++;}}
 static String u(long n){return String.format("00000000-0000-0000-0000-%012d",n);}
 static final class Mem implements NativeTimeline.Store{
   JSONObject data; int fail; boolean failRead;
   public JSONObject read()throws Exception{if(failRead)throw new IllegalStateException("read_failed");return data==null?null:new JSONObject(data.toString());}
   public void replace(JSONObject o)throws Exception{if(fail==1){fail=0;throw new IllegalStateException("before");}data=new JSONObject(o.toString());if(fail==2||fail==3){if(fail==3)failRead=true;fail=0;throw new IllegalStateException("after");}}
 }
 static final class Clock implements NativeTimeline.Clock{long t=100;String e=u(4);public long elapsedMs(){return t;}public Instant utc(){return Instant.parse("2026-12-29T10:11:12.123456789Z");}public String epoch(){return e;}}
 static JSONObject m(String id,boolean audio)throws Exception{
   JSONObject result=new JSONObject().put("media_id",id).put("mime",audio?"audio/mp4":"image/jpeg").put("size_bytes",3).put("sha256",String.join("",Collections.nCopies(64,"a"))).put("validated",true);
   if(audio)result.put("duration_ms",100);return result;
 }
 static JSONObject receipt(JSONObject event)throws Exception{return new JSONObject().put("meeting_id",event.getString("meeting_id")).put("event_id",event.getString("event_id")).put("revision",event.getInt("sequence")).put("event_digest",NativeTimeline.digest(event));}
 public static void main(String[] args)throws Exception{
   Mem data=new Mem();Clock c=new Clock();NativeTimeline a=new NativeTimeline(data,c,u(1),u(2),u(3));
   int[] spaces={9,10,11,12,13,28,29,30,31,32,0x85,0xa0,0x1680,0x2000,0x2001,0x2002,0x2003,0x2004,0x2005,0x2006,0x2007,0x2008,0x2009,0x200a,0x2028,0x2029,0x202f,0x205f,0x3000};
   JSONArray rejected=new JSONArray();
   for(int cp:spaces){String blank=new String(Character.toChars(cp));rejected.put(blank);reject(()->a.create(blank));check(a.revision()==0);}
   String mixed="\u00a0\u0085\u2007\u001c";rejected.put(mixed);reject(()->a.create(mixed));
   a.create(" בדיקה / café 😃\u00a0");reject(()->a.consent(false));reject(()->a.openSegment(u(5),u(6)));a.consent(true);a.selectLocal();reject(()->a.selectLocal());
   a.openSegment(u(5),u(6));reject(()->a.pause(100,false));reject(()->a.seal(true));
   c.t=125;a.openPhoto(u(7),u(8));c.t=250;a.closeSegment(u(5),m(u(6),true),250,true);a.pause(250,true);
   reject(()->a.resume(true));reject(()->a.seal(true));reject(()->a.cancelPhoto(u(7),false));c.t=270;
   a.savePhoto(u(7),m(u(8),false),125,270);a.note(u(9),"\u00a0 note / line\nשלום\u202f");a.resume(true);
   c.t=300;a.openSegment(u(10),u(11));c.t=310;a.openPhoto(u(12),u(13));c.e=u(14);c.t=5;a.interrupt("process_restart",true);
   reject(()->a.seal(true));reject(()->a.recover(Arrays.asList(u(11)),true));reject(()->a.recover(Arrays.asList(u(11),u(13)),false));
   a.recover(Arrays.asList(u(11),u(13)),true);reject(()->a.openSegment(u(15),u(16)));reject(()->a.resume(false));c.t=10;a.resume(true);
   c.t=20;a.openSegment(u(15),u(16));c.t=130;a.closeSegment(u(15),m(u(16),true),130,true);a.bookmark(u(17),"\u0000"); // Python strip retains NUL; canonical JSON escapes it
   int n=a.revision();data.fail=1;reject(()->a.seal(true));check(n==a.revision());data.fail=2;reject(()->a.seal(true));check(n+1==a.revision()&&"SEALED".equals(a.status()));
   // Isolated copy of pre-seal history: after committed seal and failed
   // readback no projection or cursor may escape, reopen restores durable truth.
   Mem poisonedStore=new Mem();poisonedStore.data=new JSONObject(data.data.toString());poisonedStore.data.getJSONArray("events").remove(n);
   NativeTimeline poisoned=new NativeTimeline(poisonedStore,c,u(1),u(2),u(3));check("CAPTURE_READY".equals(poisoned.status()));
   poisonedStore.fail=3;reject(()->poisoned.seal(true));reject(()->poisoned.status());reject(()->poisoned.revision());reject(()->poisoned.pendingEvents());reject(()->poisoned.seal(true));
   poisonedStore.failRead=false;NativeTimeline recovered=new NativeTimeline(poisonedStore,c,u(1),u(2),u(3));check("SEALED".equals(recovered.status())&&recovered.revision()==n+1);
   reject(()->poisoned.status());
   NativeTimeline reopened=new NativeTimeline(data,c,u(1),u(2),u(3));check(reopened.revision()==a.revision());check("SEALED".equals(reopened.status()));JSONArray all=reopened.pendingEvents();
   JSONObject first=receipt(all.getJSONObject(0)),second=receipt(all.getJSONObject(1));reject(()->reopened.acknowledge(second));
   JSONObject wrong=new JSONObject(first.toString()).put("event_digest","bad");reject(()->reopened.acknowledge(wrong));
   data.fail=2;reject(()->reopened.acknowledge(first));check(reopened.pendingEvents().length()==all.length()-1);reopened.acknowledge(first);reopened.acknowledge(second);check(reopened.pendingEvents().length()==all.length()-2);
   if(args.length>0){Files.write(Paths.get(args[0]),NativeTimeline.canonical(all).getBytes(java.nio.charset.StandardCharsets.UTF_8)); JSONArray expected=new JSONArray();for(int i=0;i<all.length();i++)expected.put(receipt(all.getJSONObject(i)));Files.write(Paths.get(args[0]+".receipts"),NativeTimeline.canonical(expected).getBytes(java.nio.charset.StandardCharsets.UTF_8));Files.write(Paths.get(args[0]+".invalid-text"),NativeTimeline.canonical(rejected).getBytes(java.nio.charset.StandardCharsets.UTF_8));}
   System.out.println("NativeTimeline checks passed: "+checks+", emitted events: "+all.length());
 }
}
