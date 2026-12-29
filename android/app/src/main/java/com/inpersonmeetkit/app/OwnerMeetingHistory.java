package com.inpersonmeetkit.app;

import java.util.*;

/**
 * Disabled presentation read model. Scope is supplied by the trusted local owner boundary,
 * never by an agent or the view. This class does not grant access or accept returned results.
 */
final class OwnerMeetingHistory {
    static final int PAGE_SIZE=20, TEXT_PAGE_SIZE=20, MAX_TEXT=4000;
    static final long MAX_REV=1_000_000_000L;
    enum Capture { LOCAL_UNSEALED, SEALED, RECOVERY_REQUIRED }
    enum Transcript { NOT_AVAILABLE, PARTIAL, READY, FAILED }
    enum TranscriptSource { NONE, ON_DEVICE, AGENT }
    enum Return { NOT_REQUESTED, REQUESTED, ACCEPTED, REVIEWING, PARTIAL, COMPLETE, FAILED }
    enum Result { NONE, PARTIAL, COMPLETE }
    enum Section { ORIGINAL, TRANSCRIPT, INSIGHTS }
    enum Kind { TRANSCRIPT, NOTE, PHOTO_REFERENCE, AUDIO_REFERENCE, DECISION, ACTION_DRAFT, QUESTION, OBSERVATION }

