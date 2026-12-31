package com.inpersonmeetkit.app;

import android.content.Context;
import android.util.AtomicFile;
import org.json.*;
import java.io.*;
import java.time.Instant;
import java.util.*;
import java.security.MessageDigest;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** App-private metadata. Mutating methods run on callers' background threads. */
final class MeetingStore {
    static String now(){return Instant.now().toString();}
    static String id(){return UUID.randomUUID().toString();}
    static boolean validId(String s){return FoundationPolicy.validId(s);}
    static File root(Context c){File f=new File(c.getFilesDir(),"meetings");f.mkdirs();return f;}
    static File dir(Context c,String id){if(!validId(id))throw new IllegalArgumentException("Invalid meeting ID");return new File(root(c),id);}
    static boolean validAsset(String name){return FoundationPolicy.validAsset(name);}
    static File asset(Context c,String id,String name){if(!validAsset(name))throw new IllegalArgumentException("Invalid filename");return new File(dir(c,id),name);}
    static synchronized JSONObject load(Context c,String id)throws Exception {
        return new JSONObject(new String(new AtomicFile(new File(dir(c,id),"meeting.json")).readFully(),java.nio.charset.StandardCharsets.UTF_8));
    }
    static synchronized void save(Context c,JSONObject j)throws Exception {
        File d=dir(c,j.getString("meeting_id"));if(!d.exists()&&!d.mkdirs())throw new IOException("Cannot create meeting");
        // Invalidate even if a write/readback became uncertain.
        try{
            AtomicFile af=new AtomicFile(new File(d,"meeting.json"));FileOutputStream o=af.startWrite();
            byte[] bytes=j.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);try{o.write(bytes);af.finishWrite(o);}catch(Exception e){af.failWrite(o);throw e;}
        if((j.has(LegacyAudioCompletionWriter.FIELD)||CaptureOwnership.provisionedOrRequired(c))&&!Arrays.equals(bytes,af.readFully()))throw new IOException("Meeting write not confirmed");
        }finally{LocalChanges.journal();}
    }
    static synchronized JSONObject create(Context c,String title,String endpoint,String key,boolean upload)throws Exception{
        LocalAudioProcessingGate.requireCaptureAdmission();
        if(!active(c).isEmpty())throw new IOException("An active meeting already exists");
        JSONObject j=new JSONObject().put("meeting_id",id()).put("title",title).put("started_at",now()).put("consent",true)
          .put("items",new JSONArray()).put("state","starting").put("automatic_upload",upload).put("endpoint",endpoint).put("token_key",key);
        String mid=j.getString("meeting_id");
        if(CaptureOwnership.provisionedOrRequired(c)){CaptureOwnership.reserve(c,CaptureOwnership.Mode.LEGACY,mid);save(c,j);}
        else{save(c,j);setLegacyPreference(c,mid);}return j;
    }
    static synchronized void add(Context c,String meeting,JSONObject item)throws Exception{
        JSONObject j=load(c,meeting);if("finished".equals(j.optString("state")))throw new IOException("Meeting sealed");
        appendUnique(j,item);save(c,j);
    }
    private static void appendUnique(JSONObject j,JSONObject item)throws Exception{
        JSONArray items=j.getJSONArray("items");String id=item.getString("id");for(int i=0;i<items.length();i++)if(id.equals(items.getJSONObject(i).getString("id")))throw new IOException("Duplicate item");
        items.put(item);
    }
    /** Journal before recorder opens the file. If the process dies, the raw tail is discoverable. */
    static synchronized void openSegment(Context c,String meeting,String segment,String when)throws Exception{
        JSONObject j=load(c,meeting);String state=j.optString("state");
        if(j.has("open_segment")||!("starting".equals(state)||"paused".equals(state)))throw new IOException("Cannot start segment");
        j.put("open_segment",new JSONObject().put("id",segment).put("captured_at",when).put("filename",segment+".m4a"));save(c,j);
    }
    /** Commit closed media and clear the journal in one atomic manifest write. */
    static synchronized void closeSegment(Context c,String meeting,JSONObject item)throws Exception{
        JSONObject j=load(c,meeting);JSONObject open=j.getJSONObject("open_segment");
        if(!open.getString("id").equals(item.getString("id")))throw new IOException("Segment journal mismatch");
        appendUnique(j,item);j.remove("open_segment");save(c,j);
    }
    /** Never reuse a request code, including across Activity recreation. */
    private static final int CAMERA_REQUEST_FIRST=0x4000,CAMERA_REQUEST_LAST=0x7fff;
    static boolean cameraRequest(int request){return request>=CAMERA_REQUEST_FIRST&&request<=CAMERA_REQUEST_LAST;}
    private static int allocateCameraRequest(Context c)throws IOException{
        android.content.SharedPreferences prefs=c.getSharedPreferences("state",0);
        int request;
        try{request=Integer.parseInt(prefs.getString("next_camera_request",Integer.toString(CAMERA_REQUEST_FIRST)));}catch(Exception invalid){throw new IOException("Camera request counter invalid");}
        if(!cameraRequest(request)||!prefs.edit().putString("next_camera_request",Integer.toString(request+1)).commit())throw new IOException("Camera request unavailable");
        return request;
    }
    /** Persist the exact request BEFORE any external grant; never expose the final JPEG inode. */
    static int openPhoto(Context c,String meeting,String photo)throws Exception{
        File cameraRoot=LegacyCameraAdmission.trustedMeetingRoot(c.getFilesDir());
        CanonicalPhotoStaging.admit(cameraRoot,File::getUsableSpace);
        synchronized(MeetingStore.class){
        JSONObject j=load(c,meeting);
        if(!meeting.equals(active(c))||!j.optBoolean("consent")||!"recording".equals(j.optString("state"))||j.has("open_photo")||!validId(photo))throw new IOException("Photo unavailable");
        File stage=CanonicalPhotoStaging.stage(cameraRoot,meeting,photo),target=LegacyCameraAdmission.target(cameraRoot,meeting,photo);
        if(stage.exists()||target.exists())throw new IOException("Photo already exists");
        int request=allocateCameraRequest(c);
        JSONArray retained=j.optJSONArray("retained_camera_sources");if(retained==null)retained=new JSONArray();
        retained.put(new JSONObject().put("id",photo).put("retention","unverified camera source; no cleanup proof"));
        j.put("retained_camera_sources",retained);
        j.put("open_photo",new JSONObject().put("id",photo).put("opened_at",now()).put("filename",photo+".jpg").put("request",request).put("stage_version",1));
        // Source descriptors can outlive any callback; keep this meeting local until
        // an explicit, separately qualified retention/deletion policy exists.
        if(!j.has("camera_original_upload_opt_in"))j.put("camera_original_upload_opt_in",j.optBoolean("automatic_upload"));
        j.put("automatic_upload",false).put("recovery_required",true).put("delivery","local (camera source retained)");
        save(c,j);
        if(!stage.createNewFile())throw new IOException("Camera stage not created");
        return request;
        }
    }
    static synchronized boolean photoOpen(Context c,String meeting,String photo)throws Exception{
        JSONObject open=load(c,meeting).optJSONObject("open_photo");return open!=null&&photo.equals(open.optString("id"));
    }
    static synchronized String openPhotoId(Context c,String meeting)throws Exception{
        JSONObject open=load(c,meeting).optJSONObject("open_photo");return open==null?"":open.getString("id");
    }
    private static JSONObject requirePhoto(JSONObject j,String photo)throws Exception{
        JSONObject open=j.optJSONObject("open_photo");if(open==null||!photo.equals(open.optString("id")))throw new IOException("Stale photo result");return open;
    }
    private static void requirePhotoRequest(JSONObject open,int request)throws Exception{
        if(!cameraRequest(request)||open.optInt("stage_version")!=1||open.optInt("request")!=request)throw new IOException("Stale or legacy camera output");
    }
    static synchronized File cameraStage(Context c,String meeting,String photo)throws Exception{
        if(!meeting.equals(active(c)))throw new IOException("Inactive camera");
        JSONObject j=load(c,meeting),open=requirePhoto(j,photo);
        requirePhotoRequest(open,open.optInt("request"));
        File f=CanonicalPhotoStaging.stage(LegacyCameraAdmission.trustedMeetingRoot(c.getFilesDir()),meeting,photo);
        if(!f.isFile())throw new IOException("Missing camera source");
        return f;
    }
    static synchronized boolean photoLaunchReady(Context c,String meeting,String photo,int request)throws Exception{
        JSONObject j=load(c,meeting),open=requirePhoto(j,photo);requirePhotoRequest(open,request);
        return meeting.equals(active(c))&&j.optBoolean("consent")&&"recording".equals(j.optString("state"))
            &&cameraStage(c,meeting,photo).length()==0;
    }
    /** Copy only to a fresh private file, verify actual JPEG, then atomically publish metadata.
     * The external source inode is NEVER deleted, even after an exact successful copy. */
    interface PhotoValidator { void validate(File source)throws Exception; }
    static void closePhoto(Context c,String meeting,String photo,int request,PhotoValidator validator)throws Exception{
        File source,target,temp;
        synchronized(MeetingStore.class){
            JSONObject j=load(c,meeting),open=requirePhoto(j,photo);requirePhotoRequest(open,request);
            if(!meeting.equals(active(c))||"finished".equals(j.optString("state")))throw new IOException("Camera result unavailable");
            source=cameraStage(c,meeting,photo);target=LegacyCameraAdmission.target(LegacyCameraAdmission.trustedMeetingRoot(c.getFilesDir()),meeting,photo);
            temp=new File(target.getParentFile(),photo+".snapshot.tmp");
            if(!CanonicalPhotoStaging.safe(temp)||!CanonicalPhotoStaging.safe(target)||target.exists()||!temp.createNewFile())throw new IOException("Camera snapshot not new");
        }
        // No global store lock during large reads, hashing or bitmap decode.
        boolean moved=false;
        try{
        CanonicalPhotoStaging.copyExact(source,temp);
        validator.validate(temp);
        JSONObject item=media(photo,"photo",temp,now()).put("filename",target.getName());
        synchronized(MeetingStore.class){
            JSONObject j=load(c,meeting),open=requirePhoto(j,photo);requirePhotoRequest(open,request);
            if(!meeting.equals(active(c))||"finished".equals(j.optString("state"))||target.exists())throw new IOException("Camera result stale");
            // Both names are app-private; neither was ever granted to an external camera.
            java.nio.file.Files.move(temp.toPath(),target.toPath(),java.nio.file.StandardCopyOption.ATOMIC_MOVE);
            moved=true;
            appendUnique(j,item);j.remove("open_photo");save(c,j);
        }
        }finally{
            // Only the never-exposed private temporary inode, before publish.
            // Camera source and moved canonical evidence are retained.
            if(!moved&&CanonicalPhotoStaging.safe(temp)&&temp.isFile())java.nio.file.Files.deleteIfExists(temp.toPath());
        }
    }
    static synchronized void cancelPhoto(Context c,String meeting,String photo,int request)throws Exception{
        JSONObject j=load(c,meeting),open=requirePhoto(j,photo);requirePhotoRequest(open,request);
        retainUncertainPhoto(c,j);
    }
    private static void retainUncertainPhoto(Context c,JSONObject j)throws Exception {
        if("finished".equals(j.optString("state")))throw new IOException("Meeting sealed");
        // Even empty old .jpg or new staging output may have an open external writer.
        // No cancellation, recovery, or callback is descriptor-closure proof.
        if(!j.has("camera_original_upload_opt_in"))j.put("camera_original_upload_opt_in",j.optBoolean("automatic_upload"));
        JSONObject open=j.getJSONObject("open_photo");
        if(open.optInt("stage_version")!=1){
            JSONArray retained=j.optJSONArray("retained_camera_sources");if(retained==null)retained=new JSONArray();
            retained.put(new JSONObject().put("id",open.getString("id")).put("legacy_output",true).put("retention","unverified legacy camera source; no cleanup proof"));
            j.put("retained_camera_sources",retained);
        }
        j.put("automatic_upload",false).put("recovery_required",true).put("delivery","local (photo recovery)");
        j.remove("open_photo");save(c,j);
    }
    static synchronized void resolvePhotoAfterPause(Context c,String meeting,String photo)throws Exception{
        JSONObject j=load(c,meeting);requirePhoto(j,photo);if(!"paused".equals(j.optString("state")))throw new IOException("Pause microphone before resolving photo");
        retainUncertainPhoto(c,j);
    }
    /** Atomically reserve sealing; camera can no longer open after this decision. */
    static synchronized boolean beginFinishing(Context c,String id)throws Exception{
        JSONObject j=load(c,id);String state=j.optString("state");if(!("recording".equals(state)||"paused".equals(state))||j.has("open_photo"))return false;
        j.put("state","finishing");save(c,j);return true;
    }
    static JSONObject media(String item,String kind,File f,String when)throws Exception{
        long size=f.length();if(size<=0)throw new IOException("Empty media");
        MessageDigest h=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)h.update(b,0,n);}
        if(f.length()!=size)throw new IOException("Media changed during hashing");
        StringBuilder hex=new StringBuilder();for(byte b:h.digest())hex.append(String.format(Locale.ROOT,"%02x",b&255));
        return new JSONObject().put("id",item).put("kind",kind).put("captured_at",when).put("filename",f.getName())
          .put("mime",kind.equals("audio")?"audio/mp4":"image/jpeg").put("sha256",hex.toString()).put("size_bytes",size);
    }
    static synchronized void addText(Context c,String meeting,String kind,String text)throws Exception{
        add(c,meeting,new JSONObject().put("id",id()).put("kind",kind).put("captured_at",now()).put("text",text));
    }
    static String legacyPreference(Context c){return c.getSharedPreferences("state",0).getString("active","");}
    private static void setLegacyPreference(Context c,String id)throws IOException{try{if(!c.getSharedPreferences("state",0).edit().putString("active",id).commit())throw new IOException("Unable to persist active meeting");}finally{LocalChanges.capture();}}
    static synchronized String active(Context c){
        if(!CaptureOwnership.provisionedOrRequired(c))return legacyPreference(c);
        try{CaptureOwnership.Owner owner=CaptureOwnership.current(c);return owner.mode==CaptureOwnership.Mode.LEGACY?owner.meeting:"";}
        catch(Exception e){throw new IllegalStateException("Capture ownership unavailable",e);}
    }
    static synchronized boolean clearFinishedActive(Context c,String expected)throws Exception{
        if(!expected.equals(active(c)))return false;
        if(!"finished".equals(load(c,expected).optString("state")))throw new IOException("Meeting is not finished");
        if(CaptureOwnership.provisionedOrRequired(c))CaptureOwnership.releaseTerminal(c,CaptureOwnership.Mode.LEGACY,expected);
        else setLegacyPreference(c,"");return true;
    }
    static synchronized void reconcileStoppedLegacy(Context c,String expected,boolean stopped)throws Exception{
        if(!stopped||!expected.equals(active(c)))throw new IOException("Capture recovery not authorized");
        if("finished".equals(load(c,expected).optString("state")))clearFinishedActive(c,expected);
        else interrupt(c,expected);
    }
    static synchronized void state(Context c,String id,String state)throws Exception{JSONObject j=load(c,id);j.put("state",state);save(c,j);}
    /** Never infer a raw/uncommitted segment is uploadable, even when its bytes look playable. */
    static synchronized void interrupt(Context c,String id)throws Exception{
        JSONObject j=load(c,id);if("finished".equals(j.optString("state")))return;
        j.remove(LegacyAudioCompletionWriter.FIELD);j.put("state","interrupted").put("automatic_upload",false).put("delivery","local (interrupted)");save(c,j);
    }
    static synchronized JSONObject finishInterrupted(Context c,String id)throws Exception{
        interrupt(c,id);JSONObject j=load(c,id);if(!"interrupted".equals(j.optString("state")))throw new IOException("Not interrupted");
        j.put("ended_at",now()).put("state","finished").put("delivery","local (interrupted)").put("recovery_required",true);save(c,j);
        clearFinishedActive(c,id);return j;
    }
    static synchronized JSONObject finish(Context c,String id)throws Exception{return finish(c,id,null,null);}
    static synchronized JSONObject finish(Context c,String id,LegacyAudioCompletionWriter.Prepared audioSeal,LegacyAudioCompletionWriter.FinishGuard guard)throws Exception{
        return finish(c,id,audioSeal,guard,null);
    }
    static synchronized JSONObject finish(Context c,String id,LegacyAudioCompletionWriter.Prepared audioSeal,LegacyAudioCompletionWriter.FinishGuard guard,ProductLocalCaptureProof.Session product)throws Exception{
        JSONObject j=load(c,id);if(!"finishing".equals(j.optString("state"))||j.has("open_segment")||j.has("open_photo")||"interrupted".equals(j.optString("state")))throw new IOException("Unreviewed partial recording");
        // Atomic normal Finish is the only receipt writer. Unavailable or
        // mismatched proof retains the normal local record without a seal.
        JSONObject completion=null;
        if(audioSeal!=null)try{completion=audioSeal.receiptIfCurrent(j,active(c),guard);}catch(Exception unavailable){/* optional proof only */}
        j.remove(LegacyAudioCompletionWriter.FIELD);if(completion!=null)j.put(LegacyAudioCompletionWriter.FIELD,completion);
        j.put("ended_at",now()).put("state","finished").put("delivery",j.getBoolean("automatic_upload")?"pending":j.optBoolean("recovery_required")?"local (recovery)":"local");save(c,j);
        if(completion!=null)try{if(product==null)LegacyAudioProvenance.publishFromNormalFinish(c,j,completion);else product.captureFinished(audioSeal,j,completion);}catch(Exception unavailable){/* Normal recording retained; missing private witness holds processing. */}
        clearFinishedActive(c,id);return j;
    }
    static synchronized void delivery(Context c,String id,String status)throws Exception{JSONObject j=load(c,id);j.put("delivery",status);save(c,j);}
    static synchronized boolean manifestAccepted(Context c,String id)throws Exception{return load(c,id).optBoolean("manifest_accepted");}
    static synchronized void markManifestAccepted(Context c,String id)throws Exception{JSONObject j=load(c,id);j.put("manifest_accepted",true);save(c,j);}
    static synchronized Set<String> acknowledgedItems(Context c,String id)throws Exception{
        JSONObject j=load(c,id);return itemReceipts(j);
    }
    private static Set<String> itemReceipts(JSONObject j)throws Exception{
        Set<String> ids=new HashSet<>();JSONArray receipts=j.optJSONArray("acknowledged_items");if(receipts!=null)for(int i=0;i<receipts.length();i++)ids.add(receipts.getString(i));return ids;
    }
    static synchronized void markItemAccepted(Context c,String id,String item)throws Exception{
        JSONObject j=load(c,id);if(!j.optBoolean("manifest_accepted"))throw new IOException("Missing manifest receipt");
        boolean known=false;JSONArray items=j.getJSONArray("items");for(int i=0;i<items.length();i++){JSONObject value=items.getJSONObject(i);if(item.equals(value.optString("id"))&&value.has("filename")){known=true;break;}}
        if(!known)throw new IOException("Unknown media receipt");
        if(!itemReceipts(j).contains(item)){JSONArray receipts=j.optJSONArray("acknowledged_items");if(receipts==null)receipts=new JSONArray();receipts.put(item);j.put("acknowledged_items",receipts);save(c,j);}
    }
    static synchronized boolean retryBlocked(Context c,String id)throws Exception{
        JSONObject j=load(c,id);if(!"finished".equals(j.optString("state"))||!j.optString("delivery").startsWith("blocked")||!j.optBoolean("automatic_upload")||j.optBoolean("recovery_required")||j.has("open_segment")||j.has("open_photo"))return false;
        j.put("delivery","pending");save(c,j);return true;
    }
    static JSONObject manifest(JSONObject j)throws Exception{
        JSONObject m=new JSONObject();for(String key:new String[]{"meeting_id","title","started_at","ended_at","consent","items"})m.put(key,j.get(key));return m;
    }
    /** No global store lock around history traversal. */
    static List<JSONObject> recent(Context c,int limit){
        List<JSONObject> out=new ArrayList<>();File[] dirs=root(c).listFiles(File::isDirectory);if(dirs==null)return out;
        Arrays.sort(dirs,(a,b)->Long.compare(b.lastModified(),a.lastModified()));
        for(File d:dirs){if(out.size()>=limit)break;try{out.add(load(c,d.getName()));}catch(Exception ignored){}}
        out.sort((a,b)->b.optString("started_at").compareTo(a.optString("started_at")));return out;
    }
    static List<JSONObject> list(Context c){return recent(c,Integer.MAX_VALUE);}
    /** Read-only legacy-capped history projection; media/credentials are not returned. */
    static final class HistoryPage {
        final List<JSONObject> rows;final boolean truncated,incomplete;
        HistoryPage(List<JSONObject> rows,boolean truncated,boolean incomplete){this.rows=rows;this.truncated=truncated;this.incomplete=incomplete;}
    }
    static HistoryPage finishedHistory(Context c,int limit,java.util.function.BooleanSupplier current)throws IOException{
        List<JSONObject> loaded=new ArrayList<>();
        File[] dirs=root(c).listFiles(File::isDirectory);
        if(dirs==null)throw new IOException("History unavailable");
        Arrays.sort(dirs,(x,y)->Long.compare(y.lastModified(),x.lastModified()));
        for(File d:dirs){
            if(!current.getAsBoolean())throw new InterruptedIOException("History selection changed");
            if(loaded.size()>limit)break;
            try{loaded.add(load(c,d.getName()));}catch(Exception ignored){}
        }
        loaded.sort((x,y)->y.optString("started_at").compareTo(x.optString("started_at")));
        List<JSONObject> rows=new ArrayList<>();
        for(int i=0;i<Math.min(loaded.size(),limit);i++){
            if(!current.getAsBoolean())throw new InterruptedIOException("History selection changed");
            JSONObject row=loaded.get(i);
            try{if("finished".equals(row.optString("state"))&&validId(row.optString("meeting_id")))rows.add(new JSONObject().put("meeting_id",row.optString("meeting_id")).put("title",row.optString("title","Meeting")).put("started_at",row.optString("started_at")).put("delivery",row.optString("delivery")));}catch(Exception unavailable){throw new IOException("History unavailable",unavailable);}
        }
        if(!current.getAsBoolean())throw new InterruptedIOException("History selection changed");
        return new HistoryPage(rows,loaded.size()>limit,false);
    }

    static List<File> localMedia(Context c,String id)throws Exception{
        // Old pending/recovered camera JPEGs are still potentially externally writable.
        // Never silently present or export them as a stable local asset.
        JSONObject j=load(c,id);Set<String> uncertain=new HashSet<>();
        JSONObject open=j.optJSONObject("open_photo");if(open!=null&&open.optInt("stage_version")!=1&&validId(open.optString("id")))uncertain.add(open.getString("id")+".jpg");
        JSONArray retained=j.optJSONArray("retained_camera_sources");
        if(retained!=null)for(int i=0;i<retained.length();i++){JSONObject entry=retained.getJSONObject(i);if(entry.optBoolean("legacy_output")&&validId(entry.optString("id")))uncertain.add(entry.getString("id")+".jpg");}
        List<File> files=new ArrayList<>();File[] found=dir(c,id).listFiles();if(found!=null)for(File f:found)if(f.isFile()&&validAsset(f.getName())&&!uncertain.contains(f.getName())&&f.length()>0)files.add(f);
        files.sort(Comparator.comparingLong(File::lastModified).thenComparing(File::getName));return files;
    }
    static Set<String> committedNames(JSONObject m)throws Exception{
        Set<String> known=new HashSet<>();JSONArray items=m.getJSONArray("items");for(int i=0;i<items.length();i++){JSONObject item=items.getJSONObject(i);if(item.has("filename"))known.add(item.getString("filename"));}return known;
    }
    /** Explicit, local SAF export only. Never include endpoint/token_key or upload metadata. */
    static void exportLocal(Context c,String id,OutputStream out)throws Exception{
        JSONObject m=load(c,id);if(!"finished".equals(m.optString("state")))throw new IOException("Finish locally before export");
        Set<String> known=committedNames(m);JSONArray raw=new JSONArray();List<File> files=localMedia(c,id);
        for(File f:files)if(!known.contains(f.getName()))raw.put(new JSONObject().put("filename",f.getName()).put("status","unverified partial/media not committed").put("size_bytes",f.length()));
        JSONArray retained=m.optJSONArray("retained_camera_sources");int retainedCount=retained==null?0:retained.length();JSONObject pending=m.optJSONObject("open_photo");if(pending!=null&&pending.optInt("stage_version")!=1)retainedCount++;
        JSONObject export=manifest(m);if(retainedCount>0)export.put("retained_unverified_camera_source_count",retainedCount);export.put("unverified_local_media",raw).put("recovery_required",m.optBoolean("recovery_required"));
        try(ZipOutputStream z=new ZipOutputStream(out)){
            z.putNextEntry(new ZipEntry("meeting.json"));z.write(export.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));z.closeEntry();
            byte[] buf=new byte[16384];for(File f:files){z.putNextEntry(new ZipEntry(f.getName()));try(InputStream in=new FileInputStream(f)){int n;while((n=in.read(buf))!=-1)z.write(buf,0,n);}z.closeEntry();}
        }
    }
}
