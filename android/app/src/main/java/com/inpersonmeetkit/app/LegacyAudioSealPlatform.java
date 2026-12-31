package com.inpersonmeetkit.app;

import android.content.Context;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.function.BooleanSupplier;
import static com.inpersonmeetkit.app.LegacyAudioCompletionWriter.*;

/** Android same-descriptor proof and optional explicit installation identity.
 * Disabled pending actual qualification/provisioning; creates no identity,
 * source files, startup state, or runtime/transcript dependency. */
final class LegacyAudioSealPlatform {
    static final boolean ENABLED=true; // DISPOSABLE D1 QUALIFICATION ONLY; normal app remains disabled.
    static boolean qualified(Context c){return android.os.Build.VERSION.SDK_INT>=28&&ENABLED&&LocalFlowQualification.admitted(c.getPackageName(),(c.getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE)!=0);}
    private static final String ID_FILE="legacy-audio-installation-v1";
    static String installation(Context c){
        if(!qualified(c))return null;
        try{
            File base=c.getNoBackupFilesDir().getCanonicalFile();File f=new File(base,ID_FILE);
            need(base.isDirectory()&&CanonicalPhotoStaging.safe(base)&&CanonicalPhotoStaging.safe(f),"install_scope");
            try(FileInputStream in=new FileInputStream(f)){
                String stamp=check(f,in,36);byte[] bytes=new byte[37];int n=in.read(bytes);need(n==36&&in.read()==-1&&stamp.equals(check(f,in,36)),"install_identity");
                String id=new String(bytes,0,36,StandardCharsets.US_ASCII);need(validId(id),"install_identity");return id;
            }
        }catch(Exception unavailable){return null;}
    }
    static String provision(Context c,boolean explicit)throws Exception{
        need(explicit&&qualified(c),"install_not_qualified");
        synchronized(MeetingStore.class){
            File base=c.getNoBackupFilesDir().getCanonicalFile(),f=new File(base,ID_FILE);
            need(base.isDirectory()&&CanonicalPhotoStaging.safe(base)&&CanonicalPhotoStaging.safe(f),"install_scope");
            if(f.exists()){String current=installation(c);need(current!=null,"install_identity_unreadable");return current;}
            need(f.createNewFile(),"install_identity_conflict");String fresh=UUID.randomUUID().toString();
            try(FileOutputStream out=new FileOutputStream(f)){out.write(fresh.getBytes(StandardCharsets.US_ASCII));out.getFD().sync();}
            need(fresh.equals(installation(c)),"install_identity_readback");return fresh;
        }
    }
    static Session begin(Context c,String meeting){String id=installation(c);if(id==null)return null;try{return new Session(id,meeting);}catch(Exception denied){return null;}}
    static File target(Context c,String meeting,String id)throws Exception{
        need(validId(id)&&validId(meeting),"audio_scope");
        File root=LegacyCameraAdmission.trustedMeetingRoot(c.getFilesDir());File folder=new File(root,meeting),f=new File(folder,id+".m4a");
        need(folder.isDirectory()&&CanonicalPhotoStaging.safe(folder)&&CanonicalPhotoStaging.safe(f),"audio_scope");return f;
    }
    // The existing recorder still opens its private path (not a provider URI).
    // Observe the exact fresh inode before native admission; after release the
    // same inode must carry the verified descriptor, not a replacement file.
    static String captureInode(Context c,String meeting,String generation,File original)throws Exception{
        File f=target(c,meeting,generation);need(original.getCanonicalFile().equals(f),"audio_scope");
        StructStat x=Os.lstat(f.getPath());need(OsConstants.S_ISREG(x.st_mode)&&x.st_nlink==1&&x.st_size==0,"audio_scope");return inode(x);
    }
    private static String inode(StructStat s){return s.st_dev+":"+s.st_ino;}
    private static String stamp(StructStat s)throws IOException{
        // Nanosecond identity is required by the existing proof, not optional.
        if(android.os.Build.VERSION.SDK_INT<27)throw new IOException("descriptor_stamp_requires_api27");
        return inode(s)+":"+s.st_size+":"+s.st_mtim.tv_sec+":"+s.st_mtim.tv_nsec+":"+s.st_ctim.tv_sec+":"+s.st_ctim.tv_nsec;
    }
    private static String same(File f,long bytes)throws Exception{
        need(CanonicalPhotoStaging.safe(f),"descriptor_scope");StructStat p=Os.lstat(f.getPath());
        need(OsConstants.S_ISREG(p.st_mode)&&p.st_nlink==1&&p.st_size==bytes,"descriptor_scope");return stamp(p);
    }
    static String check(File f,FileInputStream in,long bytes)throws Exception{
        StructStat s=Os.fstat(in.getFD());String stamp=stamp(s);
        need(OsConstants.S_ISREG(s.st_mode)&&s.st_nlink==1&&s.st_size==bytes&&stamp.equals(same(f,bytes)),"descriptor_changed");return stamp;
    }
    static String hash(FileInputStream in,long expected)throws Exception{
        need(expected>0&&expected<=64L*1024*1024,"descriptor_bound");in.getChannel().position(0);MessageDigest h=MessageDigest.getInstance("SHA-256");byte[] buf=new byte[65536];long length=0;int n;
        while((n=in.read(buf))!=-1){need(!Thread.currentThread().isInterrupted(),"descriptor_canceled");length+=n;need(length<=expected,"descriptor_changed");h.update(buf,0,n);}
        need(length==expected,"descriptor_changed");in.getChannel().position(0);return hex(h.digest());
    }
    static final class Before{final File file;final long bytes;final String identity,sha;Before(File file,long bytes,String identity,String sha){this.file=file;this.bytes=bytes;this.identity=identity;this.sha=sha;}}
    static Before before(File target,FileInputStream in,long bytes)throws Exception{
        String identity=check(target,in,bytes),sha=hash(in,bytes);need(identity.equals(check(target,in,bytes)),"descriptor_changed");return new Before(target,bytes,identity,sha);
    }
    static final class Decoded{final long frames;final int rate,channels;final Before bytes;private Decoded(long frames,int rate,int channels,Before bytes){this.frames=frames;this.rate=rate;this.channels=channels;this.bytes=bytes;}}
    static Decoded after(Before before,FileInputStream in,long frames,int rate,int channels)throws Exception{
        need(before!=null&&before.identity.equals(check(before.file,in,before.bytes))&&before.sha.equals(hash(in,before.bytes))&&before.identity.equals(check(before.file,in,before.bytes)),"descriptor_changed");return new Decoded(frames,rate,channels,before);
    }
    static Closed close(Context c,String meeting,String generation,LegacyRecorder current,String captureInode,Decoded decoded)throws Exception{
        need(current!=null&&meeting.equals(current.meeting)&&generation.equals(current.generation)&&current.verifiedRelease()&&captureInode!=null&&decoded!=null,"recorder_not_drained");
        File f=target(c,meeting,generation);need(f.equals(decoded.bytes.file)&&decoded.bytes.identity.startsWith(captureInode+":")&&decoded.bytes.identity.equals(same(f,decoded.bytes.bytes)),"descriptor_changed");
        return new Closed(meeting,generation,decoded.bytes.sha,decoded.bytes.bytes,decoded.frames,decoded.rate,decoded.channels,decoded.bytes.identity);
    }
    private static boolean inventory(Context c,String meeting,List<Closed> closed)throws Exception{
        Set<String> expected=new HashSet<>();for(Closed item:closed)expected.add(item.name);File folder=target(c,meeting,closed.get(0).id).getParentFile();Set<String> actual=new HashSet<>();int count=0;
        try(DirectoryStream<Path> stream=Files.newDirectoryStream(folder.toPath())){
            for(Path p:stream){need(++count<=2048,"audio_inventory_bound");String name=p.getFileName().toString();if(name.endsWith(".m4a")){need(expected.contains(name)&&actual.add(name)&&!Files.isSymbolicLink(p)&&Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS),"audio_inventory");}}
        }return actual.equals(expected);
    }
    static boolean current(Context c,String meeting,List<Closed> closed,boolean hashBytes)throws Exception{
        need(!closed.isEmpty()&&inventory(c,meeting,closed),"audio_inventory");
        for(Closed item:closed){need(meeting.equals(item.meeting),"audio_scope");File f=target(c,meeting,item.id);need(item.identity.equals(same(f,item.bytes)),"descriptor_changed");
            if(hashBytes)try(FileInputStream in=new FileInputStream(f)){need(item.identity.equals(check(f,in,item.bytes))&&item.sha.equals(hash(in,item.bytes))&&item.identity.equals(check(f,in,item.bytes)),"descriptor_changed");}}
        return inventory(c,meeting,closed);
    }
    /** Product-local execution only: a separately qualified provider must
     * already hold the exact current writer witness and processing lease.
     * No package identity/permission or legacy journeytest gate is changed. */
    static LegacyTranscriptWorkerSpike.Descriptor openProductDescriptor(Context c,ProductLocalAudioWitness packet,
            LegacyTranscriptSelectionSpike.Selection selection,LegacyTranscriptSelectionSpike.Audio audio)throws Exception{
        need(packet!=null&&selection!=null&&audio!=null&&selection.meeting.equals(packet.original.meeting)
                &&selection.installation.equals(packet.original.installation)&&selection.sourceDigest.equals(packet.manifestSha)
                &&selection.audioSeal.equals(packet.audioSealSha)&&selection.ordered.contains(audio),"product_audio_scope");
        Closed item=null;for(Closed q:packet.ordered)if(q.id.equals(audio.id)){need(item==null,"product_audio_scope");item=q;}
        need(item!=null&&item.sha.equals(audio.digest)&&item.bytes==audio.bytes,"product_audio_scope");
        final Closed exact=item;final File f=target(c,packet.original.meeting,item.id);
        need(exact.identity.equals(same(f,exact.bytes)),"descriptor_changed");
        final FileInputStream in=new FileInputStream(f);
        try{
            need(exact.identity.equals(check(f,in,exact.bytes)),"descriptor_changed");
            return new LegacyTranscriptWorkerSpike.Descriptor(){
                boolean closed;
                public FileInputStream stream(){return in;}
                public void exactPathStillBound()throws Exception{need(!closed&&exact.identity.equals(check(f,in,exact.bytes)),"descriptor_changed");}
                public void close()throws Exception{if(!closed){closed=true;in.close();}}
            };
        }catch(Exception|Error fail){in.close();throw fail;}
    }
    static FinishGuard finishGuard(Context c,String meeting,BooleanSupplier stopped){return new FinishGuard(){
        public String installation(){return LegacyAudioSealPlatform.installation(c);}public boolean released(){return stopped.getAsBoolean();}
        public boolean current(List<Closed> exact,boolean hashBytes)throws Exception{return LegacyAudioSealPlatform.current(c,meeting,exact,hashBytes);}
    };}
}
