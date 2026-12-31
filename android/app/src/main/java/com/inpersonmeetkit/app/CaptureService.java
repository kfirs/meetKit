package com.inpersonmeetkit.app;

import android.app.*;
import android.content.*;
import android.Manifest;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.os.*;
import org.json.*;
import java.io.File;
import static com.inpersonmeetkit.app.CaptureDiagnostic.*;

/** Native microphone foreground service; metadata worker and independent physical stop lane. */
public class CaptureService extends Service {
    static volatile boolean running=false, busy=false, launchPending=false;
    static volatile String failure="", microphoneMeeting="";
    static volatile boolean inputUnconfirmed;
    static volatile Code failureReason=Code.NONE;
    private final CaptureDiagnostic.Latch diagnostic=new CaptureDiagnostic.Latch();
    static volatile String commandGeneration="", notificationMeeting="";
    private static final Object CONTROL_LOCK=new Object();
    private static final LegacyProcessFence<LegacyRecorder> PROCESS=new LegacyProcessFence<>();
    static boolean processingQuiescent(){synchronized(CONTROL_LOCK){return !running&&!busy&&!launchPending&&!inputUnconfirmed&&microphoneMeeting.isEmpty()&&notificationMeeting.isEmpty()&&PROCESS.current()==null&&!PROCESS.poisoned()&&stagedGesture==null;}}
    private static LegacyStartGesture stagedGesture;
    private static volatile CaptureService instance;
    private boolean recoveryOnly;
    static LegacyStartGesture stageGesture(String meeting,String action,LegacyStartGesture.Tap tap){synchronized(CONTROL_LOCK){
        if(stagedGesture!=null)stagedGesture.revoke();
        if(PROCESS.current()!=null)return null;
        return stagedGesture=tap==null?null:tap.bind(meeting,action,MeetingStore.id(),SystemClock.elapsedRealtime());
    }}
    private static LegacyStartGesture takeGesture(String meeting,String action,String generation){synchronized(CONTROL_LOCK){
        LegacyStartGesture g=stagedGesture;
        if(g==null||!g.matches(meeting,action,generation))return null;
        if(!g.dispatch(meeting,action,generation,SystemClock.elapsedRealtime())){g.revoke();stagedGesture=null;return null;}
        stagedGesture=null;return g;
    }}
    // Called on the main dispatch lane. An unrelated stale command must not
    // consume or retire a still-pending exact visible gesture.
    private static boolean pendingDifferentGesture(String meeting,String action,String generation){synchronized(CONTROL_LOCK){
        LegacyStartGesture g=stagedGesture;
        if(g==null)return false;
        if(!g.pending(SystemClock.elapsedRealtime())){g.revoke();stagedGesture=null;return false;}
        return !g.matches(meeting,action,generation);
    }}
    static void discardGesture(LegacyStartGesture g){synchronized(CONTROL_LOCK){
        if(g!=null){g.revoke();if(stagedGesture==g)stagedGesture=null;}
    }}
    private static void discardMatchingGesture(String meeting,String action,String generation){synchronized(CONTROL_LOCK){
        if(stagedGesture!=null&&stagedGesture.matches(meeting,action,generation))discardGesture(stagedGesture);
    }}
    private HandlerThread workerThread,safetyThread;private Handler worker,safety;
    private volatile boolean shuttingDown, startDispatchInFlight;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final Runnable watch=new Runnable(){public void run(){
        if(instance!=CaptureService.this||shuttingDown)return;
        LegacyRecorder current=recorder;
        if(current==null||!current.meeting.equals(microphoneMeeting))return;
        if(!notificationsVisible()||!notificationPosted())current.visibilityLost();
        if(current==recorder&&current.meeting.equals(microphoneMeeting))main.postDelayed(this,500);
    }};
    private String meeting,segment,when;private volatile LegacyRecorder recorder;private File file;
    // Optional writer state is worker-confined, never reconstructed from disk.
    private ProductLocalCaptureProof.Session productAudioProof;
    private ProductLocalCaptureProof.Provider productLocalProofProvider(){return ProductHebrewTrustRegistry.capture();}
    private LegacyAudioCompletionWriter.Session audioCompletion;private String audioSealInode;
    @Override public void onCreate(){try{
        super.onCreate();synchronized(CONTROL_LOCK){
            instance=this;running=true;busy=true;
            LegacyRecorder retained=PROCESS.current();
            if(retained!=null){if(!PROCESS.adopt(retained,this))throw new IllegalStateException("capture recovery ownership changed");recorder=retained;meeting=retained.meeting;segment=retained.generation;recoveryOnly=true;
                notificationMeeting=meeting;commandGeneration=segment;microphoneMeeting=meeting;inputUnconfirmed=true;
                failure="Previous microphone release unconfirmed. Pause to retry; new recording is blocked.";diagnostic.record(failureReason);recordFailure(Code.RELEASE_UNCONFIRMED);}
        }
        getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel("record","Meeting capture",NotificationManager.IMPORTANCE_LOW));
        workerThread=new HandlerThread("meeting-capture",android.os.Process.THREAD_PRIORITY_BACKGROUND);workerThread.start();worker=new Handler(workerThread.getLooper());
        safetyThread=new HandlerThread("meeting-capture-safety");safetyThread.start();safety=new Handler(safetyThread.getLooper());
        // Reconciliation is release-only: even if the old instance released while
        // adoption was occurring, this instance must retire its recovered handle.
        if(recoveryOnly){LegacyRecorder retained=recorder;retained.requestStop();safety.post(()->stopPhysical(retained));worker.post(()->interrupt(retained.meeting));}
    }finally{LocalChanges.capture();}}
    private Notification notification(String status){
        Intent open=new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP|Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
        PendingIntent p=PendingIntent.getActivity(this,0,open,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        Notification.Builder builder=new Notification.Builder(this,"record").setContentTitle("MeetMeKit").setContentText(status).setSmallIcon(android.R.drawable.ic_btn_speak_now).setContentIntent(p).setOngoing(true)
            .setCategory(Notification.CATEGORY_SERVICE).setVisibility(Notification.VISIBILITY_PRIVATE);
        if(Build.VERSION.SDK_INT>=31)builder.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        // User can release the actual microphone from the notification even while a
        // separate camera Activity owns the screen. There is never a Start/Resume action here.
        String activeMic=microphoneMeeting, owner=notificationMeeting, generation=commandGeneration;
        if(MeetingStore.validId(owner)&&MeetingStore.validId(generation)){
            if(owner.equals(activeMic))builder.addAction(control(owner,generation,"pause",51,"Pause microphone",android.R.drawable.ic_media_pause));
            if(owner.equals(activeMic)||"Paused — microphone stopped".equals(status))builder.addAction(control(owner,generation,"finish",52,"Finish meeting",android.R.drawable.ic_menu_close_clear_cancel));
        }
        return builder.build();
    }
    private Notification.Action control(String owner,String generation,String action,int request,String label,int icon){
        Intent intent=new Intent(this,CaptureService.class).setAction(action).putExtra("meeting",owner).putExtra("generation",generation)
            .setData(android.net.Uri.parse("meetkit://capture/"+owner+"/"+generation+"/"+action));
        PendingIntent pending=PendingIntent.getService(this,request,intent,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Action.Builder(android.graphics.drawable.Icon.createWithResource(this,icon),label,pending).build();
    }
    private void notice(String text){String expected=commandGeneration;main.post(()->{
        if(instance!=this||shuttingDown||!expected.equals(commandGeneration))return;
        if(("Microphone stopped; saving meeting".equals(text)||"Recording meeting".equals(text))&&recorder==null)return;
        // A queued recording update cannot overwrite newer physical stop truth.
        String status="Recording meeting".equals(text)&&(!MeetingStore.validId(microphoneMeeting)||inputUnconfirmed)?
            inputUnconfirmed?"Microphone status unconfirmed — pause now":"Microphone stopped; saving meeting":text;
        try{getSystemService(NotificationManager.class).notify(50,notification(status));}
        catch(RuntimeException unavailable){LegacyRecorder current=recorder;if(current!=null&&current.meeting.equals(microphoneMeeting))current.visibilityLost();}
    });}
    private void recordFailure(Code reason){try{synchronized(CONTROL_LOCK){if(instance==this)failureReason=diagnostic.record(reason);}}finally{LocalChanges.capture();}}
    private void resetDiagnostic(){try{synchronized(CONTROL_LOCK){if(instance==this){diagnostic.reset();failureReason=Code.NONE;}}}finally{LocalChanges.capture();}}
    static void preDispatchFailure(Code reason){try{synchronized(CONTROL_LOCK){if(!running&&PROCESS.current()==null)failureReason=reason;}}finally{LocalChanges.capture();}}
    private void setFailure(String value){try{synchronized(CONTROL_LOCK){if(instance==this)failure=value;}}finally{LocalChanges.capture();}}
    private void retireService(){synchronized(CONTROL_LOCK){if(instance!=this)return;shuttingDown=true;}
        main.post(()->{if(instance==this){stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();}});
    }
    private boolean notificationsVisible(){try{NotificationManager nm=getSystemService(NotificationManager.class);NotificationChannel c=nm.getNotificationChannel("record");return checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED&&nm.areNotificationsEnabled()&&c!=null&&c.getImportance()!=NotificationManager.IMPORTANCE_NONE;}catch(RuntimeException unavailable){return false;}}
    private boolean notificationPosted(){try{for(android.service.notification.StatusBarNotification n:getSystemService(NotificationManager.class).getActiveNotifications())if(n.getId()==50)return true;}catch(RuntimeException unavailable){}return false;}
    private boolean visiblePermit(){return !shuttingDown&&notificationsVisible()&&notificationPosted();}
    private boolean requestedGenerationMatchesOwner(String id,String generation){return MeetingStore.validId(generation)&&generation.equals(commandGeneration)&&notificationMeeting.equals(id);}
    @Override public int onStartCommand(Intent intent,int flags,int startId){try{
        if(intent==null){if(recoveryOnly)worker.post(()->interrupt(meeting));else if(!pendingDifferentGesture(null,null,null)&&!startDispatchInFlight&&recorder==null&&notificationMeeting.isEmpty())stopSelf(startId);return START_NOT_STICKY;}
        final String action=intent.getAction(),id=intent.getStringExtra("meeting"),requestedGeneration=intent.getStringExtra("generation");
        final boolean control="pause".equals(action)||"finish".equals(action);
        final boolean startCommand="start".equals(action)||"resume".equals(action);
        if(recoveryOnly){
            // Recreated service may only retire the exact retained handle, never start or seal.
            LegacyRecorder retained=recorder;
            if(retained!=null&&control&&retained.meeting.equals(id)&&retained.generation.equals(requestedGeneration)){
                retained.requestStop();safety.post(()->stopPhysical(retained));worker.post(()->interrupt(retained.meeting));
            }else if(retained!=null){failure="Previous microphone release unconfirmed. Pause to retry.";notice("Microphone release unconfirmed — pause now");busy=false;launchPending=false;}
            return START_NOT_STICKY;
        }
        LegacyStartGesture gesture=null;
        // Do not suppress an exact active Pause/Finish. Only unrelated commands
        // that would otherwise reject/retire a cold service are ignored here.
        if((startCommand||!control||!requestedGenerationMatchesOwner(id,requestedGeneration))&&pendingDifferentGesture(id,action,requestedGeneration))return START_NOT_STICKY;
        if(!control&&!startCommand){if(!startDispatchInFlight&&recorder==null&&notificationMeeting.isEmpty())stopSelf(startId);return START_NOT_STICKY;}
        if(control&&(!MeetingStore.validId(requestedGeneration)||!requestedGeneration.equals(commandGeneration)||!notificationMeeting.equals(id))){if(!startDispatchInFlight&&recorder==null&&notificationMeeting.isEmpty()){shuttingDown=true;stopSelf(startId);}return START_NOT_STICKY;}
        if(startCommand){
            // Ignore duplicates/stale commands without retiring a valid in-flight start.
            if(shuttingDown||startDispatchInFlight||(busy&&!notificationMeeting.isEmpty())||("start".equals(action)&&!notificationMeeting.isEmpty())){discardMatchingGesture(id,action,requestedGeneration);return START_NOT_STICKY;}
            gesture=takeGesture(id,action,requestedGeneration);
            if(gesture==null||PROCESS.poisoned()){
                if(recorder==null&&PROCESS.current()==null)resetDiagnostic();recordFailure(PROCESS.poisoned()?Code.RELEASE_UNCONFIRMED:Code.FOREGROUND_GESTURE_UNAVAILABLE);
                failure="Foreground recording gesture unavailable; microphone did not start.";launchPending=false;busy=false;
                if(recorder==null&&PROCESS.current()==null&&notificationMeeting.isEmpty()){shuttingDown=true;stopSelf(startId);}
                else notice(recorder!=null?(inputUnconfirmed?"Microphone status unconfirmed — pause now":"Recording meeting"):"Paused — microphone stopped");return START_NOT_STICKY;
            }
            resetDiagnostic();
            try{
                if(Build.VERSION.SDK_INT<29||!notificationsVisible())throw new Hold(Code.MIC_OR_NOTIFICATION_PERMISSION_UNAVAILABLE);
                // Ordinary service start comes only from a visible owner action;
                // promote ACCEPTED gestures, never rejected ones. OS admission may still fail.
                startForeground(50,notification("Preparing microphone…"),ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
                if(!notificationsVisible())throw new Hold(Code.MIC_OR_NOTIFICATION_PERMISSION_UNAVAILABLE);
            }
            catch(Exception e){recordFailure(classify(e,Code.FOREGROUND_START_REJECTED));failure="Microphone start unavailable; recording did not start.";launchPending=false;busy=false;
                if(recorder==null&&PROCESS.current()==null&&notificationMeeting.isEmpty()){meeting=id;shuttingDown=true;stopSelf(startId);}
                else notice("Paused — microphone stopped");return START_NOT_STICKY;}
        }
        if(startCommand)startDispatchInFlight=true;
        busy=true;launchPending=false;
        // Physical stop is independent of the worker and every store lock.
        LegacyRecorder current=recorder;
        if(("pause".equals(action)||"finish".equals(action))&&current!=null&&current.meeting.equals(id)&&current.generation.equals(requestedGeneration)){current.requestStop();safety.post(()->stopPhysical(current));}
        LegacyStartGesture dispatch=gesture;worker.post(()->handle(action,id,requestedGeneration,dispatch));
        return START_NOT_STICKY; // OS must never silently resume a killed capture.
    }finally{LocalChanges.capture();}}
    private void handle(String action,String id,String requestedGeneration,LegacyStartGesture gesture){try{
        String failedId=meeting;Code stage=Code.OWNER_OR_JOURNAL_UNAVAILABLE;
        PowerManager.WakeLock verificationWake=null;
        try{
            if(("pause".equals(action)||"finish".equals(action))&&(!commandGeneration.equals(requestedGeneration)||!notificationMeeting.equals(id)))return;
            // Fallback/receipt: if the safety lane has not yet run, stop the exact
            // in-memory generation before reading or writing any durable state.
            LegacyRecorder current=recorder;boolean stopping=("pause".equals(action)||"finish".equals(action))&&current!=null&&current.meeting.equals(id)&&current.generation.equals(requestedGeneration);
            if(stopping){stopPhysical(current);if(!current.released())throw new Hold(Code.RELEASE_UNCONFIRMED);}
            if(shuttingDown)return;
            if(!MeetingStore.validId(id)||!id.equals(MeetingStore.active(this))){
                // Exact observed mic owner may always stop, even if the durable
                // owner record is unavailable or disagrees. Never start/resume
                // against a mismatched owner; release and retain local media.
                if(("pause".equals(action)||"finish".equals(action))&&id!=null&&id.equals(meeting)&&(stopping||id.equals(microphoneMeeting))){recordFailure(Code.OWNER_OR_JOURNAL_UNAVAILABLE);interrupt(id);return;}
                if(meeting==null){recordFailure(Code.OWNER_OR_JOURNAL_UNAVAILABLE);retireService();}return;
            }
            JSONObject m=MeetingStore.load(this,id);if(instance!=this||shuttingDown)return;String state=m.optString("state");setFailure("");
            if(stopping&&!"recording".equals(state)&&!"paused".equals(state)){recordFailure(Code.OWNER_OR_JOURNAL_UNAVAILABLE);interrupt(id);return;}
            if(!"start".equals(action)&&!"resume".equals(action)&&meeting==null){interrupt(id);return;}
            // Never delay the independent physical stop. CPU protection is only
            // best effort during bounded verification/commit, not a capture permit.
            if(("pause".equals(action)||"finish".equals(action))&&id.equals(meeting)&&microphoneMeeting.isEmpty()&&(current==null||current.released()))verificationWake=acquireVerificationWake();
            if("start".equals(action)||"resume".equals(action)){
                boolean resuming="resume".equals(action);
                if(gesture==null||!gesture.fresh(SystemClock.elapsedRealtime())||PROCESS.poisoned()){
                    recordFailure(PROCESS.poisoned()?Code.RELEASE_UNCONFIRMED:Code.GESTURE_EXPIRED_BEFORE_RECORD);if(resuming){setFailure("Foreground recording gesture expired; tap Resume again.");notice("Paused — microphone stopped");return;}
                    failedId=id;throw new Hold(Code.GESTURE_EXPIRED_BEFORE_RECORD);
                }
                if(!FoundationPolicy.canBegin(action,state,meeting!=null,id.equals(meeting),recorder!=null,m.optBoolean("consent"))){
                    if(recorder!=null)notice(inputUnconfirmed?"Microphone status unconfirmed — pause now":"Recording meeting");else if(meeting==null){recordFailure(Code.OWNER_OR_JOURNAL_UNAVAILABLE);interrupt(id);}return;
                }
                if(resuming&&m.has("open_photo")){setFailure("Resolve the pending photo before resuming.");notice("Paused — microphone stopped");return;}
                meeting=id;failedId=id;setFailure("");
                if(!resuming){
                    audioCompletion=LegacyAudioSealPlatform.begin(this,id);productAudioProof=null;
                    if(audioCompletion==null&&!LegacyAudioSealPlatform.qualified(this)){
                        productAudioProof=ProductLocalCaptureProof.beginIfAvailable(productLocalProofProvider(),gesture,SystemClock::elapsedRealtime,Boolean.FALSE.equals(m.opt("automatic_upload")));
                        if(productAudioProof!=null)audioCompletion=productAudioProof.writer;
                    }
                }
                begin(gesture);
                if(shuttingDown)throw new Hold(Code.SERVICE_STOPPED);
                if(resuming)MeetingStore.addText(this,id,"break","Resume");
                MeetingStore.state(this,id,"recording");notice("Recording meeting");
            }else if("pause".equals(action)&&FoundationPolicy.canPause(state,id.equals(meeting),stopping||id.equals(microphoneMeeting))){
                pauseCapture(id);
            }else if("finish".equals(action)&&id.equals(meeting)&&("recording".equals(state)||"paused".equals(state))){
                if("recording".equals(state)&&(!stopping||current==null||!current.released()))throw new Hold(Code.RELEASE_UNCONFIRMED);
                stage=Code.SEAL_FAILED;if(!MeetingStore.beginFinishing(this,id)){
                    // A stale Finish click is still an explicit stop request: stop the
                    // live microphone, but never seal/upload before the photo resolves.
                    if(FoundationPolicy.canPause(state,id.equals(meeting),stopping||id.equals(microphoneMeeting)))pauseCapture(id);
                    setFailure("Microphone stopped. Return from camera or resolve the pending photo locally before finishing.");return;
                }
                end("Microphone stopped; saving meeting");
                if(shuttingDown)throw new Hold(Code.SERVICE_STOPPED);
                // Optional proof preparation: physical microphone release has
                // already happened. Extra bounded file reads never run on UI.
                LegacyAudioCompletionWriter.Prepared audioSeal=null;
                LegacyAudioCompletionWriter.FinishGuard sealGuard=null;
                if(audioCompletion!=null&&audioCompletion.available()){
                    final ProductLocalCaptureProof.Session product=productAudioProof;
                    if(product==null)sealGuard=LegacyAudioSealPlatform.finishGuard(this,id,()->audioSealStopped(id));
                    else sealGuard=new LegacyAudioCompletionWriter.FinishGuard(){
                        public String installation(){return product.original.installation;}
                        public boolean released(){return product.available()&&audioSealStopped(id);}
                        public boolean current(java.util.List<LegacyAudioCompletionWriter.Closed> exact,boolean hashBytes)throws Exception{return product.available()&&LegacyAudioSealPlatform.current(CaptureService.this,id,exact,hashBytes);}
                    };
                    try{audioSeal=audioCompletion.prepare(MeetingStore.load(this,id),MeetingStore.active(this),sealGuard.installation(),sealGuard.released(),sealGuard::current);}catch(Exception unavailable){audioCompletion.invalidate();}
                }
                if(shuttingDown)throw new Hold(Code.SERVICE_STOPPED);
                // Arm a persistent job before publishing the pending sealed manifest.
                // A job that starts early must wait while this service is finishing.
                boolean auto=MeetingStore.load(this,id).optBoolean("automatic_upload");boolean armed=!auto||UploadJob.scheduleMeeting(this,id);
                MeetingStore.finish(this,id,audioSeal,sealGuard,productAudioProof);
                if(productAudioProof!=null)try{productAudioProof.publishAfterFinish(new AndroidProductLocalCaptureSource(this));}catch(RuntimeException unavailable){/* optional proof never changes ordinary Finish */}
                productAudioProof=null;audioCompletion=null;meeting=null;synchronized(CONTROL_LOCK){if(instance==this&&notificationMeeting.equals(id)){notificationMeeting="";commandGeneration="";}}
                if(!armed)setFailure("Meeting saved. Upload scheduling failed; use Retry approved deliveries.");
                retireService();
            }
        }catch(Exception e){recordFailure(classify(e,stage));interrupt(failedId!=null?failedId:id);}
        finally{
            if(verificationWake!=null)try{if(verificationWake.isHeld())verificationWake.release();}catch(RuntimeException ignored){/* timed lease will expire */}
            synchronized(CONTROL_LOCK){if(instance==this)busy=false;
                if("start".equals(action)||"resume".equals(action))startDispatchInFlight=false;}
        }
    }finally{LocalChanges.capture();}}
    private PowerManager.WakeLock acquireVerificationWake(){
        PowerManager.WakeLock lock=null;
        try{lock=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"MeetMeKit:seal");lock.setReferenceCounted(false);lock.acquire(330000L);return lock;}
        catch(RuntimeException unavailable){if(lock!=null)try{if(lock.isHeld())lock.release();}catch(RuntimeException ignored){}return null;}
    }
    private void pauseCapture(String id)throws Exception{
        LegacyRecorder current=recorder;if(current==null)throw new Hold(Code.STOP_OR_INPUT_DRAIN_FAILED);
        stopPhysical(current);if(!current.released())throw new Hold(Code.RELEASE_UNCONFIRMED);
        // Only after physical release may this path touch the store.
        MeetingStore.state(this,id,"pausing");end("Paused — microphone stopped; saving segment");
        MeetingStore.addText(this,id,"break","Pause");MeetingStore.state(this,id,"paused");notice("Paused — microphone stopped");
    }
    private void begin(LegacyStartGesture gesture)throws Exception{try{
        // The foreground notification must actually be posted before opening mic.
        long until=SystemClock.elapsedRealtime()+1500;
        while(!shuttingDown&&notificationsVisible()&&!notificationPosted()&&SystemClock.elapsedRealtime()<until)Thread.sleep(50);
        if(shuttingDown)throw new Hold(Code.SERVICE_STOPPED);
        if(!notificationsVisible())throw new Hold(Code.MIC_OR_NOTIFICATION_PERMISSION_UNAVAILABLE);
        if(!notificationPosted())throw new Hold(Code.NOTIFICATION_NOT_POSTED);
        if(gesture==null||!gesture.fresh(SystemClock.elapsedRealtime())||!gesture.meeting.equals(meeting))throw new Hold(Code.GESTURE_EXPIRED_BEFORE_RECORD);
        try{segment=gesture.generation;when=MeetingStore.now();file=MeetingStore.asset(this,meeting,segment+".m4a");
            MeetingStore.openSegment(this,meeting,segment,when); // durable before recorder opens output
            if(!file.createNewFile())throw new java.io.IOException("Fresh segment unavailable");
        }catch(Exception unavailable){throw new Hold(Code.SEGMENT_OPEN_FAILED);}
        audioSealInode=null;
        if(audioCompletion!=null&&audioCompletion.available())try{audioSealInode=LegacyAudioSealPlatform.captureInode(this,meeting,segment,file);}catch(Exception unavailable){audioCompletion.invalidate();}
        LegacyRecorder current=new LegacyRecorder(this,meeting,segment,g->{
            synchronized(CONTROL_LOCK){if(instance!=this||!PROCESS.ownedBy(g,this)||recorder!=g||!commandGeneration.equals(g.generation))return;recordFailure(g.failureCode());inputUnconfirmed=true;g.requestStop();failure=interruptionMessage(g.failureCode());}
            safety.post(()->{if(recorder==g)stopPhysical(g);});
            worker.postAtFrontOfQueue(()->{if(recorder==g)interrupt(g.meeting);});LocalChanges.capture();
        });
        synchronized(CONTROL_LOCK){if(instance!=this)throw new Hold(Code.SERVICE_STOPPED);if(!PROCESS.claim(current,this))throw new Hold(Code.RELEASE_UNCONFIRMED);recorder=current;notificationMeeting=meeting;commandGeneration=segment;microphoneMeeting=meeting;inputUnconfirmed=true;}notice("Confirming microphone input…");main.removeCallbacks(watch);main.post(watch);
        current.start(file,()->{
            if(shuttingDown)return Code.SERVICE_STOPPED;
            if(!visiblePermit())return Code.NOTICE_UNAVAILABLE_AT_NATIVE_ADMISSION;
            return gesture.admit(SystemClock.elapsedRealtime())?Code.NONE:Code.GESTURE_EXPIRED_AT_NATIVE_ADMISSION;
        });
        synchronized(current){if(shuttingDown||current.released())throw new Hold(shuttingDown?Code.SERVICE_STOPPED:current.failureCode()==Code.NONE?Code.START_CANCELED:current.failureCode());synchronized(CONTROL_LOCK){if(instance!=this||!PROCESS.ownedBy(current,this)||recorder!=current||!commandGeneration.equals(current.generation)||!current.inputConfirmed())throw new Hold(current.failureCode()==Code.NONE?Code.START_CANCELED:current.failureCode());inputUnconfirmed=false;}}
        notice("Recording meeting");
    }finally{LocalChanges.capture();}}
    private void stopPhysical(LegacyRecorder current){try{
        boolean released;
        synchronized(current){current.stopPhysical();released=current.released();
            synchronized(CONTROL_LOCK){
                if(instance!=this||!PROCESS.ownedBy(current,this)||recorder!=current||!commandGeneration.equals(current.generation)||!notificationMeeting.equals(current.meeting))return;
                if(released){microphoneMeeting="";inputUnconfirmed=false;}
                else{PROCESS.poison(current,this);recordFailure(Code.RELEASE_UNCONFIRMED);inputUnconfirmed=true;failure="Microphone release unconfirmed. Pause again; local files retained.";}
            }
        }
        notice(released?"Microphone stopped; saving meeting":"Microphone release unconfirmed — pause now");
    }finally{LocalChanges.capture();}}
    private void end(String stoppedNotice)throws Exception{
        LegacyRecorder current=recorder;if(current==null)return;
        stopPhysical(current);
        if(!current.drainedClean())throw new Hold(current.failureCode()==Code.NONE?Code.STOP_OR_INPUT_DRAIN_FAILED:current.failureCode());
        notice(stoppedNotice);
        LegacyAacValidator.Validation validation=null;
        try{
            if(file==null||file.length()<=0)throw new java.io.IOException("Missing segment");
            if(audioCompletion!=null&&audioCompletion.available()){
                File proofTarget=null;try{proofTarget=LegacyAudioSealPlatform.target(this,meeting,segment);}catch(Exception unavailable){}
                validation=LegacyAacValidator.observed(file,proofTarget);
            }else LegacyAacValidator.validate(file);
        }catch(Exception invalid){throw new Hold(Code.AAC_VALIDATION_FAILED);}
        try{
            JSONObject item=MeetingStore.media(segment,"audio",file,when);
            if(validation!=null&&validation.originalDigest!=null&&!validation.originalDigest.equals(item.getString("sha256")))throw new java.io.IOException("Audio changed after verification");
            MeetingStore.closeSegment(this,meeting,item);
            if(audioCompletion!=null&&audioCompletion.available()){
                LegacyAudioCompletionWriter.Closed proof=null;
                try{if(validation!=null)proof=LegacyAudioSealPlatform.close(this,meeting,segment,current,audioSealInode,validation.decoded);}catch(Exception unavailable){}
                audioCompletion.committed(proof,item);
            }
        }catch(Exception invalid){throw new Hold(Code.SEGMENT_COMMIT_FAILED);}file=null;audioSealInode=null;synchronized(CONTROL_LOCK){if(recorder==current){if(!PROCESS.retire(current,this,true)&&audioCompletion!=null)audioCompletion.invalidate();recorder=null;}}
    }
    private boolean audioSealStopped(String id){synchronized(CONTROL_LOCK){return instance==this&&!shuttingDown&&!recoveryOnly&&id.equals(meeting)&&recorder==null&&PROCESS.current()==null&&!inputUnconfirmed&&microphoneMeeting.isEmpty()&&id.equals(notificationMeeting);}}
    private boolean release(){LegacyRecorder current=recorder;if(current==null)return true;stopPhysical(current);if(!current.released()){PROCESS.poison(current,this);return false;}synchronized(CONTROL_LOCK){if(recorder==current){PROCESS.retire(current,this,true);recorder=null;}}return true;}
    private static String interruptionMessage(Code code){
        if(code==Code.NOTICE_LOST)return "Recording notice unavailable. Capture stopped or stopping; review retained audio. No automatic upload.";
        if(code==Code.OWN_INPUT_SILENCED||code==Code.OWN_INPUT_ABSENT)return "Microphone input interrupted. Capture stopped or stopping; review retained audio. No automatic upload.";
        return "Capture interrupted. Review the retained local files; no automatic upload.";
    }
    private void interrupt(String id){try{
        if(productAudioProof!=null)productAudioProof.invalidate();productAudioProof=null;audioCompletion=null;audioSealInode=null;setFailure(interruptionMessage(diagnostic.first()));
        boolean released=false;try{released=release();}catch(RuntimeException ignored){}if(!released)recordFailure(Code.RELEASE_UNCONFIRMED);try{if(MeetingStore.validId(id))MeetingStore.interrupt(this,id);}catch(Exception ignored){recordFailure(Code.OWNER_OR_JOURNAL_UNAVAILABLE);}recordFailure(Code.UNKNOWN);
        synchronized(CONTROL_LOCK){if(instance!=this)return;launchPending=false;busy=false;
            if(released){if(notificationMeeting.equals(id)){notificationMeeting="";commandGeneration="";}}
            else inputUnconfirmed=true;
        }
        if(released)retireService();else notice("Microphone release unconfirmed — pause now");
    }finally{LocalChanges.capture();}}
    @Override public void onDestroy(){try{
        shuttingDown=true;main.removeCallbacks(watch);
        LegacyRecorder current=recorder;
        if(current!=null){PROCESS.poison(current,this);recordFailure(Code.SERVICE_STOPPED);}if(current!=null&&safety!=null){current.requestStop();safety.post(()->stopPhysical(current));}
        if(worker!=null)worker.postAtFrontOfQueue(()->{
            try{release();if(MeetingStore.validId(meeting))MeetingStore.interrupt(this,meeting);}catch(Exception ignored){}
            finally{
                synchronized(CONTROL_LOCK){if(instance==this){
                    LegacyRecorder retained=PROCESS.current();
                    if(retained!=null){PROCESS.poison(retained,this);running=true;inputUnconfirmed=true;microphoneMeeting=retained.meeting;notificationMeeting=retained.meeting;commandGeneration=retained.generation;failure="Microphone release unconfirmed. Pause to retry; new recording blocked.";}
                    else{running=false;inputUnconfirmed=false;microphoneMeeting="";notificationMeeting="";commandGeneration="";}
                    busy=false;launchPending=false;instance=null;
                }}
                LocalChanges.capture();workerThread.quitSafely();if(safetyThread!=null)safetyThread.quitSafely();
            }
        });
        super.onDestroy();
    }finally{LocalChanges.capture();}}
    @Override public IBinder onBind(Intent i){return null;}
}
