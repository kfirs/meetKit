package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;

/**
 * Disabled capture lifecycle binding. No Android recorder, camera, Activity,
 * foreground service or launch entry point. Real ports require qualification.
 * Durable status is CanonicalMeetingStore; in-memory fields only track actual
 * attempted hardware ownership and pending callback identities.
 */
final class CanonicalCaptureLifecycle {
    interface Recorder {
        void start(File exactEmptyFile)throws Exception;
        boolean stopAndRelease()throws Exception; // true only confirmed finalized; always attempt release
        void emergencyRelease()throws Exception;
        boolean microphoneActive(); // trusted hardware observation, never journal status
    }
    interface Camera {default void preflight(String meeting)throws Exception{} void request(Photo ticket)throws Exception;}
    interface Validator {Validation validate(File exactFile,String kind)throws Exception;}
    static final class Validation {
        final String mime;final long durationMs;final boolean verified;
        Validation(String mime,long durationMs,boolean verified){this.mime=mime;this.durationMs=durationMs;this.verified=verified;}
    }
    static final class Permit {
        final String meeting;final boolean foreground,consent;private final AtomicBoolean used=new AtomicBoolean(),canceled=new AtomicBoolean();private final BooleanSupplier currentForegroundConsentAndPermission;
        Permit(String meeting,boolean foreground,boolean participantConsent,BooleanSupplier currentForegroundConsentAndPermission){this.meeting=id(meeting);this.foreground=foreground;consent=participantConsent;this.currentForegroundConsentAndPermission=Objects.requireNonNull(currentForegroundConsentAndPermission);}
        void cancel(){canceled.set(true);}
        private boolean validNow(){return foreground&&consent&&!canceled.get()&&currentForegroundConsentAndPermission.getAsBoolean();}
        private void claim()throws IOException{require(validNow()&&used.compareAndSet(false,true),"explicit_fresh_foreground_consent_required");}
    }
    static final class Photo {
        final String meeting,photo,media;final File file;final long requestMs;
        private Photo(String meeting,String photo,String media,File file,long requestMs){this.meeting=meeting;this.photo=photo;this.media=media;this.file=file;this.requestMs=requestMs;}
    }
    private static final class Hardware {
        final String meeting,segment,media;final File file;boolean startAttempted,stopped,finalized;long stopMs;
        Hardware(String meeting,String segment,String media,File file){this.meeting=meeting;this.segment=segment;this.media=media;this.file=file;}
    }
    enum Finish {SEALED,PHOTO_PENDING}
    private final CanonicalMeetingStore store;private final NativeTimeline.Clock clock;private final File privateRoot;private final Recorder recorder;private final Camera camera;private final Validator validator;private final Thread worker;
    private static final Map<String,CanonicalCaptureLifecycle> RUNTIMES=new HashMap<>();
    private final Object hardwareMonitor=new Object();private String runtimeMeeting;private Permit currentPermit;private Hardware hardware;private Photo pendingPhoto;
    CanonicalCaptureLifecycle(CanonicalMeetingStore store,NativeTimeline.Clock clock,Recorder recorder,Camera camera,Validator validator,Thread worker)throws IOException{
        this.store=store;this.clock=clock;this.privateRoot=store.lifecycleMediaRoot();this.recorder=recorder;this.camera=camera;this.validator=validator;this.worker=worker;
    }
    private static String id(String id){if(id==null||!UUID.fromString(id).toString().equals(id)||id.equals("00000000-0000-0000-0000-000000000000"))throw new IllegalArgumentException("invalid_uuid");return id;}
    private static String newId(){return UUID.randomUUID().toString();}
    private static void require(boolean b,String reason)throws IOException{if(!b)throw new IOException(reason);}
    private void onWorker(){if(Thread.currentThread()!=worker)throw new IllegalStateException("capture_worker_required");}
    private String runtimeKey()throws IOException{require(!java.nio.file.Files.isSymbolicLink(privateRoot.toPath())&&privateRoot.getCanonicalFile().equals(privateRoot.getAbsoluteFile()),"noncanonical_media_root");return privateRoot.getAbsolutePath();}
    // No ownership mutation or hardware call; lab preflight uses the exact path guard.
    void verifyRuntimePath()throws IOException{runtimeKey();}
    File companionMediaRoot()throws IOException{onWorker();runtimeKey();return privateRoot;}
    JSONObject companionView(String meeting)throws Exception{onWorker();return store.readView(id(meeting));}
    SelectedMeetingCompanion selectedMeetingAdapter(SelectedMeetingCompanion.RetentionRegistry retention){onWorker();return new SelectedMeetingCompanion(store,worker,retention,File::getUsableSpace);}
    private void claimRuntime(String meeting)throws IOException{id(meeting);synchronized(RUNTIMES){String key=runtimeKey();CanonicalCaptureLifecycle existing=RUNTIMES.get(key);require(existing==null||(existing==this&&meeting.equals(runtimeMeeting)),"capture_runtime_busy");runtimeMeeting=meeting;RUNTIMES.put(key,this);}}
    private void requireRuntime(String meeting)throws IOException{synchronized(RUNTIMES){require(RUNTIMES.get(privateRoot.getAbsolutePath())==this&&meeting.equals(runtimeMeeting),"capture_runtime_conflict");}}
    private void releaseRuntime(String meeting)throws IOException{synchronized(RUNTIMES){requireRuntime(meeting);RUNTIMES.remove(privateRoot.getAbsolutePath());runtimeMeeting=null;}}
    private int revision(String meeting)throws Exception{return store.readView(meeting).getInt("revision");}
    private String status(String meeting)throws Exception{return store.readView(meeting).getString("status");}
    private void install(Permit permit)throws Exception{
        permit.claim();claimRuntime(permit.meeting);
        synchronized(hardwareMonitor){
            require(hardware==null&&!recorder.microphoneActive(),"hardware_busy");
            currentPermit=permit;
        }
    }
    void start(Permit permit,String title)throws Exception{
        onWorker();install(permit);
        try{
            require(!new File(privateRoot,permit.meeting).exists(),"orphan_media_requires_review");
            store.createLocal(permit.meeting,title,permit.consent,permit.foreground);
            beginSegment(permit);
        }catch(Exception e){failClosed(permit.meeting,e);throw e;}
    }
    void resume(Permit permit)throws Exception{
        onWorker();require(!photoOutstanding(permit.meeting),"photo_pending");String state=status(permit.meeting);require("PAUSED".equals(state)||"RECOVERY_READY".equals(state),"not_ready_to_resume");install(permit);
        try{
            store.resumed(permit.meeting,revision(permit.meeting),permit.foreground);
            beginSegment(permit);
        }catch(Exception e){failClosed(permit.meeting,e);throw e;}
    }
    private File allocate(String meeting,String media,String suffix)throws Exception{
        require(!java.nio.file.Files.isSymbolicLink(privateRoot.toPath())&&privateRoot.getCanonicalFile().equals(privateRoot.getAbsoluteFile()),"noncanonical_media_root");
        if(!privateRoot.exists())require(privateRoot.mkdir(),"media_root_unavailable");
        File d=new File(privateRoot,id(meeting));require(!java.nio.file.Files.isSymbolicLink(d.toPath())&&d.getCanonicalFile().equals(d.getAbsoluteFile()),"noncanonical_media_directory");
        if(!d.exists())require(d.mkdir(),"media_directory_unavailable");
        File f=new File(d,id(media)+suffix);require(!java.nio.file.Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f.getAbsoluteFile())&&f.createNewFile(),"media_file_not_new");
        return f;
    }
    private void beginSegment(Permit permit)throws Exception{
        require(!permit.canceled.get(),"start_canceled");
        String segment=newId(),media=newId();
        // Durable open event before file allocation/hardware. It is not proof of recording.
        store.beforeSegment(permit.meeting,revision(permit.meeting),segment,media);
        File exact=allocate(permit.meeting,media,".m4a");
        synchronized(hardwareMonitor){
            require(currentPermit==permit&&permit.validNow(),"start_canceled_or_foreground_lost");
            Hardware h=new Hardware(permit.meeting,segment,media,exact);hardware=h;h.startAttempted=true;
            recorder.start(exact);require(recorder.microphoneActive(),"microphone_start_unconfirmed");
            if(!permit.validNow()){requestStop(permit.meeting);throw new IOException("start_canceled_or_foreground_lost");}
        }
    }
    /** Dedicated safety/hardware lane, not UI: no disk, journal, validator or camera wait. Exact meeting only. */
    boolean requestStop(String meeting)throws Exception{
        id(meeting);
        synchronized(hardwareMonitor){
            boolean relevant=(currentPermit!=null&&currentPermit.meeting.equals(meeting))||(hardware!=null&&hardware.meeting.equals(meeting));
            if(!relevant)return false;
            if(currentPermit!=null&&currentPermit.meeting.equals(meeting))currentPermit.cancel();
            Hardware h=hardware;
            if(h==null)return !recorder.microphoneActive();
            if(h.stopped)return !recorder.microphoneActive();
            boolean finalized=false;Exception problem=null;
            try{finalized=recorder.stopAndRelease();}
            catch(Exception e){problem=e;}
            if(problem!=null||recorder.microphoneActive()){
                finalized=false;try{recorder.emergencyRelease();}catch(Exception e){if(problem!=null)problem.addSuppressed(e);else problem=e;}
            }
            require(!recorder.microphoneActive(),"microphone_release_unconfirmed");
            h.stopped=true;h.finalized=finalized&&problem==null;h.stopMs=clock.elapsedMs();
            return true; // actual released; journal work is separate
        }
    }
    boolean microphoneActive(){return recorder.microphoneActive();}
    private Hardware hardwareFor(String meeting)throws IOException{
        synchronized(hardwareMonitor){if(hardware==null)return null;require(hardware.meeting.equals(meeting)&&hardware.stopped&&!recorder.microphoneActive(),"hardware_not_stopped");return hardware;}
    }
    private void clearStopped(Hardware h){synchronized(hardwareMonitor){if(hardware==h&&h.stopped)hardware=null;}}
    private long closeSegment(String meeting)throws Exception{
        Hardware h=hardwareFor(meeting);if(h==null)return -1;
        require(h.startAttempted&&h.finalized,"unvalidated_recorder_stop");
        JSONObject descriptor=validatedDescriptor(h.file,h.media,"audio");
        store.closedSegment(meeting,revision(meeting),h.segment,descriptor,h.stopMs,true);
        clearStopped(h);return h.stopMs;
    }
    private void assertStoppedFor(String meeting)throws Exception{
        requestStop(meeting);require(!recorder.microphoneActive(),"microphone_release_unconfirmed");
    }
    /**
     * Capture a point timestamp under the same short hardware-only monitor
     * that publishes release. Journal operations never hold this monitor.
     * Later release cannot precede this observed point in the monotonic clock.
     */
    private long observePoint(){synchronized(hardwareMonitor){return clock.elapsedMs();}}
    private boolean drainStopBefore(String meeting,long observed)throws Exception{
        boolean precedes;
        synchronized(hardwareMonitor){
            precedes=hardware!=null&&hardware.meeting.equals(meeting)&&hardware.stopped&&hardware.stopMs<=observed;
        }
        if(precedes){
            long release=closeSegment(meeting);
            require(release>=0,"no_live_segment");
            store.paused(meeting,revision(meeting),release,true);
        }
        return precedes;
    }
    void pause(String meeting)throws Exception{
        onWorker();assertStoppedFor(meeting);requireRuntime(meeting); // hardware first even if disk corrupt
        try{long release=closeSegment(meeting);if(release<0&&"PAUSED".equals(status(meeting)))return;require(release>=0,"no_live_segment");store.paused(meeting,revision(meeting),release,true);}
        catch(Exception e){failClosed(meeting,e);throw e;}
    }
    Finish finish(String meeting)throws Exception{
        onWorker();assertStoppedFor(meeting);requireRuntime(meeting); // never wait for pending photo before mic release
        try{
            long release=closeSegment(meeting);
            if(photoOutstanding(meeting)){
                if(release>=0)store.paused(meeting,revision(meeting),release,true);
                return Finish.PHOTO_PENDING;
            }
            store.seal(meeting,revision(meeting),true);
            synchronized(hardwareMonitor){if(currentPermit!=null&&currentPermit.meeting.equals(meeting))currentPermit=null;}
            releaseRuntime(meeting);return Finish.SEALED;
        }catch(Exception e){failClosed(meeting,e);throw e;}
    }
    private static final class PhotoStopped extends IOException {
        PhotoStopped(){super("photo_canceled_by_stop");}
    }
    Photo requestPhoto(String meeting,boolean foregroundConfirmed,boolean userRequested)throws Exception{
        onWorker();requireRuntime(meeting);require(foregroundConfirmed&&userRequested&&pendingPhoto==null,"photo_consent_or_pending");
        camera.preflight(meeting); // bounded admission before journal mutation; no hardware lock
        // Paused companion capture is explicitly owner-initiated; it never opens
        // the microphone. Keep the existing live-capture stop-race path below.
        if("PAUSED".equals(status(meeting))){
            synchronized(hardwareMonitor){require(hardware==null&&!recorder.microphoneActive(),"paused_photo_requires_stopped_mic");}
            try{
                String photo=newId(),media=newId();
                JSONObject opened=store.beforePhotoAt(meeting,revision(meeting),photo,media,observePoint());
                File f=allocate(meeting,media,".jpg");
                Photo ticket=new Photo(meeting,photo,media,f,opened.getLong("monotonic_end_ms"));pendingPhoto=ticket;
                camera.request(ticket);return ticket;
            }catch(Exception failure){failClosed(meeting,failure);throw failure;}
        }
        long observed;
        synchronized(hardwareMonitor){
            require(hardware!=null&&hardware.meeting.equals(meeting)&&!hardware.stopped&&recorder.microphoneActive(),"photo_requires_live_capture");
            observed=clock.elapsedMs();
        }
        try{
            // Safety stop winning the observation/drain race is not a
            // capture failure. A failed drain still follows failClosed.
            if(drainStopBefore(meeting,observed))throw new PhotoStopped();
            String photo=newId(),media=newId();
            JSONObject opened=store.beforePhotoAt(meeting,revision(meeting),photo,media,observed);
            long request=opened.getLong("monotonic_end_ms");File f=allocate(meeting,media,".jpg");
            Photo ticket=new Photo(meeting,photo,media,f,request);pendingPhoto=ticket;
            boolean stopped;
            synchronized(hardwareMonitor){
                require(hardware!=null&&hardware.meeting.equals(meeting),"photo_hardware_conflict");
                stopped=hardware.stopped;
                if(!stopped)require(recorder.microphoneActive(),"photo_hardware_unconfirmed");
            }
            if(stopped){
                // A request already committed but never exposed to camera:
                // positively confirm our new file is empty, close valid audio
                // at real stop time, then cancel the exact unlaunched ticket.
                long canceled=observePoint();
                require(f.isFile()&&f.length()==0,"uncertain_photo_requires_recovery");
                require(drainStopBefore(meeting,canceled),"photo_stop_unconfirmed");
                store.emptyPhotoCanceledAt(meeting,revision(meeting),photo,true,canceled);
                pendingPhoto=null;throw new PhotoStopped();
            }
            // Future UI port must recheck ticket/foreground at launch; do not
            // hold hardware monitor across its potentially blocking callback.
            camera.request(ticket);return ticket;
        }catch(PhotoStopped stopped){throw stopped;}
        catch(Exception e){failClosed(meeting,e);throw e;}
    }
    void photoResult(Photo ticket,boolean saved,boolean confirmedEmpty,long callbackMs)throws Exception{
        onWorker();require(ticket!=null,"stale_photo_result");requireRuntime(ticket.meeting);
        // No stale result can alter a new or interrupted capture.
        require(pendingPhoto==ticket,"stale_photo_result");
        try{
            JSONObject outstanding=pendingPhotoEvent(ticket.meeting);
            require(outstanding!=null&&ticket.photo.equals(outstanding.getString("photo_id"))&&ticket.media.equals(outstanding.getString("media_id")),"pending_photo_journal_conflict");
            require(callbackMs>=ticket.requestMs&&callbackMs<=observePoint(),"invalid_photo_callback_time");
            // For a callback observed before stop, its earlier end timestamp
            // belongs before release even if validation finishes later.
            drainStopBefore(ticket.meeting,callbackMs);
            if(saved){
                JSONObject descriptor=validatedDescriptor(ticket.file,ticket.media,"photo");
                store.savedPhoto(ticket.meeting,revision(ticket.meeting),ticket.photo,descriptor,ticket.requestMs,callbackMs);
            }else{
                require(confirmedEmpty&&ticket.file.isFile()&&ticket.file.length()==0,"uncertain_photo_requires_recovery");
                store.emptyPhotoCanceledAt(ticket.meeting,revision(ticket.meeting),ticket.photo,true,callbackMs);
            }
            pendingPhoto=null;
        }catch(Exception e){failClosed(ticket.meeting,e);throw e;}
    }
    private JSONObject pendingPhotoEvent(String meeting)throws Exception{
        JSONArray events=store.readView(meeting).getJSONArray("events");JSONObject pending=null;
        for(int i=0;i<events.length();i++){
            JSONObject e=events.getJSONObject(i);String type=e.getString("type");
            if(type.equals("photo_requested"))pending=e.getJSONObject("payload");
            else if(type.equals("photo_saved")||type.equals("photo_canceled")||type.equals("interrupted"))pending=null;
        }
        return pending;
    }
    private boolean photoOutstanding(String meeting)throws Exception{return pendingPhotoEvent(meeting)!=null;}
    JSONObject note(String meeting,String text)throws Exception{
        onWorker();requireRuntime(meeting);
        try{long observed=observePoint();drainStopBefore(meeting,observed);return store.noteAt(meeting,revision(meeting),newId(),text,observed);}
        catch(Exception e){failClosed(meeting,e);throw e;}
    }
    JSONObject bookmark(String meeting,String label)throws Exception{
        onWorker();requireRuntime(meeting);
        try{long observed=observePoint();drainStopBefore(meeting,observed);return store.bookmarkAt(meeting,revision(meeting),newId(),label,observed);}
        catch(Exception e){failClosed(meeting,e);throw e;}
    }
    void interrupt(String meeting,String reason)throws Exception{
        onWorker();assertStoppedFor(meeting);requireRuntime(meeting); // never claim interruption while hardware still live
        store.interrupted(meeting,revision(meeting),reason,true);clearAfterInterrupt(meeting);
    }
    private void clearAfterInterrupt(String meeting){
        synchronized(hardwareMonitor){if(hardware!=null&&hardware.meeting.equals(meeting)&&hardware.stopped)hardware=null;if(currentPermit!=null&&currentPermit.meeting.equals(meeting))currentPermit=null;}
        if(pendingPhoto!=null&&pendingPhoto.meeting.equals(meeting))pendingPhoto=null;
    }
    private void failClosed(String meeting,Exception original){
        try{
            assertStoppedFor(meeting);
            String state=status(meeting);
            if(!state.equals("SEALED")&&!state.equals("INTERRUPTED"))store.interrupted(meeting,revision(meeting),"unknown",true);
            clearAfterInterrupt(meeting);
        }catch(Exception secondary){original.addSuppressed(secondary);}
    }
    void reconcileCold(String meeting)throws Exception{
        onWorker();synchronized(hardwareMonitor){require(hardware==null&&currentPermit==null&&!recorder.microphoneActive(),"not_cold_stopped");}
        claimRuntime(meeting);store.reconcileStopped(meeting,true); // never opens recorder
        if("SEALED".equals(status(meeting)))releaseRuntime(meeting);
    }
    void recover(String meeting,Collection<String> exactExcluded,boolean confirmed)throws Exception{
        onWorker();requireRuntime(meeting);require(confirmed&&!recorder.microphoneActive(),"explicit_stopped_recovery_required");
        synchronized(hardwareMonitor){require(hardware==null,"hardware_recovery_pending");}
        store.recovered(meeting,revision(meeting),exactExcluded,true);
    }
    /** Explicit stopped service teardown; raw and journal remain for cold recovery. */
    void detachStoppedForRecovery(String meeting)throws Exception{
        onWorker();requireRuntime(meeting);assertStoppedFor(meeting);clearAfterInterrupt(meeting);releaseRuntime(meeting);
    }
    private static String checksum(File f)throws Exception{
        require(f.isFile()&&f.getCanonicalFile().equals(f.getAbsoluteFile())&&f.length()>0&&f.length()<=1024L*1024*1024,"invalid_media_file");
        MessageDigest digest=MessageDigest.getInstance("SHA-256");long size=f.length(),read=0;
        try(InputStream in=new FileInputStream(f)){byte[] buf=new byte[65536];int n;while((n=in.read(buf))!=-1){read+=n;require(read<=size,"media_changed");digest.update(buf,0,n);}}
        require(read==size&&f.length()==size,"media_changed");StringBuilder text=new StringBuilder();for(byte b:digest.digest())text.append(String.format(Locale.ROOT,"%02x",b&255));return text.toString();
    }
    private JSONObject validatedDescriptor(File file,String media,String kind)throws Exception{
        long size=file.length();String before=checksum(file);
        Validation facts=validator.validate(file,kind); // off UI; actual format/duration validator not wired
        require(facts!=null&&facts.verified&&("audio".equals(kind)?"audio/mp4".equals(facts.mime)&&facts.durationMs>0:"image/jpeg".equals(facts.mime)),"media_format_unverified");
        String after=checksum(file);require(before.equals(after)&&size==file.length(),"media_changed");
        JSONObject descriptor=new JSONObject().put("media_id",media).put("mime",facts.mime).put("size_bytes",size).put("sha256",after).put("validated",true);
        if("audio".equals(kind))descriptor.put("duration_ms",facts.durationMs);return descriptor;
    }
}
