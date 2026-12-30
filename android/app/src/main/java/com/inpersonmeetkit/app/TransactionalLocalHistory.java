package com.inpersonmeetkit.app;

import org.json.*;
import java.util.*;
import static com.inpersonmeetkit.app.OwnerMeetingHistory.*;
import static com.inpersonmeetkit.app.NativeOwnerHistoryRepository.*;

/**
 * Opt-in new local-only transactional journal/history authority. Existing AtomicFile
 * recorder is NOT migrated or connected. The same database transaction writes the
 * validated journal and authoritative metadata. No remote/derived/result authority exists.
 */
final class TransactionalLocalHistory implements Repository {
    static final int VERSION=1;
    static final int MAX_SNAPSHOT_BYTES=1024*1024;
    static final String PROFILE="CREATE TABLE local_history_profile(slot INTEGER PRIMARY KEY CHECK(slot=1),owner_id TEXT NOT NULL,room_id TEXT NOT NULL,device_id TEXT NOT NULL,active INTEGER NOT NULL CHECK(active IN (0,1)))";
    static final String META="CREATE TABLE local_capture_metadata(owner_id TEXT NOT NULL,room_id TEXT NOT NULL,device_id TEXT NOT NULL,meeting_id TEXT NOT NULL,revision INTEGER NOT NULL,stage TEXT NOT NULL,local_seal TEXT NOT NULL,journal_sha TEXT NOT NULL,header_sha TEXT NOT NULL,title TEXT NOT NULL,created_ms INTEGER NOT NULL,audio_ms INTEGER NOT NULL,audio_count INTEGER NOT NULL,photo_count INTEGER NOT NULL,visible INTEGER NOT NULL CHECK(visible IN (0,1)),PRIMARY KEY(owner_id,room_id,device_id,meeting_id)) WITHOUT ROWID";
    static final String JOURNAL="CREATE TABLE local_capture_journal(owner_id TEXT NOT NULL,room_id TEXT NOT NULL,device_id TEXT NOT NULL,meeting_id TEXT NOT NULL,revision INTEGER NOT NULL,local_seal TEXT NOT NULL,journal_sha TEXT NOT NULL,header_sha TEXT NOT NULL,snapshot TEXT NOT NULL,PRIMARY KEY(owner_id,room_id,device_id,meeting_id),FOREIGN KEY(owner_id,room_id,device_id,meeting_id) REFERENCES local_capture_metadata(owner_id,room_id,device_id,meeting_id)) WITHOUT ROWID";
    static final String PAGE_INDEX="CREATE INDEX local_capture_visible_page ON local_capture_metadata(owner_id,room_id,device_id,visible,stage,created_ms DESC,meeting_id DESC)";
    static final String PROOF_INDEX="CREATE INDEX local_capture_journal_proof ON local_capture_journal(owner_id,room_id,device_id,meeting_id,revision,local_seal,journal_sha,header_sha)";
    static final String ACTIVE_INDEX="CREATE UNIQUE INDEX local_capture_single_active ON local_capture_metadata(owner_id,room_id,device_id) WHERE stage<>'SEALED' AND visible=1";
    static final String[] SCHEMA={PROFILE,META,JOURNAL,PAGE_INDEX,PROOF_INDEX,ACTIVE_INDEX};
    private static final String PROFILE_READ="SELECT owner_id,room_id,device_id,active FROM local_history_profile WHERE slot=1";
    private static final String PROFILE_INSERT="INSERT INTO local_history_profile VALUES(1,?,?,?,1)";
    private static final String PROFILE_REVOKE="UPDATE local_history_profile SET active=0 WHERE slot=1 AND owner_id=? AND room_id=? AND device_id=? AND active=1";
    private static final String COLS="m.owner_id,m.room_id,m.device_id,m.meeting_id,m.revision,m.stage,m.local_seal,m.journal_sha,m.header_sha,CASE WHEN length(m.title)<=160 THEN m.title ELSE NULL END AS title,m.created_ms,m.audio_ms,m.audio_count,m.photo_count,m.visible,j.revision AS proof_revision,j.local_seal AS proof_seal,j.journal_sha AS proof_sha,j.header_sha AS proof_header";
    private static final String FROM=" FROM local_capture_metadata m LEFT JOIN local_capture_journal j INDEXED BY local_capture_journal_proof ON j.owner_id=m.owner_id AND j.room_id=m.room_id AND j.device_id=m.device_id AND j.meeting_id=m.meeting_id WHERE m.owner_id=? AND m.room_id=? AND m.device_id=?";
    static final String LIST="SELECT "+COLS+FROM+" AND m.visible=1 AND m.stage='SEALED'";
    static final String ORDER=" ORDER BY m.created_ms DESC,m.meeting_id DESC LIMIT ?";
    static final String FIND="SELECT "+COLS+FROM+" AND m.meeting_id=? LIMIT 1";
    static final String SELECT_JOURNAL="SELECT CASE WHEN length(CAST(snapshot AS BLOB))<=1048576 THEN snapshot ELSE NULL END AS snapshot FROM local_capture_journal WHERE owner_id=? AND room_id=? AND device_id=? AND meeting_id=? AND revision=? AND journal_sha=? LIMIT 1";
    private static final String INSERT_META="INSERT INTO local_capture_metadata VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)";
    private static final String INSERT_JOURNAL="INSERT INTO local_capture_journal VALUES(?,?,?,?,?,?,?,?,?)";
    private static final String UPDATE_META="UPDATE local_capture_metadata SET revision=?,stage=?,local_seal=?,journal_sha=?,header_sha=?,title=?,created_ms=?,audio_ms=?,audio_count=?,photo_count=? WHERE owner_id=? AND room_id=? AND device_id=? AND meeting_id=? AND revision=? AND journal_sha=? AND visible=1";
    private static final String UPDATE_JOURNAL="UPDATE local_capture_journal SET revision=?,local_seal=?,journal_sha=?,header_sha=?,snapshot=? WHERE owner_id=? AND room_id=? AND device_id=? AND meeting_id=? AND revision=? AND journal_sha=?";
    private static final String HIDE="UPDATE local_capture_metadata SET visible=0 WHERE owner_id=? AND room_id=? AND device_id=? AND meeting_id=? AND revision=? AND journal_sha=? AND visible=1 AND stage='SEALED'";

