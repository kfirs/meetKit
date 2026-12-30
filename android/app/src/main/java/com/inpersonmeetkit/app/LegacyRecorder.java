package com.inpersonmeetkit.app;

import android.content.Context;
import android.media.*;
import android.os.*;
import java.io.File;
import java.io.IOException;
import java.util.concurrent.*;
import java.util.function.Consumer;
import static com.inpersonmeetkit.app.CaptureDiagnostic.*;

/** One exact native generation, own input only; separate event/physical stop lanes. */
final class LegacyRecorder {
    final String meeting,generation;
    private final Context context;
    private final LegacyInputSignals signals;
    private final CaptureDiagnostic.Latch diagnostic=new CaptureDiagnostic.Latch();
    interface Admission {Code check();}
    private MediaRecorder nativeRecorder;
    private AudioManager.AudioRecordingCallback callback;
    private HandlerThread events;
    private LegacyStopFence stopFence;
    private boolean createUnknown;
    private volatile boolean stopRequested,drainVerified;
    private FutureTask<MediaRecorder> pendingCreate;
    LegacyRecorder(Context c,String meeting,String generation,Consumer<LegacyRecorder> reportFault){this.context=c;this.meeting=meeting;this.generation=generation;signals=new LegacyInputSignals(g->{diagnostic.record(fromInput(g.reason()));reportFault.accept(this);});}
    Code failureCode(){return diagnostic.first();}
    synchronized boolean released(){return !createUnknown&&(nativeRecorder==null||(stopFence!=null&&stopFence.released()));}
    synchronized boolean inputConfirmed(){return !stopRequested&&!signals.faulted()&&!released();}
    synchronized boolean cleanStop(){return stopFence!=null&&stopFence.clean();}
    void requestStop(){stopRequested=true;signals.stopping();}
    void visibilityLost(){requestStop();signals.fail(LegacyInputSignals.Cause.NOTICE_LOST);}
    synchronized void start(File f,Admission visiblePermit)throws Exception{
        boolean success=false;Code stage=Code.RECORDER_CREATE_FAILED;
        try{
        if(Build.VERSION.SDK_INT<29)throw new Hold(Code.MIC_OR_NOTIFICATION_PERMISSION_UNAVAILABLE);
        if(stopRequested)throw new Hold(Code.START_CANCELED);if(stopFence!=null||events!=null||createUnknown||!f.isFile()||f.length()!=0)throw new Hold(Code.RECORDER_CREATE_FAILED);
        events=new HandlerThread("meeting-recorder-events");events.start();
        FutureTask<MediaRecorder> create=new FutureTask<>(()->Build.VERSION.SDK_INT>=31?new MediaRecorder(context):new MediaRecorder());
        // Once dispatched, creation must resolve before declaring release. Native
        // creation timeout is an unknown outcome, not a safe stopped receipt.
        if(!new Handler(events.getLooper()).post(create))throw new IOException("recorder event thread unavailable");
        createUnknown=true;pendingCreate=create;
        try{nativeRecorder=create.get(5,TimeUnit.SECONDS);createUnknown=false;pendingCreate=null;}
        catch(ExecutionException failed){createUnknown=false;pendingCreate=null;throw failed;}
        final MediaRecorder r=nativeRecorder;stage=Code.RECORDER_CONFIG_FAILED;
        stopFence=new LegacyStopFence(new LegacyStopFence.Native(){
            public void stop(){r.stop();}
            public void detach(){if(callback!=null){r.unregisterAudioRecordingCallback(callback);callback=null;}}
            public void release(){r.release();}
        });
        r.setOnErrorListener((source,what,extra)->signals.fail(LegacyInputSignals.Cause.NATIVE_ERROR));
        r.setOnInfoListener((source,what,extra)->{if(what==MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED||what==MediaRecorder.MEDIA_RECORDER_INFO_MAX_FILESIZE_REACHED)signals.fail(LegacyInputSignals.Cause.NATIVE_LIMIT);});
        callback=new AudioManager.AudioRecordingCallback(){@Override public void onRecordingConfigChanged(java.util.List<AudioRecordingConfiguration> configs){
            if(configs==null||configs.size()>1){signals.fail(LegacyInputSignals.Cause.INPUT_CONFIG_INVALID);return;}
            AudioRecordingConfiguration own=configs.isEmpty()?null:configs.get(0);
            signals.delivered(own!=null,own!=null&&own.isClientSilenced());
        }};
        r.registerAudioRecordingCallback(signals.executor(),callback);
        r.setAudioSource(MediaRecorder.AudioSource.MIC);r.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
        r.setAudioChannels(1);r.setMaxDuration(60*60*1000);r.setMaxFileSize(64L*1024*1024);r.setAudioEncodingBitRate(64000);r.setAudioSamplingRate(44100);r.setOutputFile(f.getAbsolutePath());
        stage=Code.RECORDER_PREPARE_FAILED;r.prepare();stage=Code.NOTICE_UNAVAILABLE_AT_NATIVE_ADMISSION;
        Code admission=visiblePermit.check();if(admission!=Code.NONE)throw new Hold(admission);
        if(stopRequested||signals.faulted())throw new Hold(signals.faulted()?fromInput(signals.reason()):Code.START_CANCELED);
        stage=Code.NATIVE_START_FAILED;r.start();stopFence.started();stage=Code.OWN_INPUT_UNCONFIRMED;
        LegacyInputSignals.Cause hold=signals.awaitOwnInput(()->{AudioRecordingConfiguration own=r.getActiveRecordingConfiguration();return own==null?LegacyInputSignals.OwnInput.ABSENT:own.isClientSilenced()?LegacyInputSignals.OwnInput.SILENCED:LegacyInputSignals.OwnInput.PRESENT;},SystemClock::elapsedRealtime,Thread::sleep);
        if(hold!=null)throw new Hold(fromInput(hold));
        success=true;
        }catch(Exception error){throw new Hold(diagnostic.record(classify(error,stage)));}finally{if(!success)stopPhysical();}
    }
    synchronized void stopPhysical(){
        requestStop();
        if(createUnknown&&pendingCreate!=null&&pendingCreate.isDone())try{MediaRecorder orphan=pendingCreate.get();orphan.release();createUnknown=false;pendingCreate=null;}catch(ExecutionException failed){createUnknown=false;pendingCreate=null;}catch(InterruptedException interrupted){Thread.currentThread().interrupt();}catch(RuntimeException unknown){/* retain uncertain handle for explicit retry */}
        if(stopFence!=null)stopFence.stop();
        else if(nativeRecorder!=null)try{nativeRecorder.release();nativeRecorder=null;}catch(RuntimeException unknown){/* release remains unconfirmed */}
        if(released()){signals.close();if(events!=null)events.quitSafely();}
    }
    synchronized boolean verifiedRelease(){return drainVerified&&released()&&cleanStop()&&!signals.faulted();}
    boolean drainedClean()throws InterruptedException{
        HandlerThread t; synchronized(this){if(!released()||!cleanStop())return false;t=events;}
        if(t!=null){t.join(3000);if(t.isAlive()){signals.fail(LegacyInputSignals.Cause.DRAIN_TIMEOUT);return false;}}
        boolean confirmed=signals.drain(3000)&&!signals.faulted();if(confirmed)drainVerified=true;return confirmed;
    }
}
