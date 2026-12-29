package com.inpersonmeetkit.app;
import org.json.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;
import static com.inpersonmeetkit.app.LocalTranscriptLabTest.*;

final class OfflineProcessingJobTest {
 public static void main(String[] args)throws Exception{
  Path root=Files.createTempDirectory("offline-job-test");
  try{
   LocalTranscriptVersions.Store st=new LocalTranscriptVersions.Store(root.toFile());st.initialize();
   check(st.selectedLanguage(u(1),x->x.equals(u(1)))==null);
   denied("explicit_language_choice_required",()->st.selectLanguage(u(1),"he",false,x->true));
   st.selectLanguage(u(1),"en",true,x->true);
   check("en".equals(new LocalTranscriptVersions.Store(root.toFile()).selectedLanguage(u(1),x->x.equals(u(1)))));
   denied("settings_owner_required",()->st.selectedLanguage(u(2),x->x.equals(u(1))));
   check(!OfflineProcessingOptions.describe("en").getBoolean("real_meeting_processing_available"));
   denied("language_unqualified",()->OfflineProcessingOptions.verifyHebrewAssets("en",true,n->null,()->false));
   denied("explicit_model_check_required",()->OfflineProcessingOptions.verifyHebrewAssets("he",false,n->null,()->false));
   denied("model_asset_size_mismatch",()->OfflineProcessingOptions.verifyHebrewAssets("he",true,n->new ByteArrayInputStream(new byte[]{1}),()->false));
   st.selectLanguage(u(1),"he",true,x->true);check("he".equals(st.selectedLanguage(u(1),x->x.equals(u(1)))));
   File media=root.resolve("media").toFile();check(media.mkdir());
   Files.write(new File(media,u(11)+".m4a").toPath(),DUMMY);Files.write(new File(media,u(31)+".m4a").toPath(),DUMMY);
   Selection s=fixture(2);AtomicBoolean stop=new AtomicBoolean(false);String[] oldVersion={null};
   Fake cancel=new Fake(){
    @Override public void accept(long offset,float[] mono)throws Exception{
     super.accept(offset,mono);
     JSONObject progress=st.progress(s,x->true,()->false);
     check(!progress.has("payload")&&"RUNNING".equals(progress.getString("state")));
     if(offset>=16000){
      check(progress.getLong("completed_samples")==16000);
      oldVersion[0]=progress.getString("version_id");
      st.requestCancel(s,oldVersion[0],x->true,()->false);
      check(st.progress(s,x->true,()->false).getBoolean("cancel_requested"));
     }
    }
   };
   denied("transcript_cancelled",()->run(s,st,media,x->true,stop,cancel,false));
   check("CANCELLED".equals(st.progress(s,x->true,()->false).getString("state")));
   check(!state(st,s).has("payload"));
   JSONObject ready=run(s,st,media,x->true,stop,new Fake(),true);
   check("READY".equals(ready.getString("state"))&&ready.getInt("attempt")==2);
   denied("job_attempt_not_running",()->st.requestCancel(s,oldVersion[0],x->true,()->false));
   denied("job_attempt_not_running",()->st.requestCancel(s,ready.getString("version_id"),x->true,()->false));
   check(!st.progress(s,x->true,()->false).has("payload"));
   Selection s2=fixture(4);
   try(LocalTranscriptVersions.Lease lease=st.acquire(s2,true)){
    JSONObject running=lease.start(null);
    st.requestCancel(s2,running.getString("version_id"),x->true,()->false);
    JSONObject p=transcript(s2,running.getString("version_id"),new RawResult("שלום",new String[]{"שלום"},new float[]{.2f}));
    denied("job_cancel_requested",()->lease.commit(running,p,()->{}));
    check(!lease.load().has("payload"));
   }
   check("INTERRUPTED".equals(st.recoverAbandoned(s2,x->true,()->false).getString("state")));
   check("READY".equals(run(s2,st,media,x->true,stop,new Fake(),true).getString("state")));
   denied("local_authority_unavailable",()->st.progress(s,x->false,()->false));
   System.out.println("OfflineProcessingJob: "+checks+" job/configuration checks passed; fake engine, no native inference.");
  }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(IOException ex){}});}}
 }
}
