package com.inpersonmeetkit.app;
import android.content.Context;
import org.json.*;
import java.io.*;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import static com.inpersonmeetkit.app.CanonicalCaptureLifecycle.*;

final class CanonicalCaptureLifecycleTest {
 static int checks;
 static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
 interface Work{void run()throws Exception;}
 static void denied(Work w)throws Exception{try{w.run();throw new AssertionError("unexpected acceptance");}catch(IOException|IllegalStateException|IllegalArgumentException|JSONException expected){checks++;}}
 static String u(long n){return String.format("00000000-0000-0000-0000-%012d",n);}
 static final class Clock implements NativeTimeline.Clock{volatile long t=100;String epoch=u(9);Runnable onElapsed,onUtc;public long elapsedMs(){Runnable hook=onElapsed;onElapsed=null;if(hook!=null)hook.run();return t;}public String epoch(){return epoch;}public Instant utc(){Runnable hook=onUtc;onUtc=null;if(hook!=null)hook.run();return Instant.parse("2026-12-29T10:11:12Z");}}
 static final class Mic implements Recorder{
   volatile boolean active;boolean startFail,stopFail;int starts,stops,emergencies;File file;Work beforeStart;
   public void start(File p)throws Exception{if(beforeStart!=null)beforeStart.run();if(!p.isFile()||p.length()!=0)throw new IOException("not fresh");file=p;starts++;active=true;Files.write(p.toPath(),new byte[]{1,2,3});if(startFail)throw new IOException("start failure");}
   public boolean stopAndRelease()throws Exception{stops++;if(stopFail)throw new IOException("stop failure");active=false;Files.write(file.toPath(),new byte[]{1,2,3,4});return true;}
   public void emergencyRelease(){emergencies++;active=false;}
   public boolean microphoneActive(){return active;}
 }
 static final class Cam implements Camera{Photo photo;int requests;boolean rejectAdmission;public void preflight(String meeting)throws Exception{if(rejectAdmission)throw new IOException("camera_low_storage");}public void request(Photo p)throws Exception{photo=p;requests++;}}
 static class Valid implements Validator{
   final Mic mic;boolean reject,mutate;Work duringPhoto;
   Valid(Mic m){mic=m;}
   public Validation validate(File p,String kind)throws Exception{
     if(kind.equals("audio")&&mic.active)throw new AssertionError("validated before mic stop");
     if(kind.equals("photo")&&duringPhoto!=null)duringPhoto.run();
     if(mutate)Files.write(p.toPath(),new byte[]{9,9,9,9});
     return new Validation(kind.equals("audio")?"audio/mp4":"image/jpeg",kind.equals("audio")?80:0,!reject);
   }
 }
 static final class Session{
   final Context context;final Clock clock=new Clock();final Mic mic=new Mic();final Cam camera=new Cam();final Valid validator=new Valid(mic);final CanonicalMeetingStore store;final CanonicalCaptureLifecycle lane;final File root;
   Session(Path path,boolean provision)throws Exception{
     Files.createDirectory(path);context=new Context(path.toFile());store=new CanonicalMeetingStore(context,clock,u(1),u(2));
     if(provision)store.initializeNewStore(true);root=path.resolve("canonical-media-v1").toFile();lane=new CanonicalCaptureLifecycle(store,clock,mic,camera,validator,Thread.currentThread());
   }
   String state(String id)throws Exception{return store.readView(id).getString("status");}
   JSONArray events(String id)throws Exception{return store.readView(id).getJSONArray("events");}
   JSONObject last(String id,String type)throws Exception{JSONArray a=events(id);for(int i=a.length()-1;i>=0;i--){JSONObject e=a.getJSONObject(i);if(type.equals(e.getString("type")))return e;}throw new AssertionError("missing "+type);}
   void start(String id)throws Exception{mic.beforeStart=()->check("OPEN_MEDIA".equals(state(id)));lane.start(new Permit(id,true,true,()->true),"fixture");check(lane.microphoneActive());}
 }
 public static void main(String[] args)throws Exception{
   Path path=Files.createTempDirectory("canonical-lifecycle-host-");try{
     // Real filesystem alias models Android's /data/user/0 -> /data/data.
     Path trusted=Files.createDirectory(path.resolve("trusted-data"));Path alias=Files.createSymbolicLink(path.resolve("android-user-zero"),trusted);
     Path files=Files.createDirectory(trusted.resolve("files"));Context aliasedContext=new Context(alias.resolve("files").toFile());
     File oldRoot=new File(aliasedContext.getFilesDir(),"canonical-media-v1");
     check(!oldRoot.getAbsoluteFile().equals(oldRoot.getCanonicalFile())); // v3 runtimeKey rejected here
     Clock aliasClock=new Clock();CanonicalMeetingStore aliasStore=new CanonicalMeetingStore(aliasedContext,aliasClock,u(1),u(2));
     aliasStore.initializeNewStore(true);Mic aliasMic=new Mic();CanonicalCaptureLifecycle aliasLane=new CanonicalCaptureLifecycle(aliasStore,aliasClock,aliasMic,new Cam(),new Valid(aliasMic),Thread.currentThread());
     aliasLane.verifyRuntimePath();aliasLane.start(new Permit(u(95),true,true,()->true),"alias fixture");
     check(aliasMic.active&&aliasMic.file.getCanonicalFile().equals(aliasMic.file.getAbsoluteFile())&&aliasMic.file.toPath().startsWith(files));
     aliasClock.t=200;check(aliasLane.finish(u(95))==Finish.SEALED&&CaptureOwnership.current(aliasedContext).mode==CaptureOwnership.Mode.NONE);
     // A child symlink is never trusted, even when the Android parent alias is.
     Path outside=Files.createDirectory(path.resolve("outside"));Path unsafeFiles=Files.createDirectory(trusted.resolve("unsafe"));
     Context unsafe=new Context(alias.resolve("unsafe").toFile());CanonicalMeetingStore unsafeStore=new CanonicalMeetingStore(unsafe,aliasClock,u(1),u(2));unsafeStore.initializeNewStore(true);
     Files.createSymbolicLink(unsafeFiles.resolve("canonical-media-v1"),outside);
     denied(()->new CanonicalCaptureLifecycle(unsafeStore,aliasClock,new Mic(),new Cam(),new Valid(new Mic()),Thread.currentThread()));
     check(Files.list(outside).count()==0);
     Session disabled=new Session(path.resolve("disabled"),false);
     denied(()->disabled.lane.start(new Permit(u(3),true,true,()->true),"disabled"));check(disabled.mic.starts==0&&!disabled.root.exists());
     Session x=new Session(path.resolve("normal"),true);
     denied(()->x.lane.start(new Permit(u(3),true,false,()->true),"no consent"));denied(()->x.lane.start(new Permit(u(3),false,true,()->true),"no foreground"));
     Permit canceled=new Permit(u(3),true,true,()->true);canceled.cancel();denied(()->x.lane.start(canceled,"canceled"));check(x.mic.starts==0);
     x.start(u(3));denied(()->MeetingStore.create(x.context,"legacy","","",false));check(!x.lane.requestStop(u(99))&&x.mic.active);
     x.camera.rejectAdmission=true;int beforeAdmission=x.events(u(3)).length();
     denied(()->x.lane.requestPhoto(u(3),true,true));check(x.mic.active&&x.camera.requests==0&&x.events(u(3)).length()==beforeAdmission);
     x.camera.rejectAdmission=false;
     x.clock.t=110;denied(()->x.lane.requestPhoto(u(3),true,false));Photo photo=x.lane.requestPhoto(u(3),true,true);check(photo==x.camera.photo&&photo.file.isFile()&&x.mic.active);
     x.clock.t=200;check(x.lane.finish(u(3))==Finish.PHOTO_PENDING&&!x.mic.active&&"PAUSED".equals(x.state(u(3))));
     JSONObject segment=x.last(u(3),"segment_closed").getJSONObject("payload").getJSONObject("media");
     check(segment.getLong("size_bytes")==4&&segment.getString("sha256").equals("9f64a747e1b97f131fabb6b447296c9b6f0201e79fb3c5356e6c77e89b6a806a"));
     denied(()->x.lane.resume(new Permit(u(3),true,true,()->true))); // pending photo remains; must not start
     // Failed resume in pending state must not destroy pending photo or alter active capture.
     check(!x.mic.active);
     x.clock.t=230;Files.write(photo.file.toPath(),new byte[]{5,6,7});
     if("PAUSED".equals(x.state(u(3)))){
       x.lane.photoResult(photo,true,false,230);denied(()->x.lane.photoResult(photo,true,false,230));check(x.lane.finish(u(3))==Finish.SEALED&&"SEALED".equals(x.state(u(3))));
     }else throw new AssertionError("blocked resume should preserve pending photo");
     check(CaptureOwnership.current(x.context).mode==CaptureOwnership.Mode.NONE);
     // Pause/resume a second meeting with fresh single-use permit.
     Session y=new Session(path.resolve("resume"),true);y.start(u(4));y.clock.t=200;y.lane.pause(u(4));check("PAUSED".equals(y.state(u(4)))&&!y.mic.active);
     y.lane.pause(u(4));check("PAUSED".equals(y.state(u(4))));y.clock.t=210;check(y.lane.note(u(4),"synthetic break note").getString("type").equals("note_added"));check(y.lane.bookmark(u(4),"synthetic marker").getString("type").equals("bookmark_added"));denied(()->y.lane.note(u(999),"stale"));
     y.clock.t=220;
     denied(()->y.lane.requestPhoto(u(4),false,true));
     denied(()->y.lane.requestPhoto(u(4),true,false));
     Photo pausedPhoto=y.lane.requestPhoto(u(4),true,true);
     check(!y.mic.active&&y.mic.starts==1&&"PAUSED".equals(y.state(u(4))));
     denied(()->y.lane.requestPhoto(u(4),true,true));
     denied(()->y.lane.resume(new Permit(u(4),true,true,()->true)));
     Files.write(pausedPhoto.file.toPath(),new byte[]{5,6,7});
     y.clock.t=225;y.lane.photoResult(pausedPhoto,true,false,225);
     denied(()->y.lane.photoResult(pausedPhoto,true,false,225));
     check(!y.mic.active&&y.mic.starts==1&&"PAUSED".equals(y.state(u(4))));
     y.clock.t=230;Photo pausedCancel=y.lane.requestPhoto(u(4),true,true);
     y.clock.t=240;y.lane.photoResult(pausedCancel,false,true,240);
     check(!y.mic.active&&y.mic.starts==1&&"PAUSED".equals(y.state(u(4))));
     CanonicalCaptureLifecycle competing=new CanonicalCaptureLifecycle(y.store,y.clock,new Mic(),new Cam(),new Valid(new Mic()),Thread.currentThread());
     denied(()->competing.resume(new Permit(u(4),true,true,()->true)));check("PAUSED".equals(y.state(u(4))));denied(()->y.lane.detachStoppedForRecovery(u(999)));
     Permit resume=new Permit(u(4),true,true,()->true);y.clock.t=250;y.lane.resume(resume);check(y.mic.starts==2&&y.mic.active);
     denied(()->y.lane.resume(resume));y.clock.t=350;check(y.lane.finish(u(4))==Finish.SEALED);
     // Lost paused photo preserves uncertain raw bytes, never restarts mic or seals.
     Session lostPaused=new Session(path.resolve("paused-photo-recovery"),true);
     lostPaused.start(u(31));lostPaused.clock.t=200;lostPaused.lane.pause(u(31));lostPaused.clock.t=220;
     Photo lostTicket=lostPaused.lane.requestPhoto(u(31),true,true);Files.write(lostTicket.file.toPath(),new byte[]{7,8,9});
     lostPaused.clock.t=240;denied(()->lostPaused.lane.photoResult(lostTicket,false,false,240));
     check("INTERRUPTED".equals(lostPaused.state(u(31)))&&!lostPaused.mic.active&&lostPaused.mic.starts==1&&lostTicket.file.length()==3);
     denied(()->lostPaused.lane.finish(u(31)));
     lostPaused.lane.recover(u(31),java.util.Collections.singletonList(lostTicket.media),true);
     check("RECOVERY_READY".equals(lostPaused.state(u(31)))&&!lostPaused.mic.active&&lostPaused.mic.starts==1);
     check(lostPaused.lane.finish(u(31))==Finish.SEALED&&lostTicket.file.length()==3);
     // During photo validation, a separate safety caller releases actual mic without waiting for journal worker.
     Session race=new Session(path.resolve("race"),true);race.start(u(5));race.clock.t=120;Photo rp=race.lane.requestPhoto(u(5),true,true);Files.write(rp.file.toPath(),new byte[]{8,9});race.clock.t=140;
     CountDownLatch validating=new CountDownLatch(1),released=new CountDownLatch(1);java.util.concurrent.atomic.AtomicReference<Throwable> threadFailure=new java.util.concurrent.atomic.AtomicReference<>();
     race.validator.duringPhoto=()->{validating.countDown();if(!released.await(3,TimeUnit.SECONDS))throw new IOException("stop lane blocked");};
     Thread safety=new Thread(()->{try{if(!validating.await(3,TimeUnit.SECONDS))throw new IOException("validator not reached");race.clock.t=220;if(!race.lane.requestStop(u(5))||race.mic.active)throw new IOException("mic not stopped");}catch(Throwable e){threadFailure.set(e);}finally{released.countDown();}});
     safety.start();race.lane.photoResult(rp,true,false,140);safety.join(4000);check(!safety.isAlive()&&threadFailure.get()==null&&!race.mic.active);
     race.lane.pause(u(5));check("PAUSED".equals(race.state(u(5)))&&race.lane.finish(u(5))==Finish.SEALED);
     // Safety stop precedes a photo callback queued before the pause worker.
     Session latePhoto=new Session(path.resolve("late-photo"),true);latePhoto.start(u(15));latePhoto.clock.t=120;
     Photo lp=latePhoto.lane.requestPhoto(u(15),true,true);Files.write(lp.file.toPath(),new byte[]{8,9});
     latePhoto.clock.t=200;check(latePhoto.lane.requestStop(u(15))&&!latePhoto.mic.active);
     latePhoto.clock.t=240;latePhoto.lane.photoResult(lp,true,false,230);
     check("PAUSED".equals(latePhoto.state(u(15)))&&latePhoto.last(u(15),"segment_closed").getLong("monotonic_end_ms")==200);
     check(latePhoto.last(u(15),"capture_paused").getLong("monotonic_end_ms")==200&&latePhoto.last(u(15),"photo_saved").getLong("monotonic_end_ms")==230);
     latePhoto.lane.pause(u(15));check(latePhoto.lane.finish(u(15))==Finish.SEALED);
     // Notes/bookmarks after safety stop drain once and preserve exact release.
     Session lateNote=new Session(path.resolve("late-note"),true);lateNote.start(u(16));lateNote.clock.t=200;
     check(lateNote.lane.requestStop(u(16)));lateNote.clock.t=230;lateNote.lane.note(u(16),"saved after stop");lateNote.clock.t=240;lateNote.lane.bookmark(u(16),"marker after stop");
     check("PAUSED".equals(lateNote.state(u(16)))&&lateNote.last(u(16),"segment_closed").getLong("monotonic_end_ms")==200);
     check(lateNote.last(u(16),"capture_paused").getLong("monotonic_end_ms")==200&&lateNote.last(u(16),"note_added").getLong("monotonic_end_ms")==230&&lateNote.last(u(16),"bookmark_added").getLong("monotonic_end_ms")==240);
     lateNote.lane.pause(u(16));check(lateNote.lane.finish(u(16))==Finish.SEALED);
     Session lateCancel=new Session(path.resolve("late-cancel"),true);lateCancel.start(u(17));lateCancel.clock.t=120;Photo lc=lateCancel.lane.requestPhoto(u(17),true,true);
     lateCancel.clock.t=200;check(lateCancel.lane.requestStop(u(17)));lateCancel.clock.t=240;lateCancel.lane.photoResult(lc,false,true,230);
     check("PAUSED".equals(lateCancel.state(u(17)))&&lateCancel.last(u(17),"photo_canceled").getLong("monotonic_end_ms")==230&&lateCancel.last(u(17),"capture_paused").getLong("monotonic_end_ms")==200);
     check(lateCancel.lane.finish(u(17))==Finish.SEALED);
     // Controlled stop exactly between live photo check and observation: no request/camera, clean pause.
     Session beforePhoto=new Session(path.resolve("stop-before-photo"),true);beforePhoto.start(u(20));beforePhoto.clock.t=120;
     beforePhoto.clock.onElapsed=()->{beforePhoto.clock.t=200;try{check(beforePhoto.lane.requestStop(u(20)));}catch(Exception e){throw new AssertionError(e);}};
     denied(()->beforePhoto.lane.requestPhoto(u(20),true,true));
     check(beforePhoto.camera.requests==0&&!beforePhoto.mic.active&&"PAUSED".equals(beforePhoto.state(u(20))));
     check(beforePhoto.last(u(20),"segment_closed").getLong("monotonic_end_ms")==200&&beforePhoto.last(u(20),"capture_paused").getLong("monotonic_end_ms")==200);
     for(int i=0;i<beforePhoto.events(u(20)).length();i++)check(!"photo_requested".equals(beforePhoto.events(u(20)).getJSONObject(i).getString("type")));
     check(beforePhoto.lane.finish(u(20))==Finish.SEALED);
     // After the request point but before journal commit: exact never-launched empty ticket canceled.
     Session duringRequest=new Session(path.resolve("stop-during-photo-request"),true);duringRequest.start(u(21));duringRequest.clock.t=120;
     duringRequest.clock.onUtc=()->{duringRequest.clock.t=200;try{check(duringRequest.lane.requestStop(u(21)));}catch(Exception e){throw new AssertionError(e);}};
     denied(()->duringRequest.lane.requestPhoto(u(21),true,true));check(duringRequest.camera.requests==0&&!duringRequest.mic.active&&"PAUSED".equals(duringRequest.state(u(21))));
     check(duringRequest.last(u(21),"photo_requested").getLong("monotonic_end_ms")==120&&duringRequest.last(u(21),"capture_paused").getLong("monotonic_end_ms")==200&&duringRequest.last(u(21),"photo_canceled").getLong("monotonic_end_ms")==200);
     check(duringRequest.lane.finish(u(21))==Finish.SEALED);
     // An early callback arriving after a later committed pause cannot falsify observed time.
     Session delayed=new Session(path.resolve("delayed-earlier-callback"),true);delayed.start(u(22));delayed.clock.t=120;Photo dp=delayed.lane.requestPhoto(u(22),true,true);Files.write(dp.file.toPath(),new byte[]{8,9});
     delayed.clock.t=200;delayed.lane.pause(u(22));delayed.clock.t=240;
     denied(()->delayed.lane.photoResult(dp,true,false,150));
     check(!delayed.mic.active&&"INTERRUPTED".equals(delayed.state(u(22)))&&dp.file.length()==2&&delayed.last(u(22),"capture_paused").getLong("monotonic_end_ms")==200);
     for(int i=0;i<delayed.events(u(22)).length();i++)check(!"photo_saved".equals(delayed.events(u(22)).getJSONObject(i).getString("type")));
     denied(()->delayed.lane.recover(u(22),Collections.emptyList(),true));delayed.lane.recover(u(22),Arrays.asList(dp.media),true);check("RECOVERY_READY".equals(delayed.state(u(22)))&&dp.file.length()==2);
     // Exact pending result with unavailable journal must still physically stop.
     Session corruptPhoto=new Session(path.resolve("corrupt-photo"),true);corruptPhoto.start(u(18));corruptPhoto.clock.t=120;Photo cp=corruptPhoto.lane.requestPhoto(u(18),true,true);
     Files.write(cp.file.toPath(),new byte[]{8,9});corruptPhoto.clock.t=200;
     Files.write(corruptPhoto.context.getFilesDir().toPath().resolve("canonical-meetings-v1/"+u(18)+".json"),"invalid".getBytes("UTF-8"));
     denied(()->corruptPhoto.lane.photoResult(cp,true,false,200));check(!corruptPhoto.mic.active&&corruptPhoto.mic.stops==1&&cp.file.length()==2);
     // Independent annotation write failure must stop; stale calls must not.
     for(boolean bookmark:new boolean[]{false,true}){
       Session corruptAnnotation=new Session(path.resolve("corrupt-annotation-"+bookmark),true);corruptAnnotation.start(u(19));corruptAnnotation.clock.t=200;
       Files.write(corruptAnnotation.context.getFilesDir().toPath().resolve("canonical-meetings-v1/"+u(19)+".json"),"invalid".getBytes("UTF-8"));
       denied(()->{if(bookmark)corruptAnnotation.lane.bookmark(u(99),"stale");else corruptAnnotation.lane.note(u(99),"stale");});check(corruptAnnotation.mic.active);
       denied(()->{if(bookmark)corruptAnnotation.lane.bookmark(u(19),"current");else corruptAnnotation.lane.note(u(19),"current");});
       check(!corruptAnnotation.mic.active&&corruptAnnotation.mic.stops==1);
     }
     // Corrupt journal: hardware stop precedes metadata access and no valid descriptor is invented.
     Session corrupt=new Session(path.resolve("corrupt"),true);corrupt.start(u(6));corrupt.clock.t=200;Files.write(corrupt.context.getFilesDir().toPath().resolve("canonical-meetings-v1/"+u(6)+".json"),"invalid".getBytes("UTF-8"));
     denied(()->corrupt.lane.pause(u(6)));check(!corrupt.mic.active&&corrupt.mic.stops==1&&corrupt.mic.file.length()==4);
     // Hardware start/stop failures preserve raw and require explicit restart recovery.
     Session startFail=new Session(path.resolve("start-fail"),true);startFail.mic.startFail=true;denied(()->startFail.lane.start(new Permit(u(7),true,true,()->true),"fixture"));check(!startFail.mic.active&&"INTERRUPTED".equals(startFail.state(u(7))));
     Session stopFail=new Session(path.resolve("stop-fail"),true);stopFail.start(u(8));stopFail.clock.t=200;stopFail.mic.stopFail=true;denied(()->stopFail.lane.pause(u(8)));check(!stopFail.mic.active&&stopFail.mic.emergencies==1&&"INTERRUPTED".equals(stopFail.state(u(8))));
     String missing=stopFail.last(u(8),"segment_opened").getJSONObject("payload").getString("media_id");
     denied(()->stopFail.lane.recover(u(8),Collections.emptyList(),true));stopFail.lane.recover(u(8),Arrays.asList(missing),true);check("RECOVERY_READY".equals(stopFail.state(u(8)))&&stopFail.mic.starts==1);
     // Explicit recovery is not permission to resume; fresh foreground permit required.
     denied(()->stopFail.lane.resume(new Permit(u(8),false,true,()->true)));check(stopFail.mic.starts==1);
     Session recovery=new Session(path.resolve("cold"),true);recovery.start(u(9));recovery.clock.t=200;recovery.lane.requestStop(u(9));
     int starts=recovery.mic.starts;recovery.lane.detachStoppedForRecovery(u(9));recovery.clock.epoch=u(91);recovery.clock.t=5;
     CanonicalCaptureLifecycle cold=new CanonicalCaptureLifecycle(recovery.store,recovery.clock,recovery.mic,recovery.camera,recovery.validator,Thread.currentThread());
     cold.reconcileCold(u(9));check("INTERRUPTED".equals(recovery.state(u(9)))&&recovery.mic.starts==starts);
     // Media mutation during validator is never committed.
     Session changed=new Session(path.resolve("changed"),true);changed.start(u(10));changed.clock.t=200;changed.validator.mutate=true;denied(()->changed.lane.pause(u(10)));check(!changed.mic.active&&"INTERRUPTED".equals(changed.state(u(10))));
     // Known-empty camera cancel preserves capture; uncertain nonempty cancel retains raw and stops.
     Session cancelPhoto=new Session(path.resolve("camera-cancel"),true);cancelPhoto.start(u(11));cancelPhoto.clock.t=120;
     Photo empty=cancelPhoto.lane.requestPhoto(u(11),true,true);cancelPhoto.clock.t=140;cancelPhoto.lane.photoResult(empty,false,true,140);
     check(cancelPhoto.mic.active&&cancelPhoto.last(u(11),"photo_canceled")!=null);
     Photo uncertain=cancelPhoto.lane.requestPhoto(u(11),true,true);Files.write(uncertain.file.toPath(),new byte[]{12,13});cancelPhoto.clock.t=200;
     denied(()->cancelPhoto.lane.photoResult(uncertain,false,true,200));check(!cancelPhoto.mic.active&&uncertain.file.length()==2&&"INTERRUPTED".equals(cancelPhoto.state(u(11))));
     Session orphan=new Session(path.resolve("raw-orphan"),true);File raw=new File(orphan.root,u(12));raw.mkdirs();Files.write(raw.toPath().resolve("raw.bin"),new byte[]{1});
     denied(()->orphan.lane.start(new Permit(u(12),true,true,()->true),"orphan"));check(orphan.mic.starts==0);
     CaptureOwnership.reserve(orphan.context,CaptureOwnership.Mode.CANONICAL,u(12));
     denied(()->CaptureOwnership.abandonEmpty(orphan.context,CaptureOwnership.Mode.CANONICAL,u(12),true,true));check(CaptureOwnership.current(orphan.context).matches(CaptureOwnership.Mode.CANONICAL,u(12)));
     Session orphanNoOwner=new Session(path.resolve("raw-without-owner"),false);orphanNoOwner.root.mkdir();
     denied(()->orphanNoOwner.store.initializeNewStore(true));denied(()->MeetingStore.create(orphanNoOwner.context,"legacy","","",false));
     Session lostForeground=new Session(path.resolve("foreground-lost"),true);
     java.util.concurrent.atomic.AtomicInteger observations=new java.util.concurrent.atomic.AtomicInteger();
     Permit noLongerForeground=new Permit(u(13),true,true,()->observations.incrementAndGet()==1);
     denied(()->lostForeground.lane.start(noLongerForeground,"fixture"));check(lostForeground.mic.starts==0&&"INTERRUPTED".equals(lostForeground.state(u(13))));
     Session canceledStart=new Session(path.resolve("cancel-during-start"),true);Permit canceledWhileStarting=new Permit(u(14),true,true,()->true);
     canceledStart.mic.beforeStart=canceledWhileStarting::cancel;
     denied(()->canceledStart.lane.start(canceledWhileStarting,"fixture"));check(canceledStart.mic.starts==1&&!canceledStart.mic.active&&"INTERRUPTED".equals(canceledStart.state(u(14))));
     System.out.println("CanonicalCaptureLifecycle: "+checks+" checks passed; host recorder/camera/validator doubles only.");
   }finally{try(java.util.stream.Stream<Path> files=Files.walk(path)){files.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(IOException ignored){}});}}
 }
}
