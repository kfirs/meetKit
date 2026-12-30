package com.inpersonmeetkit.app;

import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import java.io.FileDescriptor;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;

/** Isolated manual fixture staged files only. Partial files are retained and
 * never accepted without the final exact ready marker AND committed receipt. */
final class AndroidSelectedTranscriptExclusiveWrite {
    enum Stage { EXCLUSIVE_PATH, EXCLUSIVE_CREATE, EXCLUSIVE_WRITE_FSYNC, EXCLUSIVE_IDENTITY, EXCLUSIVE_CLOSE }
    static final class Held extends IOException {
        private static final long serialVersionUID=1L;
        final Stage stage;Held(Stage stage){super(stage.name());this.stage=stage;}
    }
    static void write(Path file,byte[] bytes)throws Exception{
        Path p=file.toAbsolutePath().normalize(),dir=p.getParent();
        if(dir==null||bytes==null||bytes.length<1||bytes.length>131072||!Files.isDirectory(dir,LinkOption.NOFOLLOW_LINKS)||!dir.toFile().getCanonicalFile().equals(dir.toFile())||Files.exists(p,LinkOption.NOFOLLOW_LINKS))throw new Held(Stage.EXCLUSIVE_PATH);
        for(Path x=dir;x!=null;x=x.getParent())if(Files.isSymbolicLink(x))throw new Held(Stage.EXCLUSIVE_PATH);
        FileDescriptor fd;try{fd=Os.open(p.toString(),OsConstants.O_WRONLY|OsConstants.O_CREAT|OsConstants.O_EXCL|OsConstants.O_NOFOLLOW|OsConstants.O_CLOEXEC,0600);}catch(Exception e){throw new Held(Stage.EXCLUSIVE_CREATE);}
        Held failed=null;
        try{
            StructStat before;try{before=Os.fstat(fd);if(!OsConstants.S_ISREG(before.st_mode)||before.st_nlink!=1||before.st_size!=0||(before.st_mode&0077)!=0)throw new Held(Stage.EXCLUSIVE_IDENTITY);}catch(Exception e){throw new Held(Stage.EXCLUSIVE_IDENTITY);}
            try{for(int pos=0;pos<bytes.length;){int n=Os.write(fd,bytes,pos,bytes.length-pos);if(n<=0)throw new Held(Stage.EXCLUSIVE_WRITE_FSYNC);pos+=n;}Os.fsync(fd);}catch(Exception e){throw new Held(Stage.EXCLUSIVE_WRITE_FSYNC);}
            try{StructStat written=Os.fstat(fd),path=Os.lstat(p.toString());if(!same(before,written)||!same(written,path)||written.st_size!=bytes.length||path.st_size!=bytes.length||written.st_nlink!=1||path.st_nlink!=1||(written.st_mode&0077)!=0)throw new Held(Stage.EXCLUSIVE_IDENTITY);}catch(Exception e){throw new Held(Stage.EXCLUSIVE_IDENTITY);}
        }catch(Held e){failed=e;throw e;}finally{try{Os.close(fd);}catch(Exception e){if(failed==null)throw new Held(Stage.EXCLUSIVE_CLOSE);}}
    }
    private static boolean same(StructStat a,StructStat b){return OsConstants.S_ISREG(a.st_mode)&&OsConstants.S_ISREG(b.st_mode)&&a.st_ino==b.st_ino&&a.st_dev==b.st_dev;}
}
