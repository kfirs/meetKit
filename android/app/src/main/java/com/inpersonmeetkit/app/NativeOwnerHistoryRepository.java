package com.inpersonmeetkit.app;

import org.json.*;
import java.time.Instant;
import java.util.*;
import static com.inpersonmeetkit.app.OwnerMeetingHistory.*;

/**
 * Disabled native read repository binding. The private index is discovery only.
 * Every row requires an independently authoritative current bounded header and
 * returned/derived state under an authorized atomic snapshot. The current
 * whole-file canonical store alone cannot furnish that page authority.
 */
final class NativeOwnerHistoryRepository implements Repository {
    static final class Identity {
        final Scope scope; final String device;
        Identity(Scope scope,String device){this.scope=Objects.requireNonNull(scope);this.device=id(device);}
        @Override public boolean equals(Object o){return o instanceof Identity&&scope.equals(((Identity)o).scope)&&device.equals(((Identity)o).device);}
        @Override public int hashCode(){return Objects.hash(scope,device);}
    }
    /** This digest binds the exact native local event journal, NOT a backend manifest or transfer grant. */
    static final class Header {
        final Identity identity; final String meeting,title,nativeSeal; final long revision,createdMs,audioMs; final int audio,photos;
        Header(Identity identity,String meeting,long revision,String nativeSeal,String title,long createdMs,long audioMs,int audio,int photos){
            this.identity=Objects.requireNonNull(identity);this.meeting=id(meeting);
            check(revision>0&&revision<=NativeTimeline.MAX_EVENTS,"invalid_revision");this.revision=revision;
            this.nativeSeal=digest(nativeSeal);check(!nativeSeal.isEmpty(),"missing_native_seal");
            this.title=text(title,160);check(createdMs>=0&&audioMs>=0&&audio>=0&&photos>=0,"invalid_metadata");
            this.createdMs=createdMs;this.audioMs=audioMs;this.audio=audio;this.photos=photos;
        }
        Cursor cursor(){return new Cursor(createdMs,meeting);}
        @Override public boolean equals(Object o){
            if(!(o instanceof Header))return false;Header h=(Header)o;
            return identity.equals(h.identity)&&meeting.equals(h.meeting)&&revision==h.revision&&nativeSeal.equals(h.nativeSeal)&&title.equals(h.title)&&createdMs==h.createdMs&&audioMs==h.audioMs&&audio==h.audio&&photos==h.photos;
        }
        @Override public int hashCode(){return Objects.hash(identity,meeting,revision,nativeSeal,title,createdMs,audioMs,audio,photos);}
    }
    static final class Status {
        final Header header; final Transcript transcript; final TranscriptSource source; final Return handoff; final Result result;
        final long resultRevision; final boolean reviewed; final String backendSeal,transcriptVersion,contentSnapshot;
        Status(Header header,Transcript transcript,TranscriptSource source,Return handoff,Result result,long resultRevision,boolean reviewed,String backendSeal,String transcriptVersion){
            this.header=Objects.requireNonNull(header);this.transcript=Objects.requireNonNull(transcript);this.source=Objects.requireNonNull(source);
            this.handoff=Objects.requireNonNull(handoff);this.result=Objects.requireNonNull(result);this.resultRevision=resultRevision;this.reviewed=reviewed;
            this.backendSeal=digest(backendSeal);
            this.transcriptVersion=digest(transcriptVersion);
            boolean hasTranscript=transcript==Transcript.READY||transcript==Transcript.PARTIAL;
            check(hasTranscript==!this.transcriptVersion.isEmpty(),"transcript_version_required");
            // A separate authority must explicitly establish the native-to-backend seal association.
            // Do not use nativeSeal as a surrogate backend manifest digest.
            boolean external=result!=Result.NONE||source==TranscriptSource.AGENT;
            check(source!=TranscriptSource.AGENT||handoff!=Return.NOT_REQUESTED,"agent_text_without_handoff");
            check(!external||(!backendSeal.isEmpty()&&!backendSeal.equals(header.nativeSeal)),"backend_seal_binding_required");
            check(external||backendSeal.isEmpty(),"unexpected_backend_binding");
            // Bind all selected source versions and independent seal mapping.
            // The trusted transcript version must change whenever its exact content changes;
            // result revisions remain immutable per backend mapping.
            try{
                contentSnapshot=NativeTimeline.digest(new JSONObject()
                    .put("domain","meetkit-native-history-content-v1")
                    .put("native_seal",header.nativeSeal).put("device_id",header.identity.device)
                    .put("owner_id",header.identity.scope.owner()).put("room_id",header.identity.scope.room())
                    .put("backend_seal",this.backendSeal).put("transcript_version",this.transcriptVersion)
                    .put("transcript",transcript.name()).put("source",source.name()).put("handoff",handoff.name())
                    .put("result",result.name()).put("result_revision",resultRevision).put("reviewed",reviewed));
            }catch(Exception e){throw new IllegalStateException("content_snapshot_unavailable",e);}
            summary(); // enforce existing reviewed model state invariants immediately
        }
        Summary summary(){
            return new Summary(header.identity.scope,new Key(header.meeting,header.revision,header.nativeSeal,resultRevision,contentSnapshot),
                    header.title,header.createdMs,header.audioMs,header.audio,header.photos,Capture.SEALED,
                    transcript,source,handoff,result,reviewed);
        }
        @Override public boolean equals(Object o){return o instanceof Status&&header.equals(((Status)o).header)&&summary().equals(((Status)o).summary())&&backendSeal.equals(((Status)o).backendSeal);}
        @Override public int hashCode(){return Objects.hash(summary(),backendSeal);}
    }
    static final class Content {
        final Status status;final Section section;final List<Line> lines;
        Content(Status status,Section section,List<Line> lines){this.status=Objects.requireNonNull(status);this.section=Objects.requireNonNull(section);this.lines=immutable(lines);}
    }
    interface Index {
        void provision(Identity identity)throws Exception;
        void replace(Identity identity,Header header)throws Exception;
        List<Header> candidates(Identity identity,Cursor after,int limit)throws Exception;
        Header find(Identity identity,String meeting)throws Exception;
    }
    interface Work<T>{T run(AuthoritySnapshot snapshot)throws Exception;}
    /**
     * Trusted composition boundary, not implemented for the current native files.
     * Implementor MUST pin current owner/device/room membership, authoritative
     * canonical metadata/tombstones, and authoritative separate derived and
     * confirmed-return state together for the whole work callback. Fail closed
     * if that cannot be done. The index cannot implement this authority.
     */
    interface Authority {<T>T read(Identity identity,Work<T> work)throws Exception;}
    interface AuthoritySnapshot {
        Identity identity();
        void requireCurrent()throws Exception;
        // One bounded batch read; must not replay selected or unselected raw journal files or use the discovery index.
        Map<String,Header> currentHeaders(List<String> meetings)throws Exception;
        // Independently authoritative matching keyset page, including the lookahead.
        // A candidate-only proof cannot establish completeness of an empty/omitted index.
        List<Header> currentPage(Cursor after,int limit)throws Exception;
        // Independent authoritative state; empty/unknown is NOT "not sent". Backend mapping enforced by source.
        Map<String,Status> currentStatuses(List<Header> headers)throws Exception;
        Content selectedContent(Status exact,Section section,long afterOrdinal,int limit)throws Exception;
    }
    interface CanonicalSelected {Selected read(Identity identity,String meeting,long after,int limit)throws Exception;}
    static final class Selected {
        final Header header;final List<Line> originals;
        Selected(Header header,List<Line> originals){this.header=Objects.requireNonNull(header);this.originals=immutable(originals);}
    }

