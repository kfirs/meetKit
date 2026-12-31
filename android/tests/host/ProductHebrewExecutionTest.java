package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.Selection;

public final class ProductHebrewExecutionTest {
    static final String DISTRIBUTION=digest('d');
    static final class Lease implements ProductHebrewExecution.CaptureLease{
        boolean live=true,claimed,closed;
        public boolean fast(){return live&&!closed;}
        public boolean current(){return fast();}
        public void cancel(){live=false;}
        public void claim()throws Exception{need(fast()&&!claimed);claimed=true;}
        public void release(boolean ok)throws Exception{need(ok);closed=true;}
    }
    static final class FHost implements ProductHebrewExecution.Host{
        final Context c;final LocalHebrewPilotSqliteCore core;final LocalHebrewPilotAuthorization a;final F f;final File root;
        long generation=1;int runs,clears,syncs;boolean selected=true,packValid=true,cancelDecode,denyCommit,commitActive,skipCommit,failSync,cancelAfterCommit;
        Lease lease;ProductHebrewExecution.Request active;
        final ProductLocalCaptureProof.Source proof;
        FHost(Context c,LocalHebrewPilotSqliteCore core,LocalHebrewPilotAuthorization a,F f,File root){
            this.c=c;this.core=core;this.a=a;this.f=f;this.root=root;
            proof=(w,full)->{w.verifyManifest(LegacyAudioProvenance.rawForProduct(c,w.original.meeting));
                for(LegacyAudioCompletionWriter.Closed row:w.ordered){File p=MeetingStore.asset(c,w.original.meeting,row.name);if(!p.isFile()||p.length()!=row.bytes)return false;
                    if(full&&!LegacyAudioCompletionWriter.hex(java.security.MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(p.toPath()))).equals(row.sha))return false;}
                return true;};
        }
        public boolean worker(){return true;}
        public LocalHebrewPilotAuthorization authority(){return a;}
        public ProductHebrewExecution.CaptureLease acquireCaptureExclusion(){return lease=new Lease();}
        public ProductHebrewExecution.VerifiedPack openExistingPack(State s,SealedAacPcm.Cancellation stop){
            return new ProductHebrewExecution.VerifiedPack(){
                boolean closed;
                public Identity identity(){return f.i;}
                public String distributionReceiptSha(){return DISTRIBUTION;}
                public boolean current(){return !closed&&packValid&&!stop.canceled();}
                public boolean claimCommit(){return false;}
                public LegacyTranscriptWorkerSpike.Runtime runtime(SealedAacPcm.Cancellation ignored){runs++;
                    return new LegacyTranscriptWorkerSpike.Runtime(){
                        public boolean healthy(){return true;}
                        public PackLease lease(Selection exact,Gate gate){return new PackLease(){
                            boolean closed;
                            public Engine open(Selection selected,Gate current){return new Engine(){
                                boolean done;
                                public void accept(float[] samples){}
                                public String finish(){return "synthetic local text";}
                                public void close(){done=true;}
                                public boolean released(){return done;}
                            };}
                            public void close(){closed=true;}
                            public boolean released(){return closed;}
                        };}
                    };
                }
                public void close(){closed=true;}
            };
        }
        public void stagePack(ProductHebrewExecution.VerifiedPack verified,Pack expected)throws Exception{need(f.p.same(expected)&&verified.current());}
        public void clearPack(){clears++;}
        public ProductLocalAudioWitness.Store witnessStore(){return core;}
        public ProductLocalCaptureProof.Source proofSource(){return proof;}
        public boolean stillSelected(ProductHebrewExecution.Request r){return selected&&r.generation==generation;}
        public File meetingRoot(){return new File(c.getFilesDir(),"meetings");}
        public File privateResultRoot(){return root;}
        public Object sourceMonitor(){return MeetingStore.class;}
        public Descriptor openAudio(ProductLocalAudioWitness w,Selection s,LegacyTranscriptSelectionSpike.Audio item)throws Exception{
            File file=MeetingStore.asset(c,w.original.meeting,item.name);FileInputStream in=new FileInputStream(file);
            return new Descriptor(){public FileInputStream stream(){return in;}public void exactPathStillBound()throws Exception{need(file.isFile()&&file.length()==item.bytes);}
                public void close()throws Exception{in.close();}};
        }
        public Decoder decoder(){return new Decoder(){
            public Decoded decode(FileInputStream exact,long bytes,Selection selection,Gate gate,Pcm sink)throws Exception{
                for(int off=0;off<16000;){int n=Math.min(4096,16000-off);sink.accept(off,new float[n]);off+=n;if(cancelDecode)active.cancel();gate.check();}
                return new Decoded(44100,44100,1,16000);
            }
            public boolean released(){return true;}
        };}
        public <T>T withCurrentCommit(State expected,ProductLocalAudioWitness original,ProductHebrewExecution.Request request,ProductHebrewExecution.CommitWork<T> work)throws Exception{
            synchronized(a){need(!denyCommit&&stillSelected(request)&&expected.same(a.snapshot()));commitActive=true;try{if(skipCommit)return null;return core.withCurrentReadFence(expected,original,()->{T out=work.run();if(cancelAfterCommit)request.cancel();return out;});}finally{commitActive=false;}}
        }
        public void syncResultDirectory(File p)throws Exception{need(p.isDirectory());if(commitActive&&failSync)throw new IOException("synthetic directory fsync failure");syncs++;}
        ProductHebrewExecution.Request req(Action action,ProductLocalAudioWitness w,String pack)throws Exception{
            return active=new ProductHebrewExecution.Request(gesture(action,w.original.meeting),w.witnessSha,pack,generation);
        }
    }
    static ProductLocalAudioWitness record(FHost h)throws Exception{
        String mid=ProductLocalCaptureProofTest.meeting(h.c);LegacyStartGesture g=ProductLocalCaptureProofTest.start(mid);
        ProductLocalCaptureProof.Provider provider=new ProductLocalCaptureProof.Provider(){public boolean authorizeOriginalGesture(LegacyStartGesture exact){return exact!=null;}
            public LocalHebrewPilotAuthorization authority(){return h.a;}
            public ProductLocalAudioWitness.Store store(){return h.core;}
        };
        ProductLocalCaptureProof.Session session=ProductLocalCaptureProof.beginIfAvailable(provider,g,()->20,true);
        yes(session!=null&&g.admit(30));ProductLocalCaptureProofTest.ordinary(h.c,mid,g.generation,session);session.publishAfterFinish(h.proof);
        ProductLocalAudioWitness w=null;for(int n=0;n<100&&w==null;n++){Thread.sleep(25);w=h.core.readOriginal(mid);}
        yes(w!=null);h.f.witness=w.witness();return w;
    }
    static void flightInterleaving()throws Exception{
        ProductHebrewExecution.Flight f=new ProductHebrewExecution.Flight();
        ProductHebrewExecution.Flight.Token a=f.enter();yes(a!=null);
        // Deterministic adversarial ordering: B attempts while A is draining,
        // then tries immediately after A atomically releases as poisoned.
        final CountDownLatch attempted=new CountDownLatch(1),poisoned=new CountDownLatch(1);
        final java.util.concurrent.atomic.AtomicBoolean before=new java.util.concurrent.atomic.AtomicBoolean(),after=new java.util.concurrent.atomic.AtomicBoolean();
        Thread b=new Thread(()->{before.set(f.enter()==null);attempted.countDown();try{if(poisoned.await(5,TimeUnit.SECONDS))after.set(f.enter()==null);}catch(InterruptedException e){Thread.currentThread().interrupt();}});
        b.start();yes(attempted.await(5,TimeUnit.SECONDS)&&before.get());
        f.release(a,false);poisoned.countDown();b.join(5000);yes(!b.isAlive()&&after.get());
        deny(()->f.release(a,true));yes(f.enter()==null);
        // Successful release admits one new exact owner, never a stale release.
        ProductHebrewExecution.Flight g=new ProductHebrewExecution.Flight();
        ProductHebrewExecution.Flight.Token old=g.enter();g.release(old,true);
        ProductHebrewExecution.Flight.Token next=g.enter();yes(next!=null&&next!=old);
        deny(()->g.release(old,true));yes(g.enter()==null);
        g.release(next,true);ProductHebrewExecution.Flight.Token finalOwner=g.enter();yes(finalOwner!=null);g.release(finalOwner,true);
    }
    public static void main(String[] args)throws Exception{
        flightInterleaving();
        Path base=Files.createTempDirectory("execution-proof-synthetic-");Context c=new Context(base.toFile());Path dbPath=base.resolve("pilot.sqlite");F f=new F(1,false);
        try(Jdbc db=new Jdbc(dbPath,false)){
            LocalHebrewPilotSqliteCore core=core(db,f,f.i,true);LocalHebrewPilotAuthorization a=ctrl(core);State ticket=a.beginSetup(gesture(Action.ENABLE_LOCAL,null));
            String receipt=ProductHebrewSetup.receipt(f.i,PACK,DISTRIBUTION);f.p=new Pack(f.i,PACK,receipt,MODEL,AAR);a.completeSetup(ticket);
            File results=base.resolve("results").toFile();yes(results.mkdir());FHost h=new FHost(c,core,a,f,results);
            ProductLocalAudioWitness w=record(h);
            deny(()->new ProductHebrewExecution.Request(new Gesture(LocalHebrewPilotAuthorization.Source.AGENT,Action.TRANSCRIBE_LOCAL,UUID.randomUUID().toString(),w.original.meeting),w.witnessSha,receipt,1));
            deny(()->ProductHebrewExecution.run(h,h.req(Action.TRANSCRIBE_LOCAL,w,digest('e'))));yes(h.runs==0);
            h.packValid=false;deny(()->ProductHebrewExecution.run(h,h.req(Action.TRANSCRIBE_LOCAL,w,receipt)));yes(h.runs==0);h.packValid=true;
            h.cancelDecode=true;deny(()->ProductHebrewExecution.run(h,h.req(Action.TRANSCRIBE_LOCAL,w,receipt)));yes(h.runs==1);h.cancelDecode=false;
            yes(ProductHebrewExecution.run(h,h.req(Action.REOPEN_LOCAL,w,receipt))==null&&h.runs==1);
            h.denyCommit=true;deny(()->ProductHebrewExecution.run(h,h.req(Action.TRANSCRIBE_LOCAL,w,receipt)));h.denyCommit=false;
            yes(ProductHebrewExecution.run(h,h.req(Action.REOPEN_LOCAL,w,receipt))==null&&h.runs==2);
            ProductHebrewExecution.Request r=h.req(Action.TRANSCRIBE_LOCAL,w,receipt);Result result=ProductHebrewExecution.run(h,r);
            yes(result!=null&&result.ordered.size()==1&&"synthetic local text".equals(result.ordered.get(0).text)&&!result.shareable&&h.lease.claimed&&h.lease.closed);
            deny(()->ProductHebrewExecution.run(h,r));yes(h.runs==3);
            Result reopened=ProductHebrewExecution.run(h,h.req(Action.REOPEN_LOCAL,w,receipt));
            yes(reopened!=null&&reopened.key.equals(result.key)&&h.runs==3);
            h.skipCommit=true;deny(()->ProductHebrewExecution.run(h,h.req(Action.REOPEN_LOCAL,w,receipt)));h.skipCommit=false;
            ProductLocalAudioWitness next=record(h);
            h.cancelAfterCommit=true;deny(()->ProductHebrewExecution.run(h,h.req(Action.TRANSCRIBE_LOCAL,next,receipt)));h.cancelAfterCommit=false;
            yes(ProductHebrewExecution.run(h,h.req(Action.REOPEN_LOCAL,next,receipt))!=null&&h.runs==4);
            ProductLocalAudioWitness last=record(h);
            h.failSync=true;deny(()->ProductHebrewExecution.run(h,h.req(Action.TRANSCRIBE_LOCAL,last,receipt)));h.failSync=false;
            yes(ProductHebrewExecution.run(h,h.req(Action.REOPEN_LOCAL,last,receipt))!=null&&h.runs==5);
            ProductHebrewExecution.Request stale=h.req(Action.REOPEN_LOCAL,last,receipt);h.generation++;deny(()->ProductHebrewExecution.run(h,stale));
            org.json.JSONObject changed=MeetingStore.load(c,last.original.meeting);changed.put("title","changed");MeetingStore.save(c,changed);
            deny(()->ProductHebrewExecution.run(h,h.req(Action.REOPEN_LOCAL,last,receipt)));yes(h.runs==5);
        }
        System.out.println("PRODUCT_HEBREW_EXECUTION checks="+checks+" actual host SQLite + writer + immutable result; synthetic decoder and trusted authority only");
    }
}
