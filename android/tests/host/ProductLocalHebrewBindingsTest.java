package com.inpersonmeetkit.app;
import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;
import static com.inpersonmeetkit.app.ProductHebrewDetailSession.*;

/** Actual binding's UI-only/default-deny path with host Context double.
 * Trust is explicitly synthetic; worker/android runtime must never run. */
public final class ProductLocalHebrewBindingsTest {
    static final class Trust implements ProductLocalHebrewBindings.Trust {
        Identity id;boolean live=true,permitValid=true;Runnable callback;int taps,observes,closures;ProductLocalHebrewBindings.DisconnectPermit lastPermit;
        Trust()throws Exception{id=identity(1);}
        public Identity fastIdentity(){return live?id:null;}
        public boolean currentFast(Identity expected){return live&&expected.same(id);}
        public Gesture authorizeLocal(Action action,String meeting,long generation)throws Exception{taps++;return gesture(action,meeting);}
        public ProductLocalHebrewBindings.DisconnectPermit authorizeDisconnect(Identity expected)throws Exception{
            if(!currentFast(expected))return null;
            Gesture g=gesture(Action.DISCONNECT_LOCAL,null);Identity exact=id;live=false;
            return lastPermit=new ProductLocalHebrewBindings.DisconnectPermit(){
                public Identity identity(){return exact;}
                public Gesture gesture(){return g;}
                public boolean currentForRetirement(){return permitValid;}
            };
        }
        public AutoCloseable observeInvalidation(Runnable callback){this.callback=callback;observes++;return ()->{closures++;this.callback=null;};}
        public boolean publishUnderCurrentAuthority(Identity expected,Runnable publication){if(!currentFast(expected))return false;publication.run();return true;}
        public Identity currentApprovedOwner(){throw new AssertionError("worker authority on UI");}
        public String approvedDistributionReceiptSha(Identity expected){throw new AssertionError("distribution on UI");}
        public boolean authenticLocalSetup(Gesture g,Identity expected){throw new AssertionError("setup I/O on UI");}
        public boolean firstProvisioningApproved(Identity expected){throw new AssertionError("database on UI");}
        public boolean authenticLocal(Gesture g,Identity expected){throw new AssertionError("worker authority on UI");}
        public Pack verifiedCapturePack(Identity expected){throw new AssertionError("pack on UI");}
        void invalidate(){live=false;Runnable listener=callback;if(listener!=null)listener.run();}
    }
    private static void durableDisconnect(Path file,Context c,boolean explicit)throws Exception{
        setup(file);
        Trust t=new Trust();ProductLocalHebrewBindings b=ProductLocalHebrewBindings.qualified(c,t);
        Binding detail=b.detailBinding();Scope scope=new Scope(MID,1,false);AtomicInteger invalid=new AtomicInteger();detail.attach(scope,invalid::incrementAndGet);
        ProductLocalHebrewBindings.DisconnectTicket ticket=b.beginDisconnect();
        yes(ticket!=null&&!t.live&&!detail.current(scope)&&invalid.get()==1&&b.captureProvider()==null);
        if(!explicit)t.permitValid=false;
        yes(ticket.enter()&&!ticket.enter()&&ticket.current()==explicit);
        Gesture exact=t.lastPermit.gesture();yes(ticket.authentic(exact,t.id)==explicit&&!ticket.authentic(gesture(Action.DISCONNECT_LOCAL,null),t.id));
        java.util.concurrent.atomic.AtomicBoolean foreign=new java.util.concurrent.atomic.AtomicBoolean(true);
        Thread other=new Thread(()->{try{foreign.set(ticket.current());}catch(Exception denied){foreign.set(false);}});other.start();other.join(2000);yes(!foreign.get());
        LocalHebrewPilotSqliteCore.Evidence evidence=new LocalHebrewPilotSqliteCore.Evidence(){
            public Environment current()throws Exception{if(!ticket.current())throw new IOException("ordinary fast trust retired");return new Environment(t.id,null,false);}
            public boolean authenticLocal(Gesture g,Identity expected)throws Exception{return ticket.authentic(g,expected);}
            public Witness originalWitness(String m){return null;}
        };
        try(Jdbc db=new Jdbc(file,true)){
            LocalHebrewPilotSqliteCore core=new LocalHebrewPilotSqliteCore(db,evidence,t.id);core.verifyExisting();
            LocalHebrewPilotAuthorization a=ctrl(core);
            if(explicit)a.revoke(exact);else a.invalidateExact(t.id);
            yes(core.read().phase==LocalHebrewPilotAuthorization.Phase.REVOKED);
            yes(db.query("SELECT nonce FROM pilot_event WHERE action='DISCONNECT_LOCAL'",3).size()==(explicit?1:0));
        }finally{ticket.close();}
        yes(!ticket.current());
        F stale=new F(1,true);try(Jdbc db=new Jdbc(file,true)){
            LocalHebrewPilotSqliteCore core=core(db,stale,stale.i,false);deny(()->core.current());deny(()->ctrl(core).admitOriginalCapture(MID,gesture(Action.NORMAL_CAPTURE_START,MID)));
        }
    }
    private static void oldLossDoesNotRetireNew(Path file)throws Exception{
        setup(file);F f=new F(1,true);Identity old=f.i;
        try(Jdbc db=new Jdbc(file,true)){
            LocalHebrewPilotSqliteCore core=core(db,f,old,false);LocalHebrewPilotAuthorization a=ctrl(core);a.revoke(gesture(Action.DISCONNECT_LOCAL,null));
            f.i=identity(2);f.p=null;LocalHebrewPilotAuthorization.State stage=a.beginSetup(gesture(Action.ENABLE_LOCAL,null));f.p=new Pack(f.i,PACK,digest('c'),MODEL,AAR);
            LocalHebrewPilotAuthorization.State newer=a.completeSetup(stage);a.invalidateExact(old);yes(newer.same(a.snapshot())&&core.current().identity.same(f.i));
        }
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("binding-ui-synthetic-");
        try{
            Context c=new Context(root.toFile());yes(ProductLocalHebrewBindings.qualified(c,null)==null&&ProductLocalHebrewBindings.qualified(null,null)==null);
            Trust denied=new Trust();denied.live=false;yes(ProductLocalHebrewBindings.qualified(c,denied)==null);
            Trust trust=new Trust();ProductLocalHebrewBindings b=ProductLocalHebrewBindings.qualified(c,trust);yes(b!=null);
            ProductHebrewSetupPanel.Launch setup=b.setupFactory().authorizeLocalTap();yes(setup!=null&&setup.gesture().action==Action.ENABLE_LOCAL&&setup.gesture().meeting==null&&trust.taps==1);
            ProductLocalCaptureProof.Provider provider=b.captureProvider();yes(provider!=null&&provider.store()==null);
            Binding detail=b.detailBinding();Scope s=new Scope(MID,1,false);AtomicInteger invalidated=new AtomicInteger();
            detail.attach(s,invalidated::incrementAndGet);yes(detail.current(s)&&trust.observes==1);
            Scope other=new Scope(SECOND,2,false);yes(!detail.current(other));
            Offer forged=new Offer(s,ProductHebrewDetailSession.Phase.READY,digest('a'),digest('b'));deny(()->detail.authorizeTap(forged,Action.TRANSCRIBE_LOCAL));yes(trust.taps==1);
            AtomicInteger published=new AtomicInteger();Offer hold=new Offer(s,ProductHebrewDetailSession.Phase.HELD,null,null);
            yes(detail.publishCurrent(hold,null,null,published::incrementAndGet)&&published.get()==1);
            trust.invalidate();yes(!detail.current(s)&&invalidated.get()==1&&trust.closures==1);
            yes(!detail.publishCurrent(hold,null,null,published::incrementAndGet)&&published.get()==1&&b.captureProvider()==null);
            yes(b.setupFactory().authorizeLocalTap()==null&&trust.taps==1);
            // No file I/O while attaching, confirming or retiring UI binding.
            try(java.util.stream.Stream<Path> children=Files.list(root)){yes(children.findAny().isEmpty());}
            durableDisconnect(root.resolve("explicit.sqlite"),c,true);durableDisconnect(root.resolve("owner-loss.sqlite"),c,false);oldLossDoesNotRetireNew(root.resolve("newer.sqlite"));
            System.out.println("ProductLocalHebrewBindings actual UI + durable exact disconnect checks="+checks+" PASS");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.delete(p);}catch(IOException e){throw new UncheckedIOException(e);}});}}
    }
}