    interface Row {String text(String name);long number(String name);}
    interface Tx {List<Row> query(String sql,List<String> args,int max)throws Exception;int write(String sql,List<String> args)throws Exception;}
    interface Work<T>{T run(Tx tx)throws Exception;}
    interface Driver {
        void provision()throws Exception;
        <T>T transaction(boolean write,Work<T> work)throws Exception;
    }
    /** Real owner authentication remains host responsibility; lease must remain held through transaction commit. */
    interface LeaseWork<T>{T run(Lease lease)throws Exception;}
    interface OwnerLease {<T>T withCurrent(Identity requested,LeaseWork<T> work)throws Exception;}
    interface Lease {Identity identity();void requireCurrent()throws Exception;}

    private final Identity identity;private final OwnerLease owner;private final Driver driver;private final NativeTimeline.Clock clock;
    TransactionalLocalHistory(Identity identity,OwnerLease owner,Driver driver,NativeTimeline.Clock clock){
        this.identity=Objects.requireNonNull(identity);this.owner=Objects.requireNonNull(owner);this.driver=Objects.requireNonNull(driver);this.clock=clock;
    }
    private List<String> scope(){return new ArrayList<>(Arrays.asList(identity.scope.owner(),identity.scope.room(),identity.device));}
    private List<String> meeting(String meeting){List<String> a=scope();a.add(id(meeting));return a;}
    private <T>T locked(boolean write,Work<T> work)throws Exception{
        synchronized(MeetingStore.class){return owner.withCurrent(identity,lease->{
            check(identity.equals(lease.identity()),"owner_scope_mismatch");lease.requireCurrent();
            return driver.transaction(write,tx->{profile(tx);T value=work.run(tx);lease.requireCurrent();return value;});
        });}
    }
    private void profile(Tx tx)throws Exception{
        List<Row> rows=tx.query(PROFILE_READ,Collections.emptyList(),1);check(rows.size()==1,"local_profile_unavailable");
        Row r=rows.get(0);check(identity.scope.owner().equals(r.text("owner_id"))&&identity.scope.room().equals(r.text("room_id"))&&identity.device.equals(r.text("device_id"))&&r.number("active")==1,"local_profile_denied");
    }
    /** Explicit owner-confirmed provision. Fixed single owner/device/room per database; no migration. */
    void provision(boolean confirmed)throws Exception{
        check(confirmed,"explicit_provision_required");
        synchronized(MeetingStore.class){owner.withCurrent(identity,lease->{
            check(identity.equals(lease.identity()),"owner_scope_mismatch");lease.requireCurrent();driver.provision();
            return driver.transaction(true,tx->{List<Row> rows=tx.query(PROFILE_READ,Collections.emptyList(),1);
                if(rows.isEmpty()){
                    // Missing membership in a populated DB is corruption, not a new owner.
                    check(tx.query("SELECT meeting_id FROM local_capture_metadata LIMIT 1",Collections.emptyList(),1).isEmpty()
                        &&tx.query("SELECT meeting_id FROM local_capture_journal LIMIT 1",Collections.emptyList(),1).isEmpty(),"missing_profile_with_history");
                    check(tx.write(PROFILE_INSERT,scope())==1,"profile_insert_failed");
                }
                profile(tx);lease.requireCurrent();return null;});
        });}
    }
    void revokeLocalVisibility(boolean confirmed)throws Exception{
        check(confirmed,"explicit_confirmation_required");
        locked(true,tx->{check(tx.write(PROFILE_REVOKE,scope())==1,"profile_revoke_failed");return null;});
    }
    private static final class Staged implements NativeTimeline.Store {
        JSONObject value;
        Staged(JSONObject initial){value=initial;}
        public JSONObject read()throws Exception{return value==null?null:new JSONObject(value.toString());}
        public void replace(JSONObject next)throws Exception{value=new JSONObject(next.toString());}
    }
    private static final class Meta {
        final Identity identity;final String meeting,stage,seal,journalSha,headerSha,title;
        final long revision,createdMs,audioMs;final int audio,photos;final boolean visible;
        Meta(Identity i,String meeting,long revision,String stage,String seal,String journalSha,String title,long createdMs,long audioMs,int audio,int photos,boolean visible)throws Exception{
            this.identity=i;this.meeting=id(meeting);this.revision=revision;this.stage=Objects.requireNonNull(stage);
            check(revision>=3&&revision<=NativeTimeline.MAX_EVENTS,"invalid_revision");this.seal=digest(seal);this.journalSha=digest(journalSha);
            check(!journalSha.isEmpty()&&("SEALED".equals(stage)==!seal.isEmpty()),"invalid_seal_proof");
            check(Arrays.asList("CAPTURE_READY","OPEN_MEDIA","PAUSED","INTERRUPTED","RECOVERY_READY","SEALED").contains(stage),"invalid_stage");
            this.title=title;check(title!=null&&title.length()<=160&&createdMs>=0&&audioMs>=0&&audio>=0&&photos>=0,"invalid_metadata");
            check("SEALED".equals(stage)?!title.trim().isEmpty():title.isEmpty()&&createdMs==0&&audioMs==0&&audio==0&&photos==0,"invalid_stage_metadata");
            this.createdMs=createdMs;this.audioMs=audioMs;this.audio=audio;this.photos=photos;this.visible=visible;
            headerSha=NativeTimeline.digest(new JSONObject().put("domain","meetkit-transactional-local-header-v1")
                .put("owner",i.scope.owner()).put("room",i.scope.room()).put("device",i.device).put("meeting",meeting).put("revision",revision)
                .put("stage",stage).put("seal",seal).put("journal_sha",journalSha).put("title",title).put("created_ms",createdMs)
                .put("audio_ms",audioMs).put("audio",audio).put("photos",photos));
        }
        Header header(){check("SEALED".equals(stage)&&visible,"sealed_history_unavailable");return new Header(identity,meeting,revision,seal,title,createdMs,audioMs,audio,photos);}
        boolean same(Meta m){return identity.equals(m.identity)&&meeting.equals(m.meeting)&&revision==m.revision&&headerSha.equals(m.headerSha)&&journalSha.equals(m.journalSha)&&seal.equals(m.seal);}
    }
    private Meta metadata(Row r)throws Exception{
        Identity actual=new Identity(new Scope(r.text("owner_id"),r.text("room_id")),r.text("device_id"));
        check(identity.equals(actual),"foreign_metadata");long visible=r.number("visible");check(visible==0||visible==1,"invalid_visibility");
        Meta m=new Meta(actual,r.text("meeting_id"),r.number("revision"),r.text("stage"),r.text("local_seal"),r.text("journal_sha"),r.text("title"),r.number("created_ms"),r.number("audio_ms"),Math.toIntExact(r.number("audio_count")),Math.toIntExact(r.number("photo_count")),visible==1);
        check(m.headerSha.equals(r.text("header_sha"))&&m.headerSha.equals(r.text("proof_header"))&&m.revision==r.number("proof_revision")&&m.seal.equals(r.text("proof_seal"))&&m.journalSha.equals(r.text("proof_sha")),"journal_header_mismatch");
        return m;
    }
    private Meta find(Tx tx,String meeting)throws Exception{
        List<Row> rows=tx.query(FIND,meeting(meeting),1);check(rows.size()<=1,"over_limit");
        if(rows.isEmpty())return null;Meta m=metadata(rows.get(0));check(meeting.equals(m.meeting),"meeting_mismatch");return m;
    }
    private static JSONObject view(NativeTimeline timeline)throws Exception{return new JSONObject().put("status",timeline.status()).put("revision",timeline.revision()).put("events",timeline.localEvents());}
    private static void localOnly(JSONArray events)throws Exception{
        check(events.length()>=3&&"sharing_selected".equals(events.getJSONObject(2).getString("type"))&&"local_only".equals(events.getJSONObject(2).getJSONObject("payload").getString("mode")),"not_local_only");
        // This store cannot authorize any external handoff or accept returned content.
        Set<String> allowed=new HashSet<>(Arrays.asList("meeting_created","consent_confirmed","sharing_selected","segment_opened","segment_closed","capture_paused","capture_resumed","photo_requested","photo_saved","photo_canceled","note_added","bookmark_added","interrupted","recovery_accepted","capture_sealed"));
        for(int i=0;i<events.length();i++)check(allowed.contains(events.getJSONObject(i).getString("type")),"unexpected_nonlocal_event");
    }
    private Meta derive(String meeting,NativeTimeline timeline,Staged staged)throws Exception{
        JSONObject v=view(timeline);localOnly(v.getJSONArray("events"));
        check(staged.value.getJSONArray("receipts").length()==0,"external_receipts_not_supported");
        check(NativeTimeline.canonical(staged.value).getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=MAX_SNAPSHOT_BYTES,"snapshot_too_large");
        String digest=NativeTimeline.digest(staged.value);int revision=timeline.revision();String stage=timeline.status();
        if(!"SEALED".equals(stage))return new Meta(identity,meeting,revision,stage,"",digest,"",0,0,0,0,true);
        Header h=FileSelected.fromSealedView(identity,meeting,v,0,0).header;
        return new Meta(identity,meeting,revision,stage,h.nativeSeal,digest,h.title,h.createdMs,h.audioMs,h.audio,h.photos,true);
    }
    private Staged load(Tx tx,Meta meta)throws Exception{
        List<String> a=meeting(meta.meeting);a.add(Long.toString(meta.revision));a.add(meta.journalSha);
        List<Row> rows=tx.query(SELECT_JOURNAL,a,1);check(rows.size()==1,"journal_unavailable");
        String json=rows.get(0).text("snapshot");check(json.getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=MAX_SNAPSHOT_BYTES,"snapshot_too_large");
        JSONObject raw=new JSONObject(json);check(meta.journalSha.equals(NativeTimeline.digest(raw)),"journal_digest_mismatch");
        return new Staged(raw);
    }
    private List<String> metaValues(Meta m){
        return new ArrayList<>(Arrays.asList(Long.toString(m.revision),m.stage,m.seal,m.journalSha,m.headerSha,m.title,Long.toString(m.createdMs),Long.toString(m.audioMs),Integer.toString(m.audio),Integer.toString(m.photos)));
    }
    private List<String> journalValues(Meta m,Staged staged)throws Exception{
        return new ArrayList<>(Arrays.asList(Long.toString(m.revision),m.seal,m.journalSha,m.headerSha,NativeTimeline.canonical(staged.value)));
    }
    private void persist(Tx tx,Meta before,Meta after,Staged staged)throws Exception{
        List<String> meta,journal;
        if(before==null){meta=meeting(after.meeting);meta.addAll(metaValues(after));journal=meeting(after.meeting);journal.addAll(journalValues(after,staged));
            check(tx.write(INSERT_META,meta)==1,"metadata_insert_failed");check(tx.write(INSERT_JOURNAL,journal)==1,"journal_insert_failed");
        }else{
            meta=metaValues(after);meta.addAll(meeting(before.meeting));meta.add(Long.toString(before.revision));meta.add(before.journalSha);
            journal=journalValues(after,staged);journal.addAll(meeting(before.meeting));journal.add(Long.toString(before.revision));journal.add(before.journalSha);
            check(tx.write(UPDATE_META,meta)==1,"metadata_update_conflict");check(tx.write(UPDATE_JOURNAL,journal)==1,"journal_update_conflict");
        }
        check(after.same(find(tx,after.meeting)),"transaction_readback_failed");
        Staged verified=load(tx,after);check(NativeTimeline.canonical(verified.value).equals(NativeTimeline.canonical(staged.value)),"transaction_journal_readback_failed");
    }
    /** Staged transaction for explicit local capture creation; does not start a recorder. */
    long createLocal(String meeting,String title,boolean consent,boolean foreground)throws Exception{
        id(meeting);check(consent&&foreground,"explicit_confirmation_required");
        return locked(true,tx->{check(find(tx,meeting)==null,"meeting_already_exists");
            Staged staged=new Staged(null);NativeTimeline t=new NativeTimeline(staged,clock,identity.scope.owner(),meeting,identity.device);
            t.create(title);t.consent(true);t.selectLocal();Meta next=derive(meeting,t,staged);persist(tx,null,next,staged);return next.revision;});
    }
    private interface Mutation{void apply(NativeTimeline timeline)throws Exception;}
    private long change(String meeting,long expected,Mutation mutation)throws Exception{
        return locked(true,tx->{Meta before=find(tx,id(meeting));check(before!=null&&before.visible&&!"SEALED".equals(before.stage)&&before.revision==expected,"revision_or_state_conflict");
            Staged staged=load(tx,before);NativeTimeline t=new NativeTimeline(staged,clock,identity.scope.owner(),meeting,identity.device);
            check(before.same(derive(meeting,t,staged)),"journal_metadata_mismatch");
            mutation.apply(t);Meta next=derive(meeting,t,staged);check(next.revision==expected+1,"unexpected_revision");persist(tx,before,next,staged);return next.revision;});
    }
    long openSegment(String m,long r,String segment,String media)throws Exception{return change(m,r,t->t.openSegment(segment,media));}
    long closeSegment(String m,long r,String segment,JSONObject validated,long releasedAt,boolean micReleased)throws Exception{return change(m,r,t->t.closeSegment(segment,validated,releasedAt,micReleased));}
    long pause(String m,long r,long releasedAt,boolean micReleased)throws Exception{return change(m,r,t->t.pause(releasedAt,micReleased));}
    long resume(String m,long r,boolean foreground)throws Exception{return change(m,r,t->t.resume(foreground));}
    long note(String m,long r,String item,String text)throws Exception{return change(m,r,t->t.note(item,text));}
    long requestPhoto(String m,long r,String photo,String media)throws Exception{return change(m,r,t->t.openPhoto(photo,media));}
    long savePhoto(String m,long r,String photo,JSONObject validated,long start,long end)throws Exception{return change(m,r,t->t.savePhoto(photo,validated,start,end));}
    long cancelEmptyPhoto(String m,long r,String photo,boolean knownEmpty)throws Exception{return change(m,r,t->t.cancelPhoto(photo,knownEmpty));}
    long interrupt(String m,long r,String reason,boolean stopped)throws Exception{return change(m,r,t->t.interrupt(reason,stopped));}
    long recover(String m,long r,Collection<String> discarded,boolean confirmed)throws Exception{return change(m,r,t->t.recover(discarded,confirmed));}
    long seal(String m,long r,boolean stopped)throws Exception{return change(m,r,t->t.seal(stopped));}

