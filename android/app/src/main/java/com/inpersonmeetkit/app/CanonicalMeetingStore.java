package com.inpersonmeetkit.app;

import android.content.Context;
import android.util.AtomicFile;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/**
 * Disabled native storage seam for NEW local-only canonical meetings.
 * Uses the legacy writer monitor to serialize operations in the app's
 * single process, and reloads the authoritative event stream per operation.
 * No recorder, UI, camera or transport caller is registered.
 */
final class CanonicalMeetingStore {
    private static final String VERSION="meetkit-canonical-snapshot-v1";
    private static final long MAX_BYTES=8L*1024*1024;
    private final Context context;
    private final NativeTimeline.Clock clock;
    private final String tenant,source;
    CanonicalMeetingStore(Context context, NativeTimeline.Clock clock,String tenant,String source){
        this.context=context;this.clock=clock;this.tenant=id(tenant);this.source=id(source);
    }
    private static String id(String value){
        if(value==null||!UUID.fromString(value).toString().equals(value)||value.equals("00000000-0000-0000-0000-000000000000"))
            throw new IllegalArgumentException("invalid_uuid");
        return value;
    }
    private File root(){return new File(context.getFilesDir(),"canonical-meetings-v1");}
    // Fixed app-private media namespace, never caller-selected; not created by startup.
    File lifecycleMediaRoot()throws IOException{
        // Resolve only the Android-owned Context root, not caller-supplied
        // child paths. /data/user/0 may legitimately alias /data/data.
        File trusted=context.getFilesDir().getCanonicalFile();
        require(trusted.isDirectory(),"trusted_files_directory_unavailable");
        File child=new File(trusted,"canonical-media-v1");
        require(!java.nio.file.Files.isSymbolicLink(child.toPath())&&child.getCanonicalFile().equals(child.getAbsoluteFile()),"noncanonical_media_root");
        return child;
    }
    private File marker(){return new File(root(),"schema");}
    private File path(String meeting){return new File(root(),id(meeting)+".json");}
    private static void require(boolean test,String reason)throws IOException{if(!test)throw new IOException(reason);}
    private static boolean anyFile(File f){return f.exists()||new File(f.getPath()+".bak").exists()||new File(f.getPath()+".new").exists();}
    // Explicit provisioning entry, never called from startup or from legacy MeetingStore.
    void initializeNewStore(boolean explicitlyEnabled)throws Exception{
        synchronized(MeetingStore.class){
            require(explicitlyEnabled,"canonical_store_disabled");
            require(MeetingStore.active(context).isEmpty(),"legacy_capture_active");
            CaptureOwnership.provision(context,explicitlyEnabled);
            File dir=root();if(!dir.exists())require(dir.mkdir(),"store_unavailable");
            require(dir.isDirectory(),"store_unavailable");
            if(anyFile(marker())){validateSchema();return;}
            String[] contents=dir.list();require(contents!=null&&contents.length==0,"unknown_store_contents");
            write(marker(),VERSION.getBytes(StandardCharsets.UTF_8));
        }
    }
    private void validateSchema()throws Exception{
        require(root().isDirectory()&&anyFile(marker()),"canonical_store_not_initialized");
        String version=new String(read(marker(),64),StandardCharsets.UTF_8);
        require(VERSION.equals(version),"unsupported_store_version");
    }
    private static byte[] read(File file,long max)throws Exception{
        require(file.length()<=max&&new File(file.getPath()+".bak").length()<=max&&new File(file.getPath()+".new").length()<=max,"snapshot_too_large");
        byte[] bytes=new AtomicFile(file).readFully();require(bytes.length<=max,"snapshot_too_large");return bytes;
    }
    private static void write(File dest,byte[] bytes)throws Exception{
        AtomicFile f=new AtomicFile(dest);FileOutputStream stream=f.startWrite();boolean finished=false;
        try{stream.write(bytes);f.finishWrite(stream);finished=true;}
        catch(Exception e){if(!finished)f.failWrite(stream);throw e;}
        // Android AtomicFile finishWrite can return despite a failed rename.
        // Confirm exact persisted bytes before reporting success. Actual FDE,
        // storage loss, fsync and kill safety remain device qualification work.
        require(Arrays.equals(bytes,read(dest,MAX_BYTES)),"atomic_readback_mismatch");
    }
    private static JSONObject json(File file)throws Exception{return new JSONObject(new String(read(file,MAX_BYTES),StandardCharsets.UTF_8));}
    private static JSONObject copy(JSONObject o)throws Exception{return new JSONObject(o.toString());}
    private static void save(File file,JSONObject value)throws Exception{
        byte[] bytes=NativeTimeline.canonical(value).getBytes(StandardCharsets.UTF_8);
        require(bytes.length<=MAX_BYTES,"snapshot_too_large");write(file,bytes);
    }
    private static final class Staged implements NativeTimeline.Store{
        JSONObject state;
        public JSONObject read()throws Exception{return state==null?null:copy(state);}
        public void replace(JSONObject value)throws Exception{state=copy(value);}
    }
    private static final class Disk implements NativeTimeline.Store{
        private final File file;
        Disk(File file){this.file=file;}
        public JSONObject read()throws Exception{return json(file);} // missing/corrupt is NEVER an empty history
        public void replace(JSONObject value)throws Exception{save(file,value);}
    }
    // Derive terminal proof from the persisted file, not a flag supplied by
    // the caller. No clock or capture APIs are accessed during replay.
    static boolean persistedSealed(Context c,String meeting)throws Exception{
        File root=new File(c.getFilesDir(),"canonical-meetings-v1");
        require(VERSION.equals(new String(read(new File(root,"schema"),64),StandardCharsets.UTF_8)),"unsupported_store_version");
        File file=new File(root,id(meeting)+".json");JSONObject snapshot=json(file);
        JSONObject created=snapshot.getJSONArray("events").getJSONObject(0);
        NativeTimeline.Store readOnly=new NativeTimeline.Store(){public JSONObject read()throws Exception{return copy(snapshot);}public void replace(JSONObject ignored)throws Exception{throw new IOException("read_only");}};
        NativeTimeline t=new NativeTimeline(readOnly,null,created.getString("tenant_id"),meeting,created.getString("capture_source_id"));
        return t.revision()>=3&&"SEALED".equals(t.status());
    }
    private NativeTimeline open(String meeting)throws Exception{
        validateSchema();File file=path(meeting);require(anyFile(file),"meeting_not_found");
        NativeTimeline timeline=new NativeTimeline(new Disk(file),clock,tenant,meeting,source);
        require(timeline.revision()>=3,"incomplete_creation");return timeline;
    }
    private void noOtherActive()throws Exception{
        require(MeetingStore.active(context).isEmpty(),"legacy_capture_active");
        String[] names=root().list();require(names!=null,"store_unavailable");
        Set<String> meetings=new HashSet<>();
        for(String entry:names){
            if(entry.equals("schema")||entry.equals("schema.bak")||entry.equals("schema.new"))continue;
            // Recover/inspect AtomicFile companions; unknown or corrupt files
            // fail closed rather than assuming no active capture.
            String basename=entry.replaceFirst("\\.json(?:\\.bak|\\.new)?$","");
            require(!basename.equals(entry),"unknown_store_contents");
            meetings.add(id(basename));
        }
        for(String meeting:meetings)require(open(meeting).status().equals("SEALED"),"canonical_capture_active");
    }
    // Caller supplies stable creation ID before attempting commit; after any
    // ambiguous error inspect that exact ID, never blindly retry a new one.
    JSONObject createLocal(String meeting,String title,boolean participantConsent,boolean foregroundConfirmed)throws Exception{
        synchronized(MeetingStore.class){
            validateSchema();require(participantConsent&&foregroundConfirmed,"explicit_confirmation_required");
            File file=path(meeting);require(!anyFile(file),"meeting_already_exists");noOtherActive();
            Staged stage=new Staged();
            NativeTimeline t=new NativeTimeline(stage,clock,tenant,meeting,source);
            t.create(title);t.consent(true);t.selectLocal();
            // No partially committed CREATED/consent-only meeting at successful creation.
            CaptureOwnership.reserve(context,CaptureOwnership.Mode.CANONICAL,meeting);save(file,stage.state);return view(open(meeting));
        }
    }
    private static JSONObject view(NativeTimeline t)throws Exception{
        return new JSONObject().put("status",t.status()).put("revision",t.revision()).put("events",t.localEvents());
    }
    JSONObject readView(String meeting)throws Exception{
        synchronized(MeetingStore.class){return view(open(meeting));}
    }
    /** Exact private selected journal; do not recover/rename AtomicFile companions during review. */
    JSONObject readCompanionView(String meeting)throws Exception{
        synchronized(MeetingStore.class){
            File trusted=context.getFilesDir().getCanonicalFile();
            File dir=new File(trusted,"canonical-meetings-v1"), marker=new File(dir,"schema"), snapshot=new File(dir,id(meeting)+".json");
            require(CanonicalPhotoStaging.safe(dir)&&dir.isDirectory(),"canonical_store_not_initialized");
            for(File f:new File[]{marker,snapshot}){
                require(CanonicalPhotoStaging.safe(f)&&f.isFile(),"camera_review_unavailable");
                for(String suffix:new String[]{".bak",".new"}){
                    File side=new File(f.getPath()+suffix);
                    require(CanonicalPhotoStaging.safe(side)&&!side.exists(),"camera_review_recovery_pending");
                }
            }
            // readView validates the complete authoritative stream and exact tenant/source.
            // The AtomicFile sidecars are absent and the writer monitor is held.
            return readView(meeting);
        }
    }
    private interface Change {JSONObject apply(NativeTimeline t)throws Exception;}
    private JSONObject change(String meeting,int expected,Change operation)throws Exception{
        synchronized(MeetingStore.class){
            CaptureOwnership.requireOwner(context,CaptureOwnership.Mode.CANONICAL,meeting);
            NativeTimeline timeline=open(meeting);
            require(timeline.revision()==expected,"revision_conflict");
            return operation.apply(timeline);
        }
    }
    JSONObject beforeSegment(String meeting,int rev,String segment,String media)throws Exception{return change(meeting,rev,t->t.openSegment(segment,media));}
    JSONObject closedSegment(String meeting,int rev,String segment,JSONObject validated,long releaseElapsed,boolean released)throws Exception{return change(meeting,rev,t->t.closeSegment(segment,validated,releaseElapsed,released));}
    JSONObject paused(String meeting,int rev,long releaseElapsed,boolean released)throws Exception{return change(meeting,rev,t->t.pause(releaseElapsed,released));}
    JSONObject resumed(String meeting,int rev,boolean foregroundConfirmed)throws Exception{return change(meeting,rev,t->t.resume(foregroundConfirmed));}
    JSONObject beforePhoto(String meeting,int rev,String photo,String media)throws Exception{return change(meeting,rev,t->t.openPhoto(photo,media));}
    JSONObject savedPhoto(String meeting,int rev,String photo,JSONObject validated,long requestElapsed,long resultElapsed)throws Exception{return change(meeting,rev,t->t.savePhoto(photo,validated,requestElapsed,resultElapsed));}
    JSONObject emptyPhotoCanceled(String meeting,int rev,String photo,boolean knownEmpty)throws Exception{return change(meeting,rev,t->t.cancelPhoto(photo,knownEmpty));}
    JSONObject note(String meeting,int rev,String item,String text)throws Exception{return change(meeting,rev,t->t.note(item,text));}
    JSONObject bookmark(String meeting,int rev,String item,String label)throws Exception{return change(meeting,rev,t->t.bookmark(item,label));}
    JSONObject beforePhotoAt(String meeting,int rev,String photo,String media,long observed)throws Exception{return change(meeting,rev,t->t.openPhotoAt(photo,media,observed));}
    JSONObject emptyPhotoCanceledAt(String meeting,int rev,String photo,boolean knownEmpty,long observed)throws Exception{return change(meeting,rev,t->t.cancelPhotoAt(photo,knownEmpty,observed));}
    JSONObject noteAt(String meeting,int rev,String item,String text,long observed)throws Exception{return change(meeting,rev,t->t.noteAt(item,text,observed));}
    JSONObject bookmarkAt(String meeting,int rev,String item,String label,long observed)throws Exception{return change(meeting,rev,t->t.bookmarkAt(item,label,observed));}
    JSONObject interrupted(String meeting,int rev,String reason,boolean noMic)throws Exception{return change(meeting,rev,t->t.interrupt(reason,noMic));}
    JSONObject recovered(String meeting,int rev,Collection<String> excluded,boolean confirmed)throws Exception{return change(meeting,rev,t->t.recover(excluded,confirmed));}
    JSONObject seal(String meeting,int rev,boolean stopped)throws Exception{
        synchronized(MeetingStore.class){JSONObject event=change(meeting,rev,t->t.seal(stopped));
            require("SEALED".equals(open(meeting).status()),"unverified_seal");
            CaptureOwnership.releaseTerminal(context,CaptureOwnership.Mode.CANONICAL,meeting);return event;}
    }
    void reconcileStopped(String meeting,boolean stopped)throws Exception{
        synchronized(MeetingStore.class){
            require(stopped,"microphone_not_released");CaptureOwnership.requireOwner(context,CaptureOwnership.Mode.CANONICAL,meeting);
            NativeTimeline t=open(meeting);
            if("SEALED".equals(t.status()))CaptureOwnership.releaseTerminal(context,CaptureOwnership.Mode.CANONICAL,meeting);
            else {JSONArray events=t.localEvents();String lastEpoch=events.getJSONObject(events.length()-1).getString("clock_epoch");
                if(!"INTERRUPTED".equals(t.status())||!clock.epoch().equals(lastEpoch))t.interrupt("process_restart",true);}
            // Interruption never frees ownership or grants resume. Recovery must
            // remain explicit and seal must still pass the canonical event rules.
        }
    }
    // No network, agent-selection or transfer methods exposed by this seam.
}
