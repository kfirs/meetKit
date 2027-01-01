package com.inpersonmeetkit.app;

import android.content.Context;
import android.os.SystemClock;
import java.util.UUID;
import java.util.concurrent.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Default unavailable. Any future full APK SHA must be independently
 * authenticated detached release metadata, never embedded self-hash. */
final class ProductHebrewTrustRegistry {
    private static ProductHebrewTrustIssuance.Pins qualifiedBuildPins(){return null;}
    private static final class Active {
        final AndroidProductHebrewTrust trust;final ProductLocalHebrewBindings binding;
        Active(AndroidProductHebrewTrust t,ProductLocalHebrewBindings b){trust=t;binding=b;}
    }
    private static final ProductHebrewRegistryFence<Active> FENCE=new ProductHebrewRegistryFence<>();
    private static final Executor RETIRE_EXECUTOR=new ThreadPoolExecutor(0,1,30,TimeUnit.SECONDS,new SynchronousQueue<>(),r->{Thread t=new Thread(r,"local-hebrew-retire");t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy());
    private static final Executor EXECUTOR=new ThreadPoolExecutor(0,1,30,TimeUnit.SECONDS,new SynchronousQueue<>(),
        r->{Thread t=new Thread(r,"verified-local-hebrew-restore");t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy());
    static void restoreExisting(Context c){
        ProductHebrewTrustIssuance.Pins pins=qualifiedBuildPins();if(pins==null)return;
        ProductHebrewRegistryFence.View<Active> view=FENCE.available();if(view==null||view.active!=null)return;
        Context app=c.getApplicationContext();try{EXECUTOR.execute(()->{
            AndroidProductHebrewTrust trust=null;ProductLocalHebrewBindings binding=null;
            try{
                need(FENCE.current(view));trust=AndroidProductHebrewTrust.cold(app,pins,()->!FENCE.current(view));if(trust==null)return;
                binding=ProductLocalHebrewBindings.qualified(app,trust);need(binding!=null);
                if(FENCE.publish(view,new Active(trust,binding))==null){binding.close();trust.close();}
            }catch(Exception|LinkageError held){try{if(binding!=null)binding.close();}catch(Exception ignored){}try{if(trust!=null)trust.close();}catch(Exception ignored){}}
        });}catch(RejectedExecutionException held){/* never queue or retry */}
    }
    static ProductHebrewSetupPanel.Factory setup(Context c){
        ProductHebrewTrustIssuance.Pins pins=qualifiedBuildPins();if(pins==null)return null;
        ProductHebrewRegistryFence.View<Active> factoryView=FENCE.available();if(factoryView==null)return null;
        Context app=c.getApplicationContext();
        return new ProductHebrewSetupPanel.Factory(){
        volatile ProductHebrewRegistryFence.View<Active> expected=factoryView;
        public ProductHebrewSetupPanel.Launch authorizeLocalTap()throws Exception{
            ProductHebrewRegistryFence.View<Active> factoryView=expected;need(FENCE.current(factoryView));Active existing=factoryView.active;
            if(existing!=null){
                need(existing.trust.fastIdentity()!=null);
                ProductHebrewSetupPanel.Launch delegate=existing.binding.setupFactory().authorizeLocalTap();
                need(delegate!=null&&FENCE.current(factoryView));
                return new ProductHebrewSetupPanel.Launch(){
                    public Gesture gesture(){return delegate.gesture();}
                    public AndroidProductHebrewSetupHost openOnWorker()throws Exception{throw new IllegalStateException("cancellation_required");}
                    public AndroidProductHebrewSetupHost openOnWorker(SealedAacPcm.Cancellation stop)throws Exception{
                        need(FENCE.current(factoryView)&&!stop.canceled());return delegate.openOnWorker(()->stop.canceled()||!FENCE.current(factoryView));
                    }
                    public void completed(ProductHebrewSetup.Result result)throws Exception{
                        need(FENCE.current(factoryView));delegate.completed(result);need(FENCE.current(factoryView));
                    }
                    public boolean resultCurrent(){return FENCE.current(factoryView);}
                };
            }
            ProductHebrewTrustIssuance.Tap consent=new ProductHebrewTrustIssuance.Tap(SystemClock.elapsedRealtime());
            Gesture exact=new Gesture(Source.LOCAL_OWNER_UI,Action.ENABLE_LOCAL,UUID.randomUUID().toString(),null);
            return new ProductHebrewSetupPanel.Launch(){
                AndroidProductHebrewTrust trust;ProductLocalHebrewBindings binding;volatile ProductHebrewRegistryFence.View<Active> published;
                public Gesture gesture(){return exact;}
                public AndroidProductHebrewSetupHost openOnWorker()throws Exception{throw new IllegalStateException("cancellation_required");}
                public AndroidProductHebrewSetupHost openOnWorker(SealedAacPcm.Cancellation stop)throws Exception{
                    need(FENCE.current(factoryView)&&!stop.canceled());
                    trust=AndroidProductHebrewTrust.explicit(app,pins,consent,exact,()->stop.canceled()||!FENCE.current(factoryView));need(FENCE.current(factoryView)&&!stop.canceled());
                    binding=ProductLocalHebrewBindings.qualified(app,trust);need(binding!=null);
                    Identity identity=trust.currentApprovedOwner();
                    return new AndroidProductHebrewSetupHost(app,trust,identity,exact,trust.firstProvisioningApproved(identity));
                }
                public void completed(ProductHebrewSetup.Result result)throws Exception{
                    boolean accepted=false;
                    try{if(result==ProductHebrewSetup.Result.VERIFIED_SETUP_RECEIPT&&binding!=null&&trust!=null){
                        need(FENCE.current(factoryView));trust.warmCapturePack();published=FENCE.publish(factoryView,new Active(trust,binding));need(published!=null);expected=published;accepted=true;
                    }}finally{if(!accepted){try{if(binding!=null)binding.close();}finally{if(trust!=null)trust.close();}}}
                }
                public boolean resultCurrent(){return FENCE.current(published);}
            };
        }
        public boolean disconnectAvailable(){ProductHebrewRegistryFence.View<Active> v=expected;Active a=FENCE.current(v)?v.active:null;return a!=null&&a.trust.fastIdentity()!=null;}
        public void disconnectConfirmed()throws Exception{ProductHebrewTrustRegistry.disconnectConfirmed(expected);}
        };
    }
    static ProductLocalCaptureProof.Provider capture(){
        if(qualifiedBuildPins()==null)return null;ProductHebrewRegistryFence.View<Active> v=FENCE.available();Active a=v==null?null:v.active;return a==null?null:a.binding.captureProvider();
    }
    static ProductHebrewDetailSession.Binding detail(){
        if(qualifiedBuildPins()==null)return null;
        return new ProductHebrewDetailSession.Binding(){
            volatile ProductHebrewDetailSession.Binding exact;
            public void attach(ProductHebrewDetailSession.Scope s,Runnable invalidated){ProductHebrewRegistryFence.View<Active> v=FENCE.available();Active a=v==null?null:v.active;exact=a==null?null:a.binding.detailBinding();if(exact!=null)exact.attach(s,invalidated);}
            public void retire(ProductHebrewDetailSession.Scope s){ProductHebrewDetailSession.Binding e=exact;exact=null;if(e!=null)e.retire(s);}
            public boolean current(ProductHebrewDetailSession.Scope s){return exact!=null&&exact.current(s);}
            public ProductHebrewDetailSession.Offer inspect(ProductHebrewDetailSession.Scope s)throws Exception{need(exact!=null);return exact.inspect(s);}
            public ProductHebrewExecution.Request authorizeTap(ProductHebrewDetailSession.Offer o,Action a)throws Exception{need(exact!=null);return exact.authorizeTap(o,a);}
            public ProductHebrewDetailSession.HostLease openOnWorker(ProductHebrewDetailSession.Offer o,ProductHebrewExecution.Request r)throws Exception{need(exact!=null);return exact.openOnWorker(o,r);}
            public boolean publishCurrent(ProductHebrewDetailSession.Offer o,ProductHebrewExecution.Request r,LegacyTranscriptWorkerSpike.Result result,Runnable publication){return exact!=null&&exact.publishCurrent(o,r,result,publication);}
            public boolean shareCurrent(ProductHebrewDetailSession.Offer o,ProductHebrewExecution.Request r){ProductHebrewDetailSession.Binding e=exact;return e!=null&&e.shareCurrent(o,r)&&exact==e;}
            public boolean publishShareCurrent(ProductHebrewDetailSession.Offer o,ProductHebrewExecution.Request r,Runnable publish){ProductHebrewDetailSession.Binding e=exact;return e!=null&&e.publishShareCurrent(o,r,()->{if(exact==e)publish.run();})&&exact==e;}
        };
    }
    static void ownerLost(AndroidProductHebrewTrust trust){
        ProductHebrewRegistryFence.View<Active> v=FENCE.available();Active a=v==null?null:v.active;
        if(a==null||a.trust!=trust)return;
        ProductHebrewRegistryFence.View<Active> pending=FENCE.beginRetirement(a);if(pending==null)return;
        retireAsync(a,pending,null);
    }
    static void disconnectConfirmed(ProductHebrewRegistryFence.View<Active> v)throws Exception{
        if(qualifiedBuildPins()==null)return;need(FENCE.current(v));Active a=v.active;need(a!=null);
        ProductHebrewRegistryFence.View<Active> pending=FENCE.beginRetirement(a);need(pending!=null);
        ProductLocalHebrewBindings.DisconnectTicket ticket;
        try{ticket=a.binding.beginDisconnect();need(ticket!=null);}
        catch(Exception|LinkageError unknown){a.trust.retireOnLoss();retireAsync(a,pending,null);throw unknown;}
        retireAsync(a,pending,ticket);
    }
    private static void retireAsync(Active a,ProductHebrewRegistryFence.View<Active> pending,ProductLocalHebrewBindings.DisconnectTicket ticket){
        try{RETIRE_EXECUTOR.execute(()->{
            boolean known=false;
            try{
                try{a.trust.persistRetirementIntent();}catch(Exception ignored){}
                if(ticket==null){a.binding.ownerLost();known=true;}
                else known=a.binding.revokeLocal(ticket)!=ProductLocalHebrewBindings.DisconnectOutcome.HELD;
            }catch(Exception|LinkageError held){/* remain held */}
            finally{
                try{a.binding.close();}catch(Exception|LinkageError ignored){known=false;}
                try{a.trust.close();}catch(Exception|LinkageError ignored){known=false;}
                try{known=known&&a.trust.retirementRecorded();}catch(Exception|LinkageError held){known=false;}
                FENCE.completeRetirement(pending,known);
            }
        });}catch(RejectedExecutionException held){/* remain held, no automatic regrant */}
    }
}


