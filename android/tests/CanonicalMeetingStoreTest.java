package com.inpersonmeetkit.app;
import android.content.Context;
import android.util.AtomicFile;
import org.json.*;
import java.io.*;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

final class CanonicalMeetingStoreTest {
 static int checks;
 static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
 interface Work{void run()throws Exception;}
 static void denied(Work w)throws Exception{try{w.run();throw new AssertionError("unexpected acceptance");}catch(IOException|IllegalStateException|IllegalArgumentException|JSONException e){checks++;}}
 static String u(long n){return String.format("00000000-0000-0000-0000-%012d",n);}
 static final class Clock implements NativeTimeline.Clock{long t=100;String e=u(9);public long elapsedMs(){return t;}public String epoch(){return e;}public Instant utc(){return Instant.parse("2026-12-29T10:11:12Z");}}
 static JSONObject validated(String media,boolean audio)throws Exception{
  JSONObject object=new JSONObject().put("media_id",media).put("mime",audio?"audio/mp4":"image/jpeg").put("size_bytes",3).put("sha256",String.join("",Collections.nCopies(64,"a"))).put("validated",true);
  if(audio)object.put("duration_ms",80);return object;
 }
 static int r(CanonicalMeetingStore s,String id)throws Exception{return s.readView(id).getInt("revision");}
 public static void main(String[] args)throws Exception{
   Path path=Files.createTempDirectory("canonical-store-test-");try{
   Context ctx=new Context(path.toFile());Clock c=new Clock();
   CanonicalMeetingStore s=new CanonicalMeetingStore(ctx,c,u(1),u(2)), other=new CanonicalMeetingStore(ctx,c,u(1),u(2));
   denied(()->s.createLocal(u(3),"not initialized",true,true));denied(()->s.initializeNewStore(false));check(!Files.exists(path.resolve("canonical-meetings-v1")));
   JSONObject old=MeetingStore.create(ctx,"Legacy","", "",false);String legacy=old.getString("meeting_id");
   denied(()->s.initializeNewStore(true));MeetingStore.interrupt(ctx,legacy);MeetingStore.finishInterrupted(ctx,legacy);
   byte[] oldBytes=Files.readAllBytes(path.resolve("meetings/"+legacy+"/meeting.json"));
   s.initializeNewStore(true);other.initializeNewStore(true);
   denied(()->s.createLocal(u(3),"no consent",false,true));denied(()->s.createLocal(u(3),"not foreground",true,false));
   JSONObject first=s.createLocal(u(3),"חדש",true,true);check(first.getInt("revision")==3&&first.getString("status").equals("CAPTURE_READY"));
   denied(()->other.createLocal(u(4),"duplicate active",true,true));denied(()->s.createLocal(u(3),"duplicate id",true,true));
   check(Arrays.equals(oldBytes,Files.readAllBytes(path.resolve("meetings/"+legacy+"/meeting.json"))));
   // Returned view is detached; mutation cannot change persistence.
   first.getJSONArray("events").getJSONObject(0).getJSONObject("payload").put("title","tampered");
   check(s.readView(u(3)).getJSONArray("events").getJSONObject(0).getJSONObject("payload").getString("title").equals("חדש"));
   s.beforeSegment(u(3),3,u(10),u(11));
   denied(()->other.beforeSegment(u(3),3,u(12),u(13)));check(r(other,u(3))==4);
   c.t=110;s.beforePhoto(u(3),4,u(20),u(21));denied(()->other.seal(u(3),5,true));
   c.t=200;s.closedSegment(u(3),5,u(10),validated(u(11),true),200,true);s.paused(u(3),6,200,true);
   check(s.readView(u(3)).getString("status").equals("PAUSED"));denied(()->s.resumed(u(3),7,true));denied(()->s.seal(u(3),7,true));
   c.t=230;s.savedPhoto(u(3),7,u(20),validated(u(21),false),110,230);check(r(s,u(3))==8);
   // Real Java threads compete on the same exact revision through distinct wrappers.
   CountDownLatch start=new CountDownLatch(1);AtomicInteger passed=new AtomicInteger(),blocked=new AtomicInteger();
   ExecutorService pool=Executors.newFixedThreadPool(2);List<Future<?>> jobs=new ArrayList<>();
   for(int i=0;i<2;i++){final int ix=i;final CanonicalMeetingStore worker=(i==0?s:other);jobs.add(pool.submit(()->{try{start.await();worker.note(u(3),8,u(30+ix),"note");passed.incrementAndGet();}catch(IOException expected){blocked.incrementAndGet();}catch(Exception unexpected){throw new RuntimeException(unexpected);}}));}
   start.countDown();for(Future<?> f:jobs)f.get();pool.shutdown();check(passed.get()==1&&blocked.get()==1&&r(s,u(3))==9);
   AtomicFile.skipNextFinish=true;denied(()->s.resumed(u(3),9,true));check(r(other,u(3))==9&&other.readView(u(3)).getString("status").equals("PAUSED"));
   s.resumed(u(3),9,true);c.t=250;s.beforeSegment(u(3),10,u(40),u(41));
   // Cold epoch and fresh context instance: no silent restart, retain pending media as unresolved.
   c.e=u(99);c.t=5;CanonicalMeetingStore reboot=new CanonicalMeetingStore(ctx,c,u(1),u(2));
   denied(()->reboot.resumed(u(3),11,true));denied(()->reboot.seal(u(3),11,true));
   reboot.interrupted(u(3),11,"process_restart",true);denied(()->reboot.recovered(u(3),12,Collections.emptyList(),true));
   reboot.recovered(u(3),12,Arrays.asList(u(41)),true);denied(()->reboot.beforeSegment(u(3),13,u(50),u(51)));denied(()->reboot.resumed(u(3),13,false));
   reboot.seal(u(3),13,true);check(r(reboot,u(3))==14&&reboot.readView(u(3)).getString("status").equals("SEALED"));
   denied(()->reboot.note(u(3),14,u(71),"late"));
   CanonicalMeetingStore foreign=new CanonicalMeetingStore(ctx,c,u(50),u(2));denied(()->foreign.readView(u(3)));
   reboot.createLocal(u(4),"Next",true,true);check(r(reboot,u(4))==3);
   // Corrupt snapshot does not fall back to empty/writable history.
   Files.write(path.resolve("canonical-meetings-v1/"+u(4)+".json"),"broken".getBytes("UTF-8"));
   denied(()->reboot.readView(u(4)));denied(()->reboot.createLocal(u(5),"other",true,true));
   check(Arrays.equals(oldBytes,Files.readAllBytes(path.resolve("meetings/"+legacy+"/meeting.json"))));
   System.out.println("CanonicalMeetingStore: "+checks+" checks passed; host doubles only");
   }finally{try(java.util.stream.Stream<Path> files=Files.walk(path)){files.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.delete(p);}catch(IOException ignored){}});}}
 }
}
