package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.nio.channels.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;

/** Explicit private model-pack import. No download, inference, UI or external permissions. */
final class LocalHebrewModelPack {
    private static final long MAX_BYTES=72316960L, MAX_MANIFEST=16384;
    interface Owner { boolean current(String tenant)throws Exception; }
    interface Source { InputStream open(String fixedName)throws Exception; }
    private static final class Pin {
        final String name,sha;final long bytes;
        Pin(String name,String sha,long bytes)throws Exception{
            require(Arrays.asList("encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt").contains(name),"invalid_model_filename");
            this.name=name;this.sha=hex(sha);require(bytes>0&&bytes<=MAX_BYTES,"invalid_model_size");this.bytes=bytes;
        }
    }
    static final class Pack {
        private final File root;
        private final String tenant;
        private final JSONObject manifest;
        private final List<Pin> pins;
        private final boolean testOnly;
        private Pack(File privateNoBackup,String tenant,JSONObject identity,boolean testOnly)throws Exception{
            require(privateNoBackup!=null&&privateNoBackup.isAbsolute()&&privateNoBackup.isDirectory(),"private_model_root_required");
            this.tenant=uid(tenant);this.testOnly=testOnly;
            root=child(child(privateNoBackup,"local-model-pack-v1"),tenant);
            manifest=copy(identity);JSONArray rows=manifest.getJSONArray("files");
            require(rows.length()==4,"invalid_model_count");List<Pin> p=new ArrayList<>();Set<String> seen=new HashSet<>();long count=0;
            for(int i=0;i<rows.length();i++){
                JSONObject r=rows.getJSONObject(i);Pin x=new Pin(r.getString("name"),r.getString("sha256"),r.getLong("bytes"));
                require(seen.add(x.name),"duplicate_model_file");count=Math.addExact(count,x.bytes);require(count<=MAX_BYTES,"model_pack_limit");p.add(x);
            }
            require(testOnly||count==MAX_BYTES,"pinned_model_size_mismatch");pins=Collections.unmodifiableList(p);
        }
        static Pack pinned(File privateNoBackup,String tenant)throws Exception{return new Pack(privateNoBackup,tenant,pinnedModel(),false);}
        boolean matches(String ownerTenant,boolean hostOnly){return tenant.equals(ownerTenant)&&testOnly==hostOnly;}
        /** Host-only synthetic behavior; never used by Android path or reported as a qualified pack. */
        static Pack hostFixture(File privateNoBackup,String tenant,JSONObject tinyPins)throws Exception{return new Pack(privateNoBackup,tenant,tinyPins,true);}
        private void authorize(Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            check(stop);require(owner!=null&&owner.current(tenant),"model_owner_required");check(stop);
        }
        private void initialize()throws Exception{
            mkdir(root.getParentFile());mkdir(root);
        }
        private Guard lock(boolean create)throws Exception{
            if(create)initialize();else require(root.isDirectory(),"model_pack_absent");
            File f=child(root,"pack.lock");safe(f);
            RandomAccessFile file=new RandomAccessFile(f,"rw");FileLock lock=null;
            try{
                try{lock=file.getChannel().tryLock();}catch(OverlappingFileLockException e){throw new IOException("model_pack_busy");}
                require(lock!=null,"model_pack_busy");return new Guard(file,lock);
            }catch(Exception e){if(lock!=null)lock.release();file.close();throw e;}
        }
        /** Product cold receipt path: never creates or repairs a lock.
         * A WRITE channel is required for an exclusive OS file lock, but
         * CREATE/TRUNCATE/APPEND are forbidden and no bytes are written. */
        private Guard lockExistingNoCreate()throws Exception{
            safe(root);require(Files.isDirectory(root.toPath(),LinkOption.NOFOLLOW_LINKS),"model_pack_absent");
            File f=child(root,"pack.lock");Path path=f.toPath();
            java.nio.file.attribute.BasicFileAttributes before=Files.readAttributes(path,java.nio.file.attribute.BasicFileAttributes.class,LinkOption.NOFOLLOW_LINKS);
            require(before.isRegularFile()&&!before.isSymbolicLink()&&before.size()==0,"model_lock_unavailable");
            FileChannel file=FileChannel.open(path,StandardOpenOption.READ,StandardOpenOption.WRITE,LinkOption.NOFOLLOW_LINKS);FileLock lock=null;
            try{
                try{lock=file.tryLock();}catch(OverlappingFileLockException busy){throw new IOException("model_pack_busy");}
                require(lock!=null&&file.size()==0,"model_lock_unavailable");safe(f);
                java.nio.file.attribute.BasicFileAttributes after=Files.readAttributes(path,java.nio.file.attribute.BasicFileAttributes.class,LinkOption.NOFOLLOW_LINKS);
                require(after.isRegularFile()&&!after.isSymbolicLink()&&after.size()==0&&Objects.equals(before.fileKey(),after.fileKey())&&before.creationTime().equals(after.creationTime())&&before.lastModifiedTime().equals(after.lastModifiedTime()),"model_lock_changed");
                return new Guard(file,lock);
            }catch(Exception|Error failure){try{if(lock!=null)lock.release();}finally{file.close();}throw failure;}
        }
        private JSONObject status(String state)throws Exception{
            return new JSONObject().put("language","he").put("model_revision",MODEL_REVISION)
                    .put("state",state).put("test_fixture",testOnly).put("automatic_download",false)
                    .put("device_runtime_qualified",false).put("real_meeting_processing_available",false);
        }
        private Set<String> names(){Set<String> out=new HashSet<>();for(Pin p:pins)out.add(p.name);out.add("manifest.json");return out;}
        private void assertDirectory(File dir,boolean complete)throws Exception{
            safe(dir);require(dir.isDirectory(),"invalid_model_directory");File[] list=dir.listFiles();
            require(list!=null&&list.length<=5,"invalid_model_file_count");Set<String> allowed=names(),actual=new HashSet<>();
            for(File item:list){safe(item);require(item.isFile()&&allowed.contains(item.getName())&&actual.add(item.getName()),"unexpected_model_file");
                // Removal/recovery may delete known fixed files even if corrupt or oversized;
                // verification alone checks byte bounds. Never recurse or delete unknown paths.
                if(complete){
                    if("manifest.json".equals(item.getName()))require(item.length()<=MAX_MANIFEST,"model_manifest_limit");
                    else for(Pin p:pins)if(p.name.equals(item.getName()))require(item.length()<=p.bytes,"model_asset_size_mismatch");
                }}
            if(complete)require(actual.equals(allowed),"model_pack_incomplete");
        }
        private void erase(File dir)throws Exception{
            safe(dir);if(!dir.exists())return;assertDirectory(dir,false);
            for(String name:names()){File f=child(dir,name);if(f.exists())require(Files.deleteIfExists(f.toPath()),"model_cleanup_failed");}
            require(dir.delete(),"model_cleanup_failed");
        }
        private void recoverPrivateStaging()throws Exception{
            erase(child(root,"stage"));erase(child(root,"purge"));
        }
        private void checkedStream(InputStream in,Pin p,OutputStream out,Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            require(in!=null,"model_asset_missing");MessageDigest md=MessageDigest.getInstance("SHA-256");
            long total=0;byte[] buf=new byte[65536];
            for(int n;(n=in.read(buf))!=-1;){
                authorize(owner,stop);require(n>0,"model_asset_invalid");total+=n;
                require(total<=p.bytes,"model_asset_size_mismatch");md.update(buf,0,n);if(out!=null)out.write(buf,0,n);
            }
            StringBuilder b=new StringBuilder();for(byte x:md.digest())b.append(String.format(Locale.ROOT,"%02x",x&255));
            require(total==p.bytes,"model_asset_size_mismatch");require(p.sha.equals(b.toString()),"model_asset_digest_mismatch");
        }
        private void verify(File dir,Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            assertDirectory(dir,true);File marker=child(dir,"manifest.json");
            require(marker.length()<=MAX_MANIFEST,"model_manifest_limit");byte[] raw=Files.readAllBytes(marker.toPath());
            require(raw.length<=MAX_MANIFEST&&Arrays.equals(raw,NativeTimeline.canonical(manifest).getBytes(StandardCharsets.UTF_8)),"model_manifest_mismatch");
            for(Pin p:pins){authorize(owner,stop);File f=child(dir,p.name);require(f.length()==p.bytes,"model_asset_size_mismatch");
                try(InputStream in=new FileInputStream(f)){checkedStream(in,p,null,owner,stop);}}
            authorize(owner,stop);
        }
        /** Explicit owner confirmation and explicit source reader; exact fixed file names only. */
        JSONObject importPack(String language,boolean confirmed,Source source,Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            require(confirmed,"explicit_model_import_required");require("he".equals(language),"language_unqualified");
            require(source!=null,"model_source_required");authorize(owner,stop);
            try(Guard lease=lock(true)){
                authorize(owner,stop);recoverPrivateStaging();File installed=child(root,"installed");
                if(installed.exists()){verify(installed,owner,stop);return status("verified");}
                File stage=child(root,"stage");mkdir(stage);
                try{
                    for(Pin p:pins){
                        authorize(owner,stop);File f=child(stage,p.name);require(f.createNewFile(),"model_stage_exists");
                        try(InputStream in=source.open(p.name);FileOutputStream out=new FileOutputStream(f)){
                            checkedStream(in,p,out,owner,stop);out.flush();out.getFD().sync();
                        }
                    }
                    byte[] marker=NativeTimeline.canonical(manifest).getBytes(StandardCharsets.UTF_8);
                    require(marker.length<=MAX_MANIFEST,"model_manifest_limit");
                    File f=child(stage,"manifest.json");require(f.createNewFile(),"model_stage_exists");
                    try(FileOutputStream out=new FileOutputStream(f)){out.write(marker);out.flush();out.getFD().sync();}
                    verify(stage,owner,stop);authorize(owner,stop);require(!installed.exists(),"model_pack_changed");
                    Files.move(stage.toPath(),installed.toPath(),StandardCopyOption.ATOMIC_MOVE);
                    return status("verified");
                }finally{if(stage.exists())erase(stage);}
            }
        }
        /** Cheap metadata; presence is not evidence of integrity. */
        JSONObject inspect(Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            authorize(owner,stop);safe(root);
            if(!root.exists())return status("absent");
            try(Guard guard=lock(false)){authorize(owner,stop);
                if(child(root,"stage").exists()||child(root,"purge").exists())return status("recovery_required");
                return status(child(root,"installed").exists()?"present_unverified":"absent");
            }catch(IOException e){if("model_pack_busy".equals(e.getMessage()))return status("busy");throw e;}
        }
        JSONObject verifyInstalled(Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            authorize(owner,stop);
            if(!root.exists())return status("absent");
            try(Guard guard=lock(false)){
                authorize(owner,stop);File installed=child(root,"installed");
                if(!installed.exists())return status("absent");
                verify(installed,owner,stop);return status("verified");
            }
        }
        /** UI verification result. Authority/cancel/busy still propagate; invalid bytes never qualify. */
        JSONObject verifyStatus(Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            try{return verifyInstalled(owner,stop);}catch(IOException e){
                authorize(owner,stop);
                if(Arrays.asList("invalid_model_directory","invalid_model_file_count","unexpected_model_file","model_manifest_limit",
                        "model_asset_size_mismatch","model_pack_incomplete","model_manifest_mismatch","model_asset_digest_mismatch",
                        "noncanonical_model_path").contains(e.getMessage()))return status("invalid").put("reason",e.getMessage());
                throw e;
            }
        }
        /** Resolve abandoned private staging/purge only with explicit owner confirmation. */
        JSONObject recover(boolean confirmed,Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            require(confirmed,"explicit_model_recovery_required");authorize(owner,stop);
            if(!root.exists())return status("absent");
            try(Guard guard=lock(false)){authorize(owner,stop);recoverPrivateStaging();return status(child(root,"installed").exists()?"present_unverified":"absent");}
        }
        /** Explicit removal; atomically detaches installed pack before deleting its exact files.
         * Never accesses transcript storage or other owners. No deletion while lease held. */
        JSONObject remove(boolean confirmed,Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            require(confirmed,"explicit_model_removal_required");authorize(owner,stop);
            if(!root.exists())return status("absent");
            try(Guard guard=lock(false)){
                authorize(owner,stop);recoverPrivateStaging();File installed=child(root,"installed"),purge=child(root,"purge");
                if(!installed.exists())return status("absent");assertDirectory(installed,false);authorize(owner,stop);
                Files.move(installed.toPath(),purge.toPath(),StandardCopyOption.ATOMIC_MOVE);
                erase(purge);return status("absent");
            }
        }
        /** Future runtime integration must hold this exclusive lease while loading/using the four files.
         * This verifies bytes but cannot authorize inference; no Android app call site. */
        VerifiedLease lease(Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            authorize(owner,stop);Guard guard=lock(false);
            try{File installed=child(root,"installed");verify(installed,owner,stop);return new VerifiedLease(guard,installed,owner,stop);}
            catch(Exception|Error e){guard.close();throw e;}
        }
        /** Cold product verification only; old test/import lease unchanged. */
        VerifiedLease leaseExisting(Owner owner,SealedAacPcm.Cancellation stop)throws Exception{
            authorize(owner,stop);Guard guard=lockExistingNoCreate();
            try{File installed=child(root,"installed");verify(installed,owner,stop);return new VerifiedLease(guard,installed,owner,stop);}
            catch(Exception|Error e){guard.close();throw e;}
        }
        final class VerifiedLease implements AutoCloseable{
            private final Guard guard;private final File installed;private final Owner owner;private final SealedAacPcm.Cancellation stop;private boolean closed;
            private VerifiedLease(Guard guard,File installed,Owner owner,SealedAacPcm.Cancellation stop){this.guard=guard;this.installed=installed;this.owner=owner;this.stop=stop;}
            File exactFile(String name)throws Exception{
                require(!closed,"model_lease_closed");authorize(owner,stop);
                for(Pin p:pins)if(p.name.equals(name)){File f=child(installed,p.name);require(f.isFile()&&f.length()==p.bytes,"model_asset_size_mismatch");return f;}
                throw new IOException("invalid_model_filename");
            }
            @Override public void close()throws IOException{if(!closed){closed=true;guard.close();}}
        }
    }
    private static final class Guard implements AutoCloseable{
        private final Closeable file;private final FileLock lock;Guard(Closeable f,FileLock l){file=f;lock=l;}
        @Override public void close()throws IOException{try{if(lock.isValid())lock.release();}finally{file.close();}}
    }
    private static void safe(File f)throws IOException{require(!Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f.getAbsoluteFile()),"noncanonical_model_path");}
    private static File child(File parent,String name)throws IOException{
        require(name!=null&&name.matches("[A-Za-z0-9_.-]{1,128}")&&!name.equals(".")&&!name.equals(".."),"invalid_model_path");
        safe(parent);File f=new File(parent,name);safe(f);return f;
    }
    private static void mkdir(File f)throws IOException{safe(f);if(!f.exists())require(f.mkdir()||f.isDirectory(),"model_directory_unavailable");safe(f);require(f.isDirectory(),"model_directory_unavailable");}
}
