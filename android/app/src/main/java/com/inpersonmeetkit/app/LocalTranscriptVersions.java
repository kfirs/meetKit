package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.nio.*;
import java.nio.channels.*;
import java.nio.charset.*;
import java.nio.file.*;
import java.util.*;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;

/** Opt-in app-private, exact-request local lab journal. No external data, UI or sharing. */
final class LocalTranscriptVersions {
    private static final String SCHEMA="meetkit-local-transcript-versions-v1";
    private static final int MAX_FILES=1024,MAX_ATTEMPTS=100;
    interface Gate {void check()throws Exception;}

    static final class Store {
        private final File root;
        Store(File privateRoot)throws Exception{
            require(privateRoot!=null&&privateRoot.isAbsolute(),"private_store_required");
            root=child(privateRoot,"local-transcript-lab-v1");
        }
        /** Explicit setup only, never constructor/startup. Android caller uses no-backup files root. */
        void initialize()throws Exception{
            require(root.getParentFile().isDirectory(),"private_store_required");safe(root.getParentFile());
            mkdir(root);File marker=child(root,"schema");
            if(!marker.exists())writeNew(marker,SCHEMA.getBytes(StandardCharsets.UTF_8));
            require(SCHEMA.equals(readText(marker,128)),"invalid_transcript_store_schema");
        }
        private void schema()throws Exception{
            safe(root);require(root.isDirectory(),"transcript_store_not_initialized");
            require(SCHEMA.equals(readText(child(root,"schema"),128)),"invalid_transcript_store_schema");
        }
        Lease acquire(Selection s,boolean create)throws Exception{
            require(s!=null,"invalid_lab_selection");schema();
            File owner=child(root,uid(s.tenant)),meeting=child(owner,uid(s.meeting));
            if(create){mkdir(owner);mkdir(meeting);}else require(owner.isDirectory()&&meeting.isDirectory(),"transcript_not_found");
            safe(owner);safe(meeting);
            File lock=child(meeting,hex(s.key)+".lock"),state=child(meeting,s.key+".json");
            if(!create)require(lock.isFile()&&state.isFile(),"transcript_not_found");
            RandomAccessFile file=null;FileLock held=null;
            try{
                safe(lock);file=new RandomAccessFile(lock,"rw");
                try{held=file.getChannel().tryLock();}catch(OverlappingFileLockException ex){throw new IOException("lab_run_busy");}
                require(held!=null,"lab_run_busy");safe(lock);
                Lease lease=new Lease(s,meeting,state,file,held);
                lease.sweepAbandoned();
                file=null;held=null;return lease;
            }finally{
                if(held!=null)held.release();
                if(file!=null)file.close();
            }
        }
        /** Owner-authorized exact read; RUNNING is explicitly an attempt, not proven native activity. */
        JSONObject inspect(Selection s,Authority authority,SealedAacPcm.Cancellation stop,boolean includeReady)throws Exception{
            authorize(s,authority,stop);
            try(Lease lease=acquire(s,false)){
                JSONObject state=lease.load();require(state!=null,"transcript_not_found");authorize(s,authority,stop);
                if("READY".equals(state.getString("state"))&&includeReady)return lease.ready(state);
                JSONObject meta=copy(state);meta.remove("payload");return meta;
            }
        }
        /** Explicit recovery only; lock ownership proves no other cooperating processor currently holds it. */
        JSONObject recoverAbandoned(Selection s,Authority authority,SealedAacPcm.Cancellation stop)throws Exception{
            authorize(s,authority,stop);
            try(Lease lease=acquire(s,false)){
                JSONObject state=lease.load();require(state!=null,"transcript_not_found");authorize(s,authority,stop);
                if("RUNNING".equals(state.getString("state")))lease.interruptAbandoned(state);
                JSONObject meta=lease.load();meta.remove("payload");return meta;
            }
        }
    }

