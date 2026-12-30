package com.inpersonmeetkit.app;
import android.content.Context;
import android.util.AtomicFile;
import java.io.*;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import org.json.*;
import static com.inpersonmeetkit.app.CaptureOwnership.Mode.*;

final class CaptureOwnershipTest {
 static int checks;
 static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
 interface Work{void run()throws Exception;}
 static void denied(Work w)throws Exception{try{w.run();throw new AssertionError("unexpected acceptance");}catch(IOException|IllegalStateException|IllegalArgumentException|JSONException e){checks++;}}
 static String u(long n){return String.format("00000000-0000-0000-0000-%012d",n);}
 static final class Clock implements NativeTimeline.Clock{long t=100;String epoch=u(9);public long elapsedMs(){return t;}public String epoch(){return epoch;}public Instant utc(){return Instant.parse("2026-12-29T10:11:12Z");}}
 static Context fresh(Path p,String name)throws Exception{return new Context(Files.createDirectory(p.resolve(name)).toFile());}
 static String startLegacy(Context c)throws Exception{return MeetingStore.create(c,"Legacy","","",false).getString("meeting_id");}
 static void legacyDone(Context c,String id)throws Exception{MeetingStore.interrupt(c,id);MeetingStore.finishInterrupted(c,id);}
 static CanonicalMeetingStore canonical(Context c,Clock clock){return new CanonicalMeetingStore(c,clock,u(1),u(2));}
 static void canonicalDone(CanonicalMeetingStore s,String id)throws Exception{s.note(id,3,u(50),"fixture");s.seal(id,4,true);}
 public static void main(String[] args)throws Exception{
   Path folder=Files.createTempDirectory("capture-ownership-test-");try{
     Clock clock=new Clock();Context c=fresh(folder,"normal");
     String old=startLegacy(c);check(!CaptureOwnership.provisionedOrRequired(c));denied(()->CaptureOwnership.provision(c,true));legacyDone(c,old);check(!CaptureOwnership.provisionedOrRequired(c));
     byte[] oldBytes=Files.readAllBytes(c.getFilesDir().toPath().resolve("meetings/"+old+"/meeting.json"));
     CanonicalMeetingStore cs=canonical(c,clock);cs.initializeNewStore(true);check(CaptureOwnership.current(c).mode==NONE&&MeetingStore.legacyPreference(c).isEmpty());
     // Simultaneous distinct callers compete with the same process writer.
     CountDownLatch ready=new CountDownLatch(1);AtomicReference<String> legacy=new AtomicReference<>();AtomicInteger canonical=new AtomicInteger(),blocked=new AtomicInteger();
     ExecutorService pool=Executors.newFixedThreadPool(2);
     Future<?> a=pool.submit(()->{try{ready.await();legacy.set(startLegacy(c));}catch(IOException expected){blocked.incrementAndGet();}catch(Exception e){throw new RuntimeException(e);}});
     Future<?> b=pool.submit(()->{try{ready.await();cs.createLocal(u(3),"Canonical",true,true);canonical.incrementAndGet();}catch(IOException expected){blocked.incrementAndGet();}catch(Exception e){throw new RuntimeException(e);}});
     ready.countDown();a.get();b.get();pool.shutdown();check(blocked.get()==1&&((legacy.get()!=null?1:0)+canonical.get())==1);
     if(legacy.get()!=null){check(CaptureOwnership.current(c).matches(LEGACY,legacy.get()));denied(()->cs.createLocal(u(3),"Other",true,true));legacyDone(c,legacy.get());cs.createLocal(u(3),"Canonical",true,true);}
     check(CaptureOwnership.current(c).matches(CANONICAL,u(3))&&MeetingStore.active(c).isEmpty());denied(()->startLegacy(c));
     denied(()->CaptureOwnership.releaseTerminal(c,LEGACY,old));check(!MeetingStore.clearFinishedActive(c,old));
     canonicalDone(cs,u(3));check(CaptureOwnership.current(c).mode==NONE);
     String l2=startLegacy(c);check(CaptureOwnership.current(c).matches(LEGACY,l2)&&MeetingStore.active(c).equals(l2)&&MeetingStore.legacyPreference(c).isEmpty());
     denied(()->CaptureOwnership.releaseTerminal(c,CANONICAL,u(3)));denied(()->CaptureOwnership.releaseTerminal(c,LEGACY,l2));denied(()->cs.createLocal(u(4),"blocked",true,true));
     denied(()->MeetingStore.reconcileStoppedLegacy(c,l2,false));MeetingStore.reconcileStoppedLegacy(c,l2,true);check("interrupted".equals(MeetingStore.load(c,l2).getString("state"))&&CaptureOwnership.current(c).matches(LEGACY,l2));
     MeetingStore.finishInterrupted(c,l2);check(CaptureOwnership.current(c).mode==NONE);
     check(Arrays.equals(oldBytes,Files.readAllBytes(c.getFilesDir().toPath().resolve("meetings/"+old+"/meeting.json"))));
     // Reservation write cannot claim success if AtomicFile silently skips replacement.
     AtomicFile.skipFinishForName="capture-owner-v1.json";denied(()->cs.createLocal(u(4),"failed reserve",true,true));check(CaptureOwnership.current(c).mode==NONE&&!Files.exists(c.getFilesDir().toPath().resolve("canonical-meetings-v1/"+u(4)+".json")));
     // Simulated crash after reservation, before canonical metadata exists.
     CaptureOwnership.reserve(c,CANONICAL,u(5));denied(()->startLegacy(c));denied(()->CaptureOwnership.abandonEmpty(c,CANONICAL,u(5),false,true));
     CaptureOwnership.abandonEmpty(c,CANONICAL,u(5),true,true);check(CaptureOwnership.current(c).mode==NONE&&CaptureOwnership.current(c).abandoned.contains(u(5)));
     denied(()->cs.createLocal(u(5),"reused",true,true));
     // Sealed data survives interrupted owner-release write. New start remains blocked until readback reconciliation.
     cs.createLocal(u(6),"pending release",true,true);cs.note(u(6),3,u(51),"fixture");
     AtomicFile.skipFinishForName="capture-owner-v1.json";denied(()->cs.seal(u(6),4,true));
     check("SEALED".equals(cs.readView(u(6)).getString("status"))&&CaptureOwnership.current(c).matches(CANONICAL,u(6)));
     denied(()->startLegacy(c));denied(()->cs.reconcileStopped(u(6),false));cs.reconcileStopped(u(6),true);check(CaptureOwnership.current(c).mode==NONE);
     cs.createLocal(u(7),"unsealed",true,true);cs.beforeSegment(u(7),3,u(71),u(72));clock.epoch=u(99);clock.t=10;
     CanonicalMeetingStore restarted=canonical(c,clock);restarted.reconcileStopped(u(7),true);
     check(restarted.readView(u(7)).getString("status").equals("INTERRUPTED")&&CaptureOwnership.current(c).matches(CANONICAL,u(7)));
     restarted.reconcileStopped(u(7),true);check(restarted.readView(u(7)).getInt("revision")==5);
     clock.epoch=u(100);clock.t=2;restarted.reconcileStopped(u(7),true);check(restarted.readView(u(7)).getInt("revision")==6);
     denied(()->startLegacy(c));denied(()->CaptureOwnership.releaseTerminal(c,CANONICAL,u(7)));denied(()->CaptureOwnership.abandonEmpty(c,CANONICAL,u(7),true,true));denied(()->restarted.resumed(u(7),6,true));
     restarted.recovered(u(7),6,Arrays.asList(u(72)),true);check(CaptureOwnership.current(c).matches(CANONICAL,u(7)));denied(()->restarted.seal(u(7),7,true)); // no verified evidence; no fabricated seal
     // A legacy reservation holding raw bytes is not abandonable.
     Context raw=fresh(folder,"raw");CaptureOwnership.provision(raw,true);CaptureOwnership.reserve(raw,LEGACY,u(80));File d=MeetingStore.dir(raw,u(80));d.mkdirs();Files.write(d.toPath().resolve(u(81)+".m4a"),new byte[]{1});
     denied(()->CaptureOwnership.abandonEmpty(raw,LEGACY,u(80),true,true));denied(()->startLegacy(raw));
     // Preexisting canonical root cannot be silently adopted.
     Context oldCanonical=fresh(folder,"preexisting");Files.createDirectory(oldCanonical.getFilesDir().toPath().resolve("canonical-meetings-v1"));denied(()->CaptureOwnership.provision(oldCanonical,true));denied(()->startLegacy(oldCanonical));
     // Legacy orphan not automatically adopted.
     Context orphan=fresh(folder,"orphan");String oid=startLegacy(orphan); // new Context represents lost non-durable legacy pointer in host
     Context same=new Context(orphan.getFilesDir());check(!oid.isEmpty());denied(()->CaptureOwnership.provision(same,true));
     // Corrupt/missing owner with a canonical directory fails closed, not downgrade.
     Context corrupted=fresh(folder,"corrupt");canonical(corrupted,clock).initializeNewStore(true);Files.write(corrupted.getFilesDir().toPath().resolve("capture-owner-v1.json"),"invalid".getBytes("UTF-8"));
     denied(()->startLegacy(corrupted));denied(()->canonical(corrupted,clock).initializeNewStore(true));
     Files.delete(corrupted.getFilesDir().toPath().resolve("capture-owner-v1.json"));denied(()->startLegacy(corrupted));
     System.out.println("CaptureOwnership: "+checks+" checks passed (host doubles only).");
   }finally{try(java.util.stream.Stream<Path> files=Files.walk(folder)){files.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.delete(p);}catch(IOException ignored){}});}}
 }
}
