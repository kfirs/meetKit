package com.inpersonmeetkit.app;

import java.io.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.LongSupplier;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Trust issuance policy, not a grant from settings or package name.
 * Pins come only from independently approved build configuration. All
 * identity/epoch and fresh-action assertions must be verified by actual host. */
final class ProductHebrewTrustIssuance {
    static final class Pins {
        final String packageName,signerSha,artifactSha,distributionSha;
        Pins(String pkg,String signer,String artifact,String distribution)throws IOException{
            need(pkg!=null&&pkg.matches("[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)+")&&!pkg.endsWith(".journeytest"));
            packageName=pkg;signerSha=sha(signer);artifactSha=sha(artifact);distributionSha=sha(distribution);
        }
        void verify(String pkg,List<String> currentSigners,String artifact)throws Exception{
            need(packageName.equals(pkg)&&currentSigners!=null&&currentSigners.size()==1&&signerSha.equals(currentSigners.get(0))&&artifactSha.equals(artifact));
        }
        boolean matches(Identity i){return i!=null&&packageName.equals(i.packageName)&&signerSha.equals(i.signerSha)&&artifactSha.equals(i.artifactSha);}
    }
    /** Local device owner, not an inferred online account or user identity. */
    static final class LocalOwner {
        final String owner,install;final Pins pins;
        private LocalOwner(String owner,String install,Pins pins)throws IOException{this.owner=id(owner);this.install=id(install);this.pins=Objects.requireNonNull(pins);}
        Identity identity(long epoch)throws IOException{return new Identity(owner,install,CHANNEL,pins.packageName,pins.artifactSha,pins.signerSha,epoch);}
        byte[] encode()throws IOException{
            ByteArrayOutputStream raw=new ByteArrayOutputStream();try(DataOutputStream out=new DataOutputStream(raw)){
                out.writeInt(0x4d4d4849);out.writeInt(1);out.writeUTF(owner);out.writeUTF(install);out.writeUTF(pins.packageName);out.writeUTF(pins.signerSha);out.writeUTF(pins.artifactSha);out.writeUTF(pins.distributionSha);
            }return raw.toByteArray();
        }
        static LocalOwner decode(byte[] raw,Pins expected)throws Exception{
            need(raw!=null&&raw.length>0&&raw.length<=1024&&expected!=null);
            try(DataInputStream in=new DataInputStream(new ByteArrayInputStream(raw))){
                need(in.readInt()==0x4d4d4849&&in.readInt()==1);
                String owner=in.readUTF(),install=in.readUTF();Pins saved=new Pins(in.readUTF(),in.readUTF(),in.readUTF(),in.readUTF());
                need(saved.packageName.equals(expected.packageName)&&saved.signerSha.equals(expected.signerSha)&&saved.artifactSha.equals(expected.artifactSha)&&saved.distributionSha.equals(expected.distributionSha));
                LocalOwner result=new LocalOwner(owner,install,expected);need(in.read()==-1&&Arrays.equals(raw,result.encode()));return result;
            }
        }
    }
    /** Created only in explicit local owner confirmation callback, not app
     * launch, agent start, package existence or restored preference. */
    static final class Tap {
        private final long at;private final AtomicBoolean used=new AtomicBoolean();
        Tap(long at){if(at<0)throw new IllegalArgumentException();this.at=at;}
        boolean consume(long now){return now>=at&&now-at<=LegacyStartGesture.MAX_AGE_MS&&used.compareAndSet(false,true);}
    }
    static final class Consent {
        private final AtomicBoolean used=new AtomicBoolean(),adopted=new AtomicBoolean();
        private Consent(){}
        boolean take(){return used.compareAndSet(false,true);}
        boolean adoptGesture(){return used.get()&&adopted.compareAndSet(false,true);}
    }
    static Consent confirm(Tap tap,long now)throws Exception{need(tap!=null&&tap.consume(now));return new Consent();}
    static LocalOwner newLocalOwner(Pins pins,Consent consent)throws Exception{
        need(pins!=null&&consent!=null&&consent.take());
        return new LocalOwner(UUID.randomUUID().toString(),UUID.randomUUID().toString(),pins);
    }
    static LocalOwner newLocalOwner(Pins pins,Tap localConsent,long now)throws Exception{
        return newLocalOwner(pins,confirm(localConsent,now));
    }
    static Identity coldActive(LocalOwner owner,LocalHebrewPilotSqliteCore.EpochStatus durable)throws Exception{
        need(owner!=null&&durable!=null&&!durable.held&&durable.pending==0&&durable.state!=null&&durable.state.phase==Phase.ACTIVE);
        Identity current=owner.identity(durable.observed);need(durable.observed>durable.retired&&current.same(durable.state.identity)&&owner.pins.matches(current));
        return current;
    }
    /** Regrant is a worker-only candidate exposed solely during explicit
     * setup; ordinary authority remains unavailable until existing ENABLE
     * event durably advances observed epoch and ACTIVE receipt commits. */
    static boolean retirementRecorded(LocalOwner owner,Identity old,LocalHebrewPilotSqliteCore.EpochStatus durable)throws Exception{
        return owner!=null&&old!=null&&durable!=null&&owner.identity(old.authorityEpoch).same(old)
            &&owner.identity(durable.binding.authorityEpoch).same(durable.binding)&&!durable.held&&durable.pending==0
            &&durable.observed==old.authorityEpoch&&durable.retired==old.authorityEpoch
            &&durable.state!=null&&durable.state.phase==Phase.REVOKED;
    }
    static Identity regrantCandidate(LocalOwner owner,LocalHebrewPilotSqliteCore.EpochStatus durable,Tap ownerTap,long now)throws Exception{
        return regrantCandidate(owner,durable,confirm(ownerTap,now));
    }
    static Identity regrantCandidate(LocalOwner owner,LocalHebrewPilotSqliteCore.EpochStatus durable,Consent consent)throws Exception{
        need(owner!=null&&durable!=null&&consent!=null&&!durable.held&&durable.pending==0&&durable.state!=null&&durable.state.phase==Phase.REVOKED&&durable.observed==durable.retired&&consent.take());
        need(owner.identity(durable.binding.authorityEpoch).same(durable.binding));
        return owner.identity(Math.addExact(durable.observed,1));
    }
    static Identity retryCandidate(LocalOwner owner,LocalHebrewPilotSqliteCore.EpochStatus durable,Consent consent)throws Exception{
        need(owner!=null&&durable!=null&&consent!=null&&!durable.held&&durable.pending==0&&durable.state!=null&&durable.observed>durable.retired&&(durable.state.phase==Phase.REVOKED||durable.state.phase==Phase.PREPARING)&&consent.take());
        need(owner.identity(durable.binding.authorityEpoch).same(durable.binding));return owner.identity(durable.observed);
    }
    /** Process-only fresh local events. SQLite consumes the exact nonce
     * transactionally; this book never reconstructs a gesture from text. */
    static final class Gestures {
        private static final long FRESH=5000,RETIRE_FRESH=30000;
        private static final int MAX=16;
        private final Identity identity;private final LongSupplier clock;
        private final Map<String,Entry> entries=new LinkedHashMap<>();
        private boolean retired;
        private static final class Entry {
            final Gesture gesture;final long generation,issued;
            Entry(Gesture g,long generation,long issued){gesture=g;this.generation=generation;this.issued=issued;}
        }
        Gestures(Identity identity,LongSupplier clock){this.identity=Objects.requireNonNull(identity);this.clock=Objects.requireNonNull(clock);}
        private void trim(long now){entries.values().removeIf(e->now<e.issued||now-e.issued>FRESH);}
        private Gesture put(Gesture g,long generation,long now)throws IOException{
            trim(now);need(!retired&&entries.size()<MAX&&!entries.containsKey(g.nonce));entries.put(g.nonce,new Entry(g,generation,now));return g;
        }
        synchronized void adoptSetup(Gesture exact,Consent consent)throws Exception{
            need(exact!=null&&exact.source==Source.LOCAL_OWNER_UI&&exact.action==Action.ENABLE_LOCAL&&exact.meeting==null&&consent!=null&&consent.adoptGesture());
            put(exact,0,clock.getAsLong());
        }
        synchronized Gesture localTap(Action action,String meeting,long generation)throws Exception{
            need(action==Action.ENABLE_LOCAL&&meeting==null&&generation==0||
                (action==Action.TRANSCRIBE_LOCAL||action==Action.REOPEN_LOCAL)&&meeting!=null&&generation>0);
            long now=clock.getAsLong();need(now>=0);return put(new Gesture(Source.LOCAL_OWNER_UI,action,UUID.randomUUID().toString(),meeting),generation,now);
        }
        synchronized boolean normalCapture(LegacyStartGesture exact)throws Exception{
            long now=clock.getAsLong();if(retired||exact==null||!"start".equals(exact.action)||!exact.fresh(now))return false;
            put(new Gesture(Source.LOCAL_OWNER_UI,Action.NORMAL_CAPTURE_START,exact.generation,exact.meeting),0,now);return true;
        }
        synchronized boolean authentic(Gesture g,Identity expected){
            long now=clock.getAsLong();trim(now);if(retired||g==null||!identity.same(expected)||g.source!=Source.LOCAL_OWNER_UI)return false;
            Entry e=entries.get(g.nonce);return e!=null&&e.gesture.action==g.action&&Objects.equals(e.gesture.meeting,g.meeting);
        }
        synchronized void retire(){retired=true;entries.clear();}
        synchronized ProductLocalHebrewBindings.DisconnectPermit disconnect()throws Exception{
            need(!retired);long at=clock.getAsLong();need(at>=0);
            Gesture g=new Gesture(Source.LOCAL_OWNER_UI,Action.DISCONNECT_LOCAL,UUID.randomUUID().toString(),null);retire();
            return new ProductLocalHebrewBindings.DisconnectPermit(){
                public Identity identity(){return identity;}
                public Gesture gesture(){return g;}
                public boolean currentForRetirement(){long now=clock.getAsLong();return now>=at&&now-at<=RETIRE_FRESH;}
            };
        }
    }
}
