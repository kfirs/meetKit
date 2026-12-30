package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Private, bounded, selected-meeting stage review. No capture or transport dependency. */
final class SelectedMeetingCompanion {
    private final CanonicalMeetingStore store;
    private final Thread worker;
    private final RetentionRegistry retention;
    private final CanonicalPhotoStaging.AvailableSpace space;
    private final SelectionGate selectionGate=new SelectionGate();

    /** Read-only after restart: no historical stage ever gains non-exposure proof. */
    SelectedMeetingCompanion(CanonicalMeetingStore store,Thread worker){
        this(store,worker,new RetentionRegistry(),File::getUsableSpace);
    }
    SelectedMeetingCompanion(CanonicalMeetingStore store,Thread worker,RetentionRegistry retention,
                             CanonicalPhotoStaging.AvailableSpace space){
        this.store=Objects.requireNonNull(store);this.worker=Objects.requireNonNull(worker);
        this.retention=Objects.requireNonNull(retention);this.space=Objects.requireNonNull(space);
    }
    /** Only a live allocation ticket recorded after durable cancellation is eligible. */
    static final class RetentionRegistry {
        private final Map<String,CanonicalPhotoStaging.RetentionTicket> proofs=new HashMap<>();
        private static String key(String meeting,String photo){return meeting+":"+photo;}
        synchronized void recordCanceled(String meeting,String photo,CanonicalPhotoStaging.RetentionTicket ticket){
            if(FoundationPolicy.validId(meeting)&&FoundationPolicy.validId(photo)
                &&ticket.file.getName().equals(photo+".camera.tmp")&&ticket.file.getParentFile().getName().equals(meeting)
                &&ticket.cleanupAvailable()&&proofs.size()<CanonicalPhotoStaging.MAX_STAGES)proofs.put(key(meeting,photo),ticket);
        }
        synchronized boolean available(String meeting,String photo){
            CanonicalPhotoStaging.RetentionTicket ticket=proofs.get(key(meeting,photo));
            return ticket!=null&&ticket.cleanupAvailable();
        }
        synchronized void cleanup(File root,String meeting,String photo,BooleanSupplier current)throws Exception{
            CanonicalPhotoStaging.RetentionTicket ticket=proofs.get(key(meeting,photo));
            if(ticket==null||!ticket.file.equals(CanonicalPhotoStaging.stage(root,meeting,photo))||!current.getAsBoolean())
                throw new IOException("camera_cleanup_unavailable");
            ticket.cleanup(true);
            proofs.remove(key(meeting,photo));
        }
    }
    enum Namespace {CANONICAL, LEGACY}
    /** A fresh token binds the source, meeting and (for item actions) exact photo. */
    static final class Selection {
        final Namespace namespace;final String meeting,photo;private final BooleanSupplier ownerForeground;
        private Selection(Namespace namespace,String meeting,String photo,BooleanSupplier ownerForeground){
            this.namespace=Objects.requireNonNull(namespace);this.meeting=meeting;this.photo=photo;
            this.ownerForeground=Objects.requireNonNull(ownerForeground);
        }
    }
    static final class SelectionGate {
        private Selection current;
        synchronized Selection select(Namespace namespace,String meeting,String photo,BooleanSupplier ownerForeground){
            if(!FoundationPolicy.validId(meeting)||(photo!=null&&!FoundationPolicy.validId(photo)))
                throw new IllegalArgumentException("camera_review_scope");
            return current=new Selection(namespace,meeting,photo,ownerForeground);
        }
        synchronized void invalidate(){current=null;}
        synchronized boolean current(Selection token){return token!=null&&current==token&&token.ownerForeground.getAsBoolean()&&current==token;}
    }
    /** Keep one adapter/gate for the active owner review session. Invalidate on navigation/sign-out/background. */
    SelectionGate selectionGate(){return selectionGate;}
    private void requireSelection(Selection selection,boolean item)throws IOException{
        if(Thread.currentThread()!=worker||!selectionGate.current(selection)
                ||(item!=(selection.photo!=null))||(item&&selection.namespace!=Namespace.CANONICAL))
            throw new IOException("camera_review_requires_owner_selection");
    }
    private static JSONObject held(String meeting,String state)throws JSONException{
        return new JSONObject().put("meeting_id",meeting).put("status",state).put("items",new JSONArray())
                .put("next_before_sequence",0).put("unknown_stages",JSONObject.NULL).put("admission","not_checked");
    }
    /** The host must bind the live owner/foreground predicate to its trusted owner context
     * and invalidate the gate at each selection change, including a different photo or namespace.
     * Stale async results must also be discarded at display time. */
    JSONObject page(Selection selection,int beforeSequence)throws Exception{
        requireSelection(selection,false);String meeting=selection.meeting;
        if(beforeSequence<0||beforeSequence>NativeTimeline.MAX_EVENTS+1)throw new IOException("camera_review_cursor");
        if(selection.namespace==Namespace.LEGACY)return held(meeting,"legacy_unavailable");
        File root=store.lifecycleMediaRoot();
        JSONObject view=store.readCompanionView(meeting);
        JSONObject page=CanonicalStageReview.page(root,meeting,view,beforeSequence,retention::available);
        page.put("status","canonical").put("unknown_stages",unknownStages(root,meeting,view))
            .put("admission",admission(root));
        requireSelection(selection,false);
        return page;
    }
    JSONObject selected(Selection selection)throws Exception{
        requireSelection(selection,true);
        JSONObject item=CanonicalStageReview.selected(store.lifecycleMediaRoot(),selection.meeting,selection.photo,
                store.readCompanionView(selection.meeting),retention::available);
        requireSelection(selection,true);
        return item;
    }
    JSONObject cleanup(Selection selection,int requestSequence,boolean explicitlyConfirmed)throws Exception{
        if(!explicitlyConfirmed||requestSequence<=0)throw new IOException("camera_cleanup_unavailable");
        requireSelection(selection,true);String meeting=selection.meeting,photo=selection.photo;
        synchronized(MeetingStore.class){
            File root=store.lifecycleMediaRoot();
            JSONObject view=store.readCompanionView(meeting);
            JSONObject item=CanonicalStageReview.selected(root,meeting,photo,view,retention::available);
            if(item.getInt("request_sequence")!=requestSequence||!item.getBoolean("cleanup_available"))
                throw new IOException("camera_cleanup_unavailable");
            // Physical unlink is linearized with select/invalidate on the same gate.
            // Slow journal validation is outside this gate; no stale mutation if navigation won.
            synchronized(selectionGate){
                requireSelection(selection,true);
                retention.cleanup(root,meeting,photo,()->selectionGate.current(selection));
            }
            return CanonicalStageReview.selected(root,meeting,photo,view,retention::available);
        }
    }
    private String admission(File root){
        try{CanonicalPhotoStaging.admit(root,space);return "observed_available";}
        catch(IOException|RuntimeException e){return "held";}
    }
    /** Count only; never expose orphan identifiers or paths. Unsafe/incomplete enumeration is unavailable. */
    private static Object unknownStages(File root,String meeting,JSONObject view)throws JSONException{
        try{
            File dir=new File(root,meeting);
            if(!CanonicalPhotoStaging.safe(root)||!CanonicalPhotoStaging.safe(dir))return JSONObject.NULL;
            if(!dir.exists())return new JSONObject().put("count",0).put("observed_bytes",0L).put("cleanup_available",false);
            if(!dir.isDirectory())return JSONObject.NULL;
            Set<String> known=new HashSet<>();
            JSONArray events=view.getJSONArray("events");
            if(events.length()>NativeTimeline.MAX_EVENTS)return JSONObject.NULL;
            for(int i=0;i<events.length();i++){
                JSONObject e=events.getJSONObject(i);
                if("photo_requested".equals(e.getString("type")))known.add(e.getJSONObject("payload").getString("photo_id"));
            }
            int entries=0,count=0;long bytes=0;
            try(DirectoryStream<Path> files=Files.newDirectoryStream(dir.toPath())){
                for(Path path:files){
                    if(++entries>CanonicalPhotoStaging.MAX_ENTRIES)return JSONObject.NULL;
                    File f=path.toFile();String name=f.getName(),suffix=".camera.tmp";
                    if(!name.endsWith(suffix))continue;
                    String photo=name.substring(0,name.length()-suffix.length());
                    if(!FoundationPolicy.validId(photo)||!CanonicalPhotoStaging.safe(f)||!f.isFile())return JSONObject.NULL;
                    if(known.contains(photo))continue;
                    count++;long length=f.length();bytes=Math.min(CanonicalPhotoStaging.MAX_STAGE_BYTES+1,bytes+Math.min(length,CanonicalPhotoStaging.MAX_STAGE_BYTES+1));
                }
            }
            // Bounded/saturated byte observation: never offer orphan cleanup.
            return new JSONObject().put("count",count).put("observed_bytes",bytes)
                .put("bytes_saturated",bytes>CanonicalPhotoStaging.MAX_STAGE_BYTES).put("cleanup_available",false);
        }catch(IOException|RuntimeException e){return JSONObject.NULL;}
    }
}
