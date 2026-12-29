package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.Arrays;

/** Exact camera staging only. External camera never receives canonical media file. */
final class CanonicalPhotoStaging {
    static final long MAX_BYTES=32L*1024*1024;
    static File allocate(File finalMedia,String photo)throws IOException {
        require(FoundationPolicy.validId(photo),"invalid_photo_id");
        require(finalMedia.isFile()&&finalMedia.length()==0&&safe(finalMedia),"invalid_target");
        File stage=new File(finalMedia.getParentFile(),photo+".camera.tmp");
        require(safe(stage)&&stage.createNewFile(),"photo_stage_not_new");return stage;
    }
    static boolean safe(File f)throws IOException{return !Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f.getAbsoluteFile());}
    static void copyExact(File stage,File target)throws Exception{
        require(safe(stage)&&safe(target)&&stage.isFile()&&target.isFile()&&target.length()==0,"invalid_photo_files");
        long size=stage.length();require(size>0&&size<=MAX_BYTES,"invalid_photo_size");
        byte[] first=hash(stage,size);
        try(InputStream in=new FileInputStream(stage);FileOutputStream out=new FileOutputStream(target)){
            byte[] b=new byte[65536];long read=0;int n;
            while((n=in.read(b))!=-1){read+=n;require(read<=size,"photo_changed");out.write(b,0,n);}
            require(read==size,"photo_changed");out.getFD().sync();
        }
        require(Arrays.equals(first,hash(stage,size))&&Arrays.equals(first,hash(target,size)),"photo_changed");
    }
    // Never unlink a camera stage here. Even exact duplicate or empty files
    // may still have a live external writer after a callback and URI revoke.
    // Retention/recovery requires a separately qualified close/owner policy.
    // Receipt is a bounded observation of current length, not descriptor closure
    // or a promise that bytes cannot change. Never read stage contents here.
    static long retainAfterCallback(File stage)throws IOException{
        require(safe(stage)&&stage.isFile(),"photo_stage_missing");
        return stage.length();
    }
    private static byte[] hash(File f,long size)throws Exception{
        require(safe(f)&&f.isFile()&&f.length()==size,"photo_changed");
        MessageDigest d=MessageDigest.getInstance("SHA-256");long read=0;
        try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1){read+=n;require(read<=size,"photo_changed");d.update(b,0,n);}}
        require(read==size&&f.length()==size,"photo_changed");return d.digest();
    }
    private static void require(boolean value,String error)throws IOException{if(!value)throw new IOException(error);}
}
