package com.inpersonmeetkit.app;
import java.util.*;
import java.nio.charset.StandardCharsets;
import org.json.*;
public final class ConfiguredAgentEnrollmentTest {
    static int checks;static void yes(boolean v){checks++;if(!v)throw new AssertionError("case "+checks);}
    interface Checked{void run()throws Exception;}
    static void deny(Checked c)throws Exception{boolean held=false;try{c.run();}catch(Exception e){held=true;}yes(held);}
    static final String OWNER="11111111-1111-4111-8111-111111111111",CONFIG="22222222-2222-4222-8222-222222222222",ID="33333333-3333-4333-8333-333333333333";
    static AgentTranscriptHandoff.Connection recipient()throws Exception{return new AgentTranscriptHandoff.Connection(OWNER,CONFIG,"fixture-agent","Fixture reviewer");}
    static JSONObject slot(AgentTranscriptHandoff.Connection c,String state,long expiry)throws Exception{
        return ConfiguredAgentPairingStatus.request(c).put("enrollment_id",ID).put("confirm_by",1600).put("expires_at",expiry).put("duration_seconds",3600).put("state",state);
    }
    public static void main(String[] args)throws Exception{
        AgentTranscriptHandoff.Connection c=recipient();long[] now={1000};boolean[] current={true},paired={false},revoked={false};int[] calls={0};
        String[] state={"pending_agent"};
        ConfiguredAgentEnrollment.VerifiedOwnerAccess access=new ConfiguredAgentEnrollment.VerifiedOwnerAccess(){
            public boolean current(String o,AgentTranscriptHandoff.Connection q){return current[0]&&o.equals("https://fixture.invalid")&&q==c;}
            public String ownerBearer(String o,AgentTranscriptHandoff.Connection q){return "O".repeat(48);}
        };
        ConfiguredAgentEnrollment.Client client=new ConfiguredAgentEnrollment.Client("https://fixture.invalid",c,access,(origin,path,bearer,raw,key,cancel)->{
            cancel.check();yes(origin.equals("https://fixture.invalid")&&bearer.equals("O".repeat(48)));
            JSONObject b=AgentTranscriptHandoff.parseCanonical(raw,4096);yes(key.equals(NativeTimeline.digest(b)));calls[0]++;
            if(path.equals(ConfiguredAgentEnrollment.TRANSPORT+"pairing")){
                if(!paired[0]||revoked[0])throw new java.io.IOException();
                return AgentTranscriptHandoff.canonicalBytes(ConfiguredAgentPairingStatus.request(c).put("state","active").put("expires_at",4600));
            }
            if(path.endsWith("/confirm")){yes(b.getString("enrollment_id").equals(ID));paired[0]=true;state[0]="active";}
            else if(path.endsWith("/cancel")){state[0]="canceled";revoked[0]=true;}
            return AgentTranscriptHandoff.canonicalBytes(slot(c,state[0],paired[0]?4600:0));
        },()->now[0]);
        deny(()->client.begin(3600,false));yes(calls[0]==0);
        ConfiguredAgentEnrollment.Slot begin=client.begin(3600,true);yes(begin.state.equals("pending_agent"));
        deny(()->client.pairing(begin,true));deny(()->client.confirm(begin,true));
        state[0]="pending_owner";ConfiguredAgentEnrollment.Slot accepted=client.status(begin);
        deny(()->client.confirm(accepted,false));yes(!paired[0]);
        ConfiguredAgentEnrollment.Slot active=client.confirm(accepted,true);yes(active.state.equals("active")&&active.expires==4600);
        deny(()->client.pairing(active,false));
        ConfiguredAgentTransport.Pairing pairing=client.pairing(active,true);
        int before=calls[0];yes(pairing.current(c)&&pairing.current(c)&&calls[0]==before+2);
        yes(pairing.ownerBearer(c).equals("O".repeat(48)));
        AgentTranscriptHandoff.Connection foreign=new AgentTranscriptHandoff.Connection(OWNER,UUID.randomUUID().toString(),c.principal,c.label);
        yes(!pairing.current(foreign));deny(()->pairing.ownerBearer(foreign));
        for(JSONObject invalid:new JSONObject[]{slot(c,"active",4600).put("owner_id",foreign.config),slot(c,"active",4600).put("expires_at","4600"),slot(c,"active",4600).put("duration_seconds",true),slot(c,"active",4600).put("state","unknown"),slot(c,"pending_owner",4600),slot(c,"active",1000),slot(c,"active",4600).put("scope","all"),slot(c,"active",4600).put("enrollment_id","00000000-0000-0000-0000-000000000000")}){
            deny(()->ConfiguredAgentEnrollment.parseSlot(AgentTranscriptHandoff.canonicalBytes(invalid),c,ID,3600,now[0]));
        }
        deny(()->ConfiguredAgentEnrollment.parseSlot((" "+slot(c,"active",4600)).getBytes(StandardCharsets.UTF_8),c,ID,3600,now[0]));
        ConfiguredAgentEnrollment.Slot canceled=client.cancel(active,true);yes(canceled.state.equals("canceled")&&!pairing.current(c));
        deny(()->client.status(active));
        // A valid token returned by a credential callback that invalidates
        // owner authority must never reach the transport or escape to caller.
        boolean[] authority={true};int[] issued={0},credentialCalls={0},flipOn={1};
        ConfiguredAgentEnrollment.VerifiedOwnerAccess racing=new ConfiguredAgentEnrollment.VerifiedOwnerAccess(){
            public boolean current(String o,AgentTranscriptHandoff.Connection q){return authority[0]&&q==c;}
            public String ownerBearer(String o,AgentTranscriptHandoff.Connection q){
                if(++credentialCalls[0]==flipOn[0])authority[0]=false;return "O".repeat(48);
            }
        };
        ConfiguredAgentEnrollment.Client zero=new ConfiguredAgentEnrollment.Client("https://fixture.invalid",c,racing,(o,path,t,raw,key,cancel)->{
            issued[0]++;return AgentTranscriptHandoff.canonicalBytes(slot(c,"pending_agent",0));
        },()->1000L);
        deny(()->zero.begin(3600,true));yes(issued[0]==0);
        authority[0]=true;credentialCalls[0]=0;flipOn[0]=2;
        ConfiguredAgentEnrollment.Client late=new ConfiguredAgentEnrollment.Client("https://fixture.invalid",c,racing,(o,path,t,raw,key,cancel)->{
            issued[0]++;return AgentTranscriptHandoff.canonicalBytes(ConfiguredAgentPairingStatus.request(c).put("state","active").put("expires_at",4600));
        },()->1000L);
        ConfiguredAgentTransport.Pairing heldPair=late.pairing(active,true);
        // First callback authenticates the mandatory fresh status; the
        // second invalidates authority while resolving role credential.
        deny(()->heldPair.ownerBearer(c));yes(credentialCalls[0]==2&&issued[0]==1);
        yes(!heldPair.current(c));yes(issued[0]==1);
        System.out.println("CONFIGURED_AGENT_ENROLLMENT checks="+checks);
    }
}
