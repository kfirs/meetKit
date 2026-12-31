package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.*;
import java.nio.file.Files;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptAdmissionSpike.*;

/** Debug-only product-shaped coordinator. Optional qualified native adapter is
 * provided by a separate isolated test APK recipe, absent in normal beta build.
 * No auto-install, inference or sharing. UI must hold and cancel exact request. */
final class LegacyTranscriptProductCoordinator {
    private static final LegacyTranscriptAdmissionSpike ADMISSION=new LegacyTranscriptAdmissionSpike();
    private static final String RUNTIME_CLASS="com.inpersonmeetkit.app.LegacyPinnedRuntimeSpike";
    private LegacyTranscriptProductCoordinator(){}
    static final class Request {
        private final AtomicBoolean canceled=new AtomicBoolean();
        private volatile LocalAudioProcessingGate.Lease lease;
        void cancel(){LocalAudioProcessingGate.cancel(lease);canceled.set(true);LocalAudioProcessingGate.cancel(lease);}
        boolean current(){LocalAudioProcessingGate.Lease l=lease;return !canceled.get()&&(l==null||!l.canceled());}
        boolean publicationClaimed(){LocalAudioProcessingGate.Lease l=lease;return l!=null&&l.publicationClaimed();}
    }
    static boolean available(Context context){
        if(!LegacyAudioSealPlatform.qualified(context))return false;
        try{return LegacyTranscriptWorkerSpike.Runtime.class.isAssignableFrom(Class.forName(RUNTIME_CLASS,false,context.getClassLoader()));}
        catch(Exception|LinkageError unavailable){return false;}
    }
    private static void current(Context c,Request request)throws Exception{
        need(request!=null&&request.current()&&LocalAudioProcessingGate.current(c,request.lease),"local_processing_canceled");
    }
    private static LocalAudioProcessingGate.Lease begin(Context c,Request r)throws Exception{
        need(available(c)&&r!=null&&r.current(),"native_runtime_unavailable");
        LocalAudioProcessingGate.Lease l=LocalAudioProcessingGate.begin(c,true);r.lease=l;
        if(!r.current()){LocalAudioProcessingGate.release(l,true);throw new InterruptedIOException("local_processing_canceled");}
        return l;
    }
    private static void directory(File f)throws Exception{
        need(CanonicalPhotoStaging.safe(f),"transcript_private_scope");if(!f.exists())need(f.mkdir(),"transcript_private_scope");need(f.isDirectory(),"transcript_private_scope");
    }
    static void installBundledPack(Context c,Request r)throws Exception{
        LocalAudioProcessingGate.Lease lease=begin(c,r);
        try{current(c,r);String install=LegacyAudioSealPlatform.provision(c,true);
            LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(c.getNoBackupFilesDir().getCanonicalFile(),install);
            JSONObject receipt=pack.importPack("he",true,n->c.getAssets().open("models/"+n),owner->install.equals(owner)&&r.current()&&LocalAudioProcessingGate.current(c,lease),()->!r.current()||lease.canceled());
            current(c,r);need("verified".equals(receipt.getString("state")),"model_pack_unavailable");
        }finally{LocalAudioProcessingGate.release(lease,true);}
    }
    static boolean fixturePackInstalled(Context c)throws Exception{
        String installation=LegacyAudioSealPlatform.installation(c);if(installation==null)return false;
        LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(c.getNoBackupFilesDir().getCanonicalFile(),installation);
        return "verified".equals(pack.verifyInstalled(owner->installation.equals(owner),()->false).getString("state"));
    }
    /** Caller invokes from explicit selected-meeting action off UI thread. No raw
     * paths, arbitrary file import or media transfer. Result remains private.
     * Returns null only for a current explicit reopen without a saved result. */
    static Result execute(Context c,String meeting,Request r,boolean reopen)throws Exception{
        LocalAudioProcessingGate.Lease lease=begin(c,r);
        try{return executeUnderLease(c,meeting,r,reopen,lease);}
        finally{LocalAudioProcessingGate.release(lease,!ADMISSION.processing()&&!ADMISSION.restartRequired());}
    }
    private static Result executeUnderLease(Context c,String meeting,Request r,boolean reopen,LocalAudioProcessingGate.Lease lease)throws Exception{
        LegacyTranscriptStoreAdapterSpike adapter=null;JobToken job=null;boolean entered=false;
        try{
            current(c,r);need(id(meeting),"selection_scope");
            String installation=LegacyAudioSealPlatform.installation(c);need(id(installation),"install_unavailable");
            File files=c.getFilesDir().getCanonicalFile(),backup=c.getNoBackupFilesDir().getCanonicalFile();
            File results=new File(backup,"legacy-transcript-v2"),ownerDir=new File(results,installation),recordDir=new File(ownerDir,meeting);
            if(reopen){if(!recordDir.exists())return null;need(CanonicalPhotoStaging.safe(results)&&CanonicalPhotoStaging.safe(ownerDir)&&CanonicalPhotoStaging.safe(recordDir),"transcript_private_scope");}
            else {directory(results);directory(ownerDir);directory(recordDir);}
            LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(backup,installation);
            if(!reopen){need("verified".equals(pack.verifyInstalled(owner->installation.equals(owner)&&r.current()&&LocalAudioProcessingGate.current(c,lease),()->!r.current()||lease.canceled()).getString("state")),"model_pack_unavailable");}
            adapter=new LegacyTranscriptStoreAdapterSpike(MeetingStore.class,new File(files,"meetings"),results,p->{
                current(c,r);need(p.installation.equals(installation)&&p.meeting.equals(meeting),"selection_stale");
                if(CaptureOwnership.provisionedOrRequired(c))need(!CaptureOwnership.current(c).abandoned.contains(meeting),"selection_abandoned");
                return LegacyAudioProvenance.readCurrent(c,p);
            },p->p.meeting.equals(meeting)&&p.installation.equals(installation)&&r.current()&&LocalAudioProcessingGate.currentFast(lease));
            // A cold reopen is an explicitly selected read-only operation; model
            // assets are not needed to verify immutable existing text.
            Permit permit=adapter.select(installation,meeting,true,r.current(),true);
            LegacyTranscriptWorkerSpike.TrustedAuthority authority=adapter.authority(permit);
            Selection exact=adapter.selection(permit);Source source=adapter.source(permit,exact);LegacyTranscriptSidecarSpike sidecar=adapter.sidecar(permit);
            if(reopen)return LegacyTranscriptWorkerSpike.reopen(exact,permit,authority,source,sidecar);
            LegacyTranscriptWorkerSpike.Runtime nativeRuntime=(LegacyTranscriptWorkerSpike.Runtime)Class.forName(RUNTIME_CLASS).getDeclaredConstructor(LocalHebrewModelPack.Pack.class).newInstance(pack);
            current(c,r);job=ADMISSION.begin(exact,permit,authority,true);entered=true;
            return LegacyTranscriptWorkerSpike.run(job,permit,ADMISSION,authority,source,new LegacyAndroidAacDecoderSpike(),nativeRuntime,sidecar,()->LocalAudioProcessingGate.claimPublication(c,lease));
        }finally{
            if(job!=null&&!entered){ADMISSION.cancel(job);ADMISSION.retireUnstarted(job);}
            if(adapter!=null)adapter.invalidate();
        }
    }
    /** Display result under a separate exact read lease acquired and verified on
     * the worker. UI can only inspect the lightweight cancel flag, never rehash. */
    static final class VerifiedDisplay implements AutoCloseable{
        final Result result;private final Request request;private final LocalAudioProcessingGate.Lease lease;private boolean closed;
        VerifiedDisplay(Result result,Request req,LocalAudioProcessingGate.Lease lease){this.result=result;request=req;this.lease=lease;}
        boolean publicationAllowed(){return request.current()&&LocalAudioProcessingGate.currentFast(lease)&&lease.claimPublication();}
        @Override public synchronized void close()throws Exception{if(!closed){closed=true;LocalAudioProcessingGate.release(lease,true);}}
    }
    static VerifiedDisplay openDisplay(Context c,String meeting,String version,Request req)throws Exception{
        LocalAudioProcessingGate.Lease lease=begin(c,req);boolean handedOff=false;
        try{Result result=executeUnderLease(c,meeting,req,true,lease);need(result!=null&&result.key.equals(version),"display_version_stale");
            current(c,req);VerifiedDisplay display=new VerifiedDisplay(result,req,lease);handedOff=true;return display;
        }finally{if(!handedOff)LocalAudioProcessingGate.release(lease,true);}
    }
    /** Exact selected-text read lease for an independent explicit consent and
     * handoff lane. No native inference opens, and no grant is issued. Capture
     * request cancels the lease; caller must check fresh projection off UI
     * before every external transfer/result acceptance boundary. */
    static final class HeldRead implements AutoCloseable{
        private final Context context;private final String meeting,sourceVersion;
        private final java.util.List<String> ids;private final Request request;private final LocalAudioProcessingGate.Lease lease;
        private final SelectedTranscriptProjection initial;private volatile boolean closed;
        private HeldRead(Context c,String meeting,String version,java.util.List<String> ids,Request req,LocalAudioProcessingGate.Lease l,SelectedTranscriptProjection p){
            context=c;this.meeting=meeting;sourceVersion=version;this.ids=java.util.Collections.unmodifiableList(new java.util.ArrayList<>(ids));request=req;lease=l;initial=p;
        }
        SelectedTranscriptProjection selected(){return initial;}
        boolean fastCurrent(SelectedTranscriptProjection expected){return !closed&&expected==initial&&request.current()&&LocalAudioProcessingGate.currentFast(lease);}
        // For the final UI publication only, after background current() succeeds.
        boolean publicationAllowed(){return request.current()&&LocalAudioProcessingGate.currentFast(lease)&&lease.claimPublication();}
        synchronized boolean current(SelectedTranscriptProjection expected)throws Exception{
            need(!closed&&expected!=null&&initial.same(expected),"selected_transcript_stale");
            LegacyTranscriptProductCoordinator.current(context,request);
            Result reopened=executeUnderLease(context,meeting,request,true,lease);
            LegacyTranscriptProductCoordinator.current(context,request);
            return initial.same(SelectedTranscriptProjection.fromCurrent(reopened,sourceVersion,ids));
        }
        /** Combined disposable journeytest only. First UI publication uses R2
         * claim; later UI actions are pinned under same current lease and must
         * synchronously retire if cancellation occurs. Worker revalidates exact
         * source before each network/persistence boundary. */
        boolean withPinnedPublication(SelectedTranscriptProjection expected,Runnable action)throws Exception{
            synchronized(MeetingStore.class){
                if(closed||!initial.same(expected)||!request.current()||!LocalAudioProcessingGate.currentFast(lease))return false;
                if(!lease.publicationClaimed()&&!lease.claimPublication())return false;
                if(!request.current()||!LocalAudioProcessingGate.currentFast(lease))return false;
                action.run();return !closed&&request.current()&&LocalAudioProcessingGate.currentFast(lease);
            }
        }
        void cancel(){request.cancel();}
        @Override public synchronized void close()throws Exception{if(!closed){closed=true;request.cancel();LocalAudioProcessingGate.release(lease,true);}}
    }
    static HeldRead openSelectedRead(Context c,String meeting,String version,java.util.List<String> ids,Request request)throws Exception{
        LocalAudioProcessingGate.Lease lease=begin(c,request);boolean handedOff=false;
        try{
            Result reopened=executeUnderLease(c,meeting,request,true,lease);
            SelectedTranscriptProjection projection=SelectedTranscriptProjection.fromCurrent(reopened,version,ids);
            current(c,request);HeldRead out=new HeldRead(c,meeting,version,ids,request,lease,projection);handedOff=true;return out;
        }finally{if(!handedOff)LocalAudioProcessingGate.release(lease,true);}
    }
}
