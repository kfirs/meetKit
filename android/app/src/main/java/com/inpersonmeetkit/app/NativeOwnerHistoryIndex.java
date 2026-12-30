package com.inpersonmeetkit.app;

import java.util.*;
import static com.inpersonmeetkit.app.OwnerMeetingHistory.*;
import static com.inpersonmeetkit.app.NativeOwnerHistoryRepository.*;

/** Metadata-only discovery index. No transcript, result, agent state, media or authorization is persisted here. */
final class NativeOwnerHistoryIndex implements Index {
    static final int VERSION=1;
    static final String TABLE="CREATE TABLE native_owner_history_discovery (owner_id TEXT NOT NULL, room_id TEXT NOT NULL, device_id TEXT NOT NULL, meeting_id TEXT NOT NULL, revision INTEGER NOT NULL, native_seal TEXT NOT NULL, title TEXT NOT NULL, created_ms INTEGER NOT NULL, audio_ms INTEGER NOT NULL, audio_count INTEGER NOT NULL, photo_count INTEGER NOT NULL, PRIMARY KEY(owner_id,room_id,device_id,meeting_id)) WITHOUT ROWID";
    static final String PAGE_INDEX="CREATE INDEX native_owner_history_page ON native_owner_history_discovery(owner_id,room_id,device_id,created_ms DESC,meeting_id DESC)";
    static final String UPSERT="INSERT OR REPLACE INTO native_owner_history_discovery VALUES(?,?,?,?,?,?,?,?,?,?,?)";
    static final String COLS="owner_id,room_id,device_id,meeting_id,revision,native_seal,CASE WHEN length(title)<=160 THEN title ELSE NULL END AS title,created_ms,audio_ms,audio_count,photo_count";
    static final String FILTER="SELECT "+COLS+" FROM native_owner_history_discovery WHERE owner_id=? AND room_id=? AND device_id=?";
    static final String ORDER=" ORDER BY created_ms DESC,meeting_id DESC LIMIT ?";
    interface Row {String text(String key);long number(String key);}
    interface Driver {
        void provision()throws Exception;
        void write(String sql,List<String> args)throws Exception;
        List<Row> query(String sql,List<String> args)throws Exception;
    }
    private final Driver driver;
    NativeOwnerHistoryIndex(Driver driver){this.driver=Objects.requireNonNull(driver);}
    public void provision(Identity identity)throws Exception{Objects.requireNonNull(identity);driver.provision();}
    private static List<String> bind(Identity i){return new ArrayList<>(Arrays.asList(i.scope.owner(),i.scope.room(),i.device));}
    private static Header map(Row row){
        Identity identity=new Identity(new Scope(row.text("owner_id"),row.text("room_id")),row.text("device_id"));
        return new Header(identity,row.text("meeting_id"),row.number("revision"),row.text("native_seal"),row.text("title"),
                row.number("created_ms"),row.number("audio_ms"),Math.toIntExact(row.number("audio_count")),Math.toIntExact(row.number("photo_count")));
    }
    public void replace(Identity identity,Header h)throws Exception{
        check(identity.equals(h.identity),"index_scope_mismatch");List<String> a=bind(identity);
        a.add(h.meeting);a.add(Long.toString(h.revision));a.add(h.nativeSeal);a.add(h.title);a.add(Long.toString(h.createdMs));
        a.add(Long.toString(h.audioMs));a.add(Integer.toString(h.audio));a.add(Integer.toString(h.photos));
        driver.write(UPSERT,a);
    }
    public List<Header> candidates(Identity identity,Cursor after,int limit)throws Exception{
        check(limit>0&&limit<=PAGE_SIZE+1,"invalid_limit");
        String sql=FILTER;List<String> a=bind(identity);
        if(after!=null){sql+=" AND (created_ms,meeting_id)<(?,?)";a.add(Long.toString(after.createdMs()));a.add(after.meeting());}
        a.add(Integer.toString(limit));List<Row> rows=driver.query(sql+ORDER,a);check(rows.size()<=limit,"over_limit");
        List<Header> result=new ArrayList<>();for(Row r:rows){Header h=map(r);check(identity.equals(h.identity),"index_scope_mismatch");result.add(h);}return result;
    }
    public Header find(Identity identity,String meeting)throws Exception{
        List<String> a=bind(identity);a.add(id(meeting));List<Row> rows=driver.query(FILTER+" AND meeting_id=? LIMIT 1",a);
        check(rows.size()<=1,"over_limit");if(rows.isEmpty())return null;
        Header h=map(rows.get(0));check(identity.equals(h.identity)&&meeting.equals(h.meeting),"index_scope_mismatch");return h;
    }
}
