package com.inpersonmeetkit.app;
import java.io.*;
import java.util.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

public final class LocalHebrewPilotAuthorizationTest {
    static int checks,n=20;
    static final String OWNER="11111111-1111-4111-8111-111111111111", INSTALL="22222222-2222-4222-8222-222222222222";
    static final String MEETING="33333333-3333-4333-8333-333333333333", OTHER="44444444-4444-4444-8444-444444444444";
    static String digest(char c){char[] x=new char[64];Arrays.fill(x,c);return new String(x);}
    static String nonce(){return String.format(Locale.ROOT,"00000000-1111-4111-8111-%012d",++n);}
    static Identity identity(String owner,String install,String artifact,String signer,long epoch)throws Exception{
        return new Identity(owner,install,CHANNEL,"com.inpersonmeetkit.app",artifact,signer,epoch);
    }
    static Pack pack(Identity i)throws Exception{return new Pack(i,nonce(),digest('d'),MODEL,AAR);}
    static Gesture action(Action a,String mid)throws Exception{return new Gesture(Source.LOCAL_OWNER_UI,a,nonce(),mid);}
    static Gesture foreign(Source src,Action a,String mid)throws Exception{return new Gesture(src,a,nonce(),mid);}
    interface Work{void run()throws Exception;}
    static void yes(boolean b){checks++;if(!b)throw new AssertionError("case "+checks);}
    static void deny(Work w)throws Exception{boolean denied=false;try{w.run();}catch(IOException expected){denied=true;}yes(denied);}
    static final class Mem implements Journal{
        State saved;boolean failCas,failRead,failAfterWrite;int writes;
        public synchronized State read()throws Exception{if(failRead)throw new IOException();return saved;}
        public synchronized boolean compareAndSet(long rev,State next)throws Exception{
            if(failCas||(saved==null?0:saved.revision)!=rev)return false;
            saved=next;writes++;if(failAfterWrite)throw new IOException();return true;
        }
    }
    static final class Fixture implements Authority{
        Identity identity=identity(OWNER,INSTALL,digest('a'),digest('b'),1);
        Pack pack;boolean idle=true,denied,retireUncertain,consumeUncertain,rejectGesture;final Set<String> gestures=new HashSet<>();
        final Mem journal=new Mem();final Map<String,Witness> originals=new HashMap<>();
        Runnable onGesture,onWitness;
        Fixture()throws Exception{}
        public Environment current()throws Exception{if(denied)throw new IOException();return new Environment(identity,pack,idle);}
        public boolean consume(Gesture g,Identity expected)throws Exception{
            if(rejectGesture||!identity.same(expected)||!gestures.add(g.nonce))return false;
            Runnable hook=onGesture;onGesture=null;if(hook!=null)hook.run();if(consumeUncertain)throw new IOException();return true;
        }
        public void retire(Identity previous)throws Exception{
            if(retireUncertain){denied=true;throw new IOException();}
            if(identity.same(previous))identity=identity(identity.owner,identity.installation,identity.artifactSha,identity.signerSha,identity.authorityEpoch+1);
        }
        public void holdUnknownPilot(){denied=true;}
        public Witness originalWitness(String mid)throws Exception{
            Runnable hook=onWitness;onWitness=null;if(hook!=null)hook.run();return originals.get(mid);
        }
        LocalHebrewPilotAuthorization controller()throws Exception{return new LocalHebrewPilotAuthorization(this,journal);}
        void enable(LocalHebrewPilotAuthorization c)throws Exception{
            State ticket=c.beginSetup(action(Action.ENABLE_LOCAL,null));yes(ticket.phase==Phase.PREPARING);
            pack=pack(identity);State active=c.completeSetup(ticket);yes(active.phase==Phase.ACTIVE);
        }
        Witness finish(LocalHebrewPilotAuthorization c,String mid)throws Exception{
            CaptureAdmission a=c.admitOriginalCapture(mid,action(Action.NORMAL_CAPTURE_START,mid));
            Witness w=new Witness(a,digest('1'),digest('2'),digest('3'));originals.put(mid,w);return w;
        }
    }
    public static void main(String[] args)throws Exception{
        deny(()->new Identity(OWNER,INSTALL,CHANNEL,"com.inpersonmeetkit.app.journeytest",digest('a'),digest('b'),1));
        deny(()->new Identity(OWNER,INSTALL,"test","com.inpersonmeetkit.app",digest('a'),digest('b'),1));
        deny(()->new Identity(OWNER,INSTALL,CHANNEL,"com.inpersonmeetkit.app","invalid",digest('b'),1));
        Fixture f=new Fixture();LocalHebrewPilotAuthorization c=f.controller();
        deny(()->c.admitOriginalCapture(MEETING,action(Action.NORMAL_CAPTURE_START,MEETING)));
        deny(()->c.beginSetup(foreign(Source.AGENT,Action.ENABLE_LOCAL,null)));
        deny(()->c.beginSetup(foreign(Source.RESTORE,Action.ENABLE_LOCAL,null)));
        f.idle=false;deny(()->c.beginSetup(action(Action.ENABLE_LOCAL,null)));f.idle=true;
        State pending=c.beginSetup(action(Action.ENABLE_LOCAL,null));
        yes(pending.phase==Phase.PREPARING&&f.journal.writes==1);
        deny(()->c.completeSetup(pending));
        f.pack=pack(f.identity);
        deny(()->new Pack(f.identity,nonce(),digest('d'),"wrong",AAR));
        Identity stranger=identity(OTHER,INSTALL,digest('a'),digest('b'),2);
        deny(()->new Environment(f.identity,pack(stranger),true));
        c.cancelSetup(pending);deny(()->c.completeSetup(pending));
        yes(c.snapshot().phase==Phase.REVOKED);
        f.enable(c);yes(c.snapshot().revision==4);
        deny(()->c.beginSetup(action(Action.ENABLE_LOCAL,null)));
        // A cold ACTIVE journal is eligible without a second setup gesture.
        LocalHebrewPilotAuthorization cold=f.controller();
        yes(cold.snapshot().phase==Phase.ACTIVE&&cold.snapshot().revision==4);
        // No old normal-Finish witness means no transcription.
        deny(()->cold.beginLocal(null,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        Witness w=f.finish(cold,MEETING);
        yes(w.original.activationRevision==4&&w.original.owner.equals(OWNER)&&w.original.installation.equals(INSTALL));
        deny(()->cold.beginLocal(w,foreign(Source.AGENT,Action.TRANSCRIBE_LOCAL,MEETING),false));
        deny(()->cold.beginLocal(w,foreign(Source.AUTOMATIC,Action.TRANSCRIBE_LOCAL,MEETING),false));
        deny(()->cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,OTHER),false));
        deny(()->cold.beginLocal(w,action(Action.REOPEN_LOCAL,MEETING),false));
        f.idle=false;deny(()->cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false));f.idle=true;
        Witness swapped=new Witness(w.original,digest('4'),digest('2'),digest('3'));
        deny(()->cold.beginLocal(swapped,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        f.originals.clear();deny(()->cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false));f.originals.put(MEETING,w);
        Gesture once=action(Action.TRANSCRIBE_LOCAL,MEETING);
        LocalHebrewPilotAuthorization.Processing p=cold.beginLocal(w,once,false);
        yes(p.current());deny(()->cold.admitOriginalCapture(OTHER,action(Action.NORMAL_CAPTURE_START,OTHER)));
        deny(()->cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        p.cancel();yes(!p.current()&&!p.claim()&&!p.publicationClaimed());p.release(true);
        deny(()->cold.beginLocal(w,once,false));
        p=cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false);
        yes(p.claim()&&!p.claim()&&p.publicationClaimed());p.cancel();yes(!p.current());p.release(true);
        p=cold.beginLocal(w,action(Action.REOPEN_LOCAL,MEETING),true);yes(p.reopen&&p.current());
        // A current proof change causes sticky rejection even after restore.
        f.originals.put(MEETING,swapped);yes(!p.current());f.originals.put(MEETING,w);yes(!p.current()&&!p.claim());p.release(true);
        p=cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false);
        Pack old=f.pack;f.pack=pack(f.identity);yes(!p.current());f.pack=old;yes(!p.current());p.release(true);
        // Replacement requires fresh setup; exact original capture evidence survives same owner/install.
        f.pack=pack(f.identity);deny(()->cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        f.enable(cold);p=cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false);yes(p.current());p.release(true);
        // Authority epoch prevents owner/session ABA; signer and package are proof identity.
        Identity before=f.identity;f.identity=identity(OWNER,INSTALL,digest('a'),digest('b'),2);
        deny(()->cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false));f.enable(cold);
        p=cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false);yes(p.current());
        cold.revoke(action(Action.DISCONNECT_LOCAL,null));yes(!p.current()&&!p.claim());p.release(true);
        yes(f.controller().snapshot().phase==Phase.REVOKED);
        deny(()->f.controller().beginLocal(w,action(Action.REOPEN_LOCAL,MEETING),true));
        // Fresh explicit owner opt-in can re-use same authentic original proof.
        f.enable(cold);p=cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false);p.release(true);
        f.identity=identity(OWNER,OTHER,digest('a'),digest('b'),3);f.pack=null;f.enable(cold);
        deny(()->cold.beginLocal(w,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        // Cold uncertain setup never completes a prior callback without a new local gesture.
        Fixture g=new Fixture();LocalHebrewPilotAuthorization gc=g.controller();
        State staged=gc.beginSetup(action(Action.ENABLE_LOCAL,null));g.pack=pack(g.identity);
        LocalHebrewPilotAuthorization reopened=g.controller();
        deny(()->reopened.completeSetup(staged));g.enable(reopened);deny(()->gc.completeSetup(staged));
        // Stale activation after owner change blocks completion.
        Fixture h=new Fixture();LocalHebrewPilotAuthorization hc=h.controller();State ht=hc.beginSetup(action(Action.ENABLE_LOCAL,null));
        h.identity=identity(OTHER,INSTALL,digest('a'),digest('b'),2);h.pack=pack(h.identity);
        deny(()->hc.completeSetup(ht));hc.invalidate();yes(hc.snapshot().phase==Phase.REVOKED);
        // Reentrant cancel during checked gesture or source verification cannot re-admit.
        Fixture j=new Fixture();LocalHebrewPilotAuthorization jc=j.controller();
        j.onGesture=()->{try{jc.invalidate();}catch(Exception e){throw new RuntimeException(e);}};
        deny(()->jc.beginSetup(action(Action.ENABLE_LOCAL,null)));yes(jc.snapshot().phase==Phase.REVOKED);
        j.enable(jc);Witness jw=j.finish(jc,MEETING);
        j.onWitness=()->{try{jc.invalidate();}catch(Exception e){throw new RuntimeException(e);}};
        deny(()->jc.beginLocal(jw,action(Action.TRANSCRIBE_LOCAL,MEETING),false));yes(jc.snapshot().phase==Phase.REVOKED);
        // Controlled worker rehash race: nonblocking cancel wins before claim.
        Fixture racing=new Fixture();LocalHebrewPilotAuthorization pc=racing.controller();racing.enable(pc);Witness pw=racing.finish(pc,MEETING);
        LocalHebrewPilotAuthorization.Processing pp=pc.beginLocal(pw,action(Action.TRANSCRIBE_LOCAL,MEETING),false);
        java.util.concurrent.CountDownLatch entered=new java.util.concurrent.CountDownLatch(1),finishCheck=new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.atomic.AtomicBoolean winner=new java.util.concurrent.atomic.AtomicBoolean(true);
        racing.onWitness=()->{entered.countDown();try{if(!finishCheck.await(3,java.util.concurrent.TimeUnit.SECONDS))throw new IllegalStateException("race timeout");}catch(InterruptedException e){throw new RuntimeException(e);}};
        Thread worker=new Thread(()->winner.set(pp.claim()));worker.start();yes(entered.await(3,java.util.concurrent.TimeUnit.SECONDS));
        pp.cancel();finishCheck.countDown();worker.join(3000);yes(!worker.isAlive()&&!winner.get()&&!pp.publicationClaimed());pp.release(true);
        // Journal CAS failure and accepted-but-lost result never grant in current process.
        Fixture k=new Fixture();LocalHebrewPilotAuthorization kc=k.controller();k.journal.failCas=true;
        deny(()->kc.beginSetup(action(Action.ENABLE_LOCAL,null)));deny(()->kc.snapshot());
        k.journal.failCas=false;yes(k.controller().snapshot().phase==Phase.DISABLED);
        Fixture lost=new Fixture();LocalHebrewPilotAuthorization lc=lost.controller();lost.journal.failAfterWrite=true;
        deny(()->lc.beginSetup(action(Action.ENABLE_LOCAL,null)));deny(()->lc.snapshot());lost.journal.failAfterWrite=false;
        LocalHebrewPilotAuthorization recovered=lost.controller();yes(recovered.snapshot().phase==Phase.PREPARING);
        deny(()->recovered.completeSetup(recovered.snapshot()));
        // Retire owner pilot epoch before journal CAS. Accepted-but-unrecorded
        // disconnect cannot revive stale ACTIVE on a cold trusted authority.
        Fixture disconnected=new Fixture();LocalHebrewPilotAuthorization dc=disconnected.controller();
        disconnected.enable(dc);Witness dw=disconnected.finish(dc,MEETING);
        Identity retired=disconnected.identity;disconnected.journal.failCas=true;
        deny(()->dc.revoke(action(Action.DISCONNECT_LOCAL,null)));
        yes(!retired.same(disconnected.identity)&&disconnected.journal.saved.phase==Phase.ACTIVE);
        disconnected.journal.failCas=false;
        LocalHebrewPilotAuthorization dcCold=disconnected.controller();
        deny(()->dcCold.beginLocal(dw,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        disconnected.enable(dcCold);yes(dcCold.snapshot().phase==Phase.ACTIVE);
        Fixture uncertain=new Fixture();LocalHebrewPilotAuthorization un=uncertain.controller();
        uncertain.enable(un);Witness unw=uncertain.finish(un,MEETING);uncertain.retireUncertain=true;
        deny(()->un.revoke(action(Action.DISCONNECT_LOCAL,null)));
        deny(()->uncertain.controller().beginLocal(unw,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        // Journal read fails before revoke metadata write. The consumed
        // exact owner epoch must already be retired, including journalHeld.
        Fixture unreadable=new Fixture();LocalHebrewPilotAuthorization ur=unreadable.controller();
        unreadable.enable(ur);Witness urw=unreadable.finish(ur,MEETING);Identity oldEpoch=unreadable.identity;
        unreadable.journal.failRead=true;
        deny(()->ur.revoke(action(Action.DISCONNECT_LOCAL,null)));yes(!oldEpoch.same(unreadable.identity));
        unreadable.journal.failRead=false;deny(()->unreadable.controller().beginLocal(urw,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        Fixture held=new Fixture();LocalHebrewPilotAuthorization heldc=held.controller();held.enable(heldc);
        Witness heldw=held.finish(heldc,MEETING);Identity heldEpoch=held.identity;held.journal.failRead=true;
        deny(()->heldc.snapshot());deny(()->heldc.revoke(action(Action.DISCONNECT_LOCAL,null)));yes(!heldEpoch.same(held.identity));
        held.journal.failRead=false;deny(()->held.controller().beginLocal(heldw,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        // Post-consumption authority lookup unavailable: still retire exact
        // consumed epoch, not a newer one and not dependent on post-check.
        Fixture post=new Fixture();LocalHebrewPilotAuthorization postc=post.controller();post.enable(postc);
        Identity postEpoch=post.identity;post.onGesture=()->post.denied=true;
        postc.revoke(action(Action.DISCONNECT_LOCAL,null));yes(!postEpoch.same(post.identity)&&post.journal.saved.phase==Phase.REVOKED);
        post.denied=false;yes(post.controller().snapshot().phase==Phase.REVOKED);
        // Trusted authority-loss with cached exact epoch needs no readable journal.
        Fixture loss=new Fixture();LocalHebrewPilotAuthorization lossc=loss.controller();loss.enable(lossc);Witness lossw=loss.finish(lossc,MEETING);
        loss.journal.failRead=true;deny(()->lossc.invalidate());loss.journal.failRead=false;
        deny(()->loss.controller().beginLocal(lossw,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        // Unknown local authority and unreadable journal hold the gate.
        Fixture unknown=new Fixture();LocalHebrewPilotAuthorization unknownc=unknown.controller();unknown.journal.failRead=true;
        deny(()->unknownc.invalidate());yes(unknown.denied);
        // A reentrant switch to a newly explicitly enabled epoch during
        // consumed disconnect must not retire or overwrite that newer epoch.
        Fixture switched=new Fixture();LocalHebrewPilotAuthorization sc=switched.controller();switched.enable(sc);Identity exactOld=switched.identity;
        switched.onGesture=()->{try{
            switched.identity=identity(OWNER,INSTALL,digest('a'),digest('b'),10);switched.enable(sc);
        }catch(Exception e){throw new RuntimeException(e);}};
        deny(()->sc.revoke(action(Action.DISCONNECT_LOCAL,null)));yes(switched.identity.authorityEpoch==10&&!exactOld.same(switched.identity));
        yes(switched.journal.saved.phase==Phase.ACTIVE&&switched.journal.saved.identity.authorityEpoch==10);
        // Definite false is not a disconnect. Unknown acknowledgement after
        // trusted event was consumed demands durable hold across cold reopen.
        Fixture ack=new Fixture();LocalHebrewPilotAuthorization ac=ack.controller();ack.enable(ac);Witness aw=ack.finish(ac,MEETING);
        Identity ackEpoch=ack.identity;ack.rejectGesture=true;deny(()->ac.revoke(action(Action.DISCONNECT_LOCAL,null)));
        yes(ack.identity.same(ackEpoch)&&ac.snapshot().phase==Phase.ACTIVE);
        ack.rejectGesture=false;
        LocalHebrewPilotAuthorization.Processing ap=ac.beginLocal(aw,action(Action.TRANSCRIBE_LOCAL,MEETING),false);yes(ap.current());ap.release(true);
        Gesture lostAck=action(Action.DISCONNECT_LOCAL,null);ack.consumeUncertain=true;
        deny(()->ac.revoke(lostAck));yes(ack.gestures.contains(lostAck.nonce)&&ack.denied);
        ack.consumeUncertain=false;deny(()->ack.controller().beginLocal(aw,action(Action.REOPEN_LOCAL,MEETING),true));
        // Detect journal rollback on a live process and refuse all current permits.
        Fixture r=new Fixture();LocalHebrewPilotAuthorization rc=r.controller();
        State early=rc.beginSetup(action(Action.ENABLE_LOCAL,null));r.pack=pack(r.identity);rc.completeSetup(early);
        Witness rw=r.finish(rc,MEETING);LocalHebrewPilotAuthorization.Processing rp=rc.beginLocal(rw,action(Action.TRANSCRIBE_LOCAL,MEETING),false);
        r.journal.saved=early;yes(!rp.current()&&!rp.claim());rp.release(true);deny(()->rc.snapshot());
        // Native release not confirmed poisons current process; no reoffer or fresh setup.
        Fixture u=new Fixture();LocalHebrewPilotAuthorization uc=u.controller();u.enable(uc);Witness uw=u.finish(uc,MEETING);
        LocalHebrewPilotAuthorization.Processing up=uc.beginLocal(uw,action(Action.TRANSCRIBE_LOCAL,MEETING),false);deny(()->up.release(false));
        deny(()->uc.beginLocal(uw,action(Action.TRANSCRIBE_LOCAL,MEETING),false));
        deny(()->uc.admitOriginalCapture(OTHER,action(Action.NORMAL_CAPTURE_START,OTHER)));
        System.out.println("LOCAL_HEBREW_PRODUCT_AUTHORITY checks="+checks);
    }
}
