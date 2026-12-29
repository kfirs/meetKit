package com.inpersonmeetkit.app;

import android.app.*;
import android.content.*;
import android.media.MediaRecorder;
import android.os.*;
import org.json.*;
import java.io.File;

/** Native microphone foreground service; recorder and disk work confined to one worker. */
public class CaptureService extends Service {
    static volatile boolean running=false, busy=false, launchPending=false;
    static volatile String failure="";
    private HandlerThread workerThread;private Handler worker;
    private volatile boolean shuttingDown;
    private String meeting,segment,when;private MediaRecorder recorder;private File file;
    @Override public void onCreate(){
        super.onCreate();running=true;busy=true;
        getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel("record","Meeting capture",NotificationManager.IMPORTANCE_LOW));
        workerThread=new HandlerThread("meeting-capture",android.os.Process.THREAD_PRIORITY_BACKGROUND);workerThread.start();worker=new Handler(workerThread.getLooper());
    }
    private Notification notification(String status){
        Intent open=new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP|Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
        PendingIntent p=PendingIntent.getActivity(this,0,open,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this,"record").setContentTitle("inPersonMeetKit").setContentText(status).setSmallIcon(android.R.drawable.ic_btn_speak_now).setContentIntent(p).setOngoing(true).build();
    }
    private void notice(String text){getSystemService(NotificationManager.class).notify(50,notification(text));}
    @Override public int onStartCommand(Intent intent,int flags,int startId){
        if(intent==null){stopSelf();return START_NOT_STICKY;}
        final String action=intent.getAction(),id=intent.getStringExtra("meeting");
        if("start".equals(action)||"resume".equals(action)){
            try{startForeground(50,notification("Preparing microphone…"));}
            catch(Exception e){failure="Microphone start unavailable; recording did not start.";worker.post(()->interrupt(id));return START_NOT_STICKY;}
        }
        busy=true;launchPending=false;worker.post(()->handle(action,id));
        return START_NOT_STICKY; // OS must never silently resume a killed capture.
    }
    private void handle(String action,String id){
        String failedId=meeting;
        try{
            if(shuttingDown)return;
            if(!MeetingStore.validId(id)||!id.equals(MeetingStore.active(this))){if(meeting==null){stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();}return;}
            JSONObject m=MeetingStore.load(this,id);String state=m.optString("state");failure="";
            if("start".equals(action)||"resume".equals(action)){
                boolean resuming="resume".equals(action);
                if(!FoundationPolicy.canBegin(action,state,meeting!=null,id.equals(meeting),recorder!=null,m.optBoolean("consent"))){
                    if(recorder!=null)notice("Recording meeting");else if(meeting==null)interrupt(id);return;
                }
                meeting=id;failedId=id;failure="";begin();
                if(shuttingDown)throw new IllegalStateException("Service stopped");
                if(resuming)MeetingStore.addText(this,id,"break","Resume");
                MeetingStore.state(this,id,"recording");notice("Recording meeting");
            }else if("pause".equals(action)&&id.equals(meeting)&&"recording".equals(state)){
                MeetingStore.state(this,id,"pausing");end("Paused — microphone stopped; saving segment");
                MeetingStore.addText(this,id,"break","Pause");MeetingStore.state(this,id,"paused");notice("Paused — microphone stopped");
            }else if("finish".equals(action)&&id.equals(meeting)&&("recording".equals(state)||"paused".equals(state))){
                if(!MeetingStore.beginFinishing(this,id)){failure="Photo still pending. Return from camera or resolve it locally before finishing.";return;}
                end("Microphone stopped; saving meeting");
                if(shuttingDown)throw new IllegalStateException("Capture service stopped before seal");
                // Arm a persistent job before publishing the pending sealed manifest.
                // A job that starts early must wait while this service is finishing.
                boolean auto=MeetingStore.load(this,id).optBoolean("automatic_upload");boolean armed=!auto||UploadJob.scheduleMeeting(this,id);
                MeetingStore.finish(this,id);meeting=null;
                if(!armed)failure="Meeting saved. Upload scheduling failed; use Retry approved deliveries.";
                stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();
            }
        }catch(Exception e){interrupt(failedId!=null?failedId:id);}
        finally{busy=false;}
    }
    private void begin()throws Exception{
        segment=MeetingStore.id();when=MeetingStore.now();file=MeetingStore.asset(this,meeting,segment+".m4a");
        MeetingStore.openSegment(this,meeting,segment,when); // durable before recorder opens output
        recorder=Build.VERSION.SDK_INT>=31?new MediaRecorder(this):new MediaRecorder();recorder.setAudioSource(MediaRecorder.AudioSource.MIC);
        recorder.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);recorder.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);recorder.setAudioEncodingBitRate(64000);recorder.setAudioSamplingRate(44100);recorder.setOutputFile(file.getAbsolutePath());
        final MediaRecorder current=recorder;recorder.setOnErrorListener((r,what,extra)->worker.post(()->{if(recorder==current)interrupt(meeting);}));
        recorder.prepare();if(shuttingDown)throw new IllegalStateException("Service stopped");recorder.start();
    }
    private void end(String stoppedNotice)throws Exception{
        if(recorder==null)return;
        try{recorder.stop();}finally{release();}
        notice(stoppedNotice); // hardware stopped before potentially large hash
        if(file==null||file.length()<=0)throw new java.io.IOException("Missing segment");
        JSONObject item=MeetingStore.media(segment,"audio",file,when);
        MeetingStore.closeSegment(this,meeting,item);file=null;
    }
    private void release(){if(recorder!=null){try{recorder.release();}finally{recorder=null;}}}
    private void interrupt(String id){
        failure="Capture interrupted. Review the retained local files; no automatic upload.";
        try{release();}catch(RuntimeException ignored){}try{if(MeetingStore.validId(id))MeetingStore.interrupt(this,id);}catch(Exception ignored){}
        launchPending=false;busy=false;stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();
    }
    @Override public void onDestroy(){
        shuttingDown=true;
        if(worker!=null)worker.postAtFrontOfQueue(()->{
            try{release();if(MeetingStore.validId(meeting))MeetingStore.interrupt(this,meeting);}catch(Exception ignored){}
            finally{running=false;busy=false;launchPending=false;workerThread.quitSafely();}
        });
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent i){return null;}
}
