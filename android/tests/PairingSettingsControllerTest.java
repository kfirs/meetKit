package com.inpersonmeetkit.app;
import org.json.*;
import java.io.IOException;
import java.util.*;
public final class PairingSettingsControllerTest {
    static final String ORIGIN="https://fixture.invalid",OWNER="11111111-1111-4111-8111-111111111111",CFG="22222222-2222-4222-8222-222222222222",ID="33333333-3333-4333-8333-333333333333";
    static int checks;
    static void yes(boolean v){checks++;if(!v)throw new AssertionError("case "+checks);}
    interface Checked{void run()throws Exception;}
    static void deny(Checked c)throws Exception{boolean rejected=false;try{c.run();}catch(Exception e){rejected=true;}yes(rejected);}
    static class Memory implements PairingSettingsController.Journal{
        PairingSettingsController.Entry stored;
        public synchronized PairingSettingsController.Entry read(){return stored;}
        public synchronized boolean compareAndSet(long expected,PairingSettingsController.Entry next){
            if((stored==null?0:stored.revision)!=expected)return false;stored=next;return true;
        }
    }
    static final class Fixture implements PairingSettingsController.Remote {
        final AgentTranscriptHandoff.Connection c;final Memory mem=new Memory();final boolean[] gate={true};long now=1000;
        String state=null;boolean loseBegin,loseConfirm,loseCancel,beforeBeginEffect,foreign;
        int begins,lookups,confirms,cancels;Runnable afterBegin;
        Fixture()throws Exception{c=new AgentTranscriptHandoff.Connection(OWNER,CFG,"fixture-agent","Fixture");}
        PairingSettingsController ctl()throws Exception{return new PairingSettingsController(c,ORIGIN,(r,o)->gate[0]&&r==c&&o.equals(ORIGIN),mem,this,()->now);}
        ConfiguredAgentEnrollment.Slot slot()throws Exception{
            if(state==null)return null;
            AgentTranscriptHandoff.Connection target=foreign?new AgentTranscriptHandoff.Connection(OWNER,UUID.randomUUID().toString(),c.principal,c.label):c;
            JSONObject v=ConfiguredAgentPairingStatus.request(target).put("enrollment_id",ID).put("state",state).put("confirm_by",1600).put("duration_seconds",3600).put("expires_at","active".equals(state)?4600:0);
            return ConfiguredAgentEnrollment.parseSlot(AgentTranscriptHandoff.canonicalBytes(v),target,null,3600,now);
        }
        public ConfiguredAgentEnrollment.Slot begin(long term)throws Exception{
            begins++;yes(mem.stored.phase==PairingSettingsController.Phase.BEGIN_UNCERTAIN&&term==3600);
            if(beforeBeginEffect)throw new IOException();
            if(state==null)state="pending_agent";ConfiguredAgentEnrollment.Slot r=slot();
            if(afterBegin!=null)afterBegin.run();if(loseBegin)throw new IOException();return r;
        }
        public ConfiguredAgentEnrollment.Slot lookup(long term)throws Exception{lookups++;return slot();}
        public ConfiguredAgentEnrollment.Slot status(ConfiguredAgentEnrollment.Slot prior)throws Exception{return slot();}
        public ConfiguredAgentEnrollment.Slot confirm(ConfiguredAgentEnrollment.Slot prior)throws Exception{
            confirms++;yes(mem.stored.phase==PairingSettingsController.Phase.CONFIRM_UNCERTAIN&&mem.stored.localConfirmIntent);
            state="active";if(loseConfirm)throw new IOException();return slot();
        }
        public ConfiguredAgentEnrollment.Slot cancel(ConfiguredAgentEnrollment.Slot prior)throws Exception{return cancelProposal(prior.duration);}
        public ConfiguredAgentEnrollment.Slot cancelProposal(long duration)throws Exception{
            cancels++;yes(mem.stored.phase==PairingSettingsController.Phase.CANCEL_UNCERTAIN);
            state="canceled";if(loseCancel)throw new IOException();
            // Active cancellation preserves previous expiry in real wire.
            long expiry=mem.stored.slot==null?0:mem.stored.slot.expires;
            JSONObject v=ConfiguredAgentPairingStatus.request(c).put("enrollment_id",ID).put("state",state).put("confirm_by",1600).put("duration_seconds",3600).put("expires_at",expiry);
            return ConfiguredAgentEnrollment.parseSlot(AgentTranscriptHandoff.canonicalBytes(v),c,null,3600,now);
        }
    }
    static void phase(PairingSettingsController c,PairingSettingsController.Phase p){yes(c.view().phase==p);}
    public static void main(String[] args)throws Exception{
        Fixture f=new Fixture();PairingSettingsController c=f.ctl();
        phase(c,PairingSettingsController.Phase.EMPTY);deny(()->c.begin(3600,false));yes(f.begins==0);
        f.loseBegin=true;deny(()->c.begin(3600,true));phase(c,PairingSettingsController.Phase.BEGIN_UNCERTAIN);
        PairingSettingsController reopened=f.ctl();deny(()->reopened.retryBegin(true));yes(f.begins==1);
        reopened.check();phase(reopened,PairingSettingsController.Phase.WAITING_AGENT);yes(f.lookups==1&&f.begins==1);
        f.state="pending_owner";reopened.check();phase(reopened,PairingSettingsController.Phase.WAITING_OWNER);
        deny(()->reopened.confirm(false));yes(f.confirms==0);
        f.loseConfirm=true;deny(()->reopened.confirm(true));phase(reopened,PairingSettingsController.Phase.CONFIRM_UNCERTAIN);
        PairingSettingsController recovered=f.ctl();recovered.check();phase(recovered,PairingSettingsController.Phase.ACTIVE);
        yes(recovered.view().connectedLastVerified);PairingSettingsController.PairingPermit permit=recovered.confirmedSlotForFreshCheck();yes(permit.current()&&permit.slot().expires==4600);f.gate[0]=false;phase(recovered,PairingSettingsController.Phase.HOLD);
        yes(!recovered.view().connectedLastVerified&&recovered.view().actions.isEmpty());f.gate[0]=true;
        f.loseCancel=true;deny(()->recovered.disconnect(true));phase(recovered,PairingSettingsController.Phase.CANCEL_UNCERTAIN);
        yes(!recovered.view().connectedLastVerified);yes(!permit.current());deny(()->permit.slot());
        // A delayed still-active response cannot revive local disconnect.
        f.state="active";recovered.check();phase(recovered,PairingSettingsController.Phase.CANCEL_UNCERTAIN);
        f.loseCancel=false;recovered.disconnect(true);phase(recovered,PairingSettingsController.Phase.CANCELED);
        // Lost before actual remote begin, read-only lookup reveals unknown,
        // requires a deliberate same-configuration retry (no hidden retry).
        Fixture missing=new Fixture();PairingSettingsController mc=missing.ctl();missing.beforeBeginEffect=true;
        deny(()->mc.begin(3600,true));mc.check();yes(mc.view().actions.contains(PairingSettingsController.Action.RETRY_BEGIN));
        yes(missing.begins==1&&missing.lookups==1);deny(()->mc.retryBegin(false));missing.beforeBeginEffect=false;
        mc.retryBegin(true);phase(mc,PairingSettingsController.Phase.WAITING_AGENT);
        // No confirm intent means an unexpected active remote slot is held.
        missing.state="active";mc.check();phase(mc,PairingSettingsController.Phase.HOLD);yes(!mc.view().connectedLastVerified);
        // Unknown begin cancellation stages a metadata-only tombstone.
        Fixture unknown=new Fixture();PairingSettingsController uc=unknown.ctl();unknown.beforeBeginEffect=true;
        deny(()->uc.begin(3600,true));uc.disconnect(true);phase(uc,PairingSettingsController.Phase.CANCELED);yes(unknown.cancels==1);
        // A concurrent locally disconnected response wins CAS over earlier begin result.
        Fixture race=new Fixture();PairingSettingsController rc=race.ctl();
        race.afterBegin=()->{try{rc.disconnect(true);}catch(Exception e){throw new RuntimeException(e);}};
        deny(()->rc.begin(3600,true));phase(rc,PairingSettingsController.Phase.CANCELED);yes(race.cancels==1);
        // Foreign status cannot publish an active state.
        Fixture bad=new Fixture();PairingSettingsController bc=bad.ctl();bad.foreign=true;
        deny(()->bc.begin(3600,true));phase(bc,PairingSettingsController.Phase.BEGIN_UNCERTAIN);yes(!bc.view().connectedLastVerified);
        // Cold metadata serialization must bind the exact owner/config,
        // no credentials, label, transcript or arbitrary path.
        byte[] persisted=PairingSettingsController.encode(f.mem.stored);
        PairingSettingsController.Entry restored=PairingSettingsController.decode(persisted,f.c,ORIGIN,f.now);
        yes(restored.phase==PairingSettingsController.Phase.CANCELED&&restored.localConfirmIntent);
        yes(Arrays.equals(persisted,PairingSettingsController.encode(restored)));
        String saved=new String(persisted,java.nio.charset.StandardCharsets.UTF_8);
        yes(!saved.contains("Fixture")&&!saved.contains("token")&&!saved.contains("transcript"));
        JSONObject m=AgentTranscriptHandoff.parseCanonical(persisted,8192);
        for(JSONObject unsafe:new JSONObject[]{new JSONObject(m.toString()).put("owner_id",UUID.randomUUID().toString()),
                new JSONObject(m.toString()).put("origin","https://foreign.invalid"),new JSONObject(m.toString()).put("credential","O".repeat(48)),
                new JSONObject(m.toString()).put("phase","ACTIVE"),new JSONObject(m.toString()).put("revision",true),
                new JSONObject(m.toString()).put("observed_at",1001)}){
            deny(()->PairingSettingsController.decode(AgentTranscriptHandoff.canonicalBytes(unsafe),f.c,ORIGIN,f.now));
        }
        deny(()->PairingSettingsController.decode(persisted,f.c,ORIGIN,999));
        // Factory that returns a foreign bound client cannot invoke its wire.
        int[] wireCalls={0};AgentTranscriptHandoff.Connection foreign=new AgentTranscriptHandoff.Connection(OWNER,UUID.randomUUID().toString(),f.c.principal,"Fixture");
        ConfiguredAgentEnrollment.VerifiedOwnerAccess access=new ConfiguredAgentEnrollment.VerifiedOwnerAccess(){
            public boolean current(String o,AgentTranscriptHandoff.Connection c){return true;}
            public String ownerBearer(String o,AgentTranscriptHandoff.Connection c){return "O".repeat(48);}
        };
        PairingSettingsClientAdapter adapter=new PairingSettingsClientAdapter(ORIGIN,f.c,(r,o)->true,(o,r)->
            new ConfiguredAgentEnrollment.Client(o,foreign,access,(or,path,token,raw,key,cancel)->{wireCalls[0]++;throw new IOException();},()->1000L));
        deny(()->adapter.begin(3600));yes(wireCalls[0]==0);
        // Pending slot was validated just before the confirmation deadline,
        // but controller applies after deadline. Historical decode remains
        // valid at actual slot validation time; no confirm re-enabled.
        Fixture delayed=new Fixture();delayed.now=1599;PairingSettingsController dc=delayed.ctl();
        delayed.afterBegin=()->delayed.now=1601;dc.begin(3600,true);phase(dc,PairingSettingsController.Phase.HOLD);
        yes(delayed.mem.stored.slotObservedAt==1599&&delayed.mem.stored.observedAt==1601);
        PairingSettingsController.Entry history=PairingSettingsController.decode(PairingSettingsController.encode(delayed.mem.stored),delayed.c,ORIGIN,1601);
        yes(history.slot.validatedAt==1599&&history.phase==PairingSettingsController.Phase.HOLD);
        deny(()->dc.confirm(true));delayed.state="expired";dc.check();phase(dc,PairingSettingsController.Phase.EXPIRED);
        // Clock rollback between pending journal and network result cannot
        // write a lower observation or overwrite the uncertain intent.
        Fixture rollback=new Fixture();PairingSettingsController rc2=rollback.ctl();
        rollback.afterBegin=()->rollback.now=999;deny(()->rc2.begin(3600,true));
        yes(rollback.mem.stored.observedAt==1000&&rollback.mem.stored.phase==PairingSettingsController.Phase.BEGIN_UNCERTAIN);
        phase(rc2,PairingSettingsController.Phase.HOLD);rollback.now=1000;rc2.check();phase(rc2,PairingSettingsController.Phase.WAITING_AGENT);
        System.out.println("PAIRING_SETTINGS_CONTROLLER checks="+checks);
    }
}
