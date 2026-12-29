package com.inpersonmeetkit.app;

import android.app.*;
import android.content.*;
import android.Manifest;
import android.content.pm.PackageManager;
import android.os.*;
import org.json.*;
import java.io.File;

/** Native microphone foreground service; metadata worker and independent physical stop lane. */
public class CaptureService extends Service {
    static volatile boolean running=false, busy=false, launchPending=false;
    static volatile String failure="", microphoneMeeting="";
    static volatile boolean inputUnconfirmed;
    static volatile String commandGeneration="", notificationMeeting="";
    private static final Object CONTROL_LOCK=new Object();
    private static final LegacyProcessFence<LegacyRecorder> PROCESS=new LegacyProcessFence<>();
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
        if(g==null||!g.dispatch(meeting,action,generation,SystemClock.elapsedRealtime()))return null;
        stagedGesture=null;return g;
    }}
    private HandlerThread workerThread,safetyThread;private Handler worker,safety;
    private volatile boolean shuttingDown;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final Runnable watch=new Runnable(){public void run(){
        if(instance!=CaptureService.this||shuttingDown)return;
        LegacyRecorder current=recorder;
        if(current==null||!current.meeting.equals(microphoneMeeting))return;
        if(!notificationsVisible()||!notificationPosted())current.visibilityLost();
        if(current==recorder&&current.meeting.equals(microphoneMeeting))main.postDelayed(this,500);
    }};
    private String meeting,segment,when;private volatile LegacyRecorder recorder;private File file;
    @Override public void onCreate(){
        super.onCreate();synchronized(CONTROL_LOCK){
            instance=this;running=true;busy=true;
            LegacyRecorder retained=PROCESS.current();
            if(retained!=null){if(!PROCESS.adopt(retained,this))throw new IllegalStateException("capture recovery ownership changed");recorder=retained;meeting=retained.meeting;segment=retained.generation;recoveryOnly=true;
                notificationMeeting=meeting;commandGeneration=segment;microphoneMeeting=meeting;inputUnconfirmed=true;
                failure="Previous microphone release unconfirmed. Pause to retry; new recording is blocked.";}
        }
        getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel("record","Meeting capture",NotificationManager.IMPORTANCE_LOW));
        workerThread=new HandlerThread("meeting-capture",android.os.Process.THREAD_PRIORITY_BACKGROUND);workerThread.start();worker=new Handler(workerThread.getLooper());
        safetyThread=new HandlerThread("meeting-capture-safety");safetyThread.start();safety=new Handler(safetyThread.getLooper());
        // Reconciliation is release-only: even if the old instance released while
        // adoption was occurring, this instance must retire its recovered handle.
        if(recoveryOnly){LegacyRecorder retained=recorder;retained.requestStop();safety.post(()->stopPhysical(retained));worker.post(()->interrupt(retained.meeting));}
    }
    private Notification notification(String status){
        Intent open=new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP|Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
        PendingIntent p=PendingIntent.getActivity(this,0,open,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        Notification.Builder builder=new Notification.Builder(this,"record").setContentTitle("MeetMeKit").setContentText(status).setSmallIcon(android.R.drawable.ic_btn_speak_now).setContentIntent(p).setOngoing(true);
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
    private void setFailure(String value){synchronized(CONTROL_LOCK){if(instance==this)failure=value;}}
    private void retireService(){synchronized(CONTROL_LOCK){if(instance!=this)return;shuttingDown=true;}
        main.post(()->{if(instance==this){stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();}});
    }
    private boolean notificationsVisible(){try{NotificationManager nm=getSystemService(NotificationManager.class);NotificationChannel c=nm.getNotificationChannel("record");return checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED&&nm.areNotificationsEnabled()&&c!=null&&c.getImportance()!=NotificationManager.IMPORTANCE_NONE;}catch(RuntimeException unavailable){return false;}}
    private boolean notificationPosted(){try{for(android.service.notification.StatusBarNotification n:getSystemService(NotificationManager.class).getActiveNotifications())if(n.getId()==50)return true;}catch(RuntimeException unavailable){}return false;}
    private boolean visiblePermit(){return !shuttingDown&&notificationsVisible()&&notificationPosted();}
    @Override public int onStartCommand(Intent intent,int flags,int startId){
        if(intent==null){if(recoveryOnly)worker.post(()->interrupt(meeting));else stopSelf();return START_NOT_STICKY;}
        final String action=intent.getAction(),id=intent.getStringExtra("meeting"),requestedGeneration=intent.getStringExtra("generation");
        final boolean control="pause".equals(action)||"finish".equals(action);
        if(recoveryOnly){
            // Recreated service may only retire the exact retained handle, never start or seal.
            LegacyRecorder retained=recorder;
            if(retained!=null&&control&&retained.meeting.equals(id)&&retained.generation.equals(requestedGeneration)){
                retained.requestStop();safety.post(()->stopPhysical(retained));worker.post(()->interrupt(retained.meeting));
            }else if(retained!=null){failure="Previous microphone release unconfirmed. Pause to retry.";notice("Microphone release unconfirmed — pause now");busy=false;launchPending=false;}
            return START_NOT_STICKY;
        }
        LegacyStartGesture gesture=null;
        if(control&&(!MeetingStore.validId(requestedGeneration)||!requestedGeneration.equals(commandGeneration)||!notificationMeeting.equals(id))){if(recorder==null&&notificationMeeting.isEmpty()){shuttingDown=true;stopSelf();}return START_NOT_STICKY;}
        if("start".equals(action)||"resume".equals(action)){
            gesture=takeGesture(id,action,requestedGeneration);
            if(gesture==null||PROCESS.poisoned()){
                failure="Foreground recording gesture unavailable; microphone did not start.";launchPending=false;busy=false;
                if("start".equals(action)&&recorder==null&&PROCESS.current()==null){shuttingDown=true;stopSelf(startId);}
                else notice(recorder!=null?(inputUnconfirmed?"Microphone status unconfirmed — pause now":"Recording meeting"):"Paused — microphone stopped");return START_NOT_STICKY;
            }
            try{startForeground(50,notification("Preparing microphone…"));if(!notificationsVisible())throw new SecurityException("visible recording permission unavailable");}
            catch(Exception e){failure="Microphone start unavailable; recording did not start.";launchPending=false;busy=false;
                if("start".equals(action)&&recorder==null&&PROCESS.current()==null){meeting=id;shuttingDown=true;stopSelf(startId);}
                else notice("Paused — microphone stopped");return START_NOT_STICKY;}
        }
        busy=true;launchPending=false;
        // Physical stop is independent of the worker and every store lock.
        LegacyRecorder current=recorder;
        if(("pause".equals(action)||"finish".equals(action))&&current!=null&&current.meeting.equals(id)&&current.generation.equals(requestedGeneration)){current.requestStop();safety.post(()->stopPhysical(current));}
        LegacyStartGesture dispatch=gesture;worker.post(()->handle(action,id,requestedGeneration,dispatch));
        return START_NOT_STICKY; // OS must never silently resume a killed capture.
    }
    private void handle(String action,String id,String requestedGeneration,LegacyStartGesture gesture){
        String failedId=meeting;
        try{
            if(("pause".equals(action)||"finish".equals(action))&&(!commandGeneration.equals(requestedGeneration)||!notificationMeeting.equals(id)))return;
            // Fallback/receipt: if the safety lane has not yet run, stop the exact
            // in-memory generation before reading or writing any durable state.
            LegacyRecorder current=recorder;boolean stopping=("pause".equals(action)||"finish".equals(action))&&current!=null&&current.meeting.equals(id)&&current.generation.equals(requestedGeneration);
            if(stopping){stopPhysical(current);if(!current.released())throw new IllegalStateException("release not confirmed");}
            if(shuttingDown)return;
            if(!MeetingStore.validId(id)||!id.equals(MeetingStore.active(this))){
                // Exact observed mic owner may always stop, even if the durable
                // owner record is unavailable or disagrees. Never start/resume
                // against a mismatched owner; release and retain local media.
                if(("pause".equals(action)||"finish".equals(action))&&id!=null&&id.equals(meeting)&&(stopping||id.equals(microphoneMeeting))){interrupt(id);return;}
                if(meeting==null)retireService();return;
            }
            JSONObject m=MeetingStore.load(this,id);if(instance!=this||shuttingDown)return;String state=m.optString("state");setFailure("");
            if(stopping&&!"recording".equals(state)&&!"paused".equals(state)){interrupt(id);return;}
            if(!"start".equals(action)&&!"resume".equals(action)&&meeting==null){interrupt(id);return;}
            if("start".equals(action)||"resume".equals(action)){
                boolean resuming="resume".equals(action);
                if(gesture==null||!gesture.fresh(SystemClock.elapsedRealtime())||PROCESS.poisoned()){
                    if(resuming){setFailure("Foreground recording gesture expired; tap Resume again.");notice("Paused — microphone stopped");return;}
                    failedId=id;throw new SecurityException("capture gesture expired");
                }
                if(!FoundationPolicy.canBegin(action,state,meeting!=null,id.equals(meeting),recorder!=null,m.optBoolean("consent"))){
                    if(recorder!=null)notice(inputUnconfirmed?"Microphone status unconfirmed — pause now":"Recording meeting");else if(meeting==null)interrupt(id);return;
                }
                if(resuming&&m.has("open_photo")){setFailure("Resolve the pending photo before resuming.");notice("Paused — microphone stopped");return;}
                meeting=id;failedId=id;setFailure("");begin(gesture);
                if(shuttingDown)throw new IllegalStateException("Service stopped");
                if(resuming)MeetingStore.addText(this,id,"break","Resume");
                MeetingStore.state(this,id,"recording");notice("Recording meeting");
            }else if("pause".equals(action)&&FoundationPolicy.canPause(state,id.equals(meeting),stopping||id.equals(microphoneMeeting))){
                pauseCapture(id);
            }else if("finish".equals(action)&&id.equals(meeting)&&("recording".equals(state)||"paused".equals(state))){
                if("recording".equals(state)&&(!stopping||current==null||!current.released()))throw new IllegalStateException("No verified physical stop");
                if(!MeetingStore.beginFinishing(this,id)){
                    // A stale Finish click is still an explicit stop request: stop the
                    // live microphone, but never seal/upload before the photo resolves.
                    if(FoundationPolicy.canPause(state,id.equals(meeting),stopping||id.equals(microphoneMeeting)))pauseCapture(id);
                    setFailure("Microphone stopped. Return from camera or resolve the pending photo locally before finishing.");return;
                }
                end("Microphone stopped; saving meeting");
                if(shuttingDown)throw new IllegalStateException("Capture service stopped before seal");
                // Arm a persistent job before publishing the pending sealed manifest.
                // A job that starts early must wait while this service is finishing.
                boolean auto=MeetingStore.load(this,id).optBoolean("automatic_upload");boolean armed=!auto||UploadJob.scheduleMeeting(this,id);
                MeetingStore.finish(this,id);meeting=null;synchronized(CONTROL_LOCK){if(instance==this&&notificationMeeting.equals(id)){notificationMeeting="";commandGeneration="";}}
                if(!armed)setFailure("Meeting saved. Upload scheduling failed; use Retry approved deliveries.");
                retireService();
            }
        }catch(Exception e){interrupt(failedId!=null?failedId:id);}
        finally{synchronized(CONTROL_LOCK){if(instance==this)busy=false;}}
    }
    private void pauseCapture(String id)throws Exception{
        LegacyRecorder current=recorder;if(current==null)throw new IllegalStateException("No recorder generation");
        stopPhysical(current);if(!current.released())throw new IllegalStateException("Microphone release unavailable");
        // Only after physical release may this path touch the store.
        MeetingStore.state(this,id,"pausing");end("Paused — microphone stopped; saving segment");
        MeetingStore.addText(this,id,"break","Pause");MeetingStore.state(this,id,"paused");notice("Paused — microphone stopped");
    }
    private void begin(LegacyStartGesture gesture)throws Exception{
        // The foreground notification must actually be posted before opening mic.
        long until=SystemClock.elapsedRealtime()+1500;
        while(!shuttingDown&&notificationsVisible()&&!notificationPosted()&&SystemClock.elapsedRealtime()<until)Thread.sleep(50);
        if(!visiblePermit()||gesture==null||!gesture.fresh(SystemClock.elapsedRealtime())||!gesture.meeting.equals(meeting))throw new SecurityException("visible recording gesture unavailable");
        segment=gesture.generation;when=MeetingStore.now();file=MeetingStore.asset(this,meeting,segment+".m4a");
        MeetingStore.openSegment(this,meeting,segment,when); // durable before recorder opens output
        if(!file.createNewFile())throw new java.io.IOException("Fresh segment unavailable");
        LegacyRecorder current=new LegacyRecorder(this,meeting,segment,g->{
            synchronized(CONTROL_LOCK){if(instance!=this||!PROCESS.ownedBy(g,this)||recorder!=g||!commandGeneration.equals(g.generation))return;inputUnconfirmed=true;g.requestStop();failure="Recorder input interrupted. Local evidence will be retained for review.";}
            safety.post(()->{if(recorder==g)stopPhysical(g);});
            worker.postAtFrontOfQueue(()->{if(recorder==g)interrupt(g.meeting);});
        });
        synchronized(CONTROL_LOCK){if(instance!=this||!PROCESS.claim(current,this))throw new IllegalStateException("prior capture release unavailable");recorder=current;notificationMeeting=meeting;commandGeneration=segment;microphoneMeeting=meeting;inputUnconfirmed=true;}notice("Confirming microphone input…");main.removeCallbacks(watch);main.post(watch);
        current.start(file,()->visiblePermit()&&gesture.admit(SystemClock.elapsedRealtime()));
        synchronized(current){if(shuttingDown||current.released())throw new IllegalStateException("Capture stopped");synchronized(CONTROL_LOCK){if(instance!=this||!PROCESS.ownedBy(current,this)||recorder!=current||!commandGeneration.equals(current.generation)||!current.inputConfirmed())throw new IllegalStateException("Stale or interrupted capture");inputUnconfirmed=false;}}
        notice("Recording meeting");
    }
    private void stopPhysical(LegacyRecorder current){
        boolean released;
        synchronized(current){current.stopPhysical();released=current.released();
            synchronized(CONTROL_LOCK){
                if(instance!=this||!PROCESS.ownedBy(current,this)||recorder!=current||!commandGeneration.equals(current.generation)||!notificationMeeting.equals(current.meeting))return;
                if(released){microphoneMeeting="";inputUnconfirmed=false;}
                else{PROCESS.poison(current,this);inputUnconfirmed=true;failure="Microphone release unconfirmed. Pause again; local files retained.";}
            }
        }
        notice(released?"Microphone stopped; saving meeting":"Microphone release unconfirmed — pause now");
    }
    private void end(String stoppedNotice)throws Exception{
        LegacyRecorder current=recorder;if(current==null)return;
        stopPhysical(current);
        if(!current.drainedClean())throw new java.io.IOException("Recorder stop or input unconfirmed");
        notice(stoppedNotice);
        if(file==null||file.length()<=0)throw new java.io.IOException("Missing segment");
        LegacyAacValidator.validate(file); // bounded actual decoder before committing a clean segment
        JSONObject item=MeetingStore.media(segment,"audio",file,when);
        MeetingStore.closeSegment(this,meeting,item);file=null;synchronized(CONTROL_LOCK){if(recorder==current){PROCESS.retire(current,this,true);recorder=null;}}
    }
    private boolean release(){LegacyRecorder current=recorder;if(current==null)return true;stopPhysical(current);if(!current.released()){PROCESS.poison(current,this);return false;}synchronized(CONTROL_LOCK){if(recorder==current){PROCESS.retire(current,this,true);recorder=null;}}return true;}
    private void interrupt(String id){
        setFailure("Capture interrupted. Review the retained local files; no automatic upload.");
        boolean released=false;try{released=release();}catch(RuntimeException ignored){}try{if(MeetingStore.validId(id))MeetingStore.interrupt(this,id);}catch(Exception ignored){}
        synchronized(CONTROL_LOCK){if(instance!=this)return;launchPending=false;busy=false;
            if(released){if(notificationMeeting.equals(id)){notificationMeeting="";commandGeneration="";}}
            else inputUnconfirmed=true;
        }
        if(released)retireService();else notice("Microphone release unconfirmed — pause now");
    }
    @Override public void onDestroy(){
        shuttingDown=true;main.removeCallbacks(watch);
        LegacyRecorder current=recorder;
        if(current!=null)PROCESS.poison(current,this);if(current!=null&&safety!=null){current.requestStop();safety.post(()->stopPhysical(current));}
        if(worker!=null)worker.postAtFrontOfQueue(()->{
            try{release();if(MeetingStore.validId(meeting))MeetingStore.interrupt(this,meeting);}catch(Exception ignored){}
            finally{
                synchronized(CONTROL_LOCK){if(instance==this){
                    LegacyRecorder retained=PROCESS.current();
                    if(retained!=null){PROCESS.poison(retained,this);running=true;inputUnconfirmed=true;microphoneMeeting=retained.meeting;notificationMeeting=retained.meeting;commandGeneration=retained.generation;failure="Microphone release unconfirmed. Pause to retry; new recording blocked.";}
                    else{running=false;inputUnconfirmed=false;microphoneMeeting="";notificationMeeting="";commandGeneration="";}
                    busy=false;launchPending=false;instance=null;
                }}
                workerThread.quitSafely();if(safetyThread!=null)safetyThread.quitSafely();
            }
        });
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent i){return null;}
}
