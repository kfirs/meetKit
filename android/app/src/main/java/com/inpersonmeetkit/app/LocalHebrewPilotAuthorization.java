package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.Objects;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Pure unregistered product-local authority contract. No Android, files,
 * credentials, UI, network, storage, native recorder or test-package caller.
 * Host adapters MUST obtain qualified build/owner/pack and original D1
 * witness from trusted product authorities, not user-supplied metadata.
 * Exactly one coordinator per product process; all state/lease ops off UI.
 * In-memory claim is NOT a durable sidecar commit; future product store must
 * linearize these checks with its actual owner/idle/cancel transaction.
 */
final class LocalHebrewPilotAuthorization {
    static final String CHANNEL="product-internal-local-hebrew-v1";
    static final String MODEL="6c07526ebfdfc71d12ed4ce6aaebe32774a2613a";
    static final String AAR="1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc";

    enum Phase { DISABLED, PREPARING, ACTIVE, REVOKED }
    enum Action { ENABLE_LOCAL, NORMAL_CAPTURE_START, TRANSCRIBE_LOCAL, REOPEN_LOCAL, DISCONNECT_LOCAL }
    enum Source { LOCAL_OWNER_UI, AGENT, RESTORE, AUTOMATIC }
    static void need(boolean ok)throws IOException{if(!ok)throw new IOException("local_pilot_unavailable");}
    static String id(String s)throws IOException{
        try{need(s!=null&&UUID.fromString(s).toString().equals(s)&&!s.equals("00000000-0000-0000-0000-000000000000"));return s;}
        catch(IllegalArgumentException e){throw new IOException("local_pilot_unavailable");}
    }
    static String sha(String s)throws IOException{need(s!=null&&s.matches("[0-9a-f]{64}"));return s;}

