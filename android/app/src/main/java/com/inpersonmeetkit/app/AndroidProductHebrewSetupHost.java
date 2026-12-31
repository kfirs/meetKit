package com.inpersonmeetkit.app;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.os.Build;
import android.os.Process;
import android.system.*;
import java.io.*;
import java.nio.file.Path;
import java.util.zip.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Explicit one-time setup adapter for a future separately approved product.
 * No caller in normal app. Package string alone is not trust. */
final class AndroidProductHebrewSetupHost implements ProductHebrewSetup.Host,AutoCloseable {
    interface Binding {
        Identity currentApprovedOwner()throws Exception;
        String approvedDistributionReceiptSha(Identity expected)throws Exception;
        boolean authenticLocalSetup(Gesture gesture,Identity expected)throws Exception;
        boolean firstProvisioningApproved(Identity expected)throws Exception;
    }
    private final Context context;
    private final Binding binding;
    private final Identity expected;
    private final File privateRoot;
    private final AndroidLocalHebrewPilotSqliteStore store;
    private final LocalHebrewPilotAuthorization controller;
    private final LocalAudioProcessingGate.Lease setupLease;
    private volatile Inputs staged;
    private volatile Pack stagedPack;
    private boolean closed;
    AndroidProductHebrewSetupHost(Context c,Binding b,Identity i,Gesture click,boolean explicitCreateNew)throws Exception{
        if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
        context=c.getApplicationContext();binding=b;expected=i;privateRoot=context.getNoBackupFilesDir();
        need(Build.VERSION.SDK_INT>=29&&binding!=null&&expected!=null&&approvedOwner());
        need(click!=null&&click.action==Action.ENABLE_LOCAL&&click.source==Source.LOCAL_OWNER_UI&&click.meeting==null&&binding.authenticLocalSetup(click,expected));
        need(!explicitCreateNew||binding.firstProvisioningApproved(expected));
        setupLease=LocalAudioProcessingGate.begin(context,true);
        AndroidLocalHebrewPilotSqliteStore opened=null;
        try{opened=new AndroidLocalHebrewPilotSqliteStore(context,expected,new LocalHebrewPilotSqliteCore.Evidence(){
            public Environment current()throws Exception{
                need(currentOwner()&&LocalAudioProcessingGate.current(context,setupLease));Inputs x=staged;Pack p=stagedPack;
                return new Environment(expected,x!=null&&p!=null&&x.current()?p:null,CaptureService.processingQuiescent());
            }
            public boolean authenticLocal(Gesture g,Identity e)throws Exception{return currentOwner()&&expected.same(e)&&g.action==Action.ENABLE_LOCAL&&g.source==Source.LOCAL_OWNER_UI&&g.meeting==null&&g.nonce.equals(click.nonce)&&binding.authenticLocalSetup(g,e);}
            public Witness originalWitness(String meeting){return null;}
        });
        store=opened;store.open(explicitCreateNew);controller=new LocalHebrewPilotAuthorization(store,store);}
        catch(Exception|LinkageError failure){try{if(opened!=null)opened.close();}finally{LocalAudioProcessingGate.release(setupLease,true);}throw failure;}
    }
    private boolean currentOwner()throws Exception{return LocalAudioProcessingGate.currentFast(setupLease)&&approvedOwner();}
    private boolean approvedOwner()throws Exception{
        return !closed&&CaptureService.processingQuiescent()&&context.getPackageName().equals(expected.packageName)&&expected.same(binding.currentApprovedOwner());
    }
    @Override public LocalHebrewPilotAuthorization authority(){return controller;}
    interface CurrentOwner {boolean current()throws Exception;}
    static final class Distribution implements AndroidProductHebrewExecutionHost.DistributionLease {
        private final Context context;private final Binding binding;private final Identity expected;private final File privateRoot;private final CurrentOwner owner;
        private final File apk;private final String original,approved;
        private ZipFile zip;
        Distribution(Context context,Binding binding,Identity expected,CurrentOwner owner)throws Exception{
            if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
            this.context=context;this.binding=binding;this.expected=expected;this.owner=owner;privateRoot=context.getNoBackupFilesDir();
            ApplicationInfo app=context.getApplicationInfo();need(app.splitSourceDirs==null||app.splitSourceDirs.length==0);
            apk=new File(app.sourceDir);need(apk.isAbsolute()&&apk.getCanonicalFile().equals(apk));
            original=stamp();approved=sha(binding.approvedDistributionReceiptSha(expected));
        }
        private String stamp()throws Exception{
            if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");
            StructStat s=Os.lstat(apk.getPath());need(OsConstants.S_ISREG(s.st_mode)&&s.st_nlink==1&&s.st_size>0&&s.st_size<=ProductHebrewDistribution.MAX_APK_BYTES);
            return s.st_dev+":"+s.st_ino+":"+s.st_size+":"+s.st_mtim.tv_sec+":"+s.st_mtim.tv_nsec+":"+s.st_ctim.tv_sec+":"+s.st_ctim.tv_nsec;
        }
        public Identity identity()throws Exception{return binding.currentApprovedOwner();}
        public String approvalReceiptSha()throws Exception{return sha(binding.approvedDistributionReceiptSha(expected));}
        public boolean current()throws Exception{return owner.current()&&original.equals(stamp())&&approved.equals(approvalReceiptSha())&&apk.getPath().equals(context.getApplicationInfo().sourceDir);}
        public String abi(){return Process.is64Bit()&&Build.SUPPORTED_ABIS.length>0?Build.SUPPORTED_ABIS[0]:"";}
        public long freeBytes(){return privateRoot.getUsableSpace();}
        public InputStream artifact()throws Exception{need(current());return new FileInputStream(apk);}
        public InputStream entry(String fixed)throws Exception{
            need(current()); // whole approved artifact verified before ZIP entry reads
            if(zip==null)zip=new ZipFile(apk);
            need(zip.size()>0&&zip.size()<=8192);
            ZipEntry e=zip.getEntry(fixed);need(e!=null&&!e.isDirectory()&&fixed.equals(e.getName())&&e.getSize()>0);
            return zip.getInputStream(e);
        }
        public void close()throws IOException{if(zip!=null){zip.close();zip=null;}}
    }
    private final class Inputs implements ProductHebrewSetup.VerifiedInputs {
        final String approval;final Distribution distribution;final LocalHebrewModelPack.Pack.VerifiedLease lease;
        private final SealedAacPcm.Cancellation stop;
        private boolean ended;
        Inputs(String a,Distribution d,LocalHebrewModelPack.Pack.VerifiedLease l,SealedAacPcm.Cancellation stop){approval=a;distribution=d;lease=l;this.stop=stop;}
        public Identity identity(){return expected;}
        public String distributionReceiptSha(){return approval;}
        public boolean current()throws Exception{
            if(ended||stop.canceled()||!distribution.current())return false;
            for(String n:new String[]{"encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"})lease.exactFile(n);
            return true;
        }
        public boolean claimCommit()throws Exception{if(!current())return false;LocalAudioProcessingGate.claimPublication(context,setupLease);return current();}
        public void close()throws Exception{ended=true;try{lease.close();}finally{distribution.close();}}
    }
    @Override public ProductHebrewSetup.VerifiedInputs verifyAndInstall(State ticket,SealedAacPcm.Cancellation stop)throws Exception{
        need(ticket!=null&&ticket.phase==Phase.PREPARING&&expected.same(ticket.identity)&&currentOwner());
        Distribution dist=new Distribution(context,binding,expected,this::currentOwner);LocalHebrewModelPack.Pack.VerifiedLease lease=null;
        try{
            String approved=ProductHebrewDistribution.verify(dist,expected,stop);
            LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(privateRoot,expected.owner);
            LocalHebrewModelPack.Owner owner=tenant->expected.owner.equals(tenant)&&dist.current();
            pack.importPack("he",true,n->dist.entry("assets/models/"+n),owner,stop);lease=pack.lease(owner,stop);
            // Sync exact private hierarchy after the importer synced files
            // and atomically promoted staging, before writing SQLite receipt.
            Path base=privateRoot.toPath();Path top=base.resolve("local-model-pack-v1");Path tenant=top.resolve(expected.owner);
            AndroidSelectedTranscriptDirectorySync.sync(tenant.resolve("installed"));AndroidSelectedTranscriptDirectorySync.sync(tenant);AndroidSelectedTranscriptDirectorySync.sync(top);AndroidSelectedTranscriptDirectorySync.sync(base);
            Inputs result=new Inputs(approved,dist,lease,stop);need(result.current());return result;
        }catch(Exception|LinkageError unavailable){try{if(lease!=null)lease.close();}finally{dist.close();}throw unavailable;}
    }
    @Override public ProductHebrewSetup.VerifiedInputs verifyInstalled(State existing,SealedAacPcm.Cancellation stop)throws Exception{
        need(existing!=null&&existing.phase==Phase.ACTIVE&&expected.same(existing.identity)&&currentOwner());
        Distribution dist=new Distribution(context,binding,expected,this::currentOwner);LocalHebrewModelPack.Pack.VerifiedLease lease=null;
        try{
            String approved=ProductHebrewDistribution.verify(dist,expected,stop);
            LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(privateRoot,expected.owner);
            lease=pack.leaseExisting(tenant->expected.owner.equals(tenant)&&dist.current(),stop);
            Inputs result=new Inputs(approved,dist,lease,stop);need(result.current());return result;
        }catch(Exception|LinkageError unavailable){try{if(lease!=null)lease.close();}finally{dist.close();}throw unavailable;}
    }
    @Override public void stageVerified(ProductHebrewSetup.VerifiedInputs inputs,Pack pack)throws Exception{
        need(inputs instanceof Inputs&&inputs.identity().same(expected)&&pack.belongs(expected)&&inputs.current()&&staged==null&&stagedPack==null);
        staged=(Inputs)inputs;stagedPack=pack;
    }
    @Override public void clearStaged(){stagedPack=null;staged=null;}
    @Override public void close()throws Exception{clearStaged();closed=true;try{store.close();}finally{LocalAudioProcessingGate.release(setupLease,true);}}
}