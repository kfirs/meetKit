package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import static com.inpersonmeetkit.app.OwnerMeetingHistory.*;

/** Runs the real projection queries against a persisted synthetic SQLite DB, no Android or network. */
public final class OwnerMeetingHistoryTest {
    static int checks;
    static void ok(boolean test){if(!test)throw new AssertionError("check "+checks);checks++;}
    static void rejected(Throwing r)throws Exception{try{r.run();throw new AssertionError("expected rejection");}catch(IllegalArgumentException expected){checks++;}}
    interface Throwing {void run()throws Exception;}
    static String id(int type,int value){return String.format(Locale.ROOT,"%d0000000-0000-0000-0000-%012d",type,value);}
    static class Bridge implements OwnerMeetingHistoryProjection.Source{
        Path script,db;int queryCount; final List<String> queries=new ArrayList<>();final List<Scope> scopes=new ArrayList<>();
        Bridge(Path script,Path db){this.script=script;this.db=db;}
        void action(String action)throws Exception{Process p=new ProcessBuilder("python3",script.toString(),action,db.toString()).inheritIO().start();ok(p.waitFor()==0);}
        public <T>T read(Scope s,OwnerMeetingHistoryProjection.Work<T> work)throws Exception{
            scopes.add(s);Process p=new ProcessBuilder("python3",script.toString(),"read",db.toString()).redirectError(ProcessBuilder.Redirect.INHERIT).start();
            try(BufferedWriter writer=new BufferedWriter(new OutputStreamWriter(p.getOutputStream(),StandardCharsets.UTF_8));BufferedReader reader=new BufferedReader(new InputStreamReader(p.getInputStream(),StandardCharsets.UTF_8))){
                T answer=work.read((sql,args)->{
                    queries.add(sql);queryCount++;
                    writer.write(new JSONObject().put("sql",sql).put("args",new JSONArray(args)).toString());writer.newLine();writer.flush();
                    JSONArray arr=new JSONArray(reader.readLine());List<OwnerMeetingHistoryProjection.Row> rows=new ArrayList<>();
                    for(int i=0;i<arr.length();i++){JSONObject row=arr.getJSONObject(i);rows.add(new OwnerMeetingHistoryProjection.Row(){public String text(String name){return row.getString(name);}public long number(String name){return row.getLong(name);}});}
                    return rows;
                });
                writer.close();ok(p.waitFor()==0);return answer;
            }finally{if(p.isAlive())p.destroyForcibly();}
        }
    }
    public static void main(String[] args)throws Exception{
        Bridge b=new Bridge(Paths.get(args[0]),Paths.get(args[1]));b.action("init");
        OwnerMeetingHistoryProjection repo=new OwnerMeetingHistoryProjection(b);
        Scope s=new Scope(id(1,1),id(2,1));
        OwnerMeetingHistory m=new OwnerMeetingHistory(s,repo);
        Page first=m.list(null);ok(first.meetings().size()==20&&first.next()!=null);ok(b.queryCount==1&&!b.queries.get(0).contains("body")&&!b.queries.get(0).contains("owner_meeting_lines"));
        Summary newest=first.meetings().get(0);ok(newest.key().meeting().equals(id(3,401))&&newest.transcriptSource()==TranscriptSource.ON_DEVICE);
        Set<String> ids=new HashSet<>();Page page=first;int pages=0;
        while(true){pages++;for(Summary x:page.meetings()){ok(x.scope().equals(s)&&ids.add(x.key().meeting()));}if(page.next()==null)break;page=m.list(page.next());}
        ok(ids.size()==401&&pages==21&&b.queryCount==21);
        int listReads=b.queryCount;
        Detail capture=m.detail(newest.key(),Section.ORIGINAL,null);ok(capture.lines().size()==2&&capture.lines().get(0).kind()==Kind.NOTE);
        ok(b.queryCount==listReads+2);
        Detail transcript=m.detail(newest.key(),Section.TRANSCRIPT,null);ok(transcript.lines().size()==20&&transcript.next().ordinal()==20&&transcript.lines().get(1).uncertain());
        Detail next=m.detail(newest.key(),Section.TRANSCRIPT,transcript.next());ok(next.lines().size()==20&&next.lines().get(0).ordinal()==21&&next.next().ordinal()==40);
        Detail last=m.detail(newest.key(),Section.TRANSCRIPT,next.next());ok(last.lines().size()==15&&last.next()==null&&last.lines().get(14).ordinal()==55);
        Detail insights=m.detail(newest.key(),Section.INSIGHTS,null);ok(insights.lines().size()==3&&insights.lines().get(0).kind()==Kind.ACTION_DRAFT);ok(insights.lines().stream().noneMatch(x->x.body().contains("UNCONFIRMED")));
        Summary unsealed=first.meetings().get(1);ok(unsealed.capture()==Capture.LOCAL_UNSEALED);
        int before=b.queryCount;ok(m.detail(unsealed.key(),Section.INSIGHTS,null).lines().isEmpty());ok(b.queryCount==before+1); // actual planted rows ignored
        before=b.queryCount;ok(m.detail(unsealed.key(),Section.TRANSCRIPT,null).lines().isEmpty());ok(b.queryCount==before+1);
        OwnerMeetingHistory differentRoom=new OwnerMeetingHistory(new Scope(id(1,1),id(2,2)),repo);ok(differentRoom.list(null).meetings().size()==8);rejected(()->differentRoom.detail(newest.key(),Section.ORIGINAL,null));
        OwnerMeetingHistory differentOwner=new OwnerMeetingHistory(new Scope(id(1,2),id(2,1)),repo);ok(differentOwner.list(null).meetings().size()==8);rejected(()->differentOwner.detail(newest.key(),Section.INSIGHTS,null));
        // Same meeting IDs across scopes are different records, never shared content.
        Summary roomOverlap=differentRoom.list(null).meetings().get(0),ownerOverlap=differentOwner.list(null).meetings().get(0);
        ok(differentRoom.detail(roomOverlap.key(),Section.ORIGINAL,null).lines().get(0).body().startsWith("Synthetic 1/2/"));
        ok(differentOwner.detail(ownerOverlap.key(),Section.ORIGINAL,null).lines().get(0).body().startsWith("Synthetic 2/1/"));
        b.action("transcript_advance");
        Summary fresh=m.list(null).meetings().get(0);
        ok(fresh.key().revision()==newest.key().revision()&&fresh.key().resultRevision()==newest.key().resultRevision()&&!fresh.key().equals(newest.key()));
        rejected(()->m.detail(newest.key(),Section.TRANSCRIPT,transcript.next()));
        rejected(()->m.detail(fresh.key(),Section.TRANSCRIPT,transcript.next()));
        rejected(()->m.detail(fresh.key(),Section.TRANSCRIPT,new DetailCursor(new Scope(id(1,1),id(2,2)),fresh.key(),Section.TRANSCRIPT,20)));
        ok(m.detail(fresh.key(),Section.TRANSCRIPT,null).lines().get(0).body().equals("New exact transcript"));
        rejected(()->m.detail(new Key(newest.key().meeting(),6,newest.key().seal(),2,newest.key().contentSnapshot()),Section.ORIGINAL,null));
        rejected(()->m.detail(new Key(newest.key().meeting(),5,newest.key().seal(),3,newest.key().contentSnapshot()),Section.INSIGHTS,null));
        b.action("advance");rejected(()->m.detail(newest.key(),Section.INSIGHTS,null));b.action("tombstone");rejected(()->m.detail(newest.key(),Section.ORIGINAL,null));ok(!m.list(null).meetings().get(0).key().meeting().equals(newest.key().meeting()));
        // Transport may later fail while a confirmed partial receipt remains valid and visible.
        b.action("partial_failure");
        Summary prior=m.list(null).meetings().stream().filter(x->x.key().meeting().equals(id(3,399))).findFirst().orElseThrow();
        ok(prior.returned()==Return.FAILED&&prior.result()==Result.PARTIAL);
        ok(agentStatus(prior).equals("Handoff failed · Partial return receipt confirmed"));
        ok(m.detail(prior.key(),Section.INSIGHTS,null).lines().size()==3);
        ok(agentStatus(newest).equals("Insights returned · Complete return receipt confirmed"));
        ok(agentStatus(unsealed).equals("Not sent to agent · No confirmed return"));
        // Reconstruct a reviewing handoff with the same previously confirmed result.
        Summary reviewing=new Summary(prior.scope(),prior.key(),prior.title(),prior.createdMs(),prior.durationMs(),prior.audio(),prior.photos(),prior.capture(),prior.transcript(),prior.transcriptSource(),Return.REVIEWING,Result.PARTIAL,false);
        ok(agentStatus(reviewing).equals("Agent reviewing · Partial return receipt confirmed"));
        b.action("contradictory");
        rejected(()->m.list(null));rejected(()->m.detail(prior.key(),Section.INSIGHTS,null));
        rejected(()->new Summary(prior.scope(),prior.key(),prior.title(),prior.createdMs(),prior.durationMs(),prior.audio(),prior.photos(),prior.capture(),prior.transcript(),prior.transcriptSource(),Return.NOT_REQUESTED,Result.COMPLETE,true));
        // Explicit malicious/mis-scoped return adapter is rejected by presentation boundary too.
        Repository wrong=new Repository(){public List<Summary> list(Scope scope,Cursor c,int limit){return Collections.singletonList(roomOverlap);}public Snapshot detail(Scope scope,Key k,Section section,long after,int limit){return new Snapshot(roomOverlap,Collections.emptyList());}};
        OwnerMeetingHistory denied=new OwnerMeetingHistory(s,wrong);rejected(()->denied.list(null));rejected(()->denied.detail(roomOverlap.key(),Section.ORIGINAL,null));
        rejected(()->repo.list(s,null,100));rejected(()->new DetailCursor(unsealed.scope(),unsealed.key(),Section.ORIGINAL,-1));
        System.out.println("OwnerMeetingHistory: "+checks+" checks passed (real persisted SQLite, exact SQL, three scopes, 401 metadata rows, selected-only bounded content).");
    }
}