    static final class Lease implements AutoCloseable {
        private final Selection selection;
        private final File directory,statePath;
        private final RandomAccessFile lockFile;
        private final FileLock lock;
        private boolean closed;
        Lease(Selection s,File directory,File statePath,RandomAccessFile lockFile,FileLock lock){
            selection=s;this.directory=directory;this.statePath=statePath;this.lockFile=lockFile;this.lock=lock;
        }
        void sweepAbandoned()throws Exception{
            require(!closed&&lock.isValid(),"lost_transcript_lease");File[] files=directory.listFiles();
            require(files!=null&&files.length<=MAX_FILES,"transcript_directory_limit");
            // Only exact request-private temporary writes are removed. No
            // unrelated results, originals, models or previous READY files.
            String regex=selection.key+"\\.[0-9a-f-]{36}\\.part";
            for(File f:files)if(f.getName().matches(regex)){
                safe(f);require(f.isFile()&&Files.deleteIfExists(f.toPath()),"stale_transcript_cleanup_failed");
            }
        }
        JSONObject load()throws Exception{
            require(!closed&&lock.isValid(),"lost_transcript_lease");
            if(!statePath.exists()){safe(statePath);return null;}
            String raw=readText(statePath,MAX_JSON);JSONObject state;
            try{state=new JSONObject(raw);}catch(JSONException ex){throw new IOException("invalid_transcript_state");}
            require(NativeTimeline.canonical(state).equals(raw),"noncanonical_transcript_state");
            validate(state);return state;
        }
        private Set<String> keys(JSONObject o){
            Set<String> result=new HashSet<>();Iterator<String> it=o.keys();while(it.hasNext())result.add(it.next());return result;
        }
        private void validate(JSONObject state)throws Exception{
            require(SCHEMA.equals(state.optString("schema"))&&selection.key.equals(state.optString("request_key"))&&
                    selection.tenant.equals(state.optString("tenant_id"))&&selection.meeting.equals(state.optString("meeting_id"))&&
                    selection.source.equals(state.optString("capture_source_id")),"transcript_scope_mismatch");
            require(NativeTimeline.digest(state.getJSONObject("source_identity")).equals(selection.key),"transcript_identity_mismatch");
            uid(state.getString("version_id"));Object generation=state.get("attempt");
            require((generation instanceof Integer||generation instanceof Long)&&((Number)generation).longValue()>=1&&
                    ((Number)generation).longValue()<=MAX_ATTEMPTS,"invalid_transcript_attempt");
            String stage=state.getString("state");
            Set<String> expected=new HashSet<>(Arrays.asList("schema","request_key","tenant_id","meeting_id",
                    "capture_source_id","source_identity","version_id","attempt","state"));
            if("READY".equals(stage)){
                expected.add("payload");expected.add("payload_digest");
                JSONObject p=state.getJSONObject("payload");require(hex(state.getString("payload_digest")).equals(NativeTimeline.digest(p))&&
                        state.getString("version_id").equals(p.optString("transcript_version_id"))&&selection.key.equals(p.optString("request_key"))&&
                        selection.key.equals(NativeTimeline.digest(p.getJSONObject("source_identity")))&&"local_lab_only".equals(p.optString("scope"))&&
                        "unqualified".equals(p.optString("quality"))&&Boolean.TRUE.equals(p.get("review_required")),"invalid_transcript_payload");
                validatePayload(selection,state.getString("version_id"),p);
            }else if(Arrays.asList("CANCELLED","FAILED","INTERRUPTED").contains(stage)){
                expected.add("reason");require(Arrays.asList("cancelled","processing_failed","authorization_lost","process_interrupted").contains(state.optString("reason")),"invalid_transcript_reason");
            }else require("RUNNING".equals(stage),"invalid_transcript_state");
            require(expected.equals(keys(state)),"invalid_transcript_state");
        }
        private JSONObject metadata(String version,int attempt,String stage)throws Exception{
            return new JSONObject().put("schema",SCHEMA).put("request_key",selection.key)
                    .put("tenant_id",selection.tenant).put("meeting_id",selection.meeting).put("capture_source_id",selection.source)
                    .put("source_identity",selection.identity()).put("version_id",uid(version))
                    .put("attempt",attempt).put("state",stage);
        }
        private void same(JSONObject current,JSONObject prior)throws Exception{
            require(current!=null&&prior!=null&&NativeTimeline.canonical(current).equals(NativeTimeline.canonical(prior)),"transcript_state_changed");
        }
        private void write(JSONObject next,Gate gate)throws Exception{
            validate(next);require(!closed&&lock.isValid(),"lost_transcript_lease");
            byte[] bytes=NativeTimeline.canonical(next).getBytes(StandardCharsets.UTF_8);require(bytes.length<=MAX_JSON,"transcript_state_limit");
            File temp=child(directory,selection.key+"."+UUID.randomUUID()+".part");
            try{
                require(temp.createNewFile(),"transcript_temp_exists");
                try(FileOutputStream out=new FileOutputStream(temp)){out.write(bytes);out.flush();out.getFD().sync();}
                safe(temp);safe(statePath);
                if(gate!=null)gate.check();
                // Single local atomic publication point. If filesystem lacks atomic
                // move, fail closed; never fall back to a partial replace.
                Files.move(temp.toPath(),statePath.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
                require(Arrays.equals(bytes,readText(statePath,MAX_JSON).getBytes(StandardCharsets.UTF_8)),"transcript_write_uncertain");
            }finally{
                if(temp.exists()){safe(temp);Files.deleteIfExists(temp.toPath());}
            }
        }
        JSONObject start(JSONObject prior)throws Exception{
            JSONObject current=load();
            if(current==null)require(prior==null,"transcript_state_changed");
            else{
                require(!Arrays.asList("READY","RUNNING").contains(current.getString("state")),"transcript_retry_state");
                // Interrupted recovery may have changed RUNNING -> INTERRUPTED.
                require(prior!=null&&current.getInt("attempt")==prior.getInt("attempt")&&
                        current.getString("version_id").equals(prior.getString("version_id")),"transcript_state_changed");
            }
            int attempt=current==null?1:Math.addExact(current.getInt("attempt"),1);
            require(attempt<=MAX_ATTEMPTS,"transcript_attempt_limit");
            JSONObject running=metadata(UUID.randomUUID().toString(),attempt,"RUNNING");write(running,null);return copy(running);
        }
        void interruptAbandoned(JSONObject prior)throws Exception{
            JSONObject now=load();same(now,prior);require("RUNNING".equals(now.getString("state")),"transcript_not_running");
            write(metadata(now.getString("version_id"),now.getInt("attempt"),"INTERRUPTED")
                    .put("reason","process_interrupted"),null);
        }
        JSONObject commit(JSONObject running,JSONObject payload,Gate gate)throws Exception{
            require(gate!=null,"missing_commit_authority");JSONObject now=load();same(now,running);
            require("RUNNING".equals(now.getString("state")),"transcript_not_running");
            JSONObject ready=metadata(now.getString("version_id"),now.getInt("attempt"),"READY")
                    .put("payload",copy(payload)).put("payload_digest",NativeTimeline.digest(payload));
            write(ready,gate);return ready(ready);
        }
        JSONObject ready(JSONObject state)throws Exception{
            validate(state);require("READY".equals(state.getString("state")),"transcript_not_ready");return copy(state);
        }
        void failUnlessReady(JSONObject running,String stage,String reason)throws Exception{
            JSONObject now=load();if(now!=null&&"READY".equals(now.getString("state")))return;
            same(now,running);
            require("RUNNING".equals(now.getString("state"))&&Arrays.asList("FAILED","CANCELLED").contains(stage),"transcript_failure_state");
            write(metadata(now.getString("version_id"),now.getInt("attempt"),stage).put("reason",reason),null);
        }
        @Override public void close()throws IOException{
            if(closed)return;closed=true;
            try{if(lock.isValid())lock.release();}finally{lockFile.close();}
        }
    }

