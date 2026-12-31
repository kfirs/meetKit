package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** One-time explicit settings setup. No microphone, agent, download or
 * production authority. A separately approved owner/build host is required. */
final class ProductHebrewSetup {
    enum Result { VERIFIED_SETUP_RECEIPT, CANCELED, HELD }
    interface VerifiedInputs extends AutoCloseable {
        Identity identity();
        String distributionReceiptSha();
        /** Revalidate live owner, idle capture and exclusively verified pack lease. */
        boolean current()throws Exception;
        boolean claimCommit()throws Exception;
        @Override void close()throws Exception;
    }
    interface Host {
        LocalHebrewPilotAuthorization authority();
        /** Worker performs exact installed distribution and pack checks.
         * Receipt must remain unavailable until verified lease exists. */
        VerifiedInputs verifyAndInstall(State ticket,SealedAacPcm.Cancellation stop)throws Exception;
        default VerifiedInputs verifyInstalled(State existing,SealedAacPcm.Cancellation stop)throws Exception{return null;}
        /** Make exact verified Pack visible to transactional Authority
         * only while current inputs lease is held. No independent grant. */
        void stageVerified(VerifiedInputs inputs,Pack pack)throws Exception;
        void clearStaged();
    }
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("offline_hebrew_setup_held");}
    /** Claim is the boundary between cancellable preparation and SQLite
     * activation CAS. Cancel after claim returns false (receipt may commit). */
    static final class Attempt implements SealedAacPcm.Cancellation {
        private final AtomicInteger state=new AtomicInteger();
        public boolean canceled(){return state.get()==1;}
        boolean cancel(){return state.compareAndSet(0,1);}
        boolean claim(){return state.compareAndSet(0,2);}
    }
    static String receipt(Identity i,String install,String distribution)throws Exception{
        sha(distribution);
        String exact="meetmekit.product-local-hebrew-pack-receipt.v1\n"+i.owner+"\n"+i.installation+"\n"+i.packageName+"\n"+i.artifactSha+"\n"+i.signerSha+"\n"+i.authorityEpoch+"\n"+install+"\n"+MODEL+"\n"+AAR+"\n"+distribution;
        byte[] digest=MessageDigest.getInstance("SHA-256").digest(exact.getBytes(StandardCharsets.UTF_8));
        StringBuilder out=new StringBuilder(64);for(byte b:digest)out.append(String.format(java.util.Locale.ROOT,"%02x",b&255));return out.toString();
    }
    static Result run(Host h,Gesture gesture,Attempt attempt){
        if(h==null||gesture==null||attempt==null||gesture.source!=Source.LOCAL_OWNER_UI||gesture.action!=Action.ENABLE_LOCAL||gesture.meeting!=null)return Result.HELD;
        LocalHebrewPilotAuthorization a=null;State ticket=null;boolean finished=false,claimed=false;
        try{
            if(attempt.canceled())return Result.CANCELED;a=h.authority();need(a!=null);
            State existing=a.snapshot();
            if(existing.phase==Phase.ACTIVE){
                // A cold exact receipt can be verified without a new install,
                // new nonce write, revision, or pack identity. Never repair
                // or overwrite a changed existing receipt automatically.
                try(VerifiedInputs live=h.verifyInstalled(existing,attempt)){
                    need(live!=null&&existing.identity.same(live.identity())&&live.current()&&!attempt.canceled());
                    need(existing.pack.receiptSha.equals(receipt(existing.identity,existing.pack.packInstallId,live.distributionReceiptSha())));
                    need(existing.same(a.snapshot())&&live.current());
                    return Result.VERIFIED_SETUP_RECEIPT;
                }
            }
            ticket=a.beginSetup(gesture);need(ticket.phase==Phase.PREPARING);
            try(VerifiedInputs verified=h.verifyAndInstall(ticket,attempt)){
                need(verified!=null&&ticket.identity.same(verified.identity())&&verified.current()&&!attempt.canceled());
                String install=UUID.randomUUID().toString();Pack p=new Pack(ticket.identity,install,receipt(ticket.identity,install,verified.distributionReceiptSha()),MODEL,AAR);
                h.stageVerified(verified,p);need(verified.current()&&!attempt.canceled());
                if(!attempt.claim())return Result.CANCELED;
                claimed=true;need(verified.claimCommit());State committed=a.completeSetup(ticket);need(committed!=null&&committed.phase==Phase.ACTIVE&&committed.pack.same(p));
                finished=true;
                return Result.VERIFIED_SETUP_RECEIPT;
            }
        }catch(Exception|LinkageError unavailable){return attempt.canceled()&&!claimed?Result.CANCELED:Result.HELD;}
        finally{
            try{h.clearStaged();}catch(RuntimeException ignored){}
            // Cancellation/failed proof before CAS cannot leave a usable
            // ACTIVE epoch. Unknown commit after claim stays held; no retry.
            if(ticket!=null&&!finished&&!claimed)try{a.cancelSetup(ticket);}catch(Exception unavailable){/* PREPARING is unavailable even on cold reopen. */}
        }
    }
}
