package com.inpersonmeetkit.app;

import android.content.Context;
import android.content.pm.*;
import android.os.Build;
import android.os.Process;
import android.system.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Actual installed base-package signer/artifact verification and private
 * local owner identity. No login, credential, debug signer or default pin. */
final class AndroidProductHebrewIdentity {
    private static final String FILE="product-hebrew-local-owner-v1.bin";
    private static final int MAX_IDENTITY=1024;
    static final class Installed {
        final Context app;final ProductHebrewTrustIssuance.Pins pins;final File apk;final String stamp;
        private Installed(Context c,ProductHebrewTrustIssuance.Pins p,File f,String stamp){app=c;pins=p;apk=f;this.stamp=stamp;}
        boolean current()throws Exception{
            if(Build.VERSION.SDK_INT<29)return false;
            return app.getPackageName().equals(pins.packageName)&&apk.getPath().equals(app.getApplicationInfo().sourceDir)&&stamp.equals(fileStamp(Os.lstat(apk.getPath())))&&signers(app).equals(Collections.singletonList(pins.signerSha));
        }
    }
    private static String fileStamp(StructStat s)throws IOException{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        need(OsConstants.S_ISREG(s.st_mode)&&s.st_nlink==1&&s.st_size>0);
        return s.st_dev+":"+s.st_ino+":"+s.st_size+":"+s.st_mtim.tv_sec+":"+s.st_mtim.tv_nsec+":"+s.st_ctim.tv_sec+":"+s.st_ctim.tv_nsec;
    }
    private static String shaBytes(byte[] data)throws Exception{return LegacyAudioCompletionWriter.hex(MessageDigest.getInstance("SHA-256").digest(data));}
    private static List<String> signers(Context c)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        PackageInfo info=c.getPackageManager().getPackageInfo(c.getPackageName(),PackageManager.GET_SIGNING_CERTIFICATES);
        need(info!=null&&c.getPackageName().equals(info.packageName)&&info.signingInfo!=null&&!info.signingInfo.hasMultipleSigners());
        Signature[] signatures=info.signingInfo.getApkContentsSigners();need(signatures!=null&&signatures.length==1);
        return Collections.singletonList(shaBytes(signatures[0].toByteArray()));
    }
    static Installed verify(Context context,ProductHebrewTrustIssuance.Pins pins,SealedAacPcm.Cancellation stop)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        need(context!=null&&pins!=null&&stop!=null&&Build.VERSION.SDK_INT>=29&&!stop.canceled());
        Context app=context.getApplicationContext();ApplicationInfo info=app.getApplicationInfo();need(pins.packageName.equals(app.getPackageName())&&(info.splitSourceDirs==null||info.splitSourceDirs.length==0));
        File apk=new File(info.sourceDir);need(apk.isAbsolute()&&apk.getCanonicalFile().equals(apk));
        StructStat path=Os.lstat(apk.getPath());String stamp=fileStamp(path);need(path.st_size<=ProductHebrewDistribution.MAX_APK_BYTES);
        FileDescriptor fd=Os.open(apk.getPath(),OsConstants.O_RDONLY|OsConstants.O_NOFOLLOW|OsConstants.O_CLOEXEC,0);
        String hash;
        try{
            need(stamp.equals(fileStamp(Os.fstat(fd))));MessageDigest digest=MessageDigest.getInstance("SHA-256");byte[] b=new byte[65536];long count=0;
            for(int n;(n=Os.read(fd,b,0,b.length))>0;){need(!stop.canceled()&&!Thread.currentThread().isInterrupted());count+=n;need(count<=path.st_size);digest.update(b,0,n);}
            need(count==path.st_size&&stamp.equals(fileStamp(Os.fstat(fd)))&&stamp.equals(fileStamp(Os.lstat(apk.getPath()))));hash=LegacyAudioCompletionWriter.hex(digest.digest());
        }finally{Os.close(fd);}
        pins.verify(app.getPackageName(),signers(app),hash);Installed result=new Installed(app,pins,apk,stamp);need(!stop.canceled()&&result.current());return result;
    }
    private static File ownerPath(Context context)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        File root=context.getNoBackupFilesDir();need(root.isAbsolute()&&root.getCanonicalFile().equals(root)&&root.isDirectory());
        StructStat s=Os.lstat(root.getPath());need(OsConstants.S_ISDIR(s.st_mode)&&s.st_uid==Process.myUid());
        File f=new File(root,FILE);need(f.getCanonicalFile().equals(f));return f;
    }
    private static void privateFile(StructStat st)throws Exception{
        need(OsConstants.S_ISREG(st.st_mode)&&st.st_nlink==1&&st.st_uid==Process.myUid()&&(st.st_mode&0777)==0600&&st.st_size>=0&&st.st_size<=MAX_IDENTITY);
    }
    /** Explicit create only. A partially-created identity is held; never
     * delete/recreate an existing owner or replace an older installation. */
    static void createOwner(Installed installed,ProductHebrewTrustIssuance.LocalOwner owner)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        need(installed!=null&&owner!=null&&installed.current()&&installed.pins.matches(owner.identity(1)));
        byte[] bytes=owner.encode();need(bytes.length<=MAX_IDENTITY);File path=ownerPath(installed.app);
        FileDescriptor fd=Os.open(path.getPath(),OsConstants.O_WRONLY|OsConstants.O_CREAT|OsConstants.O_EXCL|OsConstants.O_NOFOLLOW|OsConstants.O_CLOEXEC,0600);
        try{
            StructStat st=Os.fstat(fd);privateFile(st);need(st.st_size==0);int n=0;while(n<bytes.length){int written=Os.write(fd,bytes,n,bytes.length-n);need(written>0);n+=written;}
            Os.fsync(fd);StructStat done=Os.fstat(fd);privateFile(done);need(done.st_size==bytes.length&&fileStamp(done).equals(fileStamp(Os.lstat(path.getPath()))));
        }finally{Os.close(fd);}
        AndroidSelectedTranscriptDirectorySync.sync(path.getParentFile().toPath());
        need(Arrays.equals(bytes,readOwner(installed).encode()));
    }
    static ProductHebrewTrustIssuance.LocalOwner readOwner(Installed installed)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        need(installed!=null&&installed.current());File path=ownerPath(installed.app);StructStat before=Os.lstat(path.getPath());privateFile(before);need(before.st_size>0);
        FileDescriptor fd=Os.open(path.getPath(),OsConstants.O_RDONLY|OsConstants.O_NOFOLLOW|OsConstants.O_CLOEXEC,0);
        byte[] raw=new byte[(int)before.st_size];
        try{
            StructStat opened=Os.fstat(fd);privateFile(opened);need(fileStamp(before).equals(fileStamp(opened)));
            int total=0;while(total<raw.length){int n=Os.read(fd,raw,total,raw.length-total);need(n>0);total+=n;}
            need(Os.read(fd,new byte[1],0,1)==0&&fileStamp(before).equals(fileStamp(Os.fstat(fd)))&&fileStamp(before).equals(fileStamp(Os.lstat(path.getPath()))));
        }finally{Os.close(fd);}
        need(installed.current());return ProductHebrewTrustIssuance.LocalOwner.decode(raw,installed.pins);
    }
    /** Immutable fail-closed retirement intent, not a second authority DB.
     * It never grants trust; old resolved markers are retained. */
    private static File retirementPath(Installed installed,long epoch)throws Exception{
        need(epoch>0);File f=new File(ownerPath(installed.app).getParentFile(),"hebrew-retirement-"+epoch+".hold");need(f.getCanonicalFile().equals(f));return f;
    }
    static void markRetirement(Installed installed,ProductHebrewTrustIssuance.LocalOwner owner,Identity exact)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        need(owner.identity(exact.authorityEpoch).same(exact)&&installed.current());
        File path=retirementPath(installed,exact.authorityEpoch);byte[] raw=retirementBytes(exact);
        FileDescriptor fd=Os.open(path.getPath(),OsConstants.O_WRONLY|OsConstants.O_CREAT|OsConstants.O_EXCL|OsConstants.O_NOFOLLOW|OsConstants.O_CLOEXEC,0600);
        try{
            privateFile(Os.fstat(fd));int offset=0;while(offset<raw.length){int n=Os.write(fd,raw,offset,raw.length-offset);need(n>0);offset+=n;}
            Os.fsync(fd);StructStat written=Os.fstat(fd);privateFile(written);need(written.st_size==raw.length&&fileStamp(written).equals(fileStamp(Os.lstat(path.getPath()))));
        }finally{Os.close(fd);}
        AndroidSelectedTranscriptDirectorySync.sync(path.getParentFile().toPath());
    }
    private static byte[] retirementBytes(Identity i){
        return ("meetmekit.hebrew.retirement.v1\n"+i.owner+"\n"+i.installation+"\n"+i.packageName+"\n"+i.artifactSha+"\n"+i.signerSha+"\n"+i.authorityEpoch).getBytes(java.nio.charset.StandardCharsets.UTF_8);
    }
    static void noUnresolvedRetirement(Installed installed,ProductHebrewTrustIssuance.LocalOwner owner,LocalHebrewPilotSqliteCore.EpochStatus status)throws Exception{
        need(status!=null&&status.observed>=status.retired&&status.observed-status.retired<=2048);
        for(long n=status.retired;n<status.observed;){
            long e=Math.addExact(n,1);n=e;File path=retirementPath(installed,e);
            try{Os.lstat(path.getPath());throw new IOException("unresolved_retirement_intent");}
            catch(ErrnoException absent){if(absent.errno!=OsConstants.ENOENT)throw absent;}
        }
    }
    static void requireVirginAuthorityStorage(Installed installed)throws Exception{
        File root=ownerPath(installed.app).getParentFile();
        for(String suffix:new String[]{"","-journal","-wal","-shm"}){
            File f=new File(root,"local-hebrew-pilot-authority-v1.sqlite"+suffix);
            try{Os.lstat(f.getPath());throw new IOException("prior_authority_storage_present");}
            catch(ErrnoException absent){if(absent.errno!=OsConstants.ENOENT)throw absent;}
        }
    }
    static boolean ownerExists(Installed installed)throws Exception{
        try{privateFile(Os.lstat(ownerPath(installed.app).getPath()));return true;}
        catch(ErrnoException absent){if(absent.errno==OsConstants.ENOENT)return false;throw absent;}
    }
}