    /** Only the trusted host may construct this after independently checking
     * exact approved package/artifact/signer/flavor, not from package alone. */
    static final class Identity {
        final String owner,installation,packageName,artifactSha,signerSha;
        final long authorityEpoch;
        Identity(String owner,String installation,String channel,String packageName,String artifact,String signer,long epoch)throws IOException{
            this.owner=id(owner);this.installation=id(installation);
            need(CHANNEL.equals(channel)&&packageName!=null&&packageName.matches("[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)+")&&!packageName.endsWith(".journeytest"));
            this.packageName=packageName;artifactSha=sha(artifact);signerSha=sha(signer);need(epoch>0);authorityEpoch=epoch;
        }
        boolean same(Identity x){return x!=null&&owner.equals(x.owner)&&installation.equals(x.installation)&&packageName.equals(x.packageName)
            &&artifactSha.equals(x.artifactSha)&&signerSha.equals(x.signerSha)&&authorityEpoch==x.authorityEpoch;}
        boolean sameLocalOwner(CaptureAdmission x){return x!=null&&owner.equals(x.owner)&&installation.equals(x.installation)&&packageName.equals(x.packageName)&&signerSha.equals(x.signerSha);}
    }
    /** Verified current private pack receipt, not a file existence flag.
     * packInstallId is unique per successful verified installation; no ABA.
     * receiptSha binds the exact immutable product model/byte receipt. */
    static final class Pack {
        final String owner,installation,packInstallId,receiptSha;
        Pack(Identity identity,String install,String receipt,String model,String aar)throws IOException{
            need(identity!=null&&MODEL.equals(model)&&AAR.equals(aar));owner=identity.owner;installation=identity.installation;packInstallId=id(install);receiptSha=sha(receipt);
        }
        boolean belongs(Identity x){return x!=null&&owner.equals(x.owner)&&installation.equals(x.installation);}
        boolean same(Pack x){return x!=null&&owner.equals(x.owner)&&installation.equals(x.installation)&&packInstallId.equals(x.packInstallId)&&receiptSha.equals(x.receiptSha);}
    }
    static final class Environment {
        final Identity identity;final Pack pack;final boolean idle;
        Environment(Identity identity,Pack verifiedPack,boolean idle)throws IOException{
            need(identity!=null&&(verifiedPack==null||verifiedPack.belongs(identity)));this.identity=identity;pack=verifiedPack;this.idle=idle;
        }
    }
    /** Metadata receipt, persist only through reviewed private journal.
     * No credentials, paths, text, raw audio, external recipient or grant. */
    static final class State {
        final long revision;final Phase phase;final Identity identity;final Pack pack;
        private State(long revision,Phase phase,Identity identity,Pack pack){
            this.revision=revision;this.phase=phase;this.identity=identity;this.pack=pack;
        }
        boolean same(State x){
            return x!=null&&revision==x.revision&&phase==x.phase
                &&(identity==null?x.identity==null:identity.same(x.identity))
                &&(pack==null?x.pack==null:pack.same(x.pack));
        }
    }
    /** One fresh approved local event. Host consume() must reject replay,
     * stale selection, wrong action and non-local sources; mere nonce is
     * not authorization. */
    static final class Gesture {
        final Source source;final Action action;final String nonce,meeting;
        Gesture(Source source,Action action,String nonce,String meeting)throws IOException{
            need(source!=null&&action!=null);this.source=source;this.action=action;this.nonce=id(nonce);
            this.meeting=meeting==null?null:id(meeting);
        }
    }
    /** Captured by trusted original normal-Begin path, before audio opens.
     * Never manufacture retrospectively from current settings or manifest.
     * The activation revision is historical, not current inference consent. */
    static final class CaptureAdmission {
        final String owner,installation,packageName,meeting,beginNonce,artifactSha,signerSha;
        final long authorityEpoch,activationRevision;
        private CaptureAdmission(Identity identity,String meeting,String beginNonce,long revision){
            owner=identity.owner;installation=identity.installation;packageName=identity.packageName;this.meeting=meeting;this.beginNonce=beginNonce;
            artifactSha=identity.artifactSha;signerSha=identity.signerSha;authorityEpoch=identity.authorityEpoch;activationRevision=revision;
        }
        boolean same(CaptureAdmission x){return x!=null&&owner.equals(x.owner)&&installation.equals(x.installation)&&meeting.equals(x.meeting)
            &&packageName.equals(x.packageName)&&beginNonce.equals(x.beginNonce)&&artifactSha.equals(x.artifactSha)&&signerSha.equals(x.signerSha)
            &&authorityEpoch==x.authorityEpoch&&activationRevision==x.activationRevision;}
    }
    /** Returned only by separate trusted original writer/provenance adapter,
     * after exact same descriptor/D1 normal Finish checks. No receipt writer,
     * reconstruction, import or raw path API here. Command/manifest JSON,
     * ordinary finished state, synthetic receipt and old installation fail.
     * Adapter MUST authenticate the admission as the original Begin event,
     * and exact witness plus current sealed manifest/original bytes. */
    static final class Witness {
        final CaptureAdmission original;final String manifestSha,audioSealSha,witnessSha;
        Witness(CaptureAdmission original,String manifest,String seal,String witness)throws IOException{
            need(original!=null);this.original=original;manifestSha=sha(manifest);audioSealSha=sha(seal);witnessSha=sha(witness);
        }
        boolean same(Witness x){return x!=null&&original.same(x.original)&&manifestSha.equals(x.manifestSha)
            &&audioSealSha.equals(x.audioSealSha)&&witnessSha.equals(x.witnessSha);}
    }
    interface CaptureFence { boolean current(); boolean claim(); }
    interface Authority {
        default boolean consumeCapture(Gesture g,Identity expected,CaptureFence fence)throws Exception{return false;}
        /** Fresh authentic product trust + current owner/install/epoch +
         * exact complete verified private pack (null if not available). */
        Environment current()throws Exception;
        /** Consume exact local action once, bind owner/installation/current
         * view and selected meeting. NORMAL_CAPTURE_START is existing fresh
         * normal consent/admission, not a separate recording command. */
        boolean consume(Gesture gesture,Identity expected)throws Exception;
        /** Trusted durable monotonic retirement of this exact pilot epoch,
         * idempotent for already retired epochs. Must never reissue an old
         * epoch after success. Uncertain retirement must hold current()
         * until reconciled. This is local authority only, no network. */
        void retire(Identity previous)throws Exception;
        /** Unknown local pilot epoch on an authority-loss event: trusted host
         * must durably refuse pilot authority until explicit reconciliation;
         * even uncertain acknowledgement must hold current(). Not a request to delete data or revoke another account. */
        void holdUnknownPilot()throws Exception;
        /** Trusted normal-Finish witness with original capture admission,
         * current exact source hash and owner. Null/throw = unavailable. */
        Witness originalWitness(String meeting)throws Exception;
    }
    /** Trusted journal decoding seam only; creates metadata, not an active
     * grant. Caller must verify canonical bounded private storage and exact
     * owner/epoch/pack through Authority on every operation. */
    static State decodeJournalMetadata(long revision,Phase phase,Identity identity,Pack pack)throws IOException{
        State s=new State(revision,phase,identity,pack);valid(s);return s;
    }
    /** Trusted durable metadata journal contract, unimplemented here.
     * CAS is linearizable, never rolls back/reuses a revision. Null denotes
     * never provisioned; caller never infers a grant from an absent row.
     * Actual Android journal/codec/owner and power-loss qualification separate. */
    interface Journal {
        State read()throws Exception;
        boolean compareAndSet(long expectedRevision,State next)throws Exception;
    }
    private final Authority authority;
    private final Journal journal;
    private State state=new State(0,Phase.DISABLED,null,null);
    private Processing active;
    private State setupTicket;
    private boolean releaseUnknown,journalHeld;
    LocalHebrewPilotAuthorization(Authority authority,Journal journal)throws Exception{
        this.authority=Objects.requireNonNull(authority);this.journal=Objects.requireNonNull(journal);refresh();
    }
    private static void valid(State s)throws IOException{
        need(s!=null&&s.revision>=0&&s.phase!=null);
        switch(s.phase){
            case DISABLED:need(s.revision==0&&s.identity==null&&s.pack==null);break;
            case PREPARING:need(s.revision>0&&s.identity!=null&&s.pack==null);break;
            case ACTIVE:need(s.revision>0&&s.identity!=null&&s.pack!=null&&s.pack.belongs(s.identity));break;
            case REVOKED:need(s.revision>0&&s.identity==null&&s.pack==null);break;
        }
    }
    private void holdJournal(){journalHeld=true;if(active!=null)active.cancel();}
    private void refresh()throws Exception{
        need(!journalHeld);
        try{
            State found=journal.read();
            if(found==null)found=new State(0,Phase.DISABLED,null,null);
            valid(found);
            need(found.revision>=state.revision);
            if(found.revision==state.revision)need(state.same(found));
            else {if(active!=null)active.cancel();setupTicket=null;state=found;}
        }catch(Exception failure){holdJournal();throw failure;}
    }
    synchronized State snapshot()throws Exception{refresh();return state;}
    private State next(Phase p,Identity i,Pack pack)throws Exception{
        State accepted=state;
        try{
            State n=new State(Math.addExact(accepted.revision,1),p,i,pack);valid(n);
            need(journal.compareAndSet(accepted.revision,n));
            need(n.same(journal.read()));state=n;return n;
        }catch(Exception failure){holdJournal();throw failure;}
    }
    private Environment current()throws Exception{Environment e=authority.current();need(e!=null&&e.identity!=null);return e;}
    private void consume(Gesture g,Action action,String meeting,Identity expected)throws Exception{
        need(g!=null&&g.source==Source.LOCAL_OWNER_UI&&g.action==action&&Objects.equals(g.meeting,meeting));
        need(authority.consume(g,expected)&&expected.same(current().identity));
    }
    private boolean applicable(State s,Environment e){
        return s.phase==Phase.ACTIVE&&s.identity.same(e.identity)&&s.pack.same(e.pack);
    }
    private Environment activeNow()throws Exception{
        refresh();State held=state;Environment e=current();refresh();need(state==held&&applicable(state,e)&&!releaseUnknown);return e;
    }

