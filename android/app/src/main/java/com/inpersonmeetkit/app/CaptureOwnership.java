package com.inpersonmeetkit.app;

import android.content.Context;
import android.util.AtomicFile;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** Local single-process capture exclusion. Provision explicitly, never during startup. */
final class CaptureOwnership {
    enum Mode {NONE,LEGACY,CANONICAL}
    static final class Owner {
        final Mode mode;final String meeting;final Set<String> abandoned;
        Owner(Mode mode,String meeting,Set<String> abandoned){this.mode=mode;this.meeting=meeting;this.abandoned=abandoned;}
        boolean matches(Mode m,String id){return mode==m&&meeting.equals(id);}
    }
    private static final int MAX=128*1024,MAX_ABANDONED=1000;
    private static File file(Context c){return new File(c.getFilesDir(),"capture-owner-v1.json");}
    static boolean anyFile(File f){return f.exists()||new File(f.getPath()+".bak").exists()||new File(f.getPath()+".new").exists();}
    static boolean provisionedOrRequired(Context c){
        // A canonical root without this owner record is not safe to downgrade.
        return anyFile(file(c))||new File(c.getFilesDir(),"canonical-meetings-v1").exists()||new File(c.getFilesDir(),"canonical-media-v1").exists();
    }
    private static void require(boolean condition,String message)throws IOException{if(!condition)throw new IOException(message);}
    private static String uuid(String value){if(!MeetingStore.validId(value)||"00000000-0000-0000-0000-000000000000".equals(value))throw new IllegalArgumentException("invalid_meeting");return value;}
    private static byte[] read(Context c)throws IOException{
        File f=file(c);require(f.length()<=MAX&&new File(f.getPath()+".bak").length()<=MAX&&new File(f.getPath()+".new").length()<=MAX,"owner_record_too_large");
        byte[] b=new AtomicFile(f).readFully();require(b.length<=MAX,"owner_record_too_large");return b;
    }
    static Owner current(Context c)throws Exception{
        synchronized(MeetingStore.class){
            JSONObject o=new JSONObject(new String(read(c),StandardCharsets.UTF_8));
            require(o.length()==4&&o.getInt("schema_version")==1,"invalid_owner_record");
            Mode mode=Mode.valueOf(o.getString("mode"));String meeting=o.getString("meeting");
            require(mode==Mode.NONE?meeting.isEmpty():uuid(meeting).equals(meeting),"invalid_owner_record");
            JSONArray prior=o.getJSONArray("abandoned");require(prior.length()<=MAX_ABANDONED,"owner_record_too_large");
            Set<String> abandoned=new TreeSet<>();for(int i=0;i<prior.length();i++)require(abandoned.add(uuid(prior.getString(i))),"invalid_owner_record");
            require(!abandoned.contains(meeting),"invalid_owner_record");return new Owner(mode,meeting,abandoned);
        }
    }
    private static void write(Context c,Owner owner)throws Exception{
        JSONObject o=new JSONObject().put("schema_version",1).put("mode",owner.mode.name()).put("meeting",owner.meeting).put("abandoned",new JSONArray(owner.abandoned));
        byte[] bytes=NativeTimeline.canonical(o).getBytes(StandardCharsets.UTF_8);require(bytes.length<=MAX,"owner_record_too_large");
        try{
            AtomicFile f=new AtomicFile(file(c));FileOutputStream stream=f.startWrite();try{stream.write(bytes);f.finishWrite(stream);}catch(Exception e){f.failWrite(stream);throw e;}
            require(Arrays.equals(bytes,read(c)),"owner_readback_mismatch");
        }finally{LocalChanges.capture();}
    }
    static void provision(Context c,boolean approved)throws Exception{
        synchronized(MeetingStore.class){
            require(approved,"ownership_provisioning_not_approved");
            if(anyFile(file(c))){current(c);return;}
            require(!new File(c.getFilesDir(),"canonical-meetings-v1").exists()&&!new File(c.getFilesDir(),"canonical-media-v1").exists(),"canonical_store_requires_explicit_migration");
            require(MeetingStore.legacyPreference(c).isEmpty(),"legacy_capture_active");
            // Refuse orphan old sessions rather than infer ownership or repair history.
            File oldRoot=new File(c.getFilesDir(),"meetings");if(oldRoot.exists()){
                File[] dirs=oldRoot.listFiles();require(dirs!=null,"legacy_store_unknown");
                for(File d:dirs){require(d.isDirectory()&&MeetingStore.validId(d.getName()),"legacy_store_unknown");
                    JSONObject m=MeetingStore.load(c,d.getName());require("finished".equals(m.optString("state")),"legacy_unsealed_orphan");}
            }
            write(c,new Owner(Mode.NONE,"",new TreeSet<>()));
        }
    }
    static void reserve(Context c,Mode mode,String id)throws Exception{
        synchronized(MeetingStore.class){
            LocalAudioProcessingGate.requireCaptureAdmission();
            require(mode!=Mode.NONE,"invalid_owner_mode");uuid(id);Owner old=current(c);
            require(old.mode==Mode.NONE&&!old.abandoned.contains(id),"capture_owner_unavailable");
            write(c,new Owner(mode,id,old.abandoned));
        }
    }
    static void requireOwner(Context c,Mode mode,String id)throws Exception{require(current(c).matches(mode,id),"capture_owner_conflict");}
    // Caller must verify actual stopped hardware and persisted terminal status.
    // Exact meeting identity comparison prevents stale callbacks clearing a later lease.
    static void releaseTerminal(Context c,Mode mode,String id)throws Exception{
        synchronized(MeetingStore.class){Owner old=current(c);require(old.matches(mode,id),"capture_owner_conflict");
            boolean sealed=mode==Mode.LEGACY?"finished".equals(MeetingStore.load(c,id).optString("state")):
                    mode==Mode.CANONICAL&&CanonicalMeetingStore.persistedSealed(c,id);
            require(sealed,"capture_not_terminal");write(c,new Owner(Mode.NONE,"",old.abandoned));}
    }
    static void abandonEmpty(Context c,Mode mode,String id,boolean ownerConfirmed,boolean microphoneStopped)throws Exception{
        synchronized(MeetingStore.class){
            require(ownerConfirmed&&microphoneStopped,"explicit_stopped_recovery_required");Owner old=current(c);require(old.matches(mode,id),"capture_owner_conflict");
            if(mode==Mode.LEGACY){File d=new File(new File(c.getFilesDir(),"meetings"),id);if(d.exists()){String[] entries=d.list();require(entries!=null&&entries.length==0,"reservation_has_local_data");}}
            else if(mode==Mode.CANONICAL){File d=new File(c.getFilesDir(),"canonical-meetings-v1");File[] entries=d.listFiles();require(entries!=null,"canonical_store_unknown");
                for(File e:entries)require(!e.getName().startsWith(id),"reservation_has_local_data");
                File raw=new File(new File(c.getFilesDir(),"canonical-media-v1"),id);if(raw.exists()){String[] content=raw.list();require(raw.getCanonicalFile().equals(raw.getAbsoluteFile())&&content!=null&&content.length==0,"reservation_has_local_data");}}
            else throw new IOException("invalid_owner_mode");
            require(old.abandoned.size()<MAX_ABANDONED,"abandoned_reservation_limit");Set<String> abandoned=new TreeSet<>(old.abandoned);abandoned.add(id);
            write(c,new Owner(Mode.NONE,"",abandoned)); // never reuse an abandoned ID
        }
    }
}
