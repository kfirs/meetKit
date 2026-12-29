package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.Arrays;

/** Exact camera staging only. External camera never receives canonical media file. */
final class CanonicalPhotoStaging {
    static final long MAX_BYTES=32L*1024*1024;
    static final int MAX_STAGES=64,MAX_DIRECTORIES=512,MAX_ENTRIES=8192;
    static final long MAX_STAGE_BYTES=256L*1024*1024,MIN_AVAILABLE_BYTES=128L*1024*1024;
    interface AvailableSpace{long bytes(File directory);}
    static final class Inventory {
        final int stages;final long observedBytes;final boolean oversize;
        Inventory(int count,long bytes,boolean oversize){stages=count;observedBytes=bytes;this.oversize=oversize;}
    }
    /** Bounded metadata-only scan; no content reads and no paths returned. */
    static Inventory inventory(File root)throws IOException{
        require(safe(root),"unsafe_camera_inventory");
        if(!root.exists())return new Inventory(0,0,false);
        require(root.isDirectory(),"unsafe_camera_inventory");
        int dirs=0,entries=0,count=0;long bytes=0;boolean oversize=false;
        try(DirectoryStream<Path> meetings=Files.newDirectoryStream(root.toPath())){
            for(Path p:meetings){
                require(++dirs<=MAX_DIRECTORIES,"camera_inventory_scan_limit");
                File d=p.toFile();require(FoundationPolicy.validId(d.getName())&&safe(d)&&d.isDirectory(),"unsafe_camera_inventory");
                try(DirectoryStream<Path> assets=Files.newDirectoryStream(p)){
                    for(Path a:assets){
                        require(++entries<=MAX_ENTRIES,"camera_inventory_scan_limit");
                        File f=a.toFile();String name=f.getName();
                        if(!name.endsWith(".camera.tmp"))continue;
                        String photo=name.substring(0,name.length()-".camera.tmp".length());
                        require(FoundationPolicy.validId(photo)&&safe(f)&&f.isFile(),"unsafe_camera_stage");
                        long length=f.length();count++;oversize|=length>MAX_BYTES;
                        bytes=Math.min(MAX_STAGE_BYTES+1,bytes+Math.min(length,MAX_STAGE_BYTES+1));
                        // Saturate and fail admission as soon as a hold is known.
                        if(count>=MAX_STAGES||bytes>MAX_STAGE_BYTES||oversize)return new Inventory(count,bytes,oversize);
                    }
                }
            }
        }
        return new Inventory(count,bytes,oversize);
    }
    static Inventory admit(File root,AvailableSpace space)throws IOException{
        Inventory i=inventory(root);
        require(!i.oversize&&i.stages<MAX_STAGES&&i.observedBytes<=MAX_STAGE_BYTES-MAX_BYTES,"camera_retention_limit");
        File storage=root.exists()?root:root.getParentFile();
        require(storage!=null&&safe(storage)&&storage.isDirectory()&&space.bytes(storage)>=MIN_AVAILABLE_BYTES,"camera_low_storage");
        return i;
    }
    static File stage(File root,String meeting,String photo)throws IOException{
        require(FoundationPolicy.validId(meeting)&&FoundationPolicy.validId(photo)&&safe(root),"invalid_photo_scope");
        File d=new File(root,meeting),f=new File(d,photo+".camera.tmp");require(safe(d)&&safe(f),"invalid_photo_scope");return f;
    }
    /** Ephemeral in-process reservation; exposure is irreversible before provider registration. */
    static final class RetentionTicket{
        final File file;private boolean exposurePossible,canceled,removed;
        private RetentionTicket(File f){file=f;}
        synchronized void beforeProvider(){if(canceled||removed)throw new IllegalStateException("closed_photo_ticket");exposurePossible=true;}
        synchronized void afterCanceled(){canceled=true;}
        synchronized boolean cleanupAvailable(){
            try{return canceled&&!exposurePossible&&!removed&&safe(file)&&file.isFile()&&file.length()==0;}catch(IOException e){return false;}
        }
        synchronized void cleanup(boolean ownerConfirmed)throws IOException{
            require(ownerConfirmed&&cleanupAvailable(),"camera_cleanup_unavailable");
            require(file.delete(),"camera_cleanup_failed");removed=true;
        }
    }
    static RetentionTicket allocateTicket(File target,String photo)throws IOException{return new RetentionTicket(allocate(target,photo));}
    static File allocate(File finalMedia,String photo)throws IOException {
        require(FoundationPolicy.validId(photo),"invalid_photo_id");
        require(finalMedia.isFile()&&finalMedia.length()==0&&safe(finalMedia),"invalid_target");
        File stage=new File(finalMedia.getParentFile(),photo+".camera.tmp");
        require(safe(stage)&&stage.createNewFile(),"photo_stage_not_new");return stage;
    }
    static boolean safe(File f)throws IOException{return !Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f.getAbsoluteFile());}
    static void copyExact(File stage,File target)throws Exception{copyExact(stage,target,File::getUsableSpace);}
    static void copyExact(File stage,File target,AvailableSpace space)throws Exception{
        require(safe(stage)&&safe(target)&&stage.isFile()&&target.isFile()&&target.length()==0,"invalid_photo_files");
        long size=stage.length();require(size>0&&size<=MAX_BYTES,"invalid_photo_size");
        require(space.bytes(target.getParentFile())>=size+64L*1024*1024,"camera_low_storage");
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
