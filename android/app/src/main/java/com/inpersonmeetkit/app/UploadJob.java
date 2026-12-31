package com.inpersonmeetkit.app;

import android.app.job.*;
import android.content.*;
import android.os.*;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/** A persistent job per consented sealed meeting; each execution owns its cancellation. */
public class UploadJob extends JobService {
    private static final int LEGACY_JOB=56703;
    private static final int JOB_START=10000;
    private static final ExecutorService POOL=Executors.newFixedThreadPool(2);
    private static final ExecutorService CANCELLATION=Executors.newSingleThreadExecutor();
    private static final ConcurrentMap<String,UploadAttemptFence> FENCES=new ConcurrentHashMap<>();
    private static UploadAttemptFence fence(String id){return FENCES.computeIfAbsent(id,key->new UploadAttemptFence());}
    private final Handler main=new Handler(Looper.getMainLooper());
    private final Map<String,Run> running=new HashMap<>(); // service main thread only
    private static final class Run {
        final UploadAttemptFence fence;final UploadAttemptFence.Lease lease;volatile HttpURLConnection connection;
        Run(String id,String attempt){this.fence=fence(id);this.lease=new UploadAttemptFence.Lease(attempt);}
        void cancel(){lease.cancel();HttpURLConnection c=connection;if(c!=null)CANCELLATION.execute(c::disconnect);}
        void check()throws IOException{lease.check();}
        void commit(UploadAttemptFence.Action action)throws Exception{fence.commit(lease,action);}
    }
    static boolean scheduleMeeting(Context c,String id){return scheduleMeeting(c,id,false);}
    static synchronized boolean scheduleMeeting(Context c,String id,boolean replace){
        if(!MeetingStore.validId(id))return false;
        try{
            SharedPreferences prefs=c.getSharedPreferences("upload-jobs",0);
            int jobId=prefs.getInt("id:"+id,-1);
            JobScheduler s=c.getSystemService(JobScheduler.class);
            JobInfo existing=jobId==-1?null:s.getPendingJob(jobId);
            if(existing!=null&&!id.equals(existing.getExtras().getString("meeting")))return false;
            // A quota hold must not replace a durable generation or change the meeting state.
            if(existing==null&&!UploadIntegrity.maySchedule(false,s.getAllPendingJobs().size()))return false;
            if(jobId==-1){jobId=FoundationPolicy.nextJobId(prefs.getInt("next",JOB_START),LEGACY_JOB);
                if(!prefs.edit().putInt("id:"+id,jobId).putInt("next",jobId+1).commit())return false;}
            String expected=prefs.getString("attempt:"+id,null);
            if(existing!=null&&!replace&&Objects.equals(expected,existing.getExtras().getString("attempt"))&&MeetingStore.validId(expected))return true;
            String attempt=MeetingStore.id();int assigned=jobId;boolean[] scheduled={false};
            fence(id).replace(attempt,()->{
                if(!prefs.edit().putString("attempt:"+id,attempt).commit())throw new IOException("Unable to persist upload generation");
                PersistableBundle extras=new PersistableBundle();extras.putString("meeting",id);extras.putString("attempt",attempt);
                scheduled[0]=s.schedule(new JobInfo.Builder(assigned,new ComponentName(c,UploadJob.class)).setExtras(extras).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPersisted(true).setBackoffCriteria(30000,JobInfo.BACKOFF_POLICY_EXPONENTIAL).build())==JobScheduler.RESULT_SUCCESS;
            });return scheduled[0];
        }catch(Exception e){return false;}
    }
    static boolean retryBlocked(Context c,String id)throws Exception{
        if(!MeetingStore.validId(id))return false;
        boolean[] reset={false};SharedPreferences prefs=c.getSharedPreferences("upload-jobs",0);
        fence(id).retire(()->{
            // Fence old attempts even if their OS callbacks arrive after this explicit retry.
            if(!prefs.edit().remove("attempt:"+id).commit())throw new IOException("Unable to retire generation");
            reset[0]=MeetingStore.retryBlocked(c,id);
        });
        return reset[0]&&scheduleMeeting(c,id,true);
    }
    /** Recovery on app opening (off main thread); not a polling job. */
    static void reconcile(Context c){
        c.getSystemService(JobScheduler.class).cancel(LEGACY_JOB);
        for(JSONObject m:MeetingStore.list(c))if(eligible(m))scheduleMeeting(c,m.optString("meeting_id"));
    }
    static boolean eligible(JSONObject m){return FoundationPolicy.uploadEligible(m.optString("state"),m.optBoolean("automatic_upload"),m.optBoolean("recovery_required"),m.has("open_segment")||m.has("open_photo"),m.optString("delivery"));}
    static String endpoint(String url)throws Exception{return ServerOrigin.parse(url);}
    @Override public boolean onStartJob(JobParameters p){
        final String id=p.getExtras().getString("meeting");
        String attempt=p.getExtras().getString("attempt");
        if(!MeetingStore.validId(id)||!MeetingStore.validId(attempt)||!fence(id).mayActivate(attempt))return false;Run run=new Run(id,attempt);
        final String callbackId=callbackId(p);Run old=running.put(callbackId,run);if(old!=null)old.cancel();
        POOL.execute(()->{boolean retry=transfer(id,run);main.post(()->{
            if(running.get(callbackId)==run){running.remove(callbackId);if(!run.lease.cancelled())jobFinished(p,retry);}
        });});return true;
    }
    private static String callbackId(JobParameters p){return p.getJobId()+":"+p.getExtras().getString("attempt");}
    @Override public boolean onStopJob(JobParameters p){Run run=running.remove(callbackId(p));if(run==null)return false;run.cancel();return true;}
    @Override public void onDestroy(){for(Run run:running.values())run.cancel();running.clear();super.onDestroy();}
    private boolean transfer(String id,Run run){
        try{
            String expected=getSharedPreferences("upload-jobs",0).getString("attempt:"+id,null);
            if(!run.fence.activate(run.lease,expected))return false;
            run.check();JSONObject m=MeetingStore.load(this,id);
            if(FoundationPolicy.waitForSeal(m.optString("state"),CaptureService.running,id.equals(MeetingStore.active(this))))return true;
            if(!eligible(m))return false;
            final String base,token;try{base=endpoint(m.getString("endpoint"));token=Secrets.get(this,m.getString("token_key"));}catch(Exception e){throw new LocalBlocked("server credentials");}
            String remote="uploading";
            if(!MeetingStore.manifestAccepted(this,id)){
                byte[] body=MeetingStore.manifest(m).toString().getBytes(StandardCharsets.UTF_8);
                JSONObject created=request(run,base+"/v1/meetings","POST",token,"application/json",body,null,null);
                remote=remoteState(created,id);
                if(!"uploading".equals(remote)&&!FoundationPolicy.acceptedServerState(remote))throw new LocalBlocked("invalid manifest receipt");
                run.commit(()->MeetingStore.markManifestAccepted(this,id));
            }
            if("uploading".equals(remote)){
                Set<String> acknowledged=MeetingStore.acknowledgedItems(this,id);
                JSONArray items=m.getJSONArray("items");
                for(int i=0;i<items.length();i++){run.check();JSONObject item=items.getJSONObject(i);if(item.has("filename")&&!acknowledged.contains(item.getString("id"))){
                    String itemId=item.getString("id");
                    File f=MeetingStore.asset(this,id,item.getString("filename"));
                    try(UploadIntegrity.Verified media=UploadIntegrity.open(f,item.getLong("size_bytes"),item.getString("sha256"),run::check)){
                        String key=UploadIntegrity.itemKey(id,itemId);
                        JSONObject put=request(run,base+"/v1/meetings/"+id+"/items/"+itemId,"PUT",token,item.getString("mime"),null,media,key);
                        if(!put.optBoolean("stored"))throw new IOException("No item receipt");
                        run.commit(()->MeetingStore.markItemAccepted(this,id,itemId));
                    }catch(UploadIntegrity.Mismatch e){throw new LocalBlocked("missing/changed file");}
                }}
                JSONObject completed=request(run,base+"/v1/meetings/"+id+"/complete","POST",token,"application/json",new byte[0],null,null);remote=remoteState(completed,id);
            }
            if(!FoundationPolicy.acceptedServerState(remote))throw new IOException("Unexpected server acceptance state");
            final String receipt=remote;run.commit(()->MeetingStore.delivery(this,id,"uploaded (server accepted: "+receipt+")"));return false;
        }catch(Rejected e){return block(id,run,"HTTP "+e.status);}
        catch(LocalBlocked e){return block(id,run,e.getMessage());}
        catch(Exception e){return true;}
    }
    private boolean block(String id,Run run,String reason){try{run.commit(()->MeetingStore.delivery(this,id,"blocked ("+reason+")"));return false;}catch(Exception e){return true;}}
    private static String remoteState(JSONObject response,String id)throws Exception{if(!id.equals(response.getString("meeting_id")))throw new IOException("Meeting receipt mismatch");return response.getString("state");}
    private static final class LocalBlocked extends IOException{private static final long serialVersionUID=1L;LocalBlocked(String s){super(s);}}
    private static final class Rejected extends IOException{private static final long serialVersionUID=1L;final int status;Rejected(int s){super("Request rejected");status=s;}}
    private JSONObject request(Run run,String url,String method,String token,String content,byte[] data,UploadIntegrity.Verified media,String itemKey)throws Exception{
        run.check();HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();run.connection=c;
        try{
            run.check();c.setInstanceFollowRedirects(false);c.setRequestMethod(method);c.setConnectTimeout(20000);c.setReadTimeout(30000);c.setDoOutput(true);c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Content-Type",content);
            if(media!=null){c.setRequestProperty("X-Content-SHA256",media.sha);c.setRequestProperty("Idempotency-Key",itemKey);}
            c.setFixedLengthStreamingMode(media!=null?media.bytes:data.length);
            try(OutputStream out=c.getOutputStream()){if(media!=null)media.copy(out,run::check);else{run.check();out.write(data);}}
            int status=c.getResponseCode();if(status<200||status>=300){InputStream error=c.getErrorStream();if(error!=null)try{error.close();}catch(IOException ignored){}if((status>=400&&status<500&&status!=408&&status!=429)||(status>=300&&status<400))throw new Rejected(status);throw new IOException("Upload failed");}
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();try(InputStream in=c.getInputStream()){byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){run.check();if(bytes.size()+n>65536)throw new IOException("Oversized receipt");bytes.write(b,0,n);}}
            return new JSONObject(new String(bytes.toByteArray(),StandardCharsets.UTF_8));
        }finally{run.connection=null;c.disconnect();}
    }
}