    private static void safe(File f)throws IOException{
        require(!Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f.getAbsoluteFile()),"noncanonical_private_path");
    }
    private static File child(File parent,String name)throws IOException{
        require(name!=null&&name.matches("[A-Za-z0-9_.-]{1,140}")&&!name.equals(".")&&!name.equals(".."),"invalid_private_path");
        safe(parent);File f=new File(parent,name);safe(f);return f;
    }
    private static void mkdir(File f)throws IOException{
        safe(f);if(!f.exists())require(f.mkdir()||f.isDirectory(),"private_directory_unavailable");
        safe(f);require(f.isDirectory(),"private_directory_unavailable");
    }
    private static String readText(File path,long max)throws Exception{
        safe(path);require(path.isFile()&&path.length()<=max,"transcript_file_unavailable");
        // Bound even if the file changes after initial stat.
        ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] chunk=new byte[8192];int n;long total=0;
        try(InputStream in=new FileInputStream(path)){while((n=in.read(chunk))!=-1){total+=n;require(total<=max,"transcript_state_limit");out.write(chunk,0,n);}}
        try{return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(out.toByteArray())).toString();}
        catch(CharacterCodingException ex){throw new IOException("invalid_transcript_encoding");}
    }
    private static void writeNew(File path,byte[] bytes)throws Exception{
        safe(path);File temp=child(path.getParentFile(),"schema."+UUID.randomUUID()+".part");
        try{
            require(temp.createNewFile(),"transcript_temp_exists");
            try(FileOutputStream out=new FileOutputStream(temp)){out.write(bytes);out.getFD().sync();}
            try{Files.move(temp.toPath(),path.toPath(),StandardCopyOption.ATOMIC_MOVE);}
            catch(FileAlreadyExistsException exists){require(Arrays.equals(bytes,readText(path,128).getBytes(StandardCharsets.UTF_8)),"invalid_transcript_store_schema");}
        }finally{if(temp.exists()){safe(temp);Files.deleteIfExists(temp.toPath());}}
    }
}

