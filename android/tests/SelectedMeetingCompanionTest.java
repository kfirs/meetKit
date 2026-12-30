package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.*;

public final class SelectedMeetingCompanionTest {
    static int checks;
    static void check(boolean value){checks++;if(!value)throw new AssertionError(checks);}
    interface Work{void run()throws Exception;}
    static void denied(Work w)throws Exception{try{w.run();throw new AssertionError("unexpected success");}
        catch(IOException|JSONException|IllegalArgumentException|IllegalStateException e){checks++;}}
    static String id(long n){return String.format("00000000-0000-0000-0000-%012d",n);}
    static class Clock implements NativeTimeline.Clock {
        long t=100; public long elapsedMs(){return t++;} public String epoch(){return id(900);}
        public Instant utc(){return Instant.parse("2026-12-29T12:00:00Z");}
    }
    static int rev(CanonicalMeetingStore store,String meeting)throws Exception{return store.readView(meeting).getInt("revision");}
    static CanonicalPhotoStaging.RetentionTicket canceled(CanonicalMeetingStore store,String meeting,File dir,long n,boolean exposed)throws Exception{
        String photo=id(n),media=id(n+1000);
        store.beforePhoto(meeting,rev(store,meeting),photo,media);
        File target=Files.createFile(dir.toPath().resolve(media+".jpg")).toFile();
        CanonicalPhotoStaging.RetentionTicket ticket=CanonicalPhotoStaging.allocateTicket(target,photo);
        if(exposed)ticket.beforeProvider();
        store.emptyPhotoCanceled(meeting,rev(store,meeting),photo,true);
        ticket.afterCanceled();return ticket;
    }
    static SelectedMeetingCompanion.Selection token(SelectedMeetingCompanion adapter,String meeting,boolean legacy,String photo,java.util.function.BooleanSupplier owner){
        return adapter.selectionGate().select(legacy?SelectedMeetingCompanion.Namespace.LEGACY:SelectedMeetingCompanion.Namespace.CANONICAL,meeting,photo,owner);
    }
    static JSONObject page(SelectedMeetingCompanion adapter,String meeting,boolean legacy,int before,java.util.function.BooleanSupplier owner)throws Exception{
        return adapter.page(token(adapter,meeting,legacy,null,owner),before);
    }
    static JSONObject selected(SelectedMeetingCompanion adapter,String meeting,String photo,java.util.function.BooleanSupplier owner)throws Exception{
        return adapter.selected(token(adapter,meeting,false,photo,owner));
    }
    static JSONObject cleanup(SelectedMeetingCompanion adapter,String meeting,String photo,int sequence,java.util.function.BooleanSupplier owner,boolean confirm)throws Exception{
        return adapter.cleanup(token(adapter,meeting,false,photo,owner),sequence,confirm);
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("selected-companion-");
        try{
            Context ctx=new Context(root.toFile());CanonicalMeetingStore store=new CanonicalMeetingStore(ctx,new Clock(),id(1),id(2));
            Thread worker=Thread.currentThread();SelectedMeetingCompanion readOnly=new SelectedMeetingCompanion(store,worker);
            JSONObject legacy=MeetingStore.create(ctx,"Synthetic legacy","", "",false);
            String old=legacy.getString("meeting_id");MeetingStore.interrupt(ctx,old);MeetingStore.finishInterrupted(ctx,old);
            Path legacyFile=root.resolve("meetings/"+old+"/meeting.json");byte[] unchanged=Files.readAllBytes(legacyFile);
            JSONObject unavailable=page(readOnly,old,true,0,()->true);
            check(unavailable.getString("status").equals("legacy_unavailable")&&unavailable.getJSONArray("items").length()==0);
            check(!Files.exists(root.resolve("canonical-meetings-v1"))&&!Files.exists(root.resolve("canonical-media-v1")));
            denied(()->page(readOnly,old,false,0,()->true));check(Arrays.equals(unchanged,Files.readAllBytes(legacyFile)));
            store.initializeNewStore(true);String meeting=old;store.createLocal(meeting,"Synthetic meeting",true,true);
            File mediaRoot=store.lifecycleMediaRoot(),dir=new File(mediaRoot,meeting);
            Files.createDirectories(dir.toPath());
            SelectedMeetingCompanion.RetentionRegistry registry=new SelectedMeetingCompanion.RetentionRegistry();
            SelectedMeetingCompanion adapter=new SelectedMeetingCompanion(store,worker,registry,d->0);
            CanonicalPhotoStaging.RetentionTicket first=canceled(store,meeting,dir,10,false);
            registry.recordCanceled(meeting,id(10),first);
            CanonicalPhotoStaging.RetentionTicket exposed=canceled(store,meeting,dir,11,true);
            registry.recordCanceled(meeting,id(11),exposed);
            // Late writer after callback/revoke cannot lose evidence.
            try(RandomAccessFile fd=new RandomAccessFile(exposed.file,"rw")){
                JSONObject a=page(adapter,meeting,false,0,()->true);
                check(a.getString("status").equals("canonical")&&a.getString("admission").equals("held"));
                check(a.getJSONArray("items").length()==2&&!a.toString().contains(root.toString()));
                JSONObject held=selected(adapter,meeting,id(11),()->true);
                denied(()->cleanup(adapter,meeting,id(11),held.getInt("request_sequence"),()->true,true));
                fd.write(new byte[]{1,2,3});fd.getFD().sync();
                check(exposed.file.length()==3&&!selected(adapter,meeting,id(11),()->true).getBoolean("cleanup_available"));
            }
            JSONObject own=selected(adapter,meeting,id(10),()->true);int seq=own.getInt("request_sequence");
            check(own.getBoolean("cleanup_available"));
            // Same persisted UUID in both namespaces: legacy can never reach canonical row/cleanup.
            JSONObject legacyCollision=page(adapter,meeting,true,0,()->true);
            check(legacyCollision.getString("status").equals("legacy_unavailable")&&legacyCollision.getJSONArray("items").length()==0);
            SelectedMeetingCompanion.Selection legacyPhoto=token(adapter,meeting,true,id(10),()->true);
            denied(()->adapter.selected(legacyPhoto));denied(()->adapter.cleanup(legacyPhoto,seq,true));
            check(first.file.exists());
            SelectedMeetingCompanion.Selection oldPhoto=token(adapter,meeting,false,id(10),()->true);
            SelectedMeetingCompanion.Selection newPhoto=token(adapter,meeting,false,id(11),()->true);
            denied(()->adapter.selected(oldPhoto));denied(()->adapter.cleanup(oldPhoto,seq,true));
            check(first.file.exists()&&!adapter.selected(newPhoto).getBoolean("cleanup_available"));
            SelectedMeetingCompanion.Selection repeated=token(adapter,meeting,false,id(10),()->true);
            adapter.selectionGate().invalidate();
            token(adapter,meeting,false,id(10),()->true);
            denied(()->adapter.cleanup(repeated,seq,true));check(first.file.exists());
            SelectedMeetingCompanion.Selection foreignToken=token(readOnly,meeting,false,id(10),()->true);
            denied(()->adapter.selected(foreignToken));denied(()->adapter.cleanup(foreignToken,seq,true));

            denied(()->cleanup(adapter,meeting,id(10),seq+1,()->true,true));
            denied(()->cleanup(adapter,meeting,id(10),seq,()->true,false));
            denied(()->cleanup(adapter,meeting,id(10),seq,()->false,true));
            denied(()->cleanup(readOnly,meeting,id(10),seq,()->true,true)); // restart cannot infer proof
            check(first.file.exists()&&!selected(readOnly,meeting,id(10),()->true).getBoolean("cleanup_available"));
            AtomicInteger calls=new AtomicInteger();denied(()->cleanup(adapter,meeting,id(10),seq,()->calls.incrementAndGet()<3,true)); // invalidated at final mutation check
            check(first.file.exists());
            File unknown=new File(dir,id(12)+".camera.tmp");try(FileOutputStream out=new FileOutputStream(unknown)){out.write(new byte[]{8,9});}
            JSONObject page=page(adapter,meeting,false,0,()->true);
            check(page.getJSONObject("unknown_stages").getInt("count")==1&&page.getJSONObject("unknown_stages").getLong("observed_bytes")==2);
            check(!page.getJSONObject("unknown_stages").getBoolean("cleanup_available")&&!page.toString().contains(id(12)));
            denied(()->selected(adapter,meeting,id(12),()->true));
            denied(()->cleanup(adapter,meeting,id(12),seq,()->true,true));check(unknown.exists());
            for(int i=20;i<45;i++)canceled(store,meeting,dir,i,true);
            JSONObject many=page(adapter,meeting,false,0,()->true);
            check(many.getJSONArray("items").length()==20&&many.getInt("next_before_sequence")>0);
            JSONObject remaining=page(adapter,meeting,false,many.getInt("next_before_sequence"),()->true);
            check(remaining.getJSONArray("items").length()==7&&remaining.getInt("next_before_sequence")==0);
            // Interruption persists an unresolved request, never a closure proof.
            store.beforePhoto(meeting,rev(store,meeting),id(60),id(61));
            Files.createFile(dir.toPath().resolve(id(60)+".camera.tmp"));
            store.interrupted(meeting,rev(store,meeting),"process_restart",true);
            JSONObject interrupted=selected(readOnly,meeting,id(60),()->true);
            check(interrupted.getString("journal_result").equals("interrupted")&&!interrupted.getBoolean("cleanup_available"));
            check(cleanup(adapter,meeting,id(10),seq,()->true,true).getString("availability").equals("unavailable"));
            check(!first.file.exists()&&exposed.file.exists()&&unknown.exists());
            denied(()->cleanup(adapter,meeting,id(10),seq,()->true,true));
            Path side=root.resolve("canonical-meetings-v1/"+meeting+".json.new");Files.createFile(side);
            denied(()->page(adapter,meeting,false,0,()->true));check(Files.exists(side));Files.delete(side);
            CanonicalMeetingStore foreign=new CanonicalMeetingStore(ctx,null,id(99),id(2));
            denied(()->page(new SelectedMeetingCompanion(foreign,worker),meeting,false,0,()->true));
            denied(()->page(adapter,id(99),false,0,()->true));denied(()->page(adapter,meeting,false,0,()->false));
            AtomicInteger readCalls=new AtomicInteger();denied(()->page(adapter,meeting,false,0,()->readCalls.incrementAndGet()==1));
            check(Arrays.equals(unchanged,Files.readAllBytes(legacyFile)));
            System.out.println(checks+" synthetic selected meeting companion checks passed");
        }finally{try(java.util.stream.Stream<Path> p=Files.walk(root)){p.sorted(Comparator.reverseOrder()).forEach(f->{try{Files.delete(f);}catch(IOException e){throw new RuntimeException(e);}});}}
    }
}