    private final Identity identity;private final Authority authority;private final Index index;private final CanonicalSelected canonical;
    NativeOwnerHistoryRepository(Identity identity,Authority authority,Index index,CanonicalSelected canonical){
        this.identity=Objects.requireNonNull(identity);this.authority=Objects.requireNonNull(authority);this.index=Objects.requireNonNull(index);this.canonical=Objects.requireNonNull(canonical);
    }
    private <T>T guarded(Work<T> work)throws Exception{
        // Same monitor as the current local canonical file writer. Does not
        // establish cross-store atomicity: Authority must acquire and hold that
        // separate fence or deny. Never call this from the recorder/main thread.
        synchronized(MeetingStore.class){return authority.read(identity,snapshot->{
            check(identity.equals(snapshot.identity()),"authority_scope_mismatch");snapshot.requireCurrent();
            T value=work.run(snapshot);snapshot.requireCurrent();return value;
        });}
    }
    /** Explicit provisioning only from a currently authorized local owner. Not a startup path. */
    void provision(boolean explicitlyConfirmed)throws Exception{
        check(explicitlyConfirmed,"explicit_provision_required");
        guarded(snapshot->{index.provision(identity);return null;});
    }
    /** Explicitly index ONE already-sealed canonical record. No directory walk or fallback. */
    void indexSelected(String meeting,boolean explicitlyConfirmed)throws Exception{
        check(explicitlyConfirmed,"explicit_index_required");id(meeting);
        guarded(snapshot->{
            // Check current owner/room membership for this exact ID BEFORE opening any file.
            Header approved=proof(snapshot,Collections.singletonList(meeting)).get(meeting);
            Selected read=canonical.read(identity,meeting,0,0);
            check(approved.equals(read.header),"canonical_proof_mismatch");
            index.replace(identity,approved);return null;
        });
    }
    private void scope(Scope scope){check(identity.scope.equals(scope),"scope_mismatch");}
    private Map<String,Header> proof(AuthoritySnapshot snapshot,List<String> meetings)throws Exception{
        check(meetings.size()<=PAGE_SIZE+1&&new HashSet<>(meetings).size()==meetings.size(),"invalid_proof_batch");
        Map<String,Header> proofs=snapshot.currentHeaders(immutable(meetings));
        check(proofs!=null&&proofs.keySet().equals(new HashSet<>(meetings)),"canonical_authority_unavailable");
        for(String m:meetings){Header h=proofs.get(m);check(h!=null&&identity.equals(h.identity)&&m.equals(h.meeting),"canonical_proof_scope_mismatch");}
        return proofs;
    }
    private Map<String,Status> statuses(AuthoritySnapshot snapshot,List<Header> headers)throws Exception{
        Map<String,Status> out=snapshot.currentStatuses(immutable(headers));Set<String> keys=new HashSet<>();
        for(Header h:headers)keys.add(h.meeting);
        check(out!=null&&out.keySet().equals(keys),"returned_or_derived_authority_unavailable");
        for(Header h:headers)check(out.get(h.meeting)!=null&&h.equals(out.get(h.meeting).header),"status_proof_mismatch");
        return out;
    }
    public List<Summary> list(Scope scope,Cursor after,int limit)throws Exception{
        scope(scope);check(limit>0&&limit<=PAGE_SIZE+1,"invalid_limit");
        return guarded(snapshot->{
            List<Header> rows=immutable(index.candidates(identity,after,limit));check(rows.size()<=limit,"over_limit");
            Set<String> keys=new HashSet<>();Cursor prior=after;
            for(Header h:rows){check(identity.equals(h.identity)&&(prior==null||compare(h.cursor(),prior)<0)&&keys.add(h.meeting),"index_scope_or_order");prior=h.cursor();}
            // Must match independently authoritative page, including membership,
            // order, lookahead and empty pages. Missing/unindexed rows fail closed.
            List<Header> exact=snapshot.currentPage(after,limit);
            check(exact!=null&&exact.size()<=limit&&rows.equals(exact),"stale_or_incomplete_discovery_index");
            Map<String,Status> states=statuses(snapshot,rows);List<Summary> out=new ArrayList<>();
            for(Header h:rows)out.add(states.get(h.meeting).summary());return out;
        });
    }
    public Snapshot detail(Scope scope,Key exact,Section section,long after,int limit)throws Exception{
        scope(scope);Objects.requireNonNull(exact);Objects.requireNonNull(section);
        check(after>=0&&limit>0&&limit<=TEXT_PAGE_SIZE+1,"invalid_limit");
        return guarded(snapshot->{
            Header indexed=index.find(identity,exact.meeting());check(indexed!=null&&identity.equals(indexed.identity),"stale_or_unavailable");
            Header proof=proof(snapshot,Collections.singletonList(exact.meeting())).get(exact.meeting());
            check(indexed.equals(proof)&&proof.revision==exact.revision()&&proof.nativeSeal.equals(exact.seal()),"stale_or_unavailable");
            Status state=statuses(snapshot,Collections.singletonList(proof)).get(exact.meeting());
            check(state.summary().key().equals(exact),"stale_result");
            // Verify only the selected private canonical journal. No raw media read.
            Selected local=canonical.read(identity,exact.meeting(),after,section==Section.ORIGINAL?limit:0);
            check(proof.equals(local.header),"canonical_proof_mismatch");
            if(section==Section.ORIGINAL)return new Snapshot(state.summary(),local.originals);
            boolean available=section==Section.TRANSCRIPT&&(state.transcript==Transcript.READY||state.transcript==Transcript.PARTIAL)||
                    section==Section.INSIGHTS&&state.result!=Result.NONE;
            if(!available)return new Snapshot(state.summary(),Collections.emptyList());
            Content content=snapshot.selectedContent(state,section,after,limit);
            check(content!=null&&state.equals(content.status)&&section==content.section&&content.lines.size()<=limit,"selected_content_mismatch");
            return new Snapshot(state.summary(),content.lines);
        });
    }

