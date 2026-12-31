package com.inpersonmeetkit.app;

import android.content.Context;
import android.os.SystemClock;
import android.os.Build;
import android.system.*;
import android.os.Process;
import java.io.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicReference;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Actual local-only trust producer behind explicit reviewed build pins.
 * No account or credential lookup. Never registered by normal app until
 * separately approved build config and owner provisioning. */
final class AndroidProductHebrewTrust implements ProductLocalHebrewBindings.Trust,AutoCloseable {
    private final AndroidProductHebrewIdentity.Installed installed;
    private final ProductHebrewTrustIssuance.LocalOwner owner;
    private final Identity identity;
    private final ProductHebrewTrustIssuance.Gestures gestures;
    private final boolean virgin;
    private volatile boolean retired;
    private volatile Warm warm;private final java.util.concurrent.locks.ReentrantLock packLock=new java.util.concurrent.locks.ReentrantLock();
    private long presentationEpoch=-1;private Runnable ownerInvalidated;
    private AndroidProductHebrewTrust(AndroidProductHebrewIdentity.Installed i,ProductHebrewTrustIssuance.LocalOwner owner,Identity identity,boolean first){
        installed=i;this.owner=owner;this.identity=identity;virgin=first;gestures=new ProductHebrewTrustIssuance.Gestures(identity,SystemClock::elapsedRealtime);
    }
    /** Explicit owner confirmation only; no startup factory, downloader,
     * recreation of missing DB or reuse of a retired epoch. */
    static AndroidProductHebrewTrust explicit(Context context,ProductHebrewTrustIssuance.Pins pins,ProductHebrewTrustIssuance.Tap tap,Gesture exactSetup,SealedAacPcm.Cancellation stop)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        need(pins!=null&&tap!=null&&stop!=null&&!stop.canceled()&&exactSetup!=null&&exactSetup.action==Action.ENABLE_LOCAL&&exactSetup.source==Source.LOCAL_OWNER_UI&&exactSetup.meeting==null);
        // Fresh consent is consumed at the action entry, before expensive APK
        // verification. Random IDs are memory-only until real pins pass.
        long now=SystemClock.elapsedRealtime();ProductHebrewTrustIssuance.Consent consent=ProductHebrewTrustIssuance.confirm(tap,now);
        AndroidProductHebrewIdentity.Installed installed=AndroidProductHebrewIdentity.verify(context,pins,stop);
        if(!AndroidProductHebrewIdentity.ownerExists(installed)){
            AndroidProductHebrewIdentity.requireVirginAuthorityStorage(installed);
            need(!stop.canceled());ProductHebrewTrustIssuance.LocalOwner proposed=ProductHebrewTrustIssuance.newLocalOwner(pins,consent);AndroidProductHebrewIdentity.createOwner(installed,proposed);
            AndroidProductHebrewTrust result=new AndroidProductHebrewTrust(installed,proposed,proposed.identity(1),true);result.gestures.adoptSetup(exactSetup,consent);return result;
        }
        ProductHebrewTrustIssuance.LocalOwner owner=AndroidProductHebrewIdentity.readOwner(installed);
        LocalHebrewPilotSqliteCore.EpochStatus status=epoch(installed.app,owner.identity(1));AndroidProductHebrewIdentity.noUnresolvedRetirement(installed,owner,status);
        // An explicit confirmed action may provision new exact higher epoch
        // only if prior one durably retired; no ordinary fast active pack
        // until the existing ENABLE/ACTIVE transaction actually completes.
        Identity selected;
        if(status.state!=null&&status.state.phase==Phase.ACTIVE){need(consent.take());selected=ProductHebrewTrustIssuance.coldActive(owner,status);}
        else if(status.state!=null&&status.state.phase==Phase.REVOKED&&status.observed==status.retired)
            selected=ProductHebrewTrustIssuance.regrantCandidate(owner,status,consent);
        else selected=ProductHebrewTrustIssuance.retryCandidate(owner,status,consent);
        need(!stop.canceled());AndroidProductHebrewTrust result=new AndroidProductHebrewTrust(installed,owner,selected,false);result.gestures.adoptSetup(exactSetup,consent);return result;
    }
    static AndroidProductHebrewTrust cold(Context context,ProductHebrewTrustIssuance.Pins pins,SealedAacPcm.Cancellation stop)throws Exception{
        if(pins==null)return null;
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        AndroidProductHebrewIdentity.Installed installed=AndroidProductHebrewIdentity.verify(context,pins,stop);
        if(!AndroidProductHebrewIdentity.ownerExists(installed))return null;
        ProductHebrewTrustIssuance.LocalOwner owner=AndroidProductHebrewIdentity.readOwner(installed);
        LocalHebrewPilotSqliteCore.EpochStatus status=epoch(installed.app,owner.identity(1));AndroidProductHebrewIdentity.noUnresolvedRetirement(installed,owner,status);Identity active=ProductHebrewTrustIssuance.coldActive(owner,status);
        AndroidProductHebrewTrust result=new AndroidProductHebrewTrust(installed,owner,active,false);
        try{result.warmCapturePack();return result;}catch(Exception|LinkageError failure){result.close();throw failure;}
    }
    private static LocalHebrewPilotSqliteCore.EpochStatus epoch(Context c,Identity expected)throws Exception{
        // Existing verified store only. This read-only evidence adapter
        // cannot authorize setup, original capture, processing or agent.
        try(AndroidLocalHebrewPilotSqliteStore store=new AndroidLocalHebrewPilotSqliteStore(c,expected,new LocalHebrewPilotSqliteCore.Evidence(){
            public Environment current(){return null;}
            public boolean authenticLocal(Gesture g,Identity i){return false;}
            public Witness originalWitness(String m){return null;}
        })){store.open(false);return store.epochStatus();}
    }
    public Identity fastIdentity(){return retired?null:identity;}
    public boolean currentFast(Identity expected){return !retired&&identity.same(expected);}
    public Identity currentApprovedOwner()throws Exception{
        try{need(!retired&&installed.current()&&Arrays.equals(owner.encode(),AndroidProductHebrewIdentity.readOwner(installed).encode()));return identity;}catch(Exception|LinkageError lost){retireOnLoss();throw lost;}
    }
    void retireOnLoss(){
        Runnable invalidated;
        synchronized(this){if(retired)return;retired=true;gestures.retire();presentationEpoch=-1;invalidated=ownerInvalidated;ownerInvalidated=null;}
        if(invalidated!=null)new android.os.Handler(android.os.Looper.getMainLooper()).post(invalidated);
        ProductHebrewTrustRegistry.ownerLost(this);
    }
    public String approvedDistributionReceiptSha(Identity expected)throws Exception{need(expected.same(currentApprovedOwner()));return installed.pins.distributionSha;}
    public boolean firstProvisioningApproved(Identity expected)throws Exception{
        need(expected.same(currentApprovedOwner()));
        File f=new File(installed.app.getNoBackupFilesDir(),"local-hebrew-pilot-authority-v1.sqlite");
        return virgin&&!f.exists(); // store itself enforces exact noncreating reopen and strict path
    }
    public synchronized Gesture authorizeLocal(Action action,String meeting,long generation)throws Exception{
        need(!retired&&(action==Action.ENABLE_LOCAL||warm!=null));
        return gestures.localTap(action,meeting,generation);
    }
    public boolean authenticLocalSetup(Gesture g,Identity i)throws Exception{return i.same(currentApprovedOwner())&&g.action==Action.ENABLE_LOCAL&&gestures.authentic(g,i);}
    public boolean authenticLocal(Gesture g,Identity i)throws Exception{return i.same(currentApprovedOwner())&&gestures.authentic(g,i);}
    public synchronized boolean authorizeOriginalCapture(LegacyStartGesture exact)throws Exception{return !retired&&warm!=null&&gestures.normalCapture(exact);}
    public synchronized ProductLocalHebrewBindings.DisconnectPermit authorizeDisconnect(Identity expected)throws Exception{
        need(currentFast(expected));ProductLocalHebrewBindings.DisconnectPermit sealed=gestures.disconnect();retired=true;return sealed;
    }
    /** Selection invalidations are process-local and journal/config epochs
     * must already change synchronously before asynchronously delivered UI. */
    public synchronized AutoCloseable observeInvalidation(Runnable callback){
        long expected=LocalChanges.BUS.journalEpoch();presentationEpoch=expected;ownerInvalidated=callback;
        LocalChangeBus.Subscription subscription=LocalChanges.BUS.subscribe(domains->{
            if((domains&(LocalChangeBus.JOURNAL|LocalChangeBus.CONFIG))!=0&&LocalChanges.BUS.journalEpoch()!=expected)callback.run();
        },callback::run);
        return ()->{subscription.close();synchronized(AndroidProductHebrewTrust.this){if(presentationEpoch==expected&&ownerInvalidated==callback){presentationEpoch=-1;ownerInvalidated=null;}}};
    }
    public synchronized boolean presentationCurrent(Identity expected){return currentFast(expected)&&presentationEpoch>=0&&presentationEpoch==LocalChanges.BUS.journalEpoch();}
    public synchronized boolean publishUnderCurrentAuthority(Identity expected,Runnable publication){
        if(!presentationCurrent(expected))return false;publication.run();return presentationCurrent(expected);
    }
    private static String modelStamp(File file)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        StructStat s=Os.lstat(file.getPath());need(OsConstants.S_ISREG(s.st_mode)&&s.st_uid==Process.myUid()&&s.st_nlink==1&&s.st_size>0);
        return s.st_dev+":"+s.st_ino+":"+s.st_size+":"+s.st_mtim.tv_sec+":"+s.st_mtim.tv_nsec+":"+s.st_ctim.tv_sec+":"+s.st_ctim.tv_nsec;
    }
    private final class Warm implements AutoCloseable {
        final Pack receipt;final AndroidProductHebrewSetupHost.Distribution distribution;final LocalHebrewModelPack.Pack.VerifiedLease lease;
        final Map<String,String> stamps=new LinkedHashMap<>();
        Warm(Pack p,AndroidProductHebrewSetupHost.Distribution d,LocalHebrewModelPack.Pack.VerifiedLease l)throws Exception{
            receipt=p;distribution=d;lease=l;
            for(String n:new String[]{"encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"})stamps.put(n,modelStamp(lease.exactFile(n)));
        }
        boolean current()throws Exception{
            if(retired||!distribution.current())return false;
            for(Map.Entry<String,String> entry:stamps.entrySet())if(!entry.getValue().equals(modelStamp(lease.exactFile(entry.getKey()))))return false;
            return true;
        }
        boolean retirementRecorded()throws Exception{
        need(retired);
        LocalHebrewPilotSqliteCore.EpochStatus e=epoch(installed.app,owner.identity(1));
        return ProductHebrewTrustIssuance.retirementRecorded(owner,identity,e);
    }
    public void close()throws Exception{try{lease.close();}finally{distribution.close();}}
    }
    /** Worker-only exact cold/after-setup recheck; no model installation.
     * Keep a verified private lease for fast original capture admission. */
    public void warmCapturePack()throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        packLock.lock();try{
        need(!retired&&identity.same(currentApprovedOwner())&&warm==null);
        LocalHebrewPilotSqliteCore.EpochStatus status=epoch(installed.app,owner.identity(1));AndroidProductHebrewIdentity.noUnresolvedRetirement(installed,owner,status);Identity live=ProductHebrewTrustIssuance.coldActive(owner,status);
        need(identity.same(live)&&status.state.pack!=null);
        AndroidProductHebrewSetupHost.Distribution dist=new AndroidProductHebrewSetupHost.Distribution(installed.app,this,identity,()->!retired&&installed.current());
        LocalHebrewModelPack.Pack.VerifiedLease lease=null;
        try{
            String approval=ProductHebrewDistribution.verify(dist,identity,()->retired);
            need(status.state.pack.receiptSha.equals(ProductHebrewSetup.receipt(identity,status.state.pack.packInstallId,approval)));
            LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(installed.app.getNoBackupFilesDir(),identity.owner);
            lease=pack.leaseExisting(tenant->identity.owner.equals(tenant)&&dist.current(),()->retired);
            Warm candidate=new Warm(status.state.pack,dist,lease);need(candidate.current());warm=candidate;
        }catch(Exception|LinkageError unavailable){try{if(lease!=null)lease.close();}finally{dist.close();}throw unavailable;}
    }finally{packLock.unlock();}}
    public Pack verifiedCapturePack(Identity expected)throws Exception{if(!packLock.tryLock())return null;try{
        Warm w=warm;if(!currentFast(expected)||w==null)return null;try{if(w.current())return w.receipt;retireOnLoss();return null;}catch(Exception|LinkageError lost){retireOnLoss();throw lost;}
    }finally{packLock.unlock();}}
    /** Worker only. Release before independent selected processing or
     * explicit re-verification; never overlap exclusive pack leases. */
    public void suspendCapturePack()throws Exception{packLock.lock();try{
        Warm w=warm;warm=null;if(w!=null)w.close();
    }finally{packLock.unlock();}}
    void persistRetirementIntent()throws Exception{need(retired);AndroidProductHebrewIdentity.markRetirement(installed,owner,identity);}
    boolean retirementRecorded()throws Exception{
        need(retired);
        LocalHebrewPilotSqliteCore.EpochStatus e=epoch(installed.app,owner.identity(1));
        return ProductHebrewTrustIssuance.retirementRecorded(owner,identity,e);
    }
    public void close()throws Exception{synchronized(this){retired=true;gestures.retire();}suspendCapturePack();}
}

