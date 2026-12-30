package com.inpersonmeetkit.app;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import static com.inpersonmeetkit.app.OwnerMeetingHistory.*;
import static com.inpersonmeetkit.app.NativeOwnerHistoryRepository.Identity;
import static com.inpersonmeetkit.app.TransactionalLocalHistory.*;

final class TransactionalLocalHistoryTest{
    static int checks;
    static void ok(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    interface Test{void run()throws Exception;}
    static void denied(Test t)throws Exception{try{t.run();throw new AssertionError("unexpected acceptance");}catch(IllegalArgumentException|IllegalStateException|IOException|JSONException expected){checks++;}}
    static String u(int n){return String.format(Locale.ROOT,"00000000-0000-0000-0000-%012d",n);}
    static final class Gate implements OwnerLease,Lease{
        final Identity i;boolean allowed=true,failAtEnd;int currentChecks;
        Gate(Identity i){this.i=i;}
        public <T>T withCurrent(Identity requested,LeaseWork<T> work)throws Exception{check(i.equals(requested)&&allowed,"owner_denied");currentChecks=0;return work.run(this);}
        public Identity identity(){return i;}
        public void requireCurrent(){currentChecks++;check(allowed&&(!failAtEnd||currentChecks<2),"owner_invalidated");}
    }
    static final class Clock implements NativeTimeline.Clock{
        long time=100;public long elapsedMs(){return time;}public String epoch(){return u(999);}public Instant utc(){return Instant.parse("2026-12-29T10:30:00Z");}
    }
    static final class SQLite implements Driver{
        final Path script,db;int journalReads,pageReads,writes;boolean failJournal;
        SQLite(Path script,Path db){this.script=script;this.db=db;}
        Process start(String mode)throws IOException{return new ProcessBuilder("python3",script.toString(),db.toString(),mode).redirectError(ProcessBuilder.Redirect.INHERIT).start();}
        void one(String mode,JSONObject request)throws Exception{
            Process p=start(mode);try{p.getOutputStream().write((request.toString()+"\n").getBytes(StandardCharsets.UTF_8));p.getOutputStream().close();p.getInputStream().readAllBytes();if(p.waitFor()!=0)throw new IOException("bridge_failed");}finally{if(p.isAlive())p.destroyForcibly();}
        }
        public void provision()throws Exception{one("provision",new JSONObject().put("schema",new JSONArray(SCHEMA)));}
        void tamper(String sql,String...args)throws Exception{one("tamper",new JSONObject().put("sql",sql).put("args",new JSONArray(Arrays.asList(args))));}
        public <T>T transaction(boolean write,Work<T> work)throws Exception{
            if(!Files.isRegularFile(db))throw new IOException("not_provisioned");Process p=start(write?"write":"read");
            try(BufferedWriter w=new BufferedWriter(new OutputStreamWriter(p.getOutputStream(),StandardCharsets.UTF_8));BufferedReader r=new BufferedReader(new InputStreamReader(p.getInputStream(),StandardCharsets.UTF_8))){
                class Bridge{JSONObject send(JSONObject q)throws Exception{w.write(q.toString());w.newLine();w.flush();String line=r.readLine();if(line==null)throw new IOException("bridge_closed");JSONObject reply=new JSONObject(line);if(!reply.getBoolean("ok"))throw new IOException("sqlite_statement_failed");return reply;}} Bridge bridge=new Bridge();
                try{
                    T result=work.run(new Tx(){
                        public List<Row> query(String sql,List<String> args,int max)throws Exception{
                            if(sql.equals(SELECT_JOURNAL))journalReads++;if(sql.startsWith(LIST))pageReads++;
                            JSONArray data=bridge.send(new JSONObject().put("mode","query").put("sql",sql).put("args",new JSONArray(args))).getJSONArray("rows");
                            check(data.length()<=max,"over_limit");List<Row> out=new ArrayList<>();
                            for(int j=0;j<data.length();j++){JSONObject row=data.getJSONObject(j);out.add(new Row(){public String text(String name){return row.getString(name);}public long number(String name){return row.getLong(name);}});}return out;
                        }
                        public int write(String sql,List<String> args)throws Exception{
                            if(!write)throw new IOException("read_only");writes++;
                            if(failJournal&&(sql.startsWith("INSERT INTO local_capture_journal")||sql.startsWith("UPDATE local_capture_journal"))){failJournal=false;throw new IOException("simulated_journal_write_failure");}
                            return bridge.send(new JSONObject().put("mode","write").put("sql",sql).put("args",new JSONArray(args))).getInt("count");
                        }
                    });
                    bridge.send(new JSONObject().put("mode","commit"));return result;
                }catch(Exception e){try{bridge.send(new JSONObject().put("mode","rollback"));}catch(Exception ignored){}throw e;}
            }finally{p.getOutputStream().close();if(!p.waitFor(3,java.util.concurrent.TimeUnit.SECONDS))p.destroyForcibly();}
        }
    }
    static JSONObject media(String id,boolean audio)throws Exception{
        JSONObject p=new JSONObject().put("media_id",id).put("mime",audio?"audio/mp4":"image/jpeg").put("size_bytes",3).put("sha256",String.join("",Collections.nCopies(64,"a"))).put("validated",true);
        if(audio)p.put("duration_ms",80);return p;
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("transactional-history-");try{
            Identity i=new Identity(new Scope(u(1),u(2)),u(3));Gate gate=new Gate(i);Clock clock=new Clock();SQLite sqlite=new SQLite(Paths.get(args[0]),root.resolve("fixture.sqlite"));
            TransactionalLocalHistory storage=new TransactionalLocalHistory(i,gate,sqlite,clock);OwnerMeetingHistory model=new OwnerMeetingHistory(i.scope,storage);
            denied(()->storage.provision(false));denied(()->model.list(null));ok(!Files.exists(sqlite.db));
            gate.allowed=false;denied(()->storage.provision(true));ok(!Files.exists(sqlite.db));gate.allowed=true;
            storage.provision(true);storage.provision(true);ok(Files.isRegularFile(sqlite.db)&&model.list(null).meetings().isEmpty());
            denied(()->storage.createLocal(u(9),"no consent",false,true));denied(()->storage.createLocal(u(9),"no foreground",true,false));
            sqlite.failJournal=true;denied(()->storage.createLocal(u(9),"rolled back initial metadata",true,true));ok(model.list(null).meetings().isEmpty());
            ok(storage.createLocal(u(9),"Fictional canonical meeting",true,true)==3);
            denied(()->storage.createLocal(u(30),"another active",true,true));ok(storage.openSegment(u(9),3,u(10),u(11))==4);
            denied(()->storage.openSegment(u(9),3,u(12),u(13)));
            clock.time=300;denied(()->storage.closeSegment(u(9),4,u(10),media(u(11),true),300,false));ok(storage.closeSegment(u(9),4,u(10),media(u(11),true),300,true)==5);
            clock.time=310;ok(storage.requestPhoto(u(9),5,u(20),u(21))==6);denied(()->storage.seal(u(9),6,true));
            clock.time=320;ok(storage.pause(u(9),6,320,true)==7);denied(()->storage.resume(u(9),7,true));clock.time=330;ok(storage.savePhoto(u(9),7,u(20),media(u(21),false),310,330)==8);
            sqlite.failJournal=true;denied(()->storage.note(u(9),8,u(22),"failed atomic note"));ok(storage.note(u(9),8,u(22),"Original owner note")==9);
            denied(()->storage.seal(u(9),9,false));gate.failAtEnd=true;denied(()->storage.seal(u(9),9,true));gate.failAtEnd=false;ok(storage.seal(u(9),9,true)==10);denied(()->storage.note(u(9),10,u(23),"late note"));
            int reads=sqlite.journalReads;Page first=model.list(null);ok(first.meetings().size()==1&&sqlite.journalReads==reads);
            Summary item=first.meetings().get(0);ok(item.capture()==Capture.SEALED&&item.durationMs()==80&&item.audio()==1&&item.photos()==1&&item.returned()==Return.NOT_REQUESTED&&item.transcript()==Transcript.NOT_AVAILABLE);
            Detail evidence=model.detail(item.key(),Section.ORIGINAL,null);ok(sqlite.journalReads==reads+1&&evidence.lines().size()==3);
            ok(evidence.lines().stream().anyMatch(x->x.body().equals("Original owner note"))&&evidence.lines().stream().noneMatch(x->x.body().contains("failed atomic")));
            ok(model.detail(item.key(),Section.TRANSCRIPT,null).lines().isEmpty()&&model.detail(item.key(),Section.INSIGHTS,null).lines().isEmpty()&&sqlite.journalReads==reads+1);
            sqlite.tamper("UPDATE local_capture_journal SET snapshot=replace(snapshot,'Original owner note','Changed owner note') WHERE meeting_id=?",u(9));denied(()->model.detail(item.key(),Section.ORIGINAL,null));
            sqlite.tamper("UPDATE local_capture_journal SET snapshot=replace(snapshot,'Changed owner note','Original owner note') WHERE meeting_id=?",u(9));ok(model.detail(item.key(),Section.ORIGINAL,null).lines().size()==3);
            sqlite.tamper("UPDATE local_capture_metadata SET title='Corrupt metadata' WHERE meeting_id=?",u(9));denied(()->model.list(null));
            sqlite.tamper("UPDATE local_capture_metadata SET title='Fictional canonical meeting' WHERE meeting_id=?",u(9));ok(model.list(null).meetings().size()==1);
            Identity wrong=new Identity(new Scope(i.scope.owner(),u(5)),i.device);OwnerMeetingHistory wrongModel=new OwnerMeetingHistory(wrong.scope,new TransactionalLocalHistory(wrong,new Gate(wrong),sqlite,clock));denied(()->wrongModel.list(null));
            Identity wrongDev=new Identity(i.scope,u(6));TransactionalLocalHistory wrongDevice=new TransactionalLocalHistory(wrongDev,new Gate(wrongDev),sqlite,clock);denied(()->wrongDevice.provision(true));
            // Rival writer wrappers must not accept the same expected revision twice.
            ok(storage.createLocal(u(50),"Concurrent recovery fixture",true,true)==3);
            TransactionalLocalHistory rival=new TransactionalLocalHistory(i,new Gate(i),new SQLite(Paths.get(args[0]),sqlite.db),clock);
            java.util.concurrent.ExecutorService pool=java.util.concurrent.Executors.newFixedThreadPool(2);
            java.util.concurrent.CountDownLatch start=new java.util.concurrent.CountDownLatch(1);
            java.util.concurrent.Future<Boolean> a=pool.submit(()->{start.await();try{return storage.note(u(50),3,u(51),"first contender")==4;}catch(IllegalArgumentException|IOException expected){return false;}});
            java.util.concurrent.Future<Boolean> b=pool.submit(()->{start.await();try{return rival.note(u(50),3,u(52),"second contender")==4;}catch(IllegalArgumentException|IOException expected){return false;}});
            start.countDown();ok(a.get()!=b.get());pool.shutdown();
            clock.time=340;ok(storage.openSegment(u(50),4,u(53),u(54))==5);
            denied(()->storage.interrupt(u(50),5,"process_restart",false));
            clock.time=350;ok(storage.interrupt(u(50),5,"process_restart",true)==6);
            denied(()->storage.recover(u(50),6,Collections.emptyList(),true));
            denied(()->storage.recover(u(50),6,Collections.singletonList(u(54)),false));
            ok(storage.recover(u(50),6,Collections.singletonList(u(54)),true)==7);
            ok(storage.seal(u(50),7,true)==8);
            Summary recovered=model.list(null).meetings().get(0);
            ok(recovered.key().meeting().equals(u(50))&&model.detail(recovered.key(),Section.ORIGINAL,null).lines().size()==1&&recovered.audio()==0);
            for(int n=100;n<124;n++){ok(storage.createLocal(u(n),"Fictional "+n,true,true)==3);ok(storage.note(u(n),3,u(n+500),"Note")==4);ok(storage.seal(u(n),4,true)==5);}
            reads=sqlite.journalReads;int pagesBefore=sqlite.pageReads;Set<String> seen=new HashSet<>();Page page=model.list(null);
            while(true){for(Summary v:page.meetings())ok(seen.add(v.key().meeting()));if(page.next()==null)break;page=model.list(page.next());}
            ok(seen.size()==26&&sqlite.pageReads-pagesBefore==2&&sqlite.journalReads==reads);
            denied(()->storage.hideSealed(item.key(),false));storage.hideSealed(item.key(),true);denied(()->model.detail(item.key(),Section.ORIGINAL,null));
            seen.clear();page=model.list(null);while(true){for(Summary v:page.meetings())seen.add(v.key().meeting());if(page.next()==null)break;page=model.list(page.next());}ok(seen.size()==25&&!seen.contains(u(9)));
            TransactionalLocalHistory reopened=new TransactionalLocalHistory(i,gate,new SQLite(Paths.get(args[0]),sqlite.db),clock);ok(new OwnerMeetingHistory(i.scope,reopened).list(null).meetings().size()==20);
            gate.allowed=false;denied(()->model.list(null));gate.allowed=true;storage.revokeLocalVisibility(true);denied(()->model.list(null));denied(()->reopened.provision(true));
            sqlite.tamper("DELETE FROM local_history_profile WHERE slot=1");denied(()->reopened.provision(true));denied(()->model.list(null));
            System.out.println("TransactionalLocalHistory: "+checks+" checks passed (actual persisted SQLite transactions, rollback, owner/profile, canonical seal, bounded metadata-only pages and selected evidence).");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.delete(p);}catch(IOException ignored){}});}}
    }
}
