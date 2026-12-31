package com.inpersonmeetkit.app;

import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import java.util.function.*;
import org.json.JSONObject;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Optional, bounded original capture hook. No configured production provider
 * exists. Failure cannot grant microphone authority or prevent ordinary Finish. */
final class ProductLocalCaptureProof {
    static final long BEGIN_BUDGET_MS=150, NATIVE_RESERVE_MS=2500;
    interface Provider { LocalHebrewPilotAuthorization authority(); ProductLocalAudioWitness.Store store(); default boolean authorizeOriginalGesture(LegacyStartGesture exact)throws Exception{return false;} }
    interface Source { boolean current(ProductLocalAudioWitness packet,boolean hashBytes)throws Exception; }
    private static ExecutorService executor(String name){
        return new ThreadPoolExecutor(0,1,30,TimeUnit.SECONDS,new SynchronousQueue<>(),r->{Thread t=new Thread(r,name);t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy());
    }
    private static final ExecutorService BEGIN=executor("optional-local-proof-begin"),FINISH=executor("optional-local-proof-finish");
    private static final class Fence implements CaptureFence {
        private final AtomicInteger state=new AtomicInteger();
        private final AtomicBoolean canceled=new AtomicBoolean();
        public boolean current(){return !canceled.get()&&state.get()!=1;}
        public boolean claim(){return current()&&state.compareAndSet(0,2);}
        void cancel(){state.compareAndSet(0,1);canceled.set(true);}
    }
    static Session beginIfAvailable(Provider p,LegacyStartGesture g,LongSupplier clock,boolean localOnly){
        if(p==null||g==null||!localOnly||!"start".equals(g.action)||!g.spareForOptionalProof(clock.getAsLong(),BEGIN_BUDGET_MS,NATIVE_RESERVE_MS))return null;
        Fence fence=new Fence();Future<Session> work=null;boolean accepted=false;
        try{
            work=BEGIN.submit(()->{
                if(!fence.current()||!g.spareForOptionalProof(clock.getAsLong(),0,NATIVE_RESERVE_MS))return null;
                if(!p.authorizeOriginalGesture(g))return null;LocalHebrewPilotAuthorization a=p.authority();ProductLocalAudioWitness.Store store=p.store();if(a==null||store==null)return null;
                CaptureAdmission original=a.admitOriginalCapture(g.meeting,new Gesture(LocalHebrewPilotAuthorization.Source.LOCAL_OWNER_UI,Action.NORMAL_CAPTURE_START,g.generation,g.meeting),fence);
                if(!fence.current()||!g.spareForOptionalProof(clock.getAsLong(),0,NATIVE_RESERVE_MS)||!store.currentOriginal(original)||!fence.current())return null;
                return new Session(original,store);
            });
            Session s=work.get(BEGIN_BUDGET_MS,TimeUnit.MILLISECONDS);
            if(s!=null&&fence.current()&&g.spareForOptionalProof(clock.getAsLong(),0,NATIVE_RESERVE_MS)){accepted=true;return s;}
        }catch(InterruptedException e){Thread.currentThread().interrupt();}catch(Exception unavailable){/* Optional proof is unavailable. */}
        finally{if(!accepted){fence.cancel();if(work!=null)work.cancel(true);}}
        return null;
    }
    static final class Session {
        final CaptureAdmission original;
        final LegacyAudioCompletionWriter.Session writer;
        private final ProductLocalAudioWitness.Store store;
        private boolean invalid,attempted;
        private ProductLocalAudioWitness finished;
        private Session(CaptureAdmission a,ProductLocalAudioWitness.Store s)throws Exception{original=a;store=s;writer=new LegacyAudioCompletionWriter.Session(a.installation,a.meeting);}
        synchronized boolean available(){return !invalid&&!attempted;}
        synchronized void invalidate(){invalid=true;finished=null;writer.invalidate();}
        /** Pure bounded writer metadata capture under MeetingStore monitor. */
        synchronized void captureFinished(LegacyAudioCompletionWriter.Prepared p,JSONObject sealed,JSONObject receipt)throws Exception{
            if(!available()||finished!=null)return;
            LegacyAudioCompletionWriter.ProductFinishEvidence evidence=LegacyAudioCompletionWriter.productEvidence(p,sealed,receipt);
            finished=ProductLocalAudioWitness.fromWriter(original,evidence,sealed,sealed.toString().getBytes(StandardCharsets.UTF_8));
        }
        /** Worker only, after normal Finish returned. No retry or blocking
         * recorder; failure or uncertainty leaves local meeting intact. */
        synchronized void publishAfterFinish(Source source){
            if(!available()||finished==null)return;attempted=true;ProductLocalAudioWitness packet=finished;finished=null;
            try{FINISH.execute(()->{try{
                if(store.currentOriginal(original)&&source.current(packet,false)&&store.currentOriginal(original))store.publish(packet);
            }catch(Exception unavailable){/* retain normal local recording */}});}catch(RejectedExecutionException unavailable){/* never queue */}
        }
    }
    /** No caller registered. Full current-byte proof must run under an
     * independently held processing lease; decoded metadata alone is insufficient. */
    static Witness readVerified(ProductLocalAudioWitness.Store store,String mid,Source source,BooleanSupplier lease)throws Exception{
        if(!lease.getAsBoolean())return null;ProductLocalAudioWitness w=store.readOriginal(mid);
        if(w==null||!source.current(w,true)||!lease.getAsBoolean())return null;
        ProductLocalAudioWitness again=store.readOriginal(mid);
        return again!=null&&Arrays.equals(w.bytes(),again.bytes())&&lease.getAsBoolean()?w.witness():null;
    }
}