    private Summary summary(Meta m){
        // Factual only in THIS closed local-only namespace: no transfer, transcript
        // adapter or remote return method exists. Do not apply to the legacy store.
        return new Status(m.header(),Transcript.NOT_AVAILABLE,TranscriptSource.NONE,Return.NOT_REQUESTED,Result.NONE,0,false,"","").summary();
    }
    public List<Summary> list(Scope scope,Cursor after,int limit)throws Exception{
        check(identity.scope.equals(scope)&&limit>0&&limit<=PAGE_SIZE+1,"invalid_scope_or_limit");
        return locked(false,tx->{String sql=LIST;List<String> a=scope();
            if(after!=null){sql+=" AND (m.created_ms,m.meeting_id)<(?,?)";a.add(Long.toString(after.createdMs()));a.add(after.meeting());}
            a.add(Integer.toString(limit));List<Row> rows=tx.query(sql+ORDER,a,limit);List<Summary> result=new ArrayList<>();
            for(Row row:rows)result.add(summary(metadata(row)));return result;});
    }
    public Snapshot detail(Scope scope,Key exact,Section section,long after,int limit)throws Exception{
        check(identity.scope.equals(scope)&&after>=0&&limit>0&&limit<=TEXT_PAGE_SIZE+1,"invalid_scope_or_limit");
        return locked(false,tx->{Meta m=find(tx,exact.meeting());check(m!=null&&m.visible&&"SEALED".equals(m.stage),"meeting_unavailable");
            Summary s=summary(m);check(s.key().equals(exact),"stale_selection");
            if(section!=Section.ORIGINAL)return new Snapshot(s,Collections.emptyList()); // explicitly local-only store, not unknown return state
            Staged staged=load(tx,m);NativeTimeline t=new NativeTimeline(staged,null,identity.scope.owner(),m.meeting,identity.device);
            check(m.same(derive(m.meeting,t,staged)),"journal_metadata_mismatch");
            Selected local=FileSelected.fromSealedView(identity,m.meeting,view(t),after,limit);
            check(m.header().equals(local.header),"sealed_header_mismatch");return new Snapshot(s,local.originals);});
    }
    /** Explicit exact-version local hide only; no physical erase, export or media modification. */
    void hideSealed(Key exact,boolean confirmed)throws Exception{
        check(confirmed,"explicit_confirmation_required");
        locked(true,tx->{Meta m=find(tx,exact.meeting());check(m!=null&&summary(m).key().equals(exact),"stale_selection");
            List<String> a=meeting(m.meeting);a.add(Long.toString(m.revision));a.add(m.journalSha);check(tx.write(HIDE,a)==1,"visibility_conflict");return null;});
    }
}