    static final class Scope {
        private final String owner;
        private final String room;
        Scope(String owner, String room){
            owner=id(owner); room=id(room);
            this.owner=owner;
            this.room=room;
        }
        String owner(){return owner;}
        String room(){return room;}
        @Override public boolean equals(Object other){
            if(this==other)return true;if(!(other instanceof Scope))return false;Scope v=(Scope)other;
            return Objects.equals(owner,v.owner)&&Objects.equals(room,v.room);
        }
        @Override public int hashCode(){return Objects.hash(owner,room);}
    }
    static final class Key {
        private final String meeting;
        private final long revision;
        private final String seal;
        private final long resultRevision;
        private final String contentSnapshot;
        Key(String meeting, long revision, String seal, long resultRevision,String contentSnapshot){
            meeting=id(meeting); check(revision>0&&revision<=MAX_REV,"invalid_revision");
            seal=digest(seal); check(resultRevision>=0&&resultRevision<=128,"invalid_result_revision");
            this.meeting=meeting;
            this.revision=revision;
            this.seal=seal;
            this.resultRevision=resultRevision;
            this.contentSnapshot=digest(contentSnapshot);check(!this.contentSnapshot.isEmpty(),"missing_content_snapshot");
        }
        String meeting(){return meeting;}
        long revision(){return revision;}
        String seal(){return seal;}
        long resultRevision(){return resultRevision;}
        String contentSnapshot(){return contentSnapshot;}
        @Override public boolean equals(Object other){
            if(this==other)return true;if(!(other instanceof Key))return false;Key v=(Key)other;
            return Objects.equals(meeting,v.meeting)&&revision==v.revision&&Objects.equals(seal,v.seal)&&resultRevision==v.resultRevision&&contentSnapshot.equals(v.contentSnapshot);
        }
        @Override public int hashCode(){return Objects.hash(meeting,revision,seal,resultRevision,contentSnapshot);}
    }
    static final class Cursor {
        private final long createdMs;
        private final String meeting;
        Cursor(long createdMs, String meeting){
            check(createdMs>=0,"invalid_time"); meeting=id(meeting);
            this.createdMs=createdMs;
            this.meeting=meeting;
        }
        long createdMs(){return createdMs;}
        String meeting(){return meeting;}
        @Override public boolean equals(Object other){
            if(this==other)return true;if(!(other instanceof Cursor))return false;Cursor v=(Cursor)other;
            return createdMs==v.createdMs&&Objects.equals(meeting,v.meeting);
        }
        @Override public int hashCode(){return Objects.hash(createdMs,meeting);}
    }
    static final class Summary {
        private final Scope scope;
        private final Key key;
        private final String title;
        private final long createdMs;
        private final long durationMs;
        private final int audio;
        private final int photos;
        private final Capture capture;
        private final Transcript transcript;
        private final TranscriptSource transcriptSource;
        private final Return returned;
        private final Result result;
        private final boolean ownerReviewed;
        Summary(Scope scope, Key key, String title, long createdMs, long durationMs, int audio, int photos, Capture capture, Transcript transcript, TranscriptSource transcriptSource, Return returned, Result result, boolean ownerReviewed){
            Objects.requireNonNull(scope);Objects.requireNonNull(key);
            title=text(title,160); check(createdMs>=0&&durationMs>=0&&audio>=0&&photos>=0,"invalid_metadata");
            Objects.requireNonNull(capture);Objects.requireNonNull(transcript);Objects.requireNonNull(transcriptSource);Objects.requireNonNull(returned);
            check(transcript!=Transcript.NOT_AVAILABLE||transcriptSource==TranscriptSource.NONE,"unexpected_transcript_source");
            check((transcript!=Transcript.READY&&transcript!=Transcript.PARTIAL)||transcriptSource!=TranscriptSource.NONE,"missing_transcript_source");Objects.requireNonNull(result);
            check((capture==Capture.SEALED)==!key.seal().isEmpty(),"seal_status_mismatch");
            boolean hasReturn=result!=Result.NONE;
            check(hasReturn==(key.resultRevision()>0),"result_status_mismatch");
            check(!hasReturn||capture==Capture.SEALED,"result_without_seal");
            check(returned!=Return.NOT_REQUESTED||!hasReturn,"unexpected_confirmed_result_without_handoff");
            check(returned!=Return.PARTIAL||hasReturn,"missing_partial_result");
            check(returned!=Return.COMPLETE||result==Result.COMPLETE,"missing_complete_result");
            check(!ownerReviewed||result==Result.COMPLETE,"review_not_complete");
            this.scope=scope;
            this.key=key;
            this.title=title;
            this.createdMs=createdMs;
            this.durationMs=durationMs;
            this.audio=audio;
            this.photos=photos;
            this.capture=capture;
            this.transcript=transcript;
            this.transcriptSource=transcriptSource;
            this.returned=returned;
            this.result=result;
            this.ownerReviewed=ownerReviewed;
        }
        Scope scope(){return scope;}
        Key key(){return key;}
        String title(){return title;}
        long createdMs(){return createdMs;}
        long durationMs(){return durationMs;}
        int audio(){return audio;}
        int photos(){return photos;}
        Capture capture(){return capture;}
        Transcript transcript(){return transcript;}
        TranscriptSource transcriptSource(){return transcriptSource;}
        Return returned(){return returned;}
        Result result(){return result;}
        boolean ownerReviewed(){return ownerReviewed;}
        @Override public boolean equals(Object other){
            if(this==other)return true;if(!(other instanceof Summary))return false;Summary v=(Summary)other;
            return Objects.equals(scope,v.scope)&&Objects.equals(key,v.key)&&Objects.equals(title,v.title)&&createdMs==v.createdMs&&durationMs==v.durationMs&&audio==v.audio&&photos==v.photos&&Objects.equals(capture,v.capture)&&Objects.equals(transcript,v.transcript)&&Objects.equals(transcriptSource,v.transcriptSource)&&Objects.equals(returned,v.returned)&&Objects.equals(result,v.result)&&ownerReviewed==v.ownerReviewed;
        }
        @Override public int hashCode(){return Objects.hash(scope,key,title,createdMs,durationMs,audio,photos,capture,transcript,transcriptSource,returned,result,ownerReviewed);}
        Cursor cursor(){return new Cursor(createdMs,key.meeting());}
    }
    /** No guessed speaker labels. Source, exact anchors and uncertainty remain explicit. */
    static final class Line {
        private final long ordinal;
        private final Kind kind;
        private final String body;
        private final long startMs;
        private final long endMs;
        private final boolean uncertain;
        private final String evidence;
        Line(long ordinal, Kind kind, String body, long startMs, long endMs, boolean uncertain, String evidence){
            check(ordinal>0&&ordinal<=MAX_REV,"invalid_line_ordinal"); Objects.requireNonNull(kind);
            body=text(body,MAX_TEXT); check((startMs==-1&&endMs==-1)||(startMs>=0&&endMs>=startMs),"invalid_time");
            evidence=evidence==null?"":evidence;
            check(evidence.length()<=2048,"invalid_evidence");
            this.ordinal=ordinal;
            this.kind=kind;
            this.body=body;
            this.startMs=startMs;
            this.endMs=endMs;
            this.uncertain=uncertain;
            this.evidence=evidence;
        }
        long ordinal(){return ordinal;}
        Kind kind(){return kind;}
        String body(){return body;}
        long startMs(){return startMs;}
        long endMs(){return endMs;}
        boolean uncertain(){return uncertain;}
        String evidence(){return evidence;}
        @Override public boolean equals(Object other){
            if(this==other)return true;if(!(other instanceof Line))return false;Line v=(Line)other;
            return ordinal==v.ordinal&&Objects.equals(kind,v.kind)&&Objects.equals(body,v.body)&&startMs==v.startMs&&endMs==v.endMs&&uncertain==v.uncertain&&Objects.equals(evidence,v.evidence);
        }
        @Override public int hashCode(){return Objects.hash(ordinal,kind,body,startMs,endMs,uncertain,evidence);}
    }
    static final class Page {
        private final List<Summary> meetings;
        private final Cursor next;
        Page(List<Summary> meetings, Cursor next){
            meetings=immutable(meetings);
            this.meetings=meetings;
            this.next=next;
        }
        List<Summary> meetings(){return meetings;}
        Cursor next(){return next;}
        @Override public boolean equals(Object other){
            if(this==other)return true;if(!(other instanceof Page))return false;Page v=(Page)other;
            return Objects.equals(meetings,v.meetings)&&Objects.equals(next,v.next);
        }
        @Override public int hashCode(){return Objects.hash(meetings,next);}
    }
    /** Continuation bound to exact immutable selected content and section. */
    static final class DetailCursor {
        private final Scope scope;private final Key key;private final Section section;private final long ordinal;
        DetailCursor(Scope scope,Key key,Section section,long ordinal){
            this.scope=Objects.requireNonNull(scope);this.key=Objects.requireNonNull(key);this.section=Objects.requireNonNull(section);
            check(ordinal>0&&ordinal<=MAX_REV,"invalid_line_cursor");this.ordinal=ordinal;
        }
        Scope scope(){return scope;} Key key(){return key;} Section section(){return section;} long ordinal(){return ordinal;}
        @Override public boolean equals(Object other){return other instanceof DetailCursor&&scope.equals(((DetailCursor)other).scope)&&key.equals(((DetailCursor)other).key)&&section==((DetailCursor)other).section&&ordinal==((DetailCursor)other).ordinal;}
        @Override public int hashCode(){return Objects.hash(scope,key,section,ordinal);}
    }
    static final class Detail {
        private final Summary summary;
        private final Section section;
        private final List<Line> lines;
        private final DetailCursor next;
        Detail(Summary summary, Section section, List<Line> lines, Long next){
            Objects.requireNonNull(summary);Objects.requireNonNull(section); lines=immutable(lines);
            this.summary=summary;
            this.section=section;
            this.lines=lines;
            this.next=next==null?null:new DetailCursor(summary.scope(),summary.key(),section,next);
        }
        Summary summary(){return summary;}
        Section section(){return section;}
        List<Line> lines(){return lines;}
        DetailCursor next(){return next;}
        @Override public boolean equals(Object other){
            if(this==other)return true;if(!(other instanceof Detail))return false;Detail v=(Detail)other;
            return Objects.equals(summary,v.summary)&&Objects.equals(section,v.section)&&Objects.equals(lines,v.lines)&&Objects.equals(next,v.next);
        }
        @Override public int hashCode(){return Objects.hash(summary,section,lines,next);}
    }
    static final class Snapshot {
        private final Summary summary;
        private final List<Line> lines;
        Snapshot(Summary summary, List<Line> lines){
            Objects.requireNonNull(summary);lines=immutable(lines);
            this.summary=summary;
            this.lines=lines;
        }
        Summary summary(){return summary;}
        List<Line> lines(){return lines;}
        @Override public boolean equals(Object other){
            if(this==other)return true;if(!(other instanceof Snapshot))return false;Snapshot v=(Snapshot)other;
            return Objects.equals(summary,v.summary)&&Objects.equals(lines,v.lines);
        }
        @Override public int hashCode(){return Objects.hash(summary,lines);}
    }
    interface Repository {
        // All operations must be executed by trusted current-owner repository reads.
        // Return limit+1 for lookahead; never read transcript/insight/media in list().
        List<Summary> list(Scope scope, Cursor after, int limit) throws Exception;
        // Resolve current exact key and selected section in one consistent owner/room snapshot.
        Snapshot detail(Scope scope, Key exact, Section section, long afterOrdinal, int limit) throws Exception;
    }
    private final Scope scope; private final Repository repository;
    OwnerMeetingHistory(Scope scope,Repository repository) {
        this.scope=Objects.requireNonNull(scope);this.repository=Objects.requireNonNull(repository);
    }
    Page list(Cursor after)throws Exception {
        List<Summary> rows=immutable(repository.list(scope,after,PAGE_SIZE+1));
        check(rows.size()<=PAGE_SIZE+1,"over_limit");
        Cursor last=after;
        Set<String> seen=new HashSet<>();
        for(Summary row:rows) {
            check(scope.equals(row.scope()),"scope_mismatch");check(seen.add(row.key().meeting()),"duplicate_meeting");
            check(last==null||compare(row.cursor(),last)<0,"unstable_pagination");
            last=row.cursor();
        }
        boolean more=rows.size()>PAGE_SIZE;
        List<Summary> page=rows.subList(0,Math.min(rows.size(),PAGE_SIZE));
        return new Page(page,more?page.get(page.size()-1).cursor():null);
    }
    Detail detail(Key exact, Section section, DetailCursor cursor)throws Exception {
        Objects.requireNonNull(exact); Objects.requireNonNull(section);
        check(cursor==null||(scope.equals(cursor.scope())&&exact.equals(cursor.key())&&section==cursor.section()),"stale_or_mismatched_line_cursor");
        long after=cursor==null?0:cursor.ordinal();
        Snapshot snap=Objects.requireNonNull(repository.detail(scope,exact,section,after,TEXT_PAGE_SIZE+1));
        Summary row=snap.summary(); check(scope.equals(row.scope())&&exact.equals(row.key()),"stale_or_out_of_scope");
        List<Line> lines=snap.lines(); check(lines.size()<=TEXT_PAGE_SIZE+1,"over_limit");
        boolean available=section==Section.ORIGINAL||
            section==Section.TRANSCRIPT&&(row.transcript()==Transcript.READY||row.transcript()==Transcript.PARTIAL)||
            section==Section.INSIGHTS&&row.result()!=Result.NONE;
        check(available||lines.isEmpty(),"ineligible_content");
        long last=after;
        for(Line line:lines){
            check(line.ordinal()>last,"unstable_line_order"); last=line.ordinal();
            check(allowed(section,line.kind()),"wrong_source");
            check(line.endMs()<=row.durationMs(),"out_of_range_time");
            if(section==Section.INSIGHTS)check(!line.evidence().trim().isEmpty(),"missing_evidence_reference");
        }
        boolean more=lines.size()>TEXT_PAGE_SIZE;
        List<Line> page=lines.subList(0,Math.min(lines.size(),TEXT_PAGE_SIZE));
        return new Detail(row,section,page,more?page.get(page.size()-1).ordinal():null);
    }
    // Shared by both history cards and the detail view; transport state and receipt are independent.
    static String agentStatus(Summary row){
        return handoffLabel(row.returned())+" · "+receiptLabel(row.result());
    }
    private static String handoffLabel(Return r){
        switch(r){
            case REQUESTED:return "Handoff requested";
            case ACCEPTED:return "Agent accepted";
            case REVIEWING:return "Agent reviewing";
            case PARTIAL:return "Partial insights returned";
            case COMPLETE:return "Insights returned";
            case FAILED:return "Handoff failed";
            default:return "Not sent to agent";
        }
    }
    private static String receiptLabel(Result result){
        switch(result){
            case PARTIAL:return "Partial return receipt confirmed";
            case COMPLETE:return "Complete return receipt confirmed";
            default:return "No confirmed return";
        }
    }
    private static boolean allowed(Section s,Kind k){
        switch(s){case ORIGINAL:return k==Kind.NOTE||k==Kind.PHOTO_REFERENCE||k==Kind.AUDIO_REFERENCE;
            case TRANSCRIPT:return k==Kind.TRANSCRIPT;
            case INSIGHTS:return k==Kind.DECISION||k==Kind.ACTION_DRAFT||k==Kind.QUESTION||k==Kind.OBSERVATION;
            default:return false;}
    }
    static int compare(Cursor a,Cursor b){
        int c=Long.compare(a.createdMs(),b.createdMs());return c!=0?c:a.meeting().compareTo(b.meeting());
    }
    static <T> List<T> immutable(List<T> values){return Collections.unmodifiableList(new ArrayList<>(values));}
    static String id(String s){check(s!=null&&s.matches("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")&&!s.equals("00000000-0000-0000-0000-000000000000"),"invalid_id");return s;}
    static String digest(String s){check(s!=null&&(s.isEmpty()||s.matches("[0-9a-f]{64}")),"invalid_digest");return s;}
    static String text(String s,int n){check(s!=null&&!s.trim().isEmpty()&&s.length()<=n,"invalid_text");return s;}
    static void check(boolean ok,String code){if(!ok)throw new IllegalArgumentException(code);}
}
