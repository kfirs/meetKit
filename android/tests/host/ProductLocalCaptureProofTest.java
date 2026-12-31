package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import org.json.JSONObject;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;

/** Actual host SQLite and ordinary MeetingStore writer. Only native frame,
 * release and descriptor evidence is a synthetic double; no Android or mic. */
public final class ProductLocalCaptureProofTest {
    static void ordinary(Context c,String mid,String nonce,ProductLocalCaptureProof.Session session)throws Exception{
        String when=MeetingStore.now();MeetingStore.openSegment(c,mid,nonce,when);File file=MeetingStore.asset(c,mid,nonce+".m4a");
        byte[] bytes={1,2,3,4};Files.write(file.toPath(),bytes);JSONObject item=MeetingStore.media(nonce,"audio",file,when);MeetingStore.state(c,mid,"recording");MeetingStore.closeSegment(c,mid,item);
        if(session!=null)session.writer.committed(new LegacyAudioCompletionWriter.Closed(mid,nonce,item.getString("sha256"),bytes.length,44100,44100,1,"1:2:4:100:1:100:2"),item);
        yes(MeetingStore.beginFinishing(c,mid));
        LegacyAudioCompletionWriter.FinishGuard guard=new LegacyAudioCompletionWriter.FinishGuard(){
            public String installation(){return INSTALL;}
            public boolean released(){return true;}
            public boolean current(List<LegacyAudioCompletionWriter.Closed> actual,boolean full){return actual.size()==1&&actual.get(0).id.equals(nonce);}
        };
        LegacyAudioCompletionWriter.Prepared prepared=session==null?null:session.writer.prepare(MeetingStore.load(c,mid),MeetingStore.active(c),INSTALL,true,guard::current);
        if(session!=null)yes(prepared!=null);
        MeetingStore.finish(c,mid,prepared,guard,session);
        yes("finished".equals(MeetingStore.load(c,mid).getString("state")));
    }
    static String meeting(Context c)throws Exception{return MeetingStore.create(c,"Synthetic","", "",false).getString("meeting_id");}
    static LegacyStartGesture start(String mid)throws Exception{
        String nonce=UUID.randomUUID().toString();LegacyStartGesture g=new LegacyStartGesture(mid,"start",nonce,0);yes(g.dispatch(mid,"start",nonce,10));return g;
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("original-writer-fixture-");Path database=root.resolve("pilot.sqlite");Context c=new Context(root.toFile());setup(database);
        F f=new F(1,true);String mid,nonce;
        try(Jdbc db=new Jdbc(database,true)){
            LocalHebrewPilotSqliteCore core=core(db,f,f.i,false);LocalHebrewPilotAuthorization a=ctrl(core);
            CountDownLatch done=new CountDownLatch(1);AtomicReference<Throwable> failed=new AtomicReference<>();
            ProductLocalAudioWitness.Store store=new ProductLocalAudioWitness.Store(){
                public boolean currentOriginal(CaptureAdmission x)throws Exception{return core.currentOriginal(x);}
                public void publish(ProductLocalAudioWitness w)throws Exception{try{core.publish(w);}catch(Exception e){failed.set(e);throw e;}finally{done.countDown();}}
                public ProductLocalAudioWitness readOriginal(String m)throws Exception{return core.readOriginal(m);}
            };
            ProductLocalCaptureProof.Provider provider=new ProductLocalCaptureProof.Provider(){public boolean authorizeOriginalGesture(LegacyStartGesture exact){return exact!=null;}public LocalHebrewPilotAuthorization authority(){return a;}public ProductLocalAudioWitness.Store store(){return store;}};
            mid=meeting(c);LegacyStartGesture g=start(mid);nonce=g.generation;
            ProductLocalCaptureProof.Session session=ProductLocalCaptureProof.beginIfAvailable(provider,g,()->20,true);
            yes(session!=null&&session.original.meeting.equals(mid)&&g.admit(30));
            ordinary(c,mid,nonce,session);yes(core.readOriginal(mid)==null);
            ProductLocalCaptureProof.Source source=(w,full)->{w.verifyManifest(LegacyAudioProvenance.rawForProduct(c,w.original.meeting));if(full){byte[] b=Files.readAllBytes(MeetingStore.asset(c,w.original.meeting,w.ordered.get(0).name).toPath());return LegacyAudioCompletionWriter.hex(java.security.MessageDigest.getInstance("SHA-256").digest(b)).equals(w.ordered.get(0).sha);}return true;};
            session.publishAfterFinish(source);yes(done.await(5,TimeUnit.SECONDS));yes(failed.get()==null);
            ProductLocalAudioWitness w=core.readOriginal(mid);yes(w!=null&&!w.writerProduced&&w.original.beginNonce.equals(nonce));
            State expected=core.read();int dirty=db.dirtyCommits;
            int committed=core.withCurrentReadFence(expected,w,()->{
                yes(db.tx&&expected.same(core.read())&&core.current().identity.same(f.i));
                yes(Arrays.equals(w.bytes(),core.readOriginal(mid).bytes()));
                deny(()->core.holdUnknownPilot()); // no reentrant write or nested native transaction
                deny(()->core.consume(gesture(Action.NORMAL_CAPTURE_START,mid),f.i));
                return 17;
            });
            yes(committed==17&&!db.tx&&db.dirtyCommits==dirty&&expected.same(core.read()));
            deny(()->core.withCurrentReadFence(expected,w,()->{throw new IOException("synthetic publication cancellation");}));
            yes(!db.tx&&expected.same(core.read()));
            Identity originalIdentity=f.i;
            try{deny(()->core.withCurrentReadFence(expected,w,()->{f.i=identity(2);return 5;}));}
            finally{f.i=originalIdentity;}
            yes(!db.tx&&expected.same(core.read()));
            Pack originalPack=f.p;
            try{deny(()->core.withCurrentReadFence(expected,w,()->{f.p=null;return 5;}));}
            finally{f.p=originalPack;}
            yes(!db.tx&&expected.same(core.read()));
            // Separate actual SQLite connection cannot acquire write
            // transaction while this commit fence owns it.
            try(Jdbc foreign=new Jdbc(database,true)){
                try(java.sql.Statement timeout=foreign.c.createStatement()){timeout.execute("PRAGMA busy_timeout=50");}
                core.withCurrentReadFence(expected,w,()->{deny(()->foreign.begin());yes(!foreign.tx);return null;});
                foreign.begin();foreign.finish(false);yes(!foreign.tx);
            }
            JSONObject recovery=MeetingStore.load(c,mid);recovery.put("recovery_required",true).put("delivery","local (recovery)");
            deny(()->LegacyAudioCompletionWriter.verifyProductFinished(recovery,INSTALL,mid,w.ordered));
            recovery.put("delivery","local");deny(()->LegacyAudioCompletionWriter.verifyProductFinished(recovery,INSTALL,mid,w.ordered));
            // Parse each actual manifest variant; coercion/absence must never turn
            // malformed recovery metadata into original-writer eligibility.
            for(Object malformed:new Object[]{JSONObject.NULL,"false","true","",0,1,0.0,Boolean.TRUE,new JSONObject(),new org.json.JSONArray()}){
                JSONObject invalid=new JSONObject(recovery.toString());
                invalid.put("recovery_required",malformed);
                JSONObject parsed=new JSONObject(invalid.toString());
                deny(()->LegacyAudioCompletionWriter.verifyProductFinished(parsed,INSTALL,mid,w.ordered));
            }
            recovery.put("recovery_required",Boolean.FALSE);
            LegacyAudioCompletionWriter.verifyProductFinished(new JSONObject(recovery.toString()),INSTALL,mid,w.ordered);yes(true);
            recovery.remove("recovery_required");
            LegacyAudioCompletionWriter.verifyProductFinished(new JSONObject(recovery.toString()),INSTALL,mid,w.ordered);yes(true);
            yes(ProductLocalCaptureProof.readVerified(core,mid,source,()->true).same(w.witness()));deny(()->core.publish(w));yes(ProductLocalCaptureProof.readVerified(core,mid,source,()->false)==null);
            session.publishAfterFinish(source);yes(db.query("SELECT meeting FROM pilot_finish",3).size()==1);
            String old=meeting(c);LegacyStartGesture oldG=start(old);yes(ProductLocalCaptureProof.beginIfAvailable(null,oldG,()->20,true)==null&&oldG.admit(30));ordinary(c,old,oldG.generation,null);yes(core.readOriginal(old)==null&&!MeetingStore.load(c,old).has(LegacyAudioCompletionWriter.FIELD));
            String denied=meeting(c);LegacyStartGesture deniedG=start(denied);f.allow=false;yes(ProductLocalCaptureProof.beginIfAvailable(provider,deniedG,()->20,true)==null&&deniedG.admit(30));ordinary(c,denied,deniedG.generation,null);f.allow=true;yes(core.readOriginal(denied)==null);
        }
        try(Jdbc db=new Jdbc(database,true)){
            LocalHebrewPilotSqliteCore core=core(db,f,f.i,false);ProductLocalAudioWitness cold=core.readOriginal(mid);yes(cold!=null&&cold.original.beginNonce.equals(nonce));cold.verifyManifest(LegacyAudioProvenance.rawForProduct(c,mid));
            JSONObject mutated=MeetingStore.load(c,mid);mutated.put("title","Changed synthetic");MeetingStore.save(c,mutated);deny(()->cold.verifyManifest(LegacyAudioProvenance.rawForProduct(c,mid)));
            CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);
            LocalHebrewPilotSqliteCore.Evidence blocked=new LocalHebrewPilotSqliteCore.Evidence(){
                public Environment current()throws Exception{return f.current();}
                public boolean authenticLocal(Gesture g,Identity i)throws Exception{
                    if(g.action==Action.NORMAL_CAPTURE_START){entered.countDown();while(release.getCount()!=0){try{release.await();}catch(InterruptedException ignored){}}}
                    return f.authenticLocal(g,i);
                }
                public Witness originalWitness(String m){return null;}
            };
            LocalHebrewPilotSqliteCore stalled=new LocalHebrewPilotSqliteCore(db,blocked,f.i);LocalHebrewPilotAuthorization control=ctrl(stalled);
            ProductLocalCaptureProof.Provider stalledProvider=new ProductLocalCaptureProof.Provider(){public boolean authorizeOriginalGesture(LegacyStartGesture exact){return exact!=null;}public LocalHebrewPilotAuthorization authority(){return control;}public ProductLocalAudioWitness.Store store(){return stalled;}};
            String timed=meeting(c);LegacyStartGesture t=start(timed);long before=System.nanoTime();
            try{
                yes(ProductLocalCaptureProof.beginIfAvailable(stalledProvider,t,()->20,true)==null);
                yes(entered.getCount()==0&&TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-before)<1000&&t.admit(30));
            }finally{release.countDown();}
            ordinary(c,timed,t.generation,null);
            // Same actual core monitor serializes after canceled transaction: no event.
            yes(stalled.readOriginal(timed)==null&&db.query("SELECT nonce FROM pilot_event WHERE nonce=?",2,t.generation).isEmpty());
            String newMid=meeting(c);LegacyStartGesture ng=start(newMid);
            yes(ProductLocalCaptureProof.beginIfAvailable(stalledProvider,ng,()->4000,true)==null);
            yes(ProductLocalCaptureProof.beginIfAvailable(stalledProvider,ng,()->20,false)==null&&ng.admit(30));
            ordinary(c,newMid,ng.generation,null);yes(stalled.readOriginal(newMid)==null);
            // Concurrent revocation is serialized after an already-entered
            // current durable fence. Once retired, no later callback enters.
            State beforeRevoke=core.read();CountDownLatch revokeStarted=new CountDownLatch(1),revoked=new CountDownLatch(1);AtomicReference<Throwable> revokeError=new AtomicReference<>();
            Thread revoker=new Thread(()->{revokeStarted.countDown();try{ctrl(core).revoke(gesture(Action.DISCONNECT_LOCAL,null));}catch(Throwable failure){revokeError.set(failure);}finally{revoked.countDown();}});
            core.withCurrentReadFence(beforeRevoke,cold,()->{
                revoker.start();yes(revokeStarted.await(2,TimeUnit.SECONDS));yes(!revoked.await(100,TimeUnit.MILLISECONDS));return null;
            });
            yes(revoked.await(3,TimeUnit.SECONDS)&&revokeError.get()==null&&!db.tx);yes(db.query("SELECT nonce FROM pilot_event WHERE action='DISCONNECT_LOCAL'",3).size()==1);
            java.util.concurrent.atomic.AtomicBoolean enteredAfterRevoke=new java.util.concurrent.atomic.AtomicBoolean();
            deny(()->core.withCurrentReadFence(beforeRevoke,cold,()->{enteredAfterRevoke.set(true);return null;}));
            yes(!enteredAfterRevoke.get()&&!db.tx);
        }
        System.out.println("ProductLocalCaptureProof: "+checks+" actual host SQLite + writer checks PASS; native proof synthetic only");
    }
}
