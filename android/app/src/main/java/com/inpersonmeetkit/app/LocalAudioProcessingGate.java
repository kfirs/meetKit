package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.IOException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/** Actual store-monitor admission for a single local processing owner. Capture blocks
 * processing, but capture requests can cancel it and require a fresh deliberate tap.
 * This candidate never launches microphone or processing by itself. */
final class LocalAudioProcessingGate {
    static final class Lease {
        private static final int OPEN=0,CANCELED=1,PUBLISH_CLAIMED=2;
        private final AtomicInteger terminal=new AtomicInteger(OPEN);
        private final AtomicBoolean cancelRequested=new AtomicBoolean();
        private Lease(){}
        // Exactly one CAS wins against publication. No lock on UI cancellation.
        void cancel(){terminal.compareAndSet(OPEN,CANCELED);cancelRequested.set(true);}
        boolean canceled(){return cancelRequested.get()||terminal.get()==CANCELED;}
        boolean publicationClaimed(){return terminal.get()==PUBLISH_CLAIMED;}
        boolean claimPublication(){return terminal.compareAndSet(OPEN,PUBLISH_CLAIMED);}
    }
    private static volatile Lease active;
    private static volatile boolean unknownRelease;
    static boolean cancelBeforeCapture(){
        Lease current=active;if(current!=null){current.cancel();LocalChanges.processing();return false;}
        return !unknownRelease;
    }
    static void requireCaptureAdmission()throws IOException{
        if(!Thread.holdsLock(MeetingStore.class)||!cancelBeforeCapture())throw new IOException("local_processing_release_required");
    }
    private static boolean idle(Context c)throws Exception{
        if(!Thread.holdsLock(MeetingStore.class)||!MeetingStore.legacyPreference(c).isEmpty()||!CaptureService.processingQuiescent())return false;
        return !CaptureOwnership.provisionedOrRequired(c)||CaptureOwnership.current(c).mode==CaptureOwnership.Mode.NONE;
    }
    static Lease begin(Context c,boolean explicitOwnerRequest)throws Exception{try{
        synchronized(MeetingStore.class){
            if(!explicitOwnerRequest||active!=null||unknownRelease||!idle(c))throw new IOException("local_processing_unavailable");
            return active=new Lease();
        }
    }finally{LocalChanges.processing();}}
    static boolean currentFast(Lease lease){return lease!=null&&lease==active&&!lease.canceled()&&!unknownRelease;}
    static boolean current(Context c,Lease lease)throws Exception{
        // All actual store mutation is excluded by this same monitor. A pending
        // capture may cancel a lease and cannot allocate a new owner concurrently.
        synchronized(MeetingStore.class){return lease!=null&&lease==active&&!lease.canceled()&&!unknownRelease&&idle(c);}
    }
    static void cancel(Lease lease){try{if(lease!=null&&lease==active)lease.cancel();}finally{LocalChanges.processing();}}
    // Called under raw-store CAS immediately before the immutable atomic move.
    // Cancellation before claim wins; after claim an outcome may be durable
    // and must be re-opened explicitly if the caller is no longer current.
    static void claimPublication(Context c,Lease lease)throws Exception{try{
        synchronized(MeetingStore.class){
            if(lease==null||lease!=active||unknownRelease||!idle(c)||!lease.claimPublication())throw new IOException("publication_canceled_before_claim");
        }
    }finally{LocalChanges.processing();}}
    static void release(Lease lease,boolean nativeReleaseVerified)throws IOException{try{
        synchronized(MeetingStore.class){
            if(lease==null||lease!=active)throw new IOException("local_processing_stale");
            if(!nativeReleaseVerified){lease.cancel();unknownRelease=true;throw new IOException("local_processing_restart_required");}
            active=null;
        }
    }finally{LocalChanges.processing();}}
}
