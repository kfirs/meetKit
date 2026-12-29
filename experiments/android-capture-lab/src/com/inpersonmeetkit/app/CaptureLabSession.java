package com.inpersonmeetkit.app;

import android.content.Context;
import android.os.SystemClock;
import android.app.NotificationManager;
import android.content.pm.PackageManager;
import android.Manifest;
import android.os.Build;
import java.time.Instant;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;

/** Process-only gesture/dispatch observations, never a second durable authority. */
final class CaptureLabSession {
    static final String TENANT="ae84fb24-c5c0-4399-aaa5-2d03e5a09f24",SOURCE="26d6e12b-d1ed-4327-9cca-37a8c8018bef";
    private static final String PROCESS_EPOCH=UUID.randomUUID().toString();
    static final NativeTimeline.Clock CLOCK=new NativeTimeline.Clock(){
        public long elapsedMs(){return SystemClock.elapsedRealtime();}
        public Instant utc(){return Instant.now();}
        public String epoch(){return PROCESS_EPOCH;}
    };
    static volatile Run current;
    static volatile boolean inspectionBusy,provisioningPassed;
    static volatile String idleMessage="No capture started. Recording is local only.";
    static final class Gesture{
        final AtomicBoolean valid=new AtomicBoolean(true);
        void cancel(){valid.set(false);}
    }
    static final class Run{
        final String id=UUID.randomUUID().toString(),token=UUID.randomUUID().toString();
        final CaptureLabDiagnostics diagnostics=new CaptureLabDiagnostics();
        volatile Gesture gesture;
        volatile CanonicalCaptureLifecycle lane;
        volatile CaptureLabRecorder recorder;
        volatile boolean terminal,stopping,serviceStarted,diagnosticSaved,canonicalSealConfirmed;
        boolean stopScheduled,wantFinish,wantInterrupt,sealClaimed;
        volatile String state="STARTING",detail="Waiting for the visible foreground service.";
        volatile long startedMs,stopMs,stopRequestedMs;
        Run(Gesture gesture){this.gesture=gesture;}
        void cancelGesture(){Gesture g=gesture;if(g!=null)g.cancel();}
        synchronized boolean queueStop(boolean finish,boolean interrupt){
            if(sealClaimed||terminal)return false;
            cancelGesture();wantFinish|=finish;wantInterrupt|=interrupt;
            if(stopScheduled)return false;
            stopScheduled=true;stopping=true;return true;
        }
        synchronized boolean completePauseIfNoEscalation(){
            if(wantFinish||wantInterrupt)return false;
            stopping=false;stopScheduled=false;return true;
        }
        // Atomic dispatch cutoff, only after physical release, callback drain,
        // successful segment close and explicit Finish. No disk under this lock.
        synchronized boolean claimSeal(boolean signalsClean){
            if(!signalsClean)wantInterrupt=true;
            if(!wantFinish||wantInterrupt||sealClaimed||terminal)return false;
            sealClaimed=true;return true;
        }
        synchronized void allowReleaseRetry(){stopping=false;stopScheduled=false;}
    }
    static synchronized Run newRun(Gesture g){
        if(inspectionBusy||current!=null&&(!current.terminal||current.serviceStarted))return null;
        current=new Run(g);return current;
    }
    static synchronized boolean beginInspection(){
        if(inspectionBusy||current!=null&&(!current.terminal||current.serviceStarted))return false;
        inspectionBusy=true;return true;
    }
    static synchronized void endInspection(){inspectionBusy=false;}
    static boolean permissions(Context context){
        try{
            return context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED
                &&(Build.VERSION.SDK_INT<33||context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED)
                &&context.getSystemService(NotificationManager.class).areNotificationsEnabled();
        }catch(RuntimeException e){return false;}
    }
    static CanonicalMeetingStore store(Context c){return new CanonicalMeetingStore(c,CLOCK,TENANT,SOURCE);}
}
