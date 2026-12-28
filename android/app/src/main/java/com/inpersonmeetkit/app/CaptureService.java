package com.inpersonmeetkit.app;

import android.app.*;import android.content.*;import android.media.MediaRecorder;import android.os.*;import org.json.*;import java.io.File;
public class CaptureService extends Service {
    static volatile boolean running=false; static volatile String failure="";
    private String meeting,segment,when; private MediaRecorder recorder; private File file;
    @Override public void onCreate(){super.onCreate();running=true;NotificationManager n=getSystemService(NotificationManager.class);n.createNotificationChannel(new NotificationChannel("record","Meeting capture",NotificationManager.IMPORTANCE_LOW));}
    private Notification notification(String status){
        Intent open=new Intent(this,MainActivity.class);
        PendingIntent p=PendingIntent.getActivity(this,0,open,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this,"record").setContentTitle("inPersonMeetKit").setContentText(status).setSmallIcon(android.R.drawable.ic_btn_speak_now).setContentIntent(p).setOngoing(true).build();
    }
    @Override public int onStartCommand(Intent i,int flags,int startId){
        if(i==null){stopSelf();return START_NOT_STICKY;}
        failure="";String action=i.getAction();String id=i.getStringExtra("meeting");
        try{
            if("start".equals(action)||"resume".equals(action)){
                startForeground(50,notification("Recording meeting"));meeting=id;if(recorder==null){begin();if("resume".equals(action))MeetingStore.addText(this,id,"break","Resume");MeetingStore.state(this,id,"recording");}
            }else if("pause".equals(action)&&id.equals(meeting)){
                end();MeetingStore.addText(this,id,"break","Pause");MeetingStore.state(this,id,"paused");
                getSystemService(NotificationManager.class).notify(50,notification("Paused — microphone stopped"));
            }else if("finish".equals(action)&&id.equals(meeting)){
                end();MeetingStore.finish(this,id);MeetingStore.active(this,"");UploadJob.schedule(this);stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();
            }
        }catch(Exception e){failure="Capture interrupted. Local files retained; verify meeting before sending.";release();try{if(id!=null)MeetingStore.state(this,id,"interrupted");}catch(Exception ignored){}stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();}
        return START_NOT_STICKY;
    }
    private void begin()throws Exception{
        segment=MeetingStore.id();when=MeetingStore.now();file=MeetingStore.asset(this,meeting,segment+".m4a");
        recorder=Build.VERSION.SDK_INT>=31?new MediaRecorder(this):new MediaRecorder();recorder.setAudioSource(MediaRecorder.AudioSource.MIC);
        recorder.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);recorder.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);recorder.setAudioEncodingBitRate(64000);recorder.setAudioSamplingRate(44100);recorder.setOutputFile(file.getAbsolutePath());recorder.prepare();recorder.start();
    }
    private void end()throws Exception{
        if(recorder==null)return;
        try{recorder.stop();}finally{release();}
        if(file!=null&&file.length()>0)MeetingStore.add(this,meeting,MeetingStore.media(segment,"audio",file,when));file=null;
    }
    private void release(){if(recorder!=null){try{recorder.release();}finally{recorder=null;}}}
    @Override public void onDestroy(){release();running=false;super.onDestroy();}
    @Override public IBinder onBind(Intent i){return null;}
}
