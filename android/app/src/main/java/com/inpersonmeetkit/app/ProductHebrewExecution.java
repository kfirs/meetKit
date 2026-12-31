package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.Permit;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.Selection;

/** Unregistered, explicit product-local processing coordinator. A separately
 * qualified owner/artifact/pack/gesture host is required; there is no default
 * host, activity, upload, agent, or journeytest authority. */
final class ProductHebrewExecution {
    /** Single atomic owner/poison state. Poison publication and relinquishing
     * the exact token are one CAS; a competing worker can never admit in the
     * gap between an earlier independent poison read and flight acquisition. */
    static final class Flight {
        static final class Token {private Token(){}}
        private static final Object POISONED=new Object();
        private final AtomicReference<Object> owner=new AtomicReference<>();
        Token enter(){Token ticket=new Token();return owner.compareAndSet(null,ticket)?ticket:null;}
        void release(Token ticket,boolean healthy)throws IOException{
            need(ticket!=null&&owner.compareAndSet(ticket,healthy?null:POISONED));
        }
    }
    private static final Flight FLIGHT=new Flight();
    static final class UnknownRelease extends IOException{UnknownRelease(Throwable why){super("product_processing_release_unknown",why);}}
    interface CaptureLease {
        boolean fast(); boolean current()throws Exception; void cancel();
        void claim()throws Exception; void release(boolean verified)throws Exception;
    }
    interface VerifiedPack extends ProductHebrewSetup.VerifiedInputs {
        LegacyTranscriptWorkerSpike.Runtime runtime(SealedAacPcm.Cancellation stop)throws Exception;
    }
    interface CommitWork<T>{T run()throws Exception;}
    interface Host {
        /** A dedicated worker, never the UI/main thread. */
        boolean worker();
        LocalHebrewPilotAuthorization authority();
        CaptureLease acquireCaptureExclusion()throws Exception;
        VerifiedPack openExistingPack(State state,SealedAacPcm.Cancellation stop)throws Exception;
        /** Expose exact pack receipt only while its verified lease is held. */
        void stagePack(VerifiedPack verified,Pack expected)throws Exception;
        void clearPack();
        ProductLocalAudioWitness.Store witnessStore();
        ProductLocalCaptureProof.Source proofSource();
        /** Lightweight current local selection/revision and cancellation check;
         * no storage/network I/O per sample/decoder callback. */
        boolean stillSelected(Request request);
        File meetingRoot()throws Exception; File privateResultRoot()throws Exception;
        Object sourceMonitor();
        /** Must open exact private descriptor and verify original writer stamp,
         * not a caller path or pathname-only identity. */
        Descriptor openAudio(ProductLocalAudioWitness original,Selection exact,LegacyTranscriptSelectionSpike.Audio audio)throws Exception;
        Decoder decoder()throws Exception;
        /** Actual current owner/pack/selection, journal and source mutation
         * exclusion through the synchronous work and durable fsync. May deny.
         * Do NOT implement as just callback invocation or in-memory claim. */
        <T>T withCurrentCommit(State expected,ProductLocalAudioWitness original,Request request,CommitWork<T> work)throws Exception;
        void syncResultDirectory(File exactPrivateDirectory)throws Exception;
    }
    static final class Request implements SealedAacPcm.Cancellation {
        final Gesture action;final String meeting,witnessSha,packReceipt;final long generation;
        private final AtomicBoolean started=new AtomicBoolean(), stop=new AtomicBoolean();
        private final AtomicInteger publication=new AtomicInteger();
        private volatile CaptureLease capture;private volatile LocalHebrewPilotAuthorization.Processing processing;
        Request(Gesture action,String witnessSha,String packReceipt,long selectionGeneration)throws IOException{
            need(action!=null&&action.source==LocalHebrewPilotAuthorization.Source.LOCAL_OWNER_UI&&(action.action==Action.TRANSCRIBE_LOCAL||action.action==Action.REOPEN_LOCAL)&&action.meeting!=null&&selectionGeneration>0);
            this.action=action;meeting=id(action.meeting);this.witnessSha=sha(witnessSha);this.packReceipt=sha(packReceipt);generation=selectionGeneration;
        }
        boolean reopen(){return action.action==Action.REOPEN_LOCAL;}
        public boolean canceled(){return stop.get();}
        void cancel(){publication.compareAndSet(0,1);stop.set(true);LocalHebrewPilotAuthorization.Processing p=processing;if(p!=null)p.cancel();CaptureLease c=capture;if(c!=null)c.cancel();}
        boolean claim(){return !canceled()&&publication.compareAndSet(0,2);}
        boolean claimed(){return publication.get()==2;}
    }
    private static void quick(Host h,Request r,CaptureLease c)throws IOException{
        need(!r.canceled()&&!Thread.currentThread().isInterrupted()&&h.stillSelected(r)&&c.fast());
    }
    private static void current(Host h,Request r,CaptureLease c,VerifiedPack pack,State expected,LocalHebrewPilotAuthorization a,LocalHebrewPilotAuthorization.Processing p)throws Exception{
        quick(h,r,c);need(c.current()&&pack.current()&&expected.same(a.snapshot())&&p.current());quick(h,r,c);
    }
    private static ProductLocalAudioWitness exactWitness(Host h,Request r,CaptureLease capture)throws Exception{
        quick(h,r,capture);
        Witness exact=ProductLocalCaptureProof.readVerified(h.witnessStore(),r.meeting,h.proofSource(),()->!r.canceled()&&capture.fast()&&h.stillSelected(r));
        ProductLocalAudioWitness packet=h.witnessStore().readOriginal(r.meeting);
        need(exact!=null&&packet!=null&&r.meeting.equals(packet.original.meeting)&&r.witnessSha.equals(exact.witnessSha)&&exact.same(packet.witness()));
        quick(h,r,capture);return packet;
    }
    private static VerifiedAudioCompletionSpike.Seal seal(ProductLocalAudioWitness packet)throws Exception{
        // Called only after trusted durable original witness, exact current
        // private source, actual release/descriptor metadata and full raw hash.
        List<VerifiedAudioCompletionSpike.Closed> rows=new ArrayList<>();
        for(LegacyAudioCompletionWriter.Closed c:packet.ordered)rows.add(VerifiedAudioCompletionSpike.afterValidatedClose(c.id,c.id+".m4a",c.sha,c.bytes,c.frames,c.rate,c.channels,true,true,true));
        VerifiedAudioCompletionSpike.Seal proof=VerifiedAudioCompletionSpike.atNormalFinish(packet.original.installation,packet.original.meeting,rows,true,true,true,true);
        need(packet.audioSealSha.equals(proof.digest));return proof;
    }
    private static File directory(File parent,String leaf,boolean create)throws Exception{
        need(parent!=null&&parent.isAbsolute()&&parent.getCanonicalFile().equals(parent)&&parent.isDirectory()&&!Files.isSymbolicLink(parent.toPath()));
        need(leaf!=null&&leaf.matches("[a-z0-9-]{1,128}"));
        File f=new File(parent,leaf);need(f.getCanonicalFile().equals(f)&&!Files.isSymbolicLink(f.toPath()));
        if(!f.exists()){if(!create)return null;need(f.mkdir());}
        need(f.isDirectory()&&!Files.isSymbolicLink(f.toPath()));return f;
    }
    static Result run(Host h,Request r)throws Exception{
        need(h!=null&&r!=null&&h.worker()&&!r.canceled()&&h.stillSelected(r)&&r.started.compareAndSet(false,true));
        final Flight.Token flight=FLIGHT.enter();need(flight!=null);
        CaptureLease capture=null;VerifiedPack pack=null;LocalHebrewPilotAuthorization.Processing processing=null;
        LegacyTranscriptStoreAdapterSpike adapter=null;LegacyTranscriptAdmissionSpike admission=new LegacyTranscriptAdmissionSpike();
        boolean healthy=true,staged=false;Exception cleanup=null;
        try{
            capture=h.acquireCaptureExclusion();final CaptureLease c=capture;need(c!=null);r.capture=c;quick(h,r,c);
            LocalHebrewPilotAuthorization a=h.authority();need(a!=null);
            State state=a.snapshot();
            need(state.phase==Phase.ACTIVE&&state.pack!=null&&state.pack.receiptSha.equals(r.packReceipt));
            pack=h.openExistingPack(state,r);final VerifiedPack verified=pack;
            need(verified!=null&&state.identity.same(verified.identity())&&verified.current());
            need(state.pack.receiptSha.equals(ProductHebrewSetup.receipt(state.identity,state.pack.packInstallId,verified.distributionReceiptSha())));
            staged=true;h.stagePack(verified,state.pack);
            need(state.same(a.snapshot()));ProductLocalAudioWitness packet=exactWitness(h,r,c);
            need(state.identity.sameLocalOwner(packet.original)&&state.identity.artifactSha.equals(packet.original.artifactSha));
            processing=a.beginLocal(packet.witness(),r.action,r.reopen());final LocalHebrewPilotAuthorization.Processing p=processing;r.processing=p;
            current(h,r,c,verified,state,a,p);
            VerifiedAudioCompletionSpike.Seal proof=seal(packet);
            // Scope includes exact product owner/build/epoch and verified pack
            // receipt; prior journeytest sidecars and other receipts never alias.
            boolean create=!r.reopen();
            File root=directory(h.privateResultRoot(),"product-hebrew-local-v1",create);
            if(root==null)return null;
            File owner=directory(root,state.identity.owner,create);if(owner==null)return null;
            File build=directory(owner,state.pack.receiptSha,create);if(build==null)return null;
            File original=directory(build,packet.witnessSha,create);if(original==null)return null;
            File install=directory(original,state.identity.installation,create);if(install==null)return null;
            File record=directory(install,r.meeting,create);if(record==null)return null;
            if(create){h.syncResultDirectory(install);h.syncResultDirectory(original);h.syncResultDirectory(build);h.syncResultDirectory(owner);h.syncResultDirectory(root);h.syncResultDirectory(h.privateResultRoot());}
            adapter=new LegacyTranscriptStoreAdapterSpike(h.sourceMonitor(),h.meetingRoot(),original,permit->{
                quick(h,r,c);need(permit.installation.equals(packet.original.installation)&&permit.meeting.equals(packet.original.meeting));
                ProductLocalAudioWitness live=h.witnessStore().readOriginal(r.meeting);
                need(live!=null&&Arrays.equals(packet.bytes(),live.bytes())&&h.proofSource().current(live,false));return proof;
            },permit->!r.canceled()&&c.fast()&&h.stillSelected(r));
            Permit permit=adapter.select(state.identity.installation,r.meeting,true,true,true);
            Selection exact=adapter.selection(permit);need(exact.verifiedClosedAudioSet&&!exact.cameraSourceRetained&&packet.manifestSha.equals(exact.sourceDigest)&&packet.audioSealSha.equals(exact.audioSeal));
            TrustedAuthority inner=adapter.authority(permit);
            TrustedAuthority pinned=new TrustedAuthority(){
                public LegacyTranscriptSelectionSpike.Snapshot current(Permit x)throws Exception{return inner.current(x);}
                public boolean currentLease(LegacyTranscriptAdmissionSpike.JobToken j)throws Exception{return !r.canceled()&&c.fast()&&h.stillSelected(r)&&inner.currentLease(j);}
                public <T>T withCurrent(Selection s,Permit x,CurrentWork<T> work)throws Exception{
                    final Thread caller=Thread.currentThread();AtomicBoolean open=new AtomicBoolean(true),entered=new AtomicBoolean(),finished=new AtomicBoolean();AtomicReference<T> issued=new AtomicReference<>();
                    T outcome;
                    try{outcome=h.withCurrentCommit(state,packet,r,()->{
                        need(Thread.currentThread()==caller&&open.get()&&entered.compareAndSet(false,true));
                        ProductHebrewExecution.current(h,r,c,verified,state,a,p);
                        need(Arrays.equals(packet.bytes(),exactWitness(h,r,c).bytes()));
                        T result=inner.withCurrent(s,x,work);
                        if(!r.reopen())need(r.claimed());
                        if(result!=null)h.syncResultDirectory(record);
                        issued.set(result);finished.set(true);return result;
                    });}finally{open.set(false);}
                    need(entered.get()&&finished.get()&&outcome==issued.get()&&(r.reopen()||r.claimed()));
                    return outcome;
                }
            };
            LegacyTranscriptWorkerSpike.Source source=(s,item)->{quick(h,r,c);need(s==exact&&s.ordered.contains(item));return h.openAudio(packet,s,item);};
            LegacyTranscriptSidecarSpike sidecar=adapter.sidecar(permit);
            if(r.reopen()){
                Result result=LegacyTranscriptWorkerSpike.reopen(exact,permit,pinned,source,sidecar);
                current(h,r,c,verified,state,a,p);return result;
            }
            Decoder decoder=h.decoder();LegacyTranscriptWorkerSpike.Runtime runtime=verified.runtime(r);need(decoder!=null&&runtime!=null);
            LegacyTranscriptAdmissionSpike.JobToken job=admission.begin(exact,permit,pinned,true);
            Result result=LegacyTranscriptWorkerSpike.run(job,permit,admission,pinned,source,decoder,runtime,sidecar,()->{
                current(h,r,c,verified,state,a,p);need(Arrays.equals(packet.bytes(),exactWitness(h,r,c).bytes()));
                need(r.claim()&&p.claim());c.claim();
            });
            current(h,r,c,verified,state,a,p);return result;
        }catch(UnknownRelease failure){healthy=false;throw failure;}finally{
            if(adapter!=null)adapter.invalidate();
            healthy=healthy&&!admission.processing()&&!admission.restartRequired();
            if(staged)try{h.clearPack();}catch(RuntimeException failure){healthy=false;cleanup=new IOException("pack_release_unknown",failure);}
            if(pack!=null)try{pack.close();}catch(Exception|LinkageError failure){healthy=false;cleanup=new IOException("pack_release_unknown",failure);}
            if(processing!=null)try{processing.release(healthy);}catch(Exception failure){healthy=false;cleanup=new IOException("processing_release_unknown",failure);}
            if(capture!=null)try{capture.release(healthy);}catch(Exception failure){healthy=false;cleanup=new IOException("capture_release_unknown",failure);}
            r.capture=null;r.processing=null;FLIGHT.release(flight,healthy);
            if(cleanup!=null)throw cleanup;
        }
    }
}
