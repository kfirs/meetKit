package com.inpersonmeetkit.app;
import org.json.*;
import java.util.*;
public final class ConfiguredAgentPairingStatusTest {
    static int checks;static void yes(boolean value){checks++;if(!value)throw new AssertionError("case "+checks);}
    interface Checked{void run()throws Exception;}
    static void deny(Checked c)throws Exception{boolean held=false;try{c.run();}catch(Exception unavailable){held=true;}yes(held);}
    public static void main(String[] args)throws Exception{
        AgentTranscriptHandoff.Connection c=new AgentTranscriptHandoff.Connection(UUID.randomUUID().toString(),UUID.randomUUID().toString(),"synthetic agent","Fixture");
        JSONObject body=ConfiguredAgentPairingStatus.request(c),reply=new JSONObject(body.toString()).put("state","active").put("expires_at",2000);
        int[] calls={0};ConfiguredAgentPairingStatus.Proof p=ConfiguredAgentPairingStatus.verify(c,1000,(raw,key)->{calls[0]++;yes(Arrays.equals(raw,AgentTranscriptHandoff.canonicalBytes(body))&&key.equals(NativeTimeline.digest(body)));return AgentTranscriptHandoff.canonicalBytes(reply);});
        yes(calls[0]==1&&p.current(c,1000)&&p.current(c,1999)&&!p.current(c,999)&&!p.current(c,2000));
        AgentTranscriptHandoff.Connection foreign=new AgentTranscriptHandoff.Connection(c.owner,UUID.randomUUID().toString(),c.principal,c.label);yes(!p.current(foreign,1000));
        for(JSONObject invalid:new JSONObject[]{new JSONObject(reply.toString()).put("agent_principal","foreign"),new JSONObject(reply.toString()).put("expires_at",1000),new JSONObject(reply.toString()).put("expires_at","2000"),new JSONObject(reply.toString()).put("state","revoked"),new JSONObject(reply.toString()).put("scope","all")}){
            deny(()->ConfiguredAgentPairingStatus.verify(c,1000,(raw,key)->AgentTranscriptHandoff.canonicalBytes(invalid)));
        }
        deny(()->ConfiguredAgentPairingStatus.verify(c,1000,(raw,key)->(" "+NativeTimeline.canonical(reply)).getBytes(java.nio.charset.StandardCharsets.UTF_8)));
        deny(()->ConfiguredAgentPairingStatus.verify(null,1000,(raw,key)->{throw new AssertionError("invalid pairing request");}));
        System.out.println("CONFIGURED_AGENT_PAIRING_STATUS checks="+checks);
    }
}