    /** Stage before verifier/import work. No model import or install occurs here.
     * An existing trusted state is invalidated on new explicit setup. */
    synchronized State beginSetup(Gesture g)throws Exception{
        refresh();State accepted=state;
        Environment e=current();need(e.idle&&active==null&&!releaseUnknown&&(state.phase!=Phase.PREPARING||setupTicket==null));
        need(!applicable(state,e));consume(g,Action.ENABLE_LOCAL,null,e.identity);
        Environment after=current();refresh();
        need(state==accepted&&active==null&&!releaseUnknown&&after.idle&&e.identity.same(after.identity));
        return setupTicket=next(Phase.PREPARING,e.identity,null);
    }
    /** Only current, exact staged setup and complete verified pack can commit.
     * Stale callback, owner/build/epoch swap, canceled or replaced setup holds. */
    synchronized State completeSetup(State ticket)throws Exception{
        refresh();need(ticket!=null&&ticket==state&&ticket==setupTicket&&ticket.phase==Phase.PREPARING&&!releaseUnknown&&active==null);
        Environment e=current();need(e.idle&&ticket.identity.same(e.identity)&&e.pack!=null);
        Environment after=current();refresh();need(ticket==state&&ticket==setupTicket&&after.idle&&e.identity.same(after.identity)&&e.pack.same(after.pack));
        State result=next(Phase.ACTIVE,e.identity,e.pack);setupTicket=null;return result;
    }
    synchronized void cancelSetup(State ticket)throws Exception{
        refresh();need(ticket!=null&&ticket==state&&ticket==setupTicket&&ticket.phase==Phase.PREPARING);setupTicket=null;next(Phase.REVOKED,null,null);
    }
    private void retireExact(Identity previous)throws Exception {
        if(active!=null)active.cancel();
        setupTicket=null;
        try{
            need(previous!=null);
            authority.retire(previous);
            Environment after=null;try{after=authority.current();}catch(Exception unavailable){}
            need(after==null||!previous.same(after.identity));
        }catch(Exception failure){holdJournal();throw failure;}
    }
    private void revokeJournal(Identity previous)throws Exception{
        // Only now read/CAS metadata: the consumed epoch is already retired.
        // Never overwrite a different newly staged/active owner epoch found
        // during reentrant callbacks or recovery.
        refresh();need(state.identity==null||previous!=null&&previous.same(state.identity));
        next(Phase.REVOKED,null,null);
    }
    /** Trusted owner/authority loss. Retire the cached exact epoch before
     * ANY fallible journal access. If no known identity and read fails, hold
     * unknown pilot authority durably until trusted reconciliation. */
    synchronized void invalidate()throws Exception{
        if(active!=null)active.cancel();
        setupTicket=null;
        Identity previous=state.identity;
        if(previous!=null){retireExact(previous);revokeJournal(previous);return;}
        try{refresh();}
        catch(Exception uncertain){
            // No cached identity. Must not let a subsequent cold read revive
            // an unknown ACTIVE epoch on a failed authority-loss transition.
            try{authority.holdUnknownPilot();}catch(Exception held){uncertain.addSuppressed(held);}
            throw uncertain;
        }
        previous=state.identity;
        if(previous!=null)retireExact(previous);
        revokeJournal(previous);
    }
    /** Trusted external loss of this exact formerly bound owner epoch.
     * Retire the old epoch even if a newer same-owner revision exists, but
     * never rewrite or retire the newer identity. Unknown failure holds. */
    synchronized void invalidateExact(Identity previous)throws Exception{
        need(previous!=null);
        if(state.identity!=null&&state.identity.same(previous)){if(active!=null)active.cancel();setupTicket=null;}
        try{
            authority.retire(previous);
            Environment after=null;try{after=authority.current();}catch(Exception unavailable){}
            need(after==null||!previous.same(after.identity));
            refresh();
            if(state.phase!=Phase.REVOKED&&(state.identity==null||previous.same(state.identity)))revokeJournal(previous);
        }catch(Exception failure){holdJournal();throw failure;}
    }
    synchronized void revoke(Gesture g)throws Exception{
        Environment e=current();
        need(g!=null&&g.source==Source.LOCAL_OWNER_UI&&g.action==Action.DISCONNECT_LOCAL&&g.meeting==null);
        // A consumed local disconnect intent is bound to this exact epoch.
        // Do not call generic consume's fallible post-check or refresh before
        // retirement; even if owner changed, retire ONLY the consumed epoch.
        boolean consumed;
        try{consumed=authority.consume(g,e.identity);}
        catch(Exception uncertain){
            // The trusted event may have been consumed before its reply was
            // lost. No durable revoke success claim; hold the pilot gate
            // across cold read rather than silently revive prior ACTIVE.
            holdJournal();setupTicket=null;
            try{authority.holdUnknownPilot();}catch(Exception held){uncertain.addSuppressed(held);}
            throw uncertain;
        }
        need(consumed); // definite false is not authority to retire an epoch
        retireExact(e.identity);
        revokeJournal(e.identity);
    }
    synchronized CaptureAdmission admitOriginalCapture(String meeting,Gesture g)throws Exception{
        meeting=id(meeting);Environment e=activeNow();State accepted=state;
        need(active==null);consume(g,Action.NORMAL_CAPTURE_START,meeting,e.identity);
        // Model removal after capture admission does not change writer's original
        // evidence; later local inference still needs a current active pack.
        Environment after=activeNow();need(state==accepted&&active==null&&e.identity.same(after.identity)&&e.pack.same(after.pack));
        return new CaptureAdmission(e.identity,meeting,g.nonce,accepted.revision);
    }
    synchronized CaptureAdmission admitOriginalCapture(String meeting,Gesture g,CaptureFence fence)throws Exception{
        meeting=id(meeting);Environment e=activeNow();State accepted=state;
        need(active==null&&fence.current()&&g!=null&&g.source==Source.LOCAL_OWNER_UI&&g.action==Action.NORMAL_CAPTURE_START&&meeting.equals(g.meeting));
        need(authority.consumeCapture(g,e.identity,fence)&&fence.current());
        Environment after=activeNow();need(state==accepted&&active==null&&e.identity.same(after.identity)&&e.pack.same(after.pack)&&fence.current());
        return new CaptureAdmission(e.identity,meeting,g.nonce,accepted.revision);
    }
    static CaptureAdmission decodeOriginalAdmission(Identity identity,String meeting,String nonce,long revision)throws IOException{
        need(identity!=null&&revision>0);return new CaptureAdmission(identity,id(meeting),id(nonce),revision);
    }
    private Witness witness(Identity identity,Witness expected)throws Exception{
        need(expected!=null&&identity.sameLocalOwner(expected.original));
        Witness live=authority.originalWitness(expected.original.meeting);
        need(expected.same(live));return live;
    }
    /** No current pack, prior D1, current exact source or explicit local action
     * => no local processing. No external-agent path, no permission widening. */
    synchronized Processing beginLocal(Witness expected,Gesture g,boolean reopen)throws Exception{
        Environment e=activeNow();State accepted=state;need(e.idle&&active==null);
        Witness live=witness(e.identity,expected);refresh();need(state==accepted&&active==null);
        consume(g,reopen?Action.REOPEN_LOCAL:Action.TRANSCRIBE_LOCAL,live.original.meeting,e.identity);
        Environment after=activeNow();need(state==accepted&&after.idle&&e.identity.same(after.identity)&&e.pack.same(after.pack));
        witness(after.identity,live);Environment verified=activeNow();need(verified.idle&&state==accepted&&active==null&&after.identity.same(verified.identity)&&after.pack.same(verified.pack));
        return active=new Processing(accepted,live,reopen);
    }
    final class Processing {
        private final State accepted;final Witness selected;final boolean reopen;
        private static final int OPEN=0,CANCELED=1,CLAIMED=2;
        private final AtomicInteger terminal=new AtomicInteger(OPEN);
        private final AtomicBoolean cancelRequested=new AtomicBoolean();
        private boolean closed;
        private Processing(State s,Witness w,boolean reopen){accepted=s;selected=w;this.reopen=reopen;}
        /** Worker revalidation. Once a failure is observed, ABA cannot revive
         * this processing object. Actual D1/media and pack hashing off UI. */
        boolean current(){synchronized(LocalHebrewPilotAuthorization.this){
            if(canceled()||closed||active!=this||state!=accepted||releaseUnknown)return false;
            try{Environment e=activeNow();need(e.idle);witness(e.identity,selected);Environment verified=activeNow();need(verified.idle&&e.identity.same(verified.identity)&&e.pack.same(verified.pack)&&!canceled()&&!closed&&active==this&&state==accepted);return true;}
            catch(Exception denied){cancel();return false;}
        }}
        private boolean canceled(){return cancelRequested.get()||terminal.get()==CANCELED;}
        // Nonblocking cancellation even while a worker is rehashing. Exact
        // CAS decides which arrived before publication claim; no UI lock.
        void cancel(){terminal.compareAndSet(OPEN,CANCELED);cancelRequested.set(true);}
        /** In-memory winner only. Future durable publication must compose
         * with existing LocalAudioProcessingGate and sidecar commit CAS;
         * after claim cancellation suppresses visible output, explicit reopen
         * may find a committed result. No fake READY or disk claim here. */
        boolean claim(){synchronized(LocalHebrewPilotAuthorization.this){
            if(terminal.get()!=OPEN||!current())return false;return terminal.compareAndSet(OPEN,CLAIMED);
        }}
        /** Product path only, called within the already verified durable
         * commit fence, after worker current()/same-source verification.
         * No authority or database I/O under the MeetingStore monitor. */
        boolean claimVerifiedFence(){if(!Thread.holdsLock(LocalHebrewPilotAuthorization.this))return false;
            return !closed&&!canceled()&&active==this&&state==accepted&&!releaseUnknown&&terminal.compareAndSet(OPEN,CLAIMED);
        }
        boolean publicationClaimed(){return terminal.get()==CLAIMED;}
        void release(boolean nativeReleaseVerified)throws IOException{synchronized(LocalHebrewPilotAuthorization.this){
            need(!closed&&active==this);closed=true;cancel();
            if(!nativeReleaseVerified){releaseUnknown=true;throw new IOException("local_pilot_restart_required");}
            active=null;
        }}
    }
}