    /**
     * Actual native canonical reader for ONE selected meeting, wired to the
     * existing app-private CanonicalMeetingStore. It cannot prove a whole page.
     * The evidence list is metadata only, without inferred anchors.
     */
    static final class FileSelected implements CanonicalSelected {
        private final CanonicalMeetingStore store;
        FileSelected(CanonicalMeetingStore store){this.store=Objects.requireNonNull(store);}
        public Selected read(Identity identity,String meeting,long after,int limit)throws Exception{
            check(after>=0&&limit>=0&&limit<=TEXT_PAGE_SIZE+1,"invalid_limit");
            return fromSealedView(identity,meeting,store.readView(id(meeting)),after,limit);
        }
        // Reused by the opt-in transactional store: caller supplies a replay-validated sealed journal view.
        static Selected fromSealedView(Identity identity,String meeting,JSONObject view,long after,int limit)throws Exception{
            check(after>=0&&limit>=0&&limit<=TEXT_PAGE_SIZE+1,"invalid_limit");
            check("SEALED".equals(view.getString("status")),"local_capture_not_sealed");
            JSONArray events=view.getJSONArray("events");int revision=view.getInt("revision");
            check(revision==events.length()&&revision>=4&&revision<=NativeTimeline.MAX_EVENTS,"invalid_native_revision");
            JSONObject initial=events.getJSONObject(0);
            check("meeting_created".equals(initial.getString("type"))&&"capture_sealed".equals(events.getJSONObject(revision-1).getString("type")),"invalid_native_seal");
            // CanonicalMeetingStore already replays and verifies tenant/source. Check
            // exact active identity again so wrong configured store cannot leak content.
            check(identity.scope.owner().equals(initial.getString("tenant_id"))&&identity.device.equals(initial.getString("capture_source_id"))&&meeting.equals(initial.getString("meeting_id")),"foreign_canonical_file");
            long audioMs=0;int audio=0,photos=0;List<Line> originals=new ArrayList<>();
            for(int i=0;i<events.length();i++){
                JSONObject event=events.getJSONObject(i); JSONObject p=event.getJSONObject("payload");String type=event.getString("type");
                Kind kind=null;String body=null,ref=null;
                if("segment_closed".equals(type)){JSONObject m=p.getJSONObject("media");audio++;audioMs=Math.addExact(audioMs,m.getLong("duration_ms"));kind=Kind.AUDIO_REFERENCE;body="Saved audio reference";ref=id(m.getString("media_id"));}
                else if("photo_saved".equals(type)){photos++;kind=Kind.PHOTO_REFERENCE;body="Saved photo reference";ref=id(p.getJSONObject("media").getString("media_id"));}
                else if("note_added".equals(type)){kind=Kind.NOTE;body=p.getString("text");ref=id(p.getString("item_id"));}
                else if("bookmark_added".equals(type)){kind=Kind.NOTE;body=p.optString("label","Bookmark");ref=id(p.getString("item_id"));}
                // No guessed absolute timestamp from independent monotonic epochs.
                if(kind!=null&&i+1>after&&originals.size()<limit)originals.add(new Line(i+1,kind,body,-1,-1,false,ref));
            }
            // Domain-separated local seal journal digest, deliberately not backend sealed_manifest digest.
            String nativeSeal=NativeTimeline.digest(new JSONObject().put("domain","meetkit-native-local-sealed-events-v1").put("events",events));
            String title=initial.getJSONObject("payload").getString("title");
            if(title.length()>160){int end=159;if(Character.isHighSurrogate(title.charAt(end-1)))end--;title=title.substring(0,end)+"…";}
            long createdMs=Instant.parse(initial.getString("display_utc")).toEpochMilli();
            Header header=new Header(identity,meeting,revision,nativeSeal,title,createdMs,audioMs,audio,photos);
            return new Selected(header,originals);
        }
    }
}
