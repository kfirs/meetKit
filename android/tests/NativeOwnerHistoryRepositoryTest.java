package com.inpersonmeetkit.app;

import android.content.Context;
import org.json.*;
import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.*;
import static com.inpersonmeetkit.app.OwnerMeetingHistory.*;
import static com.inpersonmeetkit.app.NativeOwnerHistoryRepository.*;

final class NativeOwnerHistoryRepositoryTest {
    static int checks;
    static void ok(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    interface Test{void run()throws Exception;}
    static void denied(Test t)throws Exception{try{t.run();throw new AssertionError("unexpected acceptance");}catch(IllegalArgumentException|IllegalStateException|IOException|JSONException expected){checks++;}}
    static String u(int n){return String.format(Locale.ROOT,"00000000-0000-0000-0000-%012d",n);}
    static final class Driver implements NativeOwnerHistoryIndex.Driver{
        final Path script,db;int queries,writes;
        Driver(Path s,Path d){script=s;db=d;}
        JSONArray call(JSONObject request)throws Exception{
            Process p=new ProcessBuilder("python3",script.toString(),db.toString()).redirectError(ProcessBuilder.Redirect.INHERIT).start();
            try{p.getOutputStream().write(request.toString().getBytes(StandardCharsets.UTF_8));p.getOutputStream().close();
                String output=new String(p.getInputStream().readAllBytes(),StandardCharsets.UTF_8);if(p.waitFor()!=0)throw new IOException("sqlite failed");return new JSONArray(output);
            }finally{if(p.isAlive())p.destroyForcibly();}
        }
        public void provision()throws Exception{call(new JSONObject().put("mode","provision").put("table",NativeOwnerHistoryIndex.TABLE).put("index",NativeOwnerHistoryIndex.PAGE_INDEX));}
        public void write(String sql,List<String> args)throws Exception{writes++;call(new JSONObject().put("mode","write").put("sql",sql).put("args",new JSONArray(args)));}
        public List<NativeOwnerHistoryIndex.Row> query(String sql,List<String> args)throws Exception{
            queries++;JSONArray res=call(new JSONObject().put("mode","query").put("sql",sql).put("args",new JSONArray(args)));List<NativeOwnerHistoryIndex.Row> rows=new ArrayList<>();
            for(int i=0;i<res.length();i++){JSONObject row=res.getJSONObject(i);rows.add(new NativeOwnerHistoryIndex.Row(){public String text(String k){return row.getString(k);}public long number(String k){return row.getLong(k);}});}return rows;
        }
    }
    static final class Clock implements NativeTimeline.Clock {
        long now=100;public long elapsedMs(){return now;}public Instant utc(){return Instant.parse("2026-12-29T10:00:00Z");}public String epoch(){return u(900);}
    }
    /** Explicit test authority. Never used by app; independent of discovery rows. */
    static final class Gate implements Authority,AuthoritySnapshot {
        final Identity identity; final Map<String,Header> headers=new HashMap<>();final Map<String,Status> states=new HashMap<>();
        boolean available=true, statusesAvailable=true, invalidateAtEnd, wrongContent;int currentCalls,headerCalls,pageCalls,statusCalls,contentCalls;Section requested;
        Gate(Identity i){identity=i;}
        public <T>T read(Identity i,Work<T> w)throws Exception{
            check(Thread.holdsLock(MeetingStore.class),"missing_local_writer_fence");check(identity.equals(i)&&available,"owner_denied");currentCalls=0;return w.run(this);
        }
        public Identity identity(){return identity;}
        public void requireCurrent(){currentCalls++;check(available&&(!invalidateAtEnd||currentCalls<2),"owner_invalidated");}
        public Map<String,Header> currentHeaders(List<String> ids){headerCalls++;check(ids.size()<=21,"unbounded_proof");Map<String,Header> out=new HashMap<>();for(String id:ids)if(headers.containsKey(id))out.put(id,headers.get(id));return out;}
        public List<Header> currentPage(Cursor after,int limit){
            pageCalls++;check(limit<=21,"unbounded_authoritative_page");List<Header> out=new ArrayList<>();
            for(Header h:headers.values())if(after==null||compare(h.cursor(),after)<0)out.add(h);
            out.sort((a,b)->compare(b.cursor(),a.cursor()));return out.subList(0,Math.min(out.size(),limit));
        }
        public Map<String,Status> currentStatuses(List<Header> hs){statusCalls++;Map<String,Status> out=new HashMap<>();if(statusesAvailable)for(Header h:hs)if(states.containsKey(h.meeting))out.put(h.meeting,states.get(h.meeting));return out;}
        public Content selectedContent(Status exact,Section s,long after,int limit){
            contentCalls++;requested=s;List<Line> lines=new ArrayList<>();
            for(long n=after+1;n<=25&&lines.size()<limit;n++)lines.add(new Line(n,s==Section.TRANSCRIPT?Kind.TRANSCRIPT:Kind.ACTION_DRAFT,"Synthetic derived or returned content",-1,-1,true,"synthetic-ref"));
            return new Content(exact,wrongContent?Section.TRANSCRIPT:s,lines);
        }
        void put(Header h){headers.put(h.meeting,h);states.put(h.meeting,new Status(h,Transcript.NOT_AVAILABLE,TranscriptSource.NONE,Return.NOT_REQUESTED,Result.NONE,0,false,"",""));}
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("native-history-test-");
        try{
            Context context=new Context(root.toFile());Clock clock=new Clock();Identity i=new Identity(new Scope(u(1),u(2)),u(3));
            CanonicalMeetingStore store=new CanonicalMeetingStore(context,clock,i.scope.owner(),i.device);store.initializeNewStore(true);
            store.createLocal(u(10),"Real persisted fictional meeting",true,true);clock.now=200;store.note(u(10),3,u(11),"Original owner note");store.seal(u(10),4,true);
            FileSelected real=new FileSelected(store);
            Header original=real.read(i,u(10),0,0).header;
            ok(original.revision==5&&original.nativeSeal.matches("[a-f0-9]{64}")&&original.createdMs==Instant.parse("2026-12-29T10:00:00Z").toEpochMilli());
            Driver driver=new Driver(Paths.get(args[0]),root.resolve("test-index.sqlite"));NativeOwnerHistoryIndex index=new NativeOwnerHistoryIndex(driver);
            Gate gate=new Gate(i);gate.put(original);int[] selections={0};
            CanonicalSelected counted=(identity,meeting,after,limit)->{selections[0]++;return real.read(identity,meeting,after,limit);};
            NativeOwnerHistoryRepository repo=new NativeOwnerHistoryRepository(i,gate,index,counted);OwnerMeetingHistory model=new OwnerMeetingHistory(i.scope,repo);
            denied(()->repo.provision(false));ok(!Files.exists(driver.db));denied(()->repo.indexSelected(u(10),false));ok(selections[0]==0);
            gate.available=false;denied(()->repo.provision(true));ok(!Files.exists(driver.db));gate.available=true;
            repo.provision(true);ok(Files.isRegularFile(driver.db));
            // Omitted indexed row cannot falsely display an empty owner history.
            denied(()->model.list(null));ok(selections[0]==0);
            // A genuinely empty authoritative page may display empty.
            gate.headers.remove(u(10));ok(model.list(null).meetings().isEmpty()&&selections[0]==0);gate.headers.put(u(10),original);
            denied(()->repo.indexSelected(u(999),true));ok(selections[0]==0);
            repo.indexSelected(u(10),true);ok(selections[0]==1&&driver.writes==1);
            Summary summary=model.list(null).meetings().get(0);ok(summary.key().seal().equals(original.nativeSeal)&&selections[0]==1);
            Detail selected=model.detail(summary.key(),Section.ORIGINAL,null);ok(selections[0]==2&&selected.lines().size()==1&&selected.lines().get(0).body().equals("Original owner note"));
            ok(selected.lines().get(0).startMs()==-1&&gate.contentCalls==0);
            // Separate current statuses fail closed, not "not sent" fallback.
            gate.statusesAvailable=false;denied(()->model.list(null));denied(()->model.detail(summary.key(),Section.ORIGINAL,null));ok(selections[0]==2);gate.statusesAvailable=true;
            String transcriptV1=String.join("",Collections.nCopies(64,"d")),transcriptV2=String.join("",Collections.nCopies(64,"e"));
            String backendV1=String.join("",Collections.nCopies(64,"b")),backendV2=String.join("",Collections.nCopies(64,"f"));
            gate.states.put(u(10),new Status(original,Transcript.READY,TranscriptSource.ON_DEVICE,Return.NOT_REQUESTED,Result.NONE,0,false,"",transcriptV1));
            Summary oldTranscript=model.list(null).meetings().get(0);
            Detail oldPage=model.detail(oldTranscript.key(),Section.TRANSCRIPT,null);
            ok(oldPage.next()!=null&&oldPage.next().ordinal()==20&&oldTranscript.key().resultRevision()==0);
            gate.states.put(u(10),new Status(original,Transcript.READY,TranscriptSource.ON_DEVICE,Return.NOT_REQUESTED,Result.NONE,0,false,"",transcriptV2));
            Summary newTranscript=model.list(null).meetings().get(0);int oldReads=selections[0],oldContent=gate.contentCalls;
            ok(oldTranscript.key().revision()==newTranscript.key().revision()&&oldTranscript.key().resultRevision()==newTranscript.key().resultRevision()&&!oldTranscript.key().equals(newTranscript.key()));
            denied(()->model.detail(oldTranscript.key(),Section.TRANSCRIPT,oldPage.next()));
            denied(()->model.detail(newTranscript.key(),Section.TRANSCRIPT,oldPage.next()));
            denied(()->model.detail(newTranscript.key(),Section.ORIGINAL,oldPage.next()));
            ok(selections[0]==oldReads&&gate.contentCalls==oldContent);
            Detail freshTranscript=model.detail(newTranscript.key(),Section.TRANSCRIPT,null);
            ok(model.detail(newTranscript.key(),Section.TRANSCRIPT,freshTranscript.next()).lines().size()==5);
            int beforePartial=selections[0];
            gate.states.put(u(10),new Status(original,Transcript.READY,TranscriptSource.ON_DEVICE,Return.FAILED,Result.PARTIAL,2,false,backendV1,transcriptV1));
            denied(()->model.detail(summary.key(),Section.INSIGHTS,null));ok(selections[0]==beforePartial);
            Summary partial=model.list(null).meetings().get(0);ok(selections[0]==beforePartial&&partial.result()==Result.PARTIAL);
            ok(model.detail(partial.key(),Section.INSIGHTS,null).lines().get(0).kind()==Kind.ACTION_DRAFT&&gate.requested==Section.INSIGHTS&&selections[0]==beforePartial+1);
            ok(model.detail(partial.key(),Section.TRANSCRIPT,null).lines().get(0).kind()==Kind.TRANSCRIPT&&gate.requested==Section.TRANSCRIPT&&selections[0]==beforePartial+2);
            Detail oldInsights=model.detail(partial.key(),Section.INSIGHTS,null);
            ok(oldInsights.next()!=null);
            gate.states.put(u(10),new Status(original,Transcript.READY,TranscriptSource.ON_DEVICE,Return.FAILED,Result.PARTIAL,2,false,backendV2,transcriptV1));
            Summary remapped=model.list(null).meetings().get(0);
            ok(remapped.key().revision()==partial.key().revision()&&remapped.key().resultRevision()==partial.key().resultRevision()&&!remapped.key().equals(partial.key()));
            denied(()->model.detail(partial.key(),Section.INSIGHTS,oldInsights.next()));
            denied(()->model.detail(remapped.key(),Section.INSIGHTS,oldInsights.next()));
            ok(model.detail(remapped.key(),Section.INSIGHTS,null).lines().size()==20);
            gate.wrongContent=true;denied(()->model.detail(remapped.key(),Section.INSIGHTS,null));gate.wrongContent=false;
            denied(()->new Status(original,Transcript.READY,TranscriptSource.AGENT,Return.COMPLETE,Result.COMPLETE,2,false,original.nativeSeal,String.join("",Collections.nCopies(64,"d"))));
            denied(()->new Status(original,Transcript.READY,TranscriptSource.AGENT,Return.NOT_REQUESTED,Result.NONE,0,false,String.join("",Collections.nCopies(64,"b")),String.join("",Collections.nCopies(64,"d"))));
            gate.invalidateAtEnd=true;denied(()->model.list(null));gate.invalidateAtEnd=false;
            // Tamper with the actual canonical selected journal at the SAME revision.
            Path file=root.resolve("canonical-meetings-v1").resolve(u(10)+".json");
            byte[] back=Files.readAllBytes(file);JSONObject altered=new JSONObject(new String(back,StandardCharsets.UTF_8));
            altered.getJSONArray("events").getJSONObject(3).getJSONObject("payload").put("text","changed owner note");
            Files.write(file,NativeTimeline.canonical(altered).getBytes(StandardCharsets.UTF_8));
            denied(()->model.detail(remapped.key(),Section.ORIGINAL,null));Files.write(file,back);
            // A bounded header source is mandatory. No local file sweep on failure.
            gate.headers.remove(u(10));int before=selections[0];denied(()->model.list(null));ok(selections[0]==before);
            gate.headers.put(u(10),original);
            // Same meeting ID in a different room/device never joins scope.
            Identity wrongRoom=new Identity(new Scope(u(1),u(8)),u(3));
            Header roomHeader=new Header(wrongRoom,original.meeting,original.revision,original.nativeSeal,original.title,original.createdMs,original.audioMs,original.audio,original.photos);
            index.replace(wrongRoom,roomHeader);ok(index.candidates(wrongRoom,null,21).size()==1&&index.candidates(i,null,21).size()==1);
            Identity differentDevice=new Identity(i.scope,u(4));
            Header deviceHeader=new Header(differentDevice,original.meeting,original.revision,original.nativeSeal,original.title,original.createdMs,original.audioMs,original.audio,original.photos);
            index.replace(differentDevice,deviceHeader);ok(index.candidates(differentDevice,null,21).size()==1&&index.candidates(i,null,21).size()==1);
            denied(()->real.read(differentDevice,u(10),0,1));
            // Large persisted metadata fixtures are independent of private canonical files.
            for(int j=20;j<65;j++){
                Header h=new Header(i,u(j),4,String.join("",Collections.nCopies(64,"c")),"Synthetic index fixture",original.createdMs+j,0,0,0);
                gate.put(h);index.replace(i,h);
            }
            int queries=driver.queries;int pcalls=gate.pageCalls,hcalls=gate.headerCalls,scalls=gate.statusCalls;before=selections[0];
            Set<String> seen=new HashSet<>();Page page=model.list(null);while(true){for(Summary r:page.meetings())ok(seen.add(r.key().meeting()));if(page.next()==null)break;page=model.list(page.next());}
            ok(seen.size()==46&&driver.queries-queries==3&&gate.pageCalls-pcalls==3&&gate.headerCalls-hcalls==0&&gate.statusCalls-scalls==3&&selections[0]==before);
            // Persisted discovery remains after re-opening driver, without providing entitlement.
            NativeOwnerHistoryIndex reopenedIndex=new NativeOwnerHistoryIndex(new Driver(Paths.get(args[0]),driver.db));
            Gate noAuthority=new Gate(i);noAuthority.available=false;
            OwnerMeetingHistory unavailable=new OwnerMeetingHistory(i.scope,new NativeOwnerHistoryRepository(i,noAuthority,reopenedIndex,counted));
            denied(()->unavailable.list(null));ok(selections[0]==before);
            OwnerMeetingHistory reopened=new OwnerMeetingHistory(i.scope,new NativeOwnerHistoryRepository(i,gate,reopenedIndex,counted));ok(reopened.list(null).meetings().size()==20);
            // Corrupt candidate metadata cannot sneak into an authoritative page.
            Header good=gate.headers.get(u(64));index.replace(i,new Header(i,good.meeting,good.revision,good.nativeSeal,"tampered title",good.createdMs,0,0,0));
            denied(()->reopened.list(null));ok(selections[0]==before);
            System.out.println("NativeOwnerHistoryRepository: "+checks+" checks passed (persisted canonical + SQLite, bounded proof batches, no page file reads, separate result gate, stale/tamper denial).");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.delete(p);}catch(IOException ignored){}});}}
    }
}
