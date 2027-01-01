package com.inpersonmeetkit.app;

import android.content.Context;
import android.os.Looper;
import java.io.IOException;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicReference;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.ProductHebrewDetailSession.*;

/** Product-shaped composition behind a single independently qualified trust
 * source. No default registration; normal MainActivity/CaptureService remain
 * unavailable. Trust must be actual release/owner/install/epoch authority. */
final class ProductLocalHebrewBindings implements AutoCloseable {
    interface Trust extends AndroidProductHebrewSetupHost.Binding {
        /** Lightweight, immutable fast authority snapshot; no package hashing,
         * SQLite, network or UI in these methods. Null means unavailable. */
        Identity fastIdentity();
        boolean currentFast(Identity expected);
        default boolean presentationCurrent(Identity expected){return currentFast(expected);}
        default boolean authorizeOriginalCapture(LegacyStartGesture exact)throws Exception{return false;}
        default void suspendCapturePack()throws Exception{}
        default void warmCapturePack()throws Exception{}
        /** Nonblocking authentic fresh local UI action, not a caller UUID. */
        Gesture authorizeLocal(Action action,String meeting,long generation)throws Exception;
        default DisconnectPermit authorizeDisconnect(Identity expected)throws Exception{return null;}
        boolean authenticLocal(Gesture gesture,Identity expected)throws Exception;
        /** Actual verified current capture pack, not file existence/journal
         * metadata. Must be maintained by independently qualified private
         * pack/installation authority, revoked synchronously when invalid. */
        Pack verifiedCapturePack(Identity expected)throws Exception;
        /** Synchronous UI-only fence against exact owner/source retirement; no I/O. */
        boolean publishUnderCurrentAuthority(Identity expected,Runnable publication);
        /** UI-thread invalidation of owner, source, pack or revision; fast
         * authority must already have retired before notification. */
        AutoCloseable observeInvalidation(Runnable callback)throws Exception;
    }
    /** Sealed exact UI disconnect capability from trusted authority, usable
     * only for old-epoch retirement, even after ordinary fast trust retires.
     * Provider must atomically retire ordinary publication on issuing it. */
    interface DisconnectPermit {
        Identity identity();
        Gesture gesture();
        boolean currentForRetirement()throws Exception;
    }
    enum DisconnectOutcome { EXPLICIT_RETIRED, OWNER_LOSS_RETIRED, HELD }
    static final class DisconnectTicket {
        private final Identity identity;private final Gesture gesture;private final DisconnectPermit permit;
        private final java.util.concurrent.atomic.AtomicBoolean started=new java.util.concurrent.atomic.AtomicBoolean();
        private volatile Thread worker;
        private DisconnectTicket(Identity expected,DisconnectPermit permit)throws Exception{
            need(permit!=null&&expected.same(permit.identity()));Gesture g=permit.gesture();
            need(g!=null&&g.source==LocalHebrewPilotAuthorization.Source.LOCAL_OWNER_UI&&g.action==Action.DISCONNECT_LOCAL&&g.meeting==null);
            identity=expected;gesture=g;this.permit=permit;
        }
        boolean enter(){if(!started.compareAndSet(false,true))return false;worker=Thread.currentThread();return true;}
        boolean current()throws Exception{return worker==Thread.currentThread()&&permit.currentForRetirement()&&identity.same(permit.identity())&&gesture==permit.gesture();}
        boolean authentic(Gesture g,Identity expected)throws Exception{return g==gesture&&identity.same(expected)&&current();}
        void close(){worker=null;}
    }
    private final Context app;private final Trust trust;private final Identity identity;
    private volatile boolean closed,retiring;private volatile DisconnectTicket disconnect;
    private Shared shared;
    private final AtomicReference<Presentation> live=new AtomicReference<>();
    private ProductLocalHebrewBindings(Context context,Trust trust,Identity id){app=context.getApplicationContext();this.trust=trust;identity=id;}
    /** Explicit future injected trust only; normal caller supplies nothing.
     * Never opportunistically initialize via package or debug/test flag. */
    static ProductLocalHebrewBindings qualified(Context context,Trust trust)throws Exception{
        if(context==null||trust==null)return null;
        try{Identity id=trust.fastIdentity();if(id==null||!trust.currentFast(id)||!context.getPackageName().equals(id.packageName))return null;return new ProductLocalHebrewBindings(context,trust,id);}catch(RuntimeException held){return null;}
    }
    private boolean fast(){try{return !closed&&identity.same(trust.fastIdentity())&&trust.currentFast(identity);}catch(RuntimeException held){return false;}}
    private boolean admitting(){return !retiring&&fast();}
    private boolean worker(){return Looper.myLooper()!=Looper.getMainLooper();}
    private void requireWorker()throws IOException{need(worker()&&fast());}
    private boolean actual()throws Exception{return fast()&&identity.same(trust.currentApprovedOwner());}
    /** Existing database only; no setup or lazy DDL while opening a meeting. */
    private synchronized Shared shared()throws Exception{
        requireWorker();need(actual());if(shared==null)shared=new Shared();return shared;
    }
    private final class Shared {
        final AndroidLocalHebrewPilotSqliteStore store;final LocalHebrewPilotAuthorization authority;
        private volatile ProductHebrewExecution.VerifiedPack processingPack;private volatile Pack staged;
        private volatile ProductHebrewExecution.CaptureLease processingLease;
        Shared()throws Exception{
            store=new AndroidLocalHebrewPilotSqliteStore(app,identity,new LocalHebrewPilotSqliteCore.Evidence(){
                public Environment current()throws Exception{
                    DisconnectTicket d=disconnect;if(retiring){need(d!=null&&d.current());return new Environment(identity,null,false);}
                    need(actual());ProductHebrewExecution.VerifiedPack v=processingPack;Pack p=staged;
                    boolean processing=processingLease!=null;
                    Pack verified=processing?(v!=null&&p!=null&&v.current()&&processingLease.fast()?p:null):trust.verifiedCapturePack(identity);
                    return new Environment(identity,verified,CaptureService.processingQuiescent());
                }
                public boolean authenticLocal(Gesture g,Identity expected)throws Exception{DisconnectTicket d=disconnect;if(retiring)return d!=null&&d.authentic(g,expected);return expected.same(identity)&&actual()&&trust.authenticLocal(g,expected);}
                public Witness originalWitness(String mid)throws Exception{
                    ProductHebrewExecution.CaptureLease lease=processingLease;
                    need(lease!=null&&lease.current());
                    return ProductLocalCaptureProof.readVerified(store,mid,new AndroidProductLocalCaptureSource(app),()->fast()&&lease.fast());
                }
            });
            try{store.open(false);authority=new LocalHebrewPilotAuthorization(store,store);}
            catch(Exception|LinkageError failure){store.close();throw failure;}
        }
        synchronized void begin(ProductHebrewExecution.CaptureLease lease)throws Exception{
            need(processingLease==null&&lease!=null&&lease.current());processingLease=lease;
        }
        synchronized void stage(ProductHebrewExecution.CaptureLease lease,ProductHebrewExecution.VerifiedPack pack,Pack expected)throws Exception{
            need(processingLease==lease&&lease!=null&&lease.fast()&&processingPack==null&&pack!=null&&pack.current()&&identity.same(pack.identity())&&expected.belongs(identity));
            staged=expected;processingPack=pack;
        }
        synchronized void clear(ProductHebrewExecution.CaptureLease lease){if(lease!=null&&processingLease==lease){processingPack=null;staged=null;}}
        synchronized void end(ProductHebrewExecution.CaptureLease lease){if(lease!=null&&processingLease==lease){clear(lease);processingLease=null;}}
    }
    ProductHebrewSetupPanel.Factory setupFactory(){
        return ()->{
            if(!admitting())return null;
            Gesture gesture=trust.authorizeLocal(Action.ENABLE_LOCAL,null,0);
            need(gesture!=null&&gesture.source==LocalHebrewPilotAuthorization.Source.LOCAL_OWNER_UI&&gesture.action==Action.ENABLE_LOCAL&&gesture.meeting==null&&fast());
            return new ProductHebrewSetupPanel.Launch(){
                public Gesture gesture(){return gesture;}
                public AndroidProductHebrewSetupHost openOnWorker()throws Exception{
                    requireWorker();need(actual()&&trust.authenticLocalSetup(gesture,identity));
                    // Missing prior authority never silently creates a DB;
                    // only the independently approved first provision can.
                    boolean create=trust.firstProvisioningApproved(identity);
                    trust.suspendCapturePack();return new AndroidProductHebrewSetupHost(app,trust,identity,gesture,create);
                }
                public void completed(ProductHebrewSetup.Result result)throws Exception{if(result==ProductHebrewSetup.Result.VERIFIED_SETUP_RECEIPT)trust.warmCapturePack();}
            };
        };
    }
    ProductLocalCaptureProof.Provider captureProvider(){
        if(!admitting())return null;
        return new ProductLocalCaptureProof.Provider(){
            private Shared exact;
            public boolean authorizeOriginalGesture(LegacyStartGesture gesture)throws Exception{return admitting()&&trust.authorizeOriginalCapture(gesture);}
            public LocalHebrewPilotAuthorization authority(){try{if(!admitting())return null;exact=shared();return exact.authority;}catch(Exception unavailable){return null;}}
            public ProductLocalAudioWitness.Store store(){return admitting()&&exact!=null?exact.store:null;}
        };
    }
    private static final class Presentation{
        final Scope scope;final Runnable invalidated;
        volatile Offer offered;volatile ProductHebrewExecution.Request request;volatile LegacyTranscriptWorkerSpike.Result result;volatile boolean returned;
        volatile AutoCloseable observation;
        Presentation(Scope s,Runnable callback){scope=s;invalidated=callback;}
    }
    private boolean selected(Presentation p){return p!=null&&live.get()==p&&admitting()&&trust.presentationCurrent(identity);}
    private void invalidate(Presentation p){
        if(p!=null&&live.compareAndSet(p,null)){
            if(p.request!=null)p.request.cancel();p.offered=null;p.result=null;p.returned=false;
            if(p.observation!=null)try{p.observation.close();}catch(Exception ignored){}
            p.invalidated.run();
        }
    }
    private final class Execution extends AndroidProductHebrewExecutionHost implements HostLease {
        final Shared db;final Presentation p;final ProductHebrewExecution.Request request;
        private ProductHebrewExecution.CaptureLease ownLease;private boolean resultRecorded;private LegacyTranscriptWorkerSpike.Result exactResult;
        Execution(Shared db,Presentation p,ProductHebrewExecution.Request request){super(app);this.db=db;this.p=p;this.request=request;}
        @Override DistributionLease openApprovedDistribution(Identity expected)throws Exception{need(actual()&&identity.same(expected));return new AndroidProductHebrewSetupHost.Distribution(app,trust,identity,ProductLocalHebrewBindings.this::actual);}
        @Override void onCaptureExclusion(ProductHebrewExecution.CaptureLease lease)throws Exception{trust.suspendCapturePack();db.begin(lease);ownLease=lease;}
        @Override public LocalHebrewPilotAuthorization authority(){return db.authority;}
        @Override public ProductLocalAudioWitness.Store witnessStore(){return db.store;}
        @Override public boolean stillSelected(ProductHebrewExecution.Request r){return selected(p)&&p.request==r&&request==r&&!r.canceled();}
        @Override public void stagePack(ProductHebrewExecution.VerifiedPack verified,Pack expected)throws Exception{db.stage(ownLease,verified,expected);}
        @Override public void clearPack(){db.clear(ownLease);}
        @Override public <T>T withCurrentCommit(LocalHebrewPilotAuthorization.State state,ProductLocalAudioWitness packet,ProductHebrewExecution.Request req,ProductHebrewExecution.CommitWork<T> work)throws Exception{
            requireWorker();need(stillSelected(req));
            // Lock order controller -> SQLite -> MeetingStore. No new DB
            // query from the MeetingStore callback; nested read APIs reuse
            // the exact SQLite transaction. Revocation shares this order.
            synchronized(db.authority){return db.store.withCurrentReadFence(state,packet,()->{need(stillSelected(req));T value=work.run();need(stillSelected(req));return value;});}
        }
        @Override public ProductHebrewExecution.Host host(){return this;}
        @Override public void recordResult(ProductHebrewExecution.Request r,LegacyTranscriptWorkerSpike.Result result)throws Exception{need(stillSelected(r)&&!resultRecorded);exactResult=result;resultRecorded=true;}
        @Override public void close()throws Exception{db.end(ownLease);if(resultRecorded&&stillSelected(request)){trust.warmCapturePack();p.result=exactResult;p.returned=true;}}
    }
    /** The existing platform host creates the actual capture lease. It must
     * be reflected into shared evidence before any pack or witness use. */
    private ProductHebrewExecution.CaptureLease acquire(Shared db)throws Exception{
        AndroidProductHebrewCaptureLease actual=new AndroidProductHebrewCaptureLease(app);
        try{trust.suspendCapturePack();db.begin(actual);return actual;}catch(Exception failure){actual.release(true);throw failure;}
    }
    ProductHebrewDetailSession.Binding detailBinding(){
        return new ProductHebrewDetailSession.Binding(){
            public void attach(Scope scope,Runnable callback){
                if(!admitting())return;Presentation p=new Presentation(scope,callback);Presentation previous=live.getAndSet(p);
                if(previous!=null){if(previous.request!=null)previous.request.cancel();try{if(previous.observation!=null)previous.observation.close();}catch(Exception unavailable){}previous.invalidated.run();}
                try{AutoCloseable subscription=trust.observeInvalidation(()->invalidate(p));p.observation=subscription;if(!selected(p)){if(subscription!=null)subscription.close();invalidate(p);}}
                catch(Exception failure){invalidate(p);}
            }
            public void retire(Scope scope){Presentation p=live.get();if(p!=null&&p.scope==scope)invalidate(p);}
            public boolean current(Scope scope){Presentation p=live.get();return selected(p)&&p.scope==scope;}
            public Offer inspect(Scope scope)throws Exception{
                requireWorker();Presentation p=live.get();need(selected(p)&&p.scope==scope);
                if(scope.recoveryHint)return new Offer(scope,ProductHebrewDetailSession.Phase.RECOVERY,null,null);
                Shared db=shared();LocalHebrewPilotAuthorization.State state=db.authority.snapshot();if(state.phase!=LocalHebrewPilotAuthorization.Phase.ACTIVE||state.pack==null)return new Offer(scope,ProductHebrewDetailSession.Phase.SETUP_REQUIRED,null,null);
                ProductHebrewExecution.CaptureLease l=acquire(db);ProductHebrewExecution.VerifiedPack pack=null;boolean healthy=true;
                try{
                    Execution h=new Execution(db,p,null);pack=h.openExistingPack(state,()->!selected(p)||!l.fast());
                    need(pack.current()&&state.pack.receiptSha.equals(ProductHebrewSetup.receipt(state.identity,state.pack.packInstallId,pack.distributionReceiptSha())));
                    db.stage(l,pack,state.pack);
                    Witness w=ProductLocalCaptureProof.readVerified(db.store,scope.meeting,h.proofSource(),()->selected(p)&&l.fast());
                    if(w==null)return new Offer(scope,ProductHebrewDetailSession.Phase.NO_VERIFIED_AUDIO,null,null);
                    need(selected(p)&&state.same(db.authority.snapshot())&&pack.current());
                    Offer ready=new Offer(scope,ProductHebrewDetailSession.Phase.READY,w.witnessSha,state.pack.receiptSha);p.offered=ready;return ready;
                }catch(ProductHebrewExecution.UnknownRelease uncertain){healthy=false;throw uncertain;}finally{db.clear(l);if(pack!=null)try{pack.close();}catch(Exception|LinkageError failure){healthy=false;throw failure;}finally{try{l.release(healthy);}finally{db.end(l);}}else{try{l.release(healthy);}finally{db.end(l);}}if(healthy&&selected(p))trust.warmCapturePack();}
            }
            public ProductHebrewExecution.Request authorizeTap(Offer exact,Action action)throws Exception{
                Presentation p=live.get();need(selected(p)&&p.scope==exact.scope&&p.offered==exact&&(action==Action.TRANSCRIBE_LOCAL||action==Action.REOPEN_LOCAL));
                Gesture gesture=trust.authorizeLocal(action,exact.scope.meeting,exact.scope.generation);
                ProductHebrewExecution.Request r=new ProductHebrewExecution.Request(gesture,exact.witness,exact.pack,exact.scope.generation);
                need(selected(p)&&action==r.action.action&&exact.scope.meeting.equals(r.meeting));p.request=r;p.result=null;p.returned=false;return r;
            }
            public HostLease openOnWorker(Offer exact,ProductHebrewExecution.Request request)throws Exception{
                requireWorker();Presentation p=live.get();need(selected(p)&&p.offered==exact&&p.request==request);
                return new Execution(shared(),p,request);
            }
            public boolean shareCurrent(Offer exact,ProductHebrewExecution.Request request){
                Presentation p=live.get();return selected(p)&&p.scope==exact.scope&&p.offered==exact&&p.request==request
                    &&request!=null&&request.reopen()&&!request.canceled();
            }
            public boolean publishShareCurrent(Offer exact,ProductHebrewExecution.Request request,Runnable publication){
                if(!shareCurrent(exact,request))return false;
                return trust.publishUnderCurrentAuthority(identity,()->{if(shareCurrent(exact,request))publication.run();})&&shareCurrent(exact,request);
            }
            public boolean publishCurrent(Offer exact,ProductHebrewExecution.Request request,LegacyTranscriptWorkerSpike.Result result,Runnable publication){
                Presentation p=live.get();if(!selected(p)||p.scope!=exact.scope)return false;
                if(request==null){if(exact.phase==ProductHebrewDetailSession.Phase.READY&&p.offered!=exact)return false;}
                else if(p.offered!=exact||p.request!=request||request.canceled()||!p.returned||p.result!=result)return false;
                return trust.publishUnderCurrentAuthority(identity,()->{if(selected(p)&&(request==null||p.request==request&&!request.canceled()))publication.run();})&&selected(p)&&(request==null||p.request==request&&!request.canceled());
            }
        };
    }
    /** UI-only explicit local disconnect. Retire presentation and all worker/
     * capture admission before any DB open or blocking work. The trusted
     * permit is exclusively the exact old gesture, not ordinary authority. */
    DisconnectTicket beginDisconnect()throws Exception{
        need(admitting());
        DisconnectPermit permit;try{permit=trust.authorizeDisconnect(identity);}catch(Exception uncertain){retirePresentationUi();throw uncertain;}
        if(permit==null){if(!fast())retirePresentationUi();return null;}
        // Even a malformed/unknown trust response is held once retirement
        // has been requested; no publication can race a later worker open.
        retirePresentationUi();
        DisconnectTicket ticket=new DisconnectTicket(identity,permit);disconnect=ticket;return ticket;
    }
    private void retirePresentationUi(){retirePresentation();invalidate(live.get());}
    private void retirePresentation(){
        retiring=true;Presentation p=live.get();if(p!=null&&p.request!=null)p.request.cancel();
    }
    private synchronized Shared existingForRetirement()throws Exception{
        need(worker());if(shared==null)shared=new Shared();return shared;
    }
    /** Consume only the sealed one-shot explicit old owner permit. If trust
     * already lost the exact permit, do not invent a disconnect event: retire
     * the previously bound epoch as owner-loss, without touching a new one. */
    DisconnectOutcome revokeLocal(DisconnectTicket ticket)throws Exception{
        need(worker()&&retiring&&disconnect==ticket&&ticket!=null&&ticket.enter());
        try{
            Shared db=existingForRetirement();
            synchronized(db.authority){
                if(!ticket.current()){db.authority.invalidateExact(identity);return DisconnectOutcome.OWNER_LOSS_RETIRED;}
                db.authority.revoke(ticket.gesture);return DisconnectOutcome.EXPLICIT_RETIRED;
            }
        }catch(Exception unavailable){try{Shared db=existingForRetirement();synchronized(db.authority){db.authority.invalidateExact(identity);}return DisconnectOutcome.OWNER_LOSS_RETIRED;}catch(Exception held){return DisconnectOutcome.HELD;}}
        finally{ticket.close();disconnect=null;}
    }
    void ownerLost()throws Exception{
        need(worker());retirePresentation();Shared db=existingForRetirement();
        synchronized(db.authority){db.authority.invalidateExact(identity);}
    }
    @Override public synchronized void close(){if(!worker())throw new IllegalStateException("dedicated_worker_required");closed=true;Presentation p=live.getAndSet(null);if(p!=null){if(p.request!=null)p.request.cancel();try{if(p.observation!=null)p.observation.close();}catch(Exception ignored){}}if(shared!=null){shared.store.close();shared=null;}}
}