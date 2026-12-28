package com.inpersonmeetkit.app;
import android.app.job.*;import android.content.*;import org.json.*;import java.io.*;import java.net.*;import java.nio.charset.StandardCharsets;
public class UploadJob extends JobService {
    static final int ID=56703;
    private volatile boolean cancelled;
    static void schedule(Context c){
        JobScheduler s=c.getSystemService(JobScheduler.class);
        if(s.getPendingJob(ID)==null)s.schedule(new JobInfo.Builder(ID,new ComponentName(c,UploadJob.class)).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).setBackoffCriteria(30000,JobInfo.BACKOFF_POLICY_EXPONENTIAL).build());
    }
    static String endpoint(String url)throws Exception { return ServerOrigin.parse(url); }
    @Override public boolean onStartJob(JobParameters p){cancelled=false;new Thread(()->{
        boolean retry=false;
        for(JSONObject m:MeetingStore.list(this)){
            if(cancelled){retry=true;break;}
            if(!m.optString("delivery").equals("pending"))continue;
            String id=m.optString("meeting_id");try{
                String base=endpoint(m.getString("endpoint"));String token=Secrets.get(this,m.getString("token_key"));
                byte[] body=MeetingStore.manifest(m).toString().getBytes(StandardCharsets.UTF_8);
                request(base+"/v1/meetings","POST",token,"application/json",body,null);
                JSONArray items=m.getJSONArray("items");
                for(int i=0;i<items.length();i++){if(cancelled)throw new IOException("Cancelled");JSONObject item=items.getJSONObject(i);if(item.has("filename")){
                    File f=MeetingStore.asset(this,id,item.getString("filename"));if(f.length()!=item.getLong("size_bytes"))throw new IOException("File changed");
                    request(base+"/v1/meetings/"+id+"/items/"+item.getString("id"),"PUT",token,item.getString("mime"),null,f);
                }}
                request(base+"/v1/meetings/"+id+"/complete","POST",token,"application/json",new byte[0],null);
                if(cancelled)throw new IOException("Cancelled");MeetingStore.delivery(this,id,"uploaded (processing queued)");
            }catch(Rejected e){try{MeetingStore.delivery(this,id,"blocked (HTTP "+e.status+")");}catch(Exception ignored){retry=true;}}catch(Exception e){retry=true;}
        }
        for(JSONObject m:MeetingStore.list(this))if(m.optString("delivery").equals("pending"))retry=true;
        jobFinished(p,retry);
    },"meeting-upload").start();return true;}
    @Override public boolean onStopJob(JobParameters p){cancelled=true;return true;}
    private static final class Rejected extends IOException {final int status;Rejected(int status){super("Request rejected");this.status=status;}}
    private void request(String url,String method,String token,String content,byte[] data,File f)throws Exception{
        if(cancelled)throw new IOException("Cancelled");
        HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();try{
            c.setInstanceFollowRedirects(false);c.setRequestMethod(method);c.setConnectTimeout(20000);c.setReadTimeout(30000);c.setDoOutput(true);c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Content-Type",content);
            c.setFixedLengthStreamingMode(f!=null?f.length():data.length);
            try(OutputStream out=c.getOutputStream()){if(f!=null)try(InputStream in=new FileInputStream(f)){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1){if(cancelled)throw new IOException("Cancelled");out.write(b,0,n);}}else out.write(data);}
            int status=c.getResponseCode();if(status<200||status>=300){if(status>=400&&status<500&&status!=408&&status!=429||status>=300&&status<400)throw new Rejected(status);throw new IOException("Upload failed");}
        }finally{c.disconnect();}
    }
}
