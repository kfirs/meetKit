package com.inpersonmeetkit.app;

import android.content.Context;
import android.media.*;
import android.os.*;
import java.io.File;
import java.io.IOException;
import java.util.concurrent.*;
import java.util.function.Consumer;

/** Real mic port; solely reachable by a consented lab foreground service. */
final class CaptureLabRecorder implements CanonicalCaptureLifecycle.Recorder {
    private final Context context;
    private final Consumer<CaptureLabInputSignals> fault;
    private volatile MediaRecorder nativeRecorder;
    private volatile CaptureLabInputSignals signals;
    private volatile HandlerThread nativeEventThread;
    private AudioManager.AudioRecordingCallback savedCallback;
    private volatile boolean maybeActive;
    CaptureLabRecorder(Context context,Consumer<CaptureLabInputSignals> fault){this.context=context;this.fault=fault;}
    boolean isCurrent(CaptureLabInputSignals candidate){return signals==candidate;}
    boolean currentFault(){CaptureLabInputSignals g=signals;return g!=null&&g.faulted();}
    /** After physical release only: drain accepted own snapshots and native listener thread. */
    boolean drainStoppedSignals()throws Exception{
        if(maybeActive)throw new IOException("release_unknown");
        CaptureLabInputSignals g=signals;HandlerThread thread=nativeEventThread;
        if(g==null)return true;
        if(thread!=null){thread.join(3000);if(thread.isAlive()){g.fail();return false;}}
        return g.drain(3000)&&!g.faulted();
    }
    @Override public synchronized void start(File exactFile)throws Exception{
        if(nativeRecorder!=null||maybeActive||!exactFile.isFile()||exactFile.length()!=0)throw new IOException("recorder_not_fresh");
        // Previous recorder generation must be cleanly released and drained.
        if(!drainStoppedSignals())throw new IOException("prior_input_signal_unknown");
        CaptureLabInputSignals g=new CaptureLabInputSignals(fault);signals=g;
        HandlerThread eventThread=new HandlerThread("capture-lab-recorder-events");nativeEventThread=eventThread;eventThread.start();
        FutureTask<MediaRecorder> create=new FutureTask<>(()->Build.VERSION.SDK_INT>=31?new MediaRecorder(context):new MediaRecorder());
        try{
            if(!new Handler(eventThread.getLooper()).post(create))throw new IOException("recorder_event_thread_unavailable");
            nativeRecorder=create.get(5,TimeUnit.SECONDS);
        }catch(Exception e){create.cancel(true);g.close();eventThread.quitSafely();throw e;}
        MediaRecorder r=nativeRecorder;
        // Unknown outcome is treated as active until release returns.
        maybeActive=true;
        try{
            r.setOnErrorListener((source,what,extra)->g.fail());
            r.setOnInfoListener((source,what,extra)->{
                if(what==MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED||what==MediaRecorder.MEDIA_RECORDER_INFO_MAX_FILESIZE_REACHED)g.fail();
            });
            savedCallback=new AudioManager.AudioRecordingCallback(){
                @Override public void onRecordingConfigChanged(java.util.List<AudioRecordingConfiguration> configs){
                    // Camera/media types not enumerated. This MediaRecorder's
                    // own registration supplies only its configuration.
                    if(configs==null||configs.size()>1){g.fail();return;}
                    AudioRecordingConfiguration own=configs.isEmpty()?null:configs.get(0);
                    g.delivered(own!=null,own!=null&&own.isClientSilenced());
                }
            };
            r.registerAudioRecordingCallback(g.executor(),savedCallback);
            r.setAudioSource(MediaRecorder.AudioSource.MIC);r.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);r.setAudioChannels(1);
            r.setAudioSamplingRate(16000);r.setAudioEncodingBitRate(48000);
            r.setMaxDuration(60*60*1000);r.setMaxFileSize(64L*1024*1024);
            r.setOutputFile(exactFile.getAbsolutePath());r.prepare();r.start();
            AudioRecordingConfiguration own=r.getActiveRecordingConfiguration();
            if(own==null||own.isClientSilenced()||g.faulted())throw new IOException("own_input_unconfirmed_or_silenced");
            g.confirmed();
        }catch(Exception error){
            try{releaseOnly();}catch(Exception release){error.addSuppressed(release);}
            throw error;
        }
    }
    private synchronized void releaseOnly()throws Exception{
        CaptureLabInputSignals g=signals;if(g!=null)g.stopping();
        MediaRecorder r=nativeRecorder;
        if(r==null){if(maybeActive)throw new IOException("release_unknown");return;}
        r.release(); // retain unknown-active flag if release throws
        nativeRecorder=null;maybeActive=false;
        try{
            if(savedCallback!=null)r.unregisterAudioRecordingCallback(savedCallback);
        }catch(RuntimeException error){if(g!=null)g.fail();}
        finally{
            savedCallback=null;
            // Unregister returns before closing admission. Already admitted
            // snapshots still run, including pre-stop silence.
            if(g!=null)g.close();
            HandlerThread thread=nativeEventThread;if(thread!=null)thread.quitSafely();
        }
    }
    @Override public synchronized boolean stopAndRelease()throws Exception{
        CaptureLabInputSignals g=signals;if(g!=null)g.stopping();
        MediaRecorder r=nativeRecorder;
        if(r==null){if(maybeActive)throw new IOException("release_unknown");return false;}
        boolean finalized=false;
        try{r.stop();finalized=true;}finally{releaseOnly();}
        return finalized;
    }
    @Override public void emergencyRelease()throws Exception{releaseOnly();}
    @Override public boolean microphoneActive(){return maybeActive;}
}
