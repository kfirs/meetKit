package com.inpersonmeetkit.app;
import org.json.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

public final class CanonicalPhotoInventoryTest {
    static int checks;
    static void check(boolean v){checks++;if(!v)throw new AssertionError(checks);}
    interface Work{void run()throws Exception;}
    static void denied(Work w)throws Exception{try{w.run();throw new AssertionError("unexpected success");}catch(IOException expected){checks++;}}
    static String id(long n){return String.format("00000000-0000-0000-0000-%012d",n);}
    static JSONObject event(String meeting,String type,int seq,String photo)throws Exception{
        return new JSONObject().put("meeting_id",meeting).put("type",type).put("sequence",seq).put("payload",photo==null?new JSONObject():new JSONObject().put("photo_id",photo));
    }
    public static void main(String[] args)throws Exception{
        final Path dir=Files.createTempDirectory("camera-inventory-");
        try{
            File root=dir.resolve("canonical-media-v1").toFile();
            check(CanonicalPhotoStaging.admit(root,d->CanonicalPhotoStaging.MIN_AVAILABLE_BYTES).stages==0);
            denied(()->CanonicalPhotoStaging.admit(root,d->CanonicalPhotoStaging.MIN_AVAILABLE_BYTES-1));
            Files.createDirectory(root.toPath());File meeting=Files.createDirectory(root.toPath().resolve(id(1))).toFile();
            File target=Files.createFile(meeting.toPath().resolve(id(2)+".jpg")).toFile();
            CanonicalPhotoStaging.RetentionTicket unexposed=CanonicalPhotoStaging.allocateTicket(target,id(3));
            unexposed.afterCanceled();check(unexposed.cleanupAvailable());
            denied(()->unexposed.cleanup(false));check(unexposed.file.exists());
            CanonicalPhotoStaging.RetentionTicket exposed=CanonicalPhotoStaging.allocateTicket(target,id(4));
            exposed.beforeProvider();exposed.afterCanceled();check(!exposed.cleanupAvailable());
            try(RandomAccessFile fd=new RandomAccessFile(exposed.file,"rw")){
                denied(()->exposed.cleanup(true));fd.write(new byte[]{1,2,3});fd.getFD().sync();
                check(exposed.file.length()==3&&target.length()==0);
                denied(()->CanonicalPhotoStaging.copyExact(exposed.file,target,d->0));check(target.length()==0&&exposed.file.length()==3);
            }
            JSONArray events=new JSONArray().put(event(id(1),"meeting_created",1,null))
                .put(event(id(1),"photo_requested",2,id(3))).put(event(id(1),"photo_canceled",3,id(3)))
                .put(event(id(1),"photo_requested",4,id(4))).put(event(id(1),"photo_canceled",5,id(4)));
            JSONObject view=new JSONObject().put("events",events);
            CanonicalStageReview.Proofs proof=(m,p)->id(1).equals(m)&&id(3).equals(p)&&unexposed.cleanupAvailable();
            JSONObject a=CanonicalStageReview.page(root,id(1),view,0,proof);
            check(a.getJSONArray("items").length()==2&&a.getInt("next_before_sequence")==0&&!a.toString().contains(root.getPath()));
            JSONObject selected=CanonicalStageReview.selected(root,id(1),id(3),view,proof);
            check(selected.getBoolean("cleanup_available")&&selected.getLong("observed_bytes")==0);
            JSONObject late=CanonicalStageReview.selected(root,id(1),id(4),view,proof);
            check(!late.getBoolean("cleanup_available")&&late.getLong("observed_bytes")==3&&late.getString("closure").equals("unproven"));
            check(!CanonicalStageReview.selected(root,id(1),id(3),view,(m,p)->false).getBoolean("cleanup_available")); // restart no proof
            denied(()->CanonicalStageReview.selected(root,id(99),id(3),view,proof));
            denied(()->CanonicalStageReview.selected(root,id(1),id(99),view,proof));
            unexposed.cleanup(true);check(!unexposed.file.exists());denied(()->unexposed.cleanup(true));
            check(CanonicalStageReview.selected(root,id(1),id(3),view,proof).getString("availability").equals("unavailable"));
            check(CanonicalPhotoStaging.admit(root,d->Long.MAX_VALUE).observedBytes==3);
            try(RandomAccessFile fd=new RandomAccessFile(exposed.file,"rw")){fd.setLength(CanonicalPhotoStaging.MAX_BYTES+1);}
            denied(()->CanonicalPhotoStaging.admit(root,d->Long.MAX_VALUE));check(exposed.file.exists());
            try(RandomAccessFile fd=new RandomAccessFile(exposed.file,"rw")){fd.setLength(3);}
            for(int i=10;i<73;i++)Files.createFile(meeting.toPath().resolve(id(i)+".camera.tmp"));
            denied(()->CanonicalPhotoStaging.admit(root,d->Long.MAX_VALUE));
            // Bounded list from journal not directory scan, with stable sequence cursor.
            for(int n=100;n<125;n++){events.put(event(id(1),"photo_requested",events.length()+1,id(n)));events.put(event(id(1),"photo_canceled",events.length()+1,id(n)));}
            JSONObject page=CanonicalStageReview.page(root,id(1),view,0,proof);
            check(page.getJSONArray("items").length()==20&&page.getInt("next_before_sequence")>0);
            check(CanonicalStageReview.page(root,id(1),view,page.getInt("next_before_sequence"),proof).getJSONArray("items").length()==7);
            // Unsafe staged file is inaccessible, not deleted.
            File alias=meeting.toPath().resolve(id(124)+".camera.tmp").toFile();Files.createSymbolicLink(alias.toPath(),target.toPath());
            check(CanonicalStageReview.selected(root,id(1),id(124),view,proof).getString("availability").equals("unavailable"));check(Files.isSymbolicLink(alias.toPath()));
            File aggregate=Files.createDirectory(dir.resolve("aggregate")).toFile();
            File aggregateMeeting=Files.createDirectory(aggregate.toPath().resolve(id(200))).toFile();
            for(int n=210;n<217;n++)try(RandomAccessFile file=new RandomAccessFile(new File(aggregateMeeting,id(n)+".camera.tmp"),"rw")){file.setLength(CanonicalPhotoStaging.MAX_BYTES);}
            check(CanonicalPhotoStaging.admit(aggregate,d->Long.MAX_VALUE).observedBytes==CanonicalPhotoStaging.MAX_STAGE_BYTES-CanonicalPhotoStaging.MAX_BYTES);
            try(RandomAccessFile file=new RandomAccessFile(new File(aggregateMeeting,id(217)+".camera.tmp"),"rw")){file.setLength(1);}
            denied(()->CanonicalPhotoStaging.admit(aggregate,d->Long.MAX_VALUE));
            File scan=Files.createDirectory(dir.resolve("scan")).toFile();
            for(int n=1000;n<=1000+CanonicalPhotoStaging.MAX_DIRECTORIES;n++)Files.createDirectory(scan.toPath().resolve(id(n)));
            denied(()->CanonicalPhotoStaging.admit(scan,d->Long.MAX_VALUE));
            System.out.println(checks+" synthetic stage admission/review/retention checks passed");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(dir)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(IOException ex){throw new RuntimeException(ex);}});}}
    }
}
