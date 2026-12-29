package com.inpersonmeetkit.app;

import java.util.*;
import static com.inpersonmeetkit.app.OwnerMeetingHistory.*;

/**
 * Bounded read-only SQL adapter for a trusted, current owner-scoped projection.
 * Disabled: no SQLite store is opened by the app, no schema is created, no authority is established here.
 * The injected transaction must provide a single consistent read snapshot, and must enforce owner visibility.
 */
final class OwnerMeetingHistoryProjection implements Repository {
    interface Row { String text(String name); long number(String name); }
    interface ReadScope { List<Row> query(String sql,List<String> bind) throws Exception; }
    interface Work<T> { T read(ReadScope snapshot)throws Exception; }
    interface Source { <T> T read(Scope ownerAndRoom,Work<T> work)throws Exception; }
    private static final String COLS="owner_id,room_id,meeting_id,journal_revision,sealed_digest,result_revision,content_snapshot,CASE WHEN length(title)<=160 THEN title ELSE NULL END AS title,created_ms,duration_ms,audio_count,photo_count,capture_state,transcript_state,transcript_source,return_state,result_kind,owner_reviewed";
    static final String LIST="SELECT "+COLS+" FROM owner_meeting_summary WHERE owner_id=? AND room_id=? AND deleted=0";
    static final String ORDER=" ORDER BY created_ms DESC,meeting_id DESC LIMIT ?";
    static final String DETAIL="SELECT "+COLS+" FROM owner_meeting_summary WHERE owner_id=? AND room_id=? AND meeting_id=? AND deleted=0 AND journal_revision=? AND sealed_digest=? AND result_revision=? AND content_snapshot=? LIMIT 1";
    static final String LINES="SELECT ordinal,kind,CASE WHEN length(body)<=4000 THEN body ELSE NULL END AS body,start_ms,end_ms,uncertain,CASE WHEN length(evidence)<=2048 THEN evidence ELSE NULL END AS evidence FROM owner_meeting_lines WHERE owner_id=? AND room_id=? AND meeting_id=? AND journal_revision=? AND sealed_digest=? AND result_revision=? AND content_snapshot=? AND section=? AND ordinal>? ORDER BY ordinal ASC LIMIT ?";
    private final Source source;
    OwnerMeetingHistoryProjection(Source source){this.source=Objects.requireNonNull(source);}
    private static List<String> scope(Scope s){return Arrays.asList(s.owner(),s.room());}
    private static List<String> key(Scope s,Key k){return Arrays.asList(s.owner(),s.room(),k.meeting(),Long.toString(k.revision()),k.seal(),Long.toString(k.resultRevision()),k.contentSnapshot());}
    private static Summary summary(Row r){
        long reviewed=r.number("owner_reviewed");check(reviewed==0||reviewed==1,"invalid_flag");
        return new Summary(new Scope(r.text("owner_id"),r.text("room_id")),new Key(r.text("meeting_id"),r.number("journal_revision"),r.text("sealed_digest"),r.number("result_revision"),r.text("content_snapshot")),
            r.text("title"),r.number("created_ms"),r.number("duration_ms"),Math.toIntExact(r.number("audio_count")),Math.toIntExact(r.number("photo_count")),
            Capture.valueOf(r.text("capture_state")),Transcript.valueOf(r.text("transcript_state")),TranscriptSource.valueOf(r.text("transcript_source")),Return.valueOf(r.text("return_state")),Result.valueOf(r.text("result_kind")),reviewed==1);
    }
    public List<Summary> list(Scope s,Cursor after,int limit)throws Exception {
        check(limit>0&&limit<=PAGE_SIZE+1,"invalid_limit");
        return source.read(s,db->{
            String query=LIST;List<String> args=new ArrayList<>(scope(s));
            if(after!=null){query+=" AND (created_ms,meeting_id)<(?,?)";args.add(Long.toString(after.createdMs()));args.add(after.meeting());}
            args.add(Integer.toString(limit));
            List<Row> rows=db.query(query+ORDER,args);check(rows.size()<=limit,"over_limit");List<Summary> out=new ArrayList<>();
            for(Row r:rows)out.add(summary(r));return out;
        });
    }
    public Snapshot detail(Scope s,Key exact,Section section,long after,int limit)throws Exception{
        check(limit>0&&limit<=TEXT_PAGE_SIZE+1&&after>=0,"invalid_limit");
        return source.read(s,db->{
            List<String> args=key(s,exact);List<Row> rows=db.query(DETAIL,args);
            check(rows.size()==1,"stale_or_unavailable"); Summary summary=summary(rows.get(0));
            check(summary.scope().equals(s)&&summary.key().equals(exact),"stale_or_out_of_scope");
            boolean eligible=section==Section.ORIGINAL||
                section==Section.TRANSCRIPT&&(summary.transcript()==Transcript.READY||summary.transcript()==Transcript.PARTIAL)||
                section==Section.INSIGHTS&&summary.result()!=Result.NONE;
            if(!eligible)return new Snapshot(summary,Collections.emptyList());
            // No original media bytes or other sections are joined. The source supplies only confirmed results.
            List<String> lineArgs=new ArrayList<>(args);lineArgs.add(section.name());lineArgs.add(Long.toString(after));lineArgs.add(Integer.toString(limit));
            List<Row> records=db.query(LINES,lineArgs);check(records.size()<=limit,"over_limit");List<Line> lines=new ArrayList<>();
            for(Row r:records){long uncertain=r.number("uncertain");check(uncertain==0||uncertain==1,"invalid_flag");lines.add(new Line(r.number("ordinal"),Kind.valueOf(r.text("kind")),r.text("body"),r.number("start_ms"),r.number("end_ms"),uncertain==1,Objects.requireNonNull(r.text("evidence"))));}
            return new Snapshot(summary,lines);
        });
    }
}
