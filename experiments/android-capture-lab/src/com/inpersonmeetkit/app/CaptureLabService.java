package com.inpersonmeetkit.app;

import android.app.*;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.*;
import org.json.*;
import java.io.IOException;
import java.util.concurrent.*;
import static com.inpersonmeetkit.app.CaptureLabSession.*;
import static com.inpersonmeetkit.app.CaptureLabDiagnostics.*;

/** Separate, non-exported, START_NOT_STICKY microphone foreground service. */
public final class CaptureLabService extends Service {
    static final String START="lab.start",RESUME="lab.resume",PAUSE="lab.pause",FINISH="lab.finish";
    private static final String CHANNEL="capture_lab_recording";private static final int NOTICE=875;
    private Handler main,work;private HandlerThread worker;private ExecutorService safety;private volatile Run run;
    private volatile boolean retiring;
    private final Runnable watch=new Runnable(){public void run(){
        Run r=run;
        if(r!=null&&!r.terminal&&!retiring){
            if((!notificationsVisible()||r.state.equals("RECORDING")&&!notificationPosted())&&!r.stopping&&(r.state.equals("RECORDING")||r.state.equals("STARTING"))){r.diagnostics.failure(Step.FOREGROUND_SERVICE,Cause.NOTICE_LOST);stop(r,false,true);}
            main.postDelayed(this,300);
        }
    }};
    @Override public void onCreate(){
        super.onCreate();main=new Handler(getMainLooper());worker=new HandlerThread("capture-lab-journal");worker.start();work=new Handler(worker.getLooper());
        safety=Executors.newSingleThreadExecutor(a->new Thread(a,"capture-lab-safety"));
    }
    @Override public IBinder onBind(Intent intent){return null;}
    @Override public int onStartCommand(Intent i,int flags,int startId){
        Run r=current;
        if(i==null||r==null||r.terminal||!r.token.equals(i.getStringExtra("token"))){if(run==null)stopSelf(startId);return START_NOT_STICKY;}
        String action=i.getAction();
        if(START.equals(action)&&run==null){
            r.diagnostics.at(Step.FOREGROUND_SERVICE);
            if(r.gesture==null||!r.gesture.valid.get()||!permissions(this)){
                r.diagnostics.failure(Step.FOREGROUND_SERVICE,r.gesture==null||!r.gesture.valid.get()?Cause.GESTURE_EXPIRED:Cause.PERMISSION_MISSING);r.terminal=true;r.state="NOT STARTED";r.detail="Foreground consent or visible notification permission unavailable.";work.post(()->persistStopped(r,Outcome.NOT_STARTED));stopSelf(startId);return START_NOT_STICKY;
            }
            try{
                NotificationManager nm=getSystemService(NotificationManager.class);
                nm.createNotificationChannel(new NotificationChannel(CHANNEL,"Visible recording",NotificationManager.IMPORTANCE_LOW));
                if(Build.VERSION.SDK_INT>=34)startForeground(NOTICE,notification(r),ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);else startForeground(NOTICE,notification(r));
                // Permission + channel + foreground notification before recorder construction.
                if(!notificationsVisible())throw new SecurityException("notification_channel_blocked");
                run=r;r.serviceStarted=true;main.post(watch);
                Gesture startGesture=r.gesture;work.post(()->startLocal(r,startGesture,false));
            }catch(Exception e){
                r.diagnostics.failure(Step.FOREGROUND_SERVICE,Cause.FGS_REJECTED);r.cancelGesture();r.state="NOT STARTED";r.terminal=true;r.detail="Foreground microphone service could not be started visibly.";work.post(()->persistStopped(r,Outcome.NOT_STARTED));stopSelf(startId);
            }
        }else if(run==r&&!retiring){
            if(PAUSE.equals(action))stop(r,false,false);
            else if(FINISH.equals(action))stop(r,true,false);
            else if(RESUME.equals(action)&&r.state.equals("PAUSED")&&!r.stopping&&r.gesture!=null&&r.gesture.valid.get()&&permissions(this)&&notificationsVisible()){
                r.state="STARTING";Gesture g=r.gesture;update(r);work.post(()->startLocal(r,g,true));
            }
        }
        return START_NOT_STICKY;
    }
    private boolean notificationsVisible(){
        try{
            NotificationManager nm=getSystemService(NotificationManager.class);NotificationChannel c=nm.getNotificationChannel(CHANNEL);
            return permissions(this)&&c!=null&&c.getImportance()!=NotificationManager.IMPORTANCE_NONE;
        }catch(RuntimeException e){return false;}
    }
    private boolean notificationPosted(){
        try{
            for(android.service.notification.StatusBarNotification s:getSystemService(NotificationManager.class).getActiveNotifications())
                if(s.getId()==NOTICE)return true;
        }catch(RuntimeException ignored){}
        return false;
    }
    private Notification notification(Run r){
        Intent open=new Intent(this,CaptureLabActivity.class);
        PendingIntent content=PendingIntent.getActivity(this,80,open,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder n=new Notification.Builder(this,CHANNEL).setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle("MeetKit Capture Lab · "+r.state).setContentText(r.detail).setContentIntent(content).setOngoing(true)
            .setCategory(Notification.CATEGORY_SERVICE).setVisibility(Notification.VISIBILITY_PRIVATE)
            .setOnlyAlertOnce(true);
        if(Build.VERSION.SDK_INT>=31)n.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        if(!r.terminal){
            n.addAction(new Notification.Action.Builder(android.R.drawable.ic_media_pause,"Pause / release mic",pending(r,PAUSE,81)).build());
            n.addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel,"Finish / release mic",pending(r,FINISH,82)).build());
        }
        return n.build();
    }
    private PendingIntent pending(Run r,String action,int code){
        Intent i=new Intent(this,CaptureLabService.class).setAction(action).setData(android.net.Uri.parse("meetkit-capture-lab:"+r.token+"/"+action)).putExtra("token",r.token);
        return PendingIntent.getService(this,code,i,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
    }
    private void update(Run r){main.post(()->{
        if(run==r&&!retiring&&!r.terminal){
            try{getSystemService(NotificationManager.class).notify(NOTICE,notification(r));}
            catch(RuntimeException e){stop(r,false,true);}
        }
    });}
    private boolean allowed(Run r,Gesture g){
        return run==r&&!r.terminal&&!retiring&&!r.stopping&&g.valid.get()&&r.gesture==g&&notificationsVisible();
    }
    private void startLocal(Run r,Gesture g,boolean resume){
        try{
            r.diagnostics.at(Step.START_GESTURE);long waitUntil=CLOCK.elapsedMs()+2500;
            while(allowed(r,g)&&!notificationPosted()&&CLOCK.elapsedMs()<waitUntil)Thread.sleep(50);
            if(!allowed(r,g)||!notificationPosted()){
                Cause cause=!g.valid.get()?Cause.GESTURE_EXPIRED:!permissions(this)?Cause.PERMISSION_MISSING:!notificationsVisible()?Cause.NOTICE_LOST:!notificationPosted()?Cause.NOTICE_NOT_POSTED:Cause.START_CANCELED;
                r.diagnostics.failure(Step.START_GESTURE,cause);throw new IOException("start_gesture_or_visible_notification_unconfirmed");
            }
            if(!resume){
                if(!CaptureLabSession.provisioningPassed)throw new IOException("store_unavailable");
                r.diagnostics.at(Step.STORE_PROVISION);CanonicalMeetingStore store=store(this);
                store.initializeNewStore(true); // explicit owner Start only, never startup
                r.diagnostics.at(Step.RUNTIME_PATH);CaptureLabRecorder recorder=new CaptureLabRecorder(this,r.diagnostics,signal->main.post(()->{
                    // Old callback generations must never stop resumed audio.
                    if(r.recorder!=null&&r.recorder.isCurrent(signal))stop(r,false,true);
                }));
                r.recorder=recorder;
                r.lane=new CanonicalCaptureLifecycle(store,CLOCK,recorder,ticket->{throw new IOException("camera_disabled");},new CaptureLabValidator(r.diagnostics),Thread.currentThread());
            }
            CanonicalCaptureLifecycle.Permit permit=new CanonicalCaptureLifecycle.Permit(r.id,true,true,()->allowed(r,g)&&notificationPosted());
            if(resume)r.lane.resume(permit);else r.lane.start(permit,"Consented synthetic capture check");
            if(!r.lane.microphoneActive())throw new IOException("mic_not_observed");
            r.startedMs=CLOCK.elapsedMs();if(!r.stopping){r.diagnostics.at(Step.RECORDING);r.state="RECORDING";r.detail="Microphone active. Pause or Finish in the notification.";update(r);}
        }catch(Exception error){r.diagnostics.failureCurrent(error);r.detail="Start was rejected or interrupted; raw data retained if present.";stop(r,false,true);}
    }
    /** Physical stop before queued journal/codec work, including notification actions. */
    private void stop(Run r,boolean finish,boolean interrupted){
        if(run!=r||r.terminal||retiring)return;
        synchronized(r){
            if(!r.queueStop(finish,interrupted))return;r.stopRequestedMs=CLOCK.elapsedMs();r.diagnostics.at(Step.STOP_REQUEST);r.state="STOPPING";r.detail="Releasing microphone — do not assume stopped yet.";
        }update(r);
        try{safety.execute(()->{
            boolean released;
            try{
                CanonicalCaptureLifecycle lane=r.lane;
                released=lane==null||(lane.requestStop(r.id)||!lane.microphoneActive())&&!lane.microphoneActive();
            }catch(Exception failure){r.diagnostics.failureCurrent(failure);released=false;}
            if(!released){
                r.diagnostics.failure(Step.RECORDER_RELEASE,Cause.RELEASE_UNKNOWN);r.state="RELEASE UNKNOWN";r.detail="Microphone release not confirmed. Tap Finish again or stop the app in Android.";update(r);r.allowReleaseRetry();return;
            }
            r.stopMs=CLOCK.elapsedMs();r.diagnostics.fact(Fact.STOP_DISPATCH_MS,Math.max(0,r.stopMs-r.stopRequestedMs));r.state="FINALIZING";r.detail="Microphone released. Verifying local audio.";update(r);
            work.post(()->finalizeLocal(r));
        });}catch(RejectedExecutionException e){r.state="RELEASE UNKNOWN";r.detail="Safety worker unavailable. Stop the app in Android.";update(r);}
    }
    private void finalizeLocal(Run r){
        if(run!=r||retiring||r.terminal)return;
        try{
            if(r.lane==null){
                r.state="NOT STARTED";r.detail="No recording opened.";retire(r);return;
            }
            if(r.lane.microphoneActive())throw new IOException("hardware_not_stopped");
            CanonicalMeetingStore store=store(this);
            // Consume all accepted generation-specific own snapshots after
            // release/unregister. Do this on journal worker, never safety.
            r.diagnostics.at(Step.INPUT_DRAIN);boolean clean=r.recorder!=null&&r.recorder.drainStoppedSignals();
            boolean interrupted;
            synchronized(r){if(!clean)r.wantInterrupt=true;interrupted=r.wantInterrupt;}
            if(!interrupted){
                // Separate potentially slow decode/close from final seal.
                // A new interruption during validation must still win.
                r.diagnostics.at(Step.SEGMENT_CLOSE);
                // Optional numeric timing evidence, never authority and never
                // a prerequisite for successful canonical validation.
                try{JSONArray es=store.readView(r.id).getJSONArray("events");
                    for(int k=es.length()-1;k>=0;k--){JSONObject e=es.getJSONObject(k);
                        if("segment_opened".equals(e.getString("type"))){r.diagnostics.fact(Fact.SEGMENT_SPAN_UPPER_MS,r.stopMs-e.getLong("monotonic_end_ms"));break;}}
                }catch(Exception ignored){}
                try{r.lane.pause(r.id);}catch(Exception failure){
                    Cause code=CaptureLabDiagnostics.classify(failure);
                    if(code==Cause.CANONICAL_DURATION||code==Cause.STORE_CLOCK||code==Cause.STORE_ATOMIC||code==Cause.STORE_REVISION||code==Cause.RECORDER_STOP_NOT_FINALIZED||code==Cause.MEDIA_CHANGED)r.diagnostics.failure(Step.SEGMENT_CLOSE,code);
                    else r.diagnostics.failureCurrent(failure);
                    throw failure;
                }
                r.diagnostics.at(Step.INPUT_DRAIN);clean=r.recorder.drainStoppedSignals();
                synchronized(r){if(!clean||r.recorder.currentFault())r.wantInterrupt=true;interrupted=r.wantInterrupt;}
            }
            if(interrupted){interruptStopped(r,store);return;}
            r.diagnostics.at(Step.JOURNAL_READ);JSONObject v=store.readView(r.id);String paused=summary(v)+" Tap visible Resume with fresh consent.";
            boolean seal,again;
            synchronized(r){
                seal=r.claimSeal(clean&&!r.recorder.currentFault());
                again=r.wantInterrupt;
                if(!seal&&!again&&r.completePauseIfNoEscalation()){
                    r.diagnostics.at(Step.COMPLETE);r.state="PAUSED";r.detail=paused;
                }
            }
            if(again){interruptStopped(r,store);return;}
            if(seal){
                // claimSeal is the dispatch cutoff. No outstanding accepted
                // input callback; no decode left; mic is physically stopped.
                r.diagnostics.at(Step.JOURNAL_SEAL);if(r.lane.finish(r.id)!=CanonicalCaptureLifecycle.Finish.SEALED)throw new IOException("unexpected_photo");
                r.canonicalSealConfirmed=true;r.diagnostics.fact(Fact.SEAL_METHOD_RETURNED,1);
                JSONObject sealed=store.readView(r.id);r.diagnostics.at(Step.COMPLETE);r.state="SEALED";r.detail=summary(sealed);retire(r);
            }else {persistStopped(r,Outcome.PAUSED);update(r);}
        }catch(Exception e){
            r.diagnostics.failureCurrent(e);
            if(r.lane!=null&&r.lane.microphoneActive()){
                r.state="RELEASE UNKNOWN";r.detail="Release not confirmed. Stop the app in Android.";r.allowReleaseRetry();update(r);return;
            }
            r.state="REVIEW REQUIRED";r.detail="Microphone released; local journal, input or AAC validation failed. Existing bytes retained.";
            if(r.lane!=null)try{r.lane.detachStoppedForRecovery(r.id);}catch(Exception ignored){}
            retire(r);
        }
    }
    private void interruptStopped(Run r,CanonicalMeetingStore store)throws Exception{
        r.diagnostics.at(Step.INTERRUPTION);String durable=store.readView(r.id).getString("status");
        if(!"INTERRUPTED".equals(durable)&&!"SEALED".equals(durable))r.lane.interrupt(r.id,"unknown");
        r.state="INTERRUPTED";r.detail="Microphone released. Input unavailable or interrupted. Inspect retained local recording before another test.";
        r.lane.detachStoppedForRecovery(r.id);retire(r);
    }
    static String summary(JSONObject view)throws Exception{
        JSONArray events=view.getJSONArray("events");long duration=0,bytes=0;int count=0;
        for(int i=0;i<events.length();i++){JSONObject e=events.getJSONObject(i);
            if("segment_closed".equals(e.getString("type"))){JSONObject m=e.getJSONObject("payload").getJSONObject("media");duration+=m.getLong("duration_ms");bytes+=m.getLong("size_bytes");count++;}
        }
        return count+" verified segment(s); "+(duration/1000.0)+" s decoded AAC; "+bytes+" bytes; journal rev "+view.getInt("revision")+". Local only.";
    }
    private void persistStopped(Run r,Outcome outcome){
        // Not an authority or an alternate journal. Observe this exact
        // run only; if projection fails, keep a separate outcome receipt.
        if(r.lane!=null&&r.lane.microphoneActive())return;
        Durable durable=r.canonicalSealConfirmed?Durable.SEALED:Durable.UNKNOWN;
        try{
            JSONObject v=store(this).readView(r.id);
            durable=Durable.valueOf(v.getString("status"));
            JSONArray events=v.getJSONArray("events");long duration=0,bytes=0;int count=0;
            for(int i=0;i<events.length();i++){JSONObject e=events.getJSONObject(i);
                if("segment_closed".equals(e.getString("type"))){JSONObject m=e.getJSONObject("payload").getJSONObject("media");duration+=m.getLong("duration_ms");bytes+=m.getLong("size_bytes");count++;}
            }
            r.diagnostics.fact(Fact.VERIFIED_SEGMENTS,count);r.diagnostics.fact(Fact.VERIFIED_TOTAL_MS,duration);
            r.diagnostics.fact(Fact.VERIFIED_TOTAL_BYTES,bytes);r.diagnostics.fact(Fact.JOURNAL_REVISION,v.getInt("revision"));
        }catch(Exception ignored){}
        r.diagnosticSaved=CaptureLabDiagnosticReceipt.save(this,r,outcome,durable);
    }
    private void retire(Run r){
        Outcome outcome;
        if("SEALED".equals(r.state))outcome=Outcome.SEALED;
        else if("INTERRUPTED".equals(r.state))outcome=Outcome.INTERRUPTED;
        else if("NOT STARTED".equals(r.state))outcome=Outcome.NOT_STARTED;
        else outcome=Outcome.REVIEW_REQUIRED;
        persistStopped(r,outcome);
        r.terminal=true;r.stopping=false;retiring=true;
        main.post(()->{main.removeCallbacks(watch);stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();});
    }
    @Override public void onTaskRemoved(Intent rootIntent){
        Run r=run;if(r!=null&&!r.terminal)stop(r,false,true);super.onTaskRemoved(rootIntent);
    }
    @Override public void onDestroy(){
        main.removeCallbacks(watch);
        Run r=run;
        if(r!=null&&!r.terminal){
            synchronized(r){r.cancelGesture();if(!r.sealClaimed)r.wantInterrupt=true;}
            // OS owns final release on process death. This best-effort fallback
            // must never auto-resume or claim durable closure.
            try{safety.execute(()->{
                try{if(r.lane!=null)r.lane.requestStop(r.id);}catch(Exception ignored){}
                work.post(()->{try{if(r.lane!=null&&!r.lane.microphoneActive())r.lane.detachStoppedForRecovery(r.id);}catch(Exception ignored){}finally{if(r.lane==null||!r.lane.microphoneActive()){persistStopped(r,Outcome.REVIEW_REQUIRED);r.serviceStarted=false;}worker.quitSafely();}});
            });}catch(RejectedExecutionException ignored){}
            r.diagnostics.failure(Step.INTERRUPTION,Cause.UNKNOWN);r.state="REVIEW REQUIRED";r.detail="Service ended; physical release must be confirmed before another test. Never auto-resumes.";r.terminal=true;
        }else {if(r!=null)r.serviceStarted=false;worker.quitSafely();}
        safety.shutdown();super.onDestroy();
    }
}
