package com.inpersonmeetkit.app;

import android.content.Context;
import android.os.Build;
import android.os.Looper;
import java.io.File;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Real Android platform adapters for the unregistered execution coordinator.
 * The remaining abstract binding owns trusted signer/owner/UI events, exact
 * installed distribution descriptor and serialized durable commit authority.
 * Do not instantiate from MainActivity or expand package qualification. */
abstract class AndroidProductHebrewExecutionHost implements ProductHebrewExecution.Host {
    interface DistributionLease extends ProductHebrewDistribution.Source,AutoCloseable{
        @Override void close()throws Exception;
    }
    private final Context context;
    AndroidProductHebrewExecutionHost(Context c){context=c.getApplicationContext();}
    abstract DistributionLease openApprovedDistribution(Identity expected)throws Exception;
    @Override public final boolean worker(){return Build.VERSION.SDK_INT>=29&&Looper.myLooper()!=Looper.getMainLooper();}
    void onCaptureExclusion(ProductHebrewExecution.CaptureLease lease)throws Exception{}
    @Override public final ProductHebrewExecution.CaptureLease acquireCaptureExclusion()throws Exception{AndroidProductHebrewCaptureLease lease=new AndroidProductHebrewCaptureLease(context);try{onCaptureExclusion(lease);return lease;}catch(Exception|LinkageError failure){try{lease.release(true);}catch(Exception cleanup){cleanup.addSuppressed(failure);throw new ProductHebrewExecution.UnknownRelease(cleanup);}throw failure;}}
    @Override public final ProductLocalCaptureProof.Source proofSource(){return new AndroidProductLocalCaptureSource(context);}
    @Override public final File meetingRoot()throws Exception{return LegacyCameraAdmission.trustedMeetingRoot(context.getFilesDir());}
    @Override public final File privateResultRoot()throws Exception{
        File f=context.getNoBackupFilesDir();need(f.isDirectory()&&CanonicalPhotoStaging.safe(f)&&f.getCanonicalFile().equals(f));return f;
    }
    @Override public final Object sourceMonitor(){return MeetingStore.class;}
    @Override public final LegacyTranscriptWorkerSpike.Descriptor openAudio(ProductLocalAudioWitness w,LegacyTranscriptSelectionSpike.Selection s,LegacyTranscriptSelectionSpike.Audio a)throws Exception{
        return LegacyAudioSealPlatform.openProductDescriptor(context,w,s,a);
    }
    @Override public final LegacyTranscriptWorkerSpike.Decoder decoder(){return new LegacyAndroidAacDecoderSpike();}
    @Override public final void syncResultDirectory(File exact)throws Exception{AndroidSelectedTranscriptDirectorySync.sync(exact.toPath());}
    @Override public final ProductHebrewExecution.VerifiedPack openExistingPack(State state,SealedAacPcm.Cancellation stop)throws Exception{
        need(worker()&&state!=null&&state.phase==Phase.ACTIVE&&context.getPackageName().equals(state.identity.packageName));
        DistributionLease dist=openApprovedDistribution(state.identity);need(dist!=null);
        LocalHebrewModelPack.Pack.VerifiedLease files=null;
        try{
            String approval=ProductHebrewDistribution.verify(dist,state.identity,stop);
            LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(privateResultRoot(),state.identity.owner);
            files=pack.leaseExisting(owner->state.identity.owner.equals(owner)&&dist.current()&&state.identity.same(dist.identity()),stop);
            LocalHebrewModelPack.Pack.VerifiedLease verified=files;
            return new ProductHebrewExecution.VerifiedPack(){
                boolean closed;
                public Identity identity(){return state.identity;}
                public String distributionReceiptSha(){return approval;}
                public boolean current()throws Exception{
                    if(closed||stop.canceled()||!dist.current()||!state.identity.same(dist.identity())||!approval.equals(dist.approvalReceiptSha()))return false;
                    for(String n:new String[]{"encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"})verified.exactFile(n);
                    return true;
                }
                public boolean claimCommit(){return false;} // setup is not writable here
                public LegacyTranscriptWorkerSpike.Runtime runtime(SealedAacPcm.Cancellation cancellation)throws Exception{
                    need(current());return new AndroidProductHebrewRuntime(verified,cancellation);
                }
                public void close()throws Exception{closed=true;try{verified.close();}finally{dist.close();}}
            };
        }catch(Exception|LinkageError unavailable){
            try{try{if(files!=null)files.close();}finally{dist.close();}}
            catch(Exception|LinkageError cleanup){cleanup.addSuppressed(unavailable);throw new ProductHebrewExecution.UnknownRelease(cleanup);}
            throw unavailable;
        }
    }
}
