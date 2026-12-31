package com.inpersonmeetkit.app;
import java.io.*;
import java.util.*;
import org.json.*;

public final class ConfiguredAgentTransportTest {
    static int checks;static void yes(boolean ok){checks++;if(!ok)throw new AssertionError("case "+checks);}
    interface Checked{void run()throws Exception;}
    static void deny(Checked action)throws Exception{boolean blocked=false;try{action.run();}catch(Exception expected){blocked=true;}yes(blocked);}
    static final String TOKEN=String.join("",Collections.nCopies(43,"x"));
    static final String HEX=String.join("",Collections.nCopies(64,"a"));
    static final class Pair implements ConfiguredAgentTransport.Pairing{
        AgentTranscriptHandoff.Connection recipient;boolean active=true;String origin="https://example.invalid",token=TOKEN;
        Pair()throws Exception{recipient=new AgentTranscriptHandoff.Connection(UUID.randomUUID().toString(),UUID.randomUUID().toString(),"fixture-agent","Fixture");}
        public String approvedOrigin(){return origin;}
        public AgentTranscriptHandoff.Connection verifiedRecipient(){return recipient;}
        public boolean current(AgentTranscriptHandoff.Connection r){return active;}
        public String ownerBearer(AgentTranscriptHandoff.Connection r){return token;}
    }
    public static void main(String[] args)throws Exception{
        Pair p=new Pair();AgentTranscriptHandoff.Selection s=new AgentTranscriptHandoff.Selection(UUID.randomUUID().toString(),HEX,HEX,"he","שלום\nFixture");
        final boolean[] auth={true};SelectedTranscriptDispatchFence d=new SelectedTranscriptDispatchFence();
        JSONObject envelope=AgentTranscriptHandoff.envelope(s,p.recipient),receipt=s.reference();
        receipt.remove("language");receipt.put("request_id",UUID.randomUUID().toString()).put("envelope_digest",NativeTimeline.digest(envelope))
            .put("owner_id",p.recipient.owner).put("agent_config_id",p.recipient.config).put("agent_principal",p.recipient.principal);
        byte[] expected=AgentTranscriptHandoff.canonicalBytes(receipt);int[] calls={0};boolean[] pending={true};boolean[] revokeDuring={false};
        JSONObject result=new JSONObject(receipt.toString());result.remove("envelope_digest");result.put("result_id",UUID.randomUUID().toString()).put("result_revision",1)
            .put("summary","A synthetic fixture").put("entries",new JSONArray()).put("review_required",true);result.put("result_digest",NativeTimeline.digest(result));
        ConfiguredAgentTransport adapter=new ConfiguredAgentTransport(p,s,(x,c)->auth[0],d,(o,op,t,b,l,cancel)->{
            calls[0]++;yes(o.equals("https://example.invalid")&&t.equals(TOKEN));
            if(revokeDuring[0])d.revoke();
            if(op.equals("prepare")){yes(Arrays.equals(b,AgentTranscriptHandoff.canonicalBytes(envelope))&&l==4096);return expected;}
            yes(op.equals("result")&&Arrays.equals(b,expected)&&l==AgentTranscriptHandoff.MAX_RESULT);
            return AgentTranscriptHandoff.canonicalBytes(pending[0]?new JSONObject().put("pending",true):result);
        });
        yes(adapter.recipient()==p.recipient);yes(Arrays.equals(adapter.prepare(envelope),expected));yes(adapter.result(receipt)==null);
        pending[0]=false;yes(Arrays.equals(adapter.result(receipt),AgentTranscriptHandoff.canonicalBytes(result)));
        int before=calls[0];JSONObject wrong=new JSONObject(envelope.toString()).put("scope","audio");deny(()->adapter.prepare(wrong));yes(calls[0]==before);
        JSONObject wrongReceipt=new JSONObject(receipt.toString()).put("agent_principal","foreign");deny(()->adapter.result(wrongReceipt));yes(calls[0]==before);
        p.active=false;deny(()->adapter.result(receipt));p.active=true;auth[0]=false;deny(()->adapter.result(receipt));auth[0]=true;yes(calls[0]==before);
        p.origin="https://other.invalid";deny(()->adapter.prepare(envelope));p.origin="https://example.invalid";yes(calls[0]==before);
        p.token="invalid";deny(()->adapter.prepare(envelope));p.token=TOKEN;yes(calls[0]==before);
        revokeDuring[0]=true;deny(()->adapter.result(receipt));yes(calls[0]==before+1);deny(()->adapter.prepare(envelope));yes(calls[0]==before+1);
        Pair disabled=new Pair();disabled.active=false;deny(()->new ConfiguredAgentTransport(disabled,s,(x,c)->true,new SelectedTranscriptDispatchFence(),(o,op,t,b,l,cancel)->{throw new AssertionError();}));
        // Exercise real existing handoff entry point and private durable host store.
        Pair paired=new Pair();AgentTranscriptHandoff.Connection conn=paired.recipient;
        AgentTranscriptHandoff.Authority current=(x,c)->true;JSONObject env=AgentTranscriptHandoff.envelope(s,conn),r=s.reference();
        r.remove("language");r.put("request_id",UUID.randomUUID().toString()).put("envelope_digest",NativeTimeline.digest(env))
          .put("owner_id",conn.owner).put("agent_config_id",conn.config).put("agent_principal",conn.principal);
        JSONObject ret=new JSONObject(r.toString());ret.remove("envelope_digest");ret.put("result_id",UUID.randomUUID().toString()).put("result_revision",1)
          .put("summary","A verified synthetic insight").put("entries",new JSONArray()).put("review_required",true);ret.put("result_digest",NativeTimeline.digest(ret));
        int[] wire={0};ConfiguredAgentTransport bound=new ConfiguredAgentTransport(paired,s,current,new SelectedTranscriptDispatchFence(),(o,op,t,b,l,cancel)->{
            wire[0]++;return AgentTranscriptHandoff.canonicalBytes(op.equals("prepare")?r:ret);
        });
        java.nio.file.Path folder=java.nio.file.Files.createTempDirectory("selected-agent-transport-test");
        try{
            AgentTranscriptHandoff.Store store=new AgentTranscriptHandoff.Store(folder.toFile());store.initialize();
            deny(()->AgentTranscriptHandoff.send(s,conn,null,current,bound,store));yes(wire[0]==0);
            deny(()->AgentTranscriptHandoff.Consent.explicit(s,conn,false));yes(wire[0]==0);
            JSONObject accepted=AgentTranscriptHandoff.send(s,conn,AgentTranscriptHandoff.Consent.explicit(s,conn,true),current,bound,store);
            yes(wire[0]==1&&NativeTimeline.canonical(accepted).equals(NativeTimeline.canonical(r)));
            deny(()->AgentTranscriptHandoff.send(s,conn,AgentTranscriptHandoff.Consent.explicit(s,conn,true),current,bound,store));yes(wire[0]==1);
            JSONObject forged=new JSONObject(accepted.toString()).put("request_id",UUID.randomUUID().toString());
            deny(()->AgentTranscriptHandoff.pull(s,conn,forged,current,bound,store));yes(wire[0]==1);
            JSONObject received=AgentTranscriptHandoff.pull(s,conn,accepted,current,bound,store);yes(wire[0]==2&&NativeTimeline.canonical(received).equals(NativeTimeline.canonical(ret)));
            AgentTranscriptHandoff.Store cold=new AgentTranscriptHandoff.Store(folder.toFile());cold.initialize();
            yes(NativeTimeline.canonical(cold.read(s,conn,accepted,current)).equals(NativeTimeline.canonical(ret))&&wire[0]==2);
            // Uncertain prepare: one outbound attempt, no receipt, durable pending
            // survives cold reopen and blocks reoffer even with fresh consent.
            AgentTranscriptHandoff.Selection other=new AgentTranscriptHandoff.Selection(UUID.randomUUID().toString(),HEX,HEX,"he","Fixture uncertain");
            int[] attempted={0};
            ConfiguredAgentTransport uncertain=new ConfiguredAgentTransport(paired,other,current,new SelectedTranscriptDispatchFence(),(o,op,t,b,l,cancel)->{attempted[0]++;throw new IOException("uncertain write");});
            deny(()->AgentTranscriptHandoff.send(other,conn,AgentTranscriptHandoff.Consent.explicit(other,conn,true),current,uncertain,store));yes(attempted[0]==1&&store.pending(other,conn,current)&&store.readReceipt(other,conn,current)==null);
            yes(cold.pending(other,conn,current));
            ConfiguredAgentTransport fresh=new ConfiguredAgentTransport(paired,other,current,new SelectedTranscriptDispatchFence(),(o,op,t,b,l,cancel)->{attempted[0]++;return expected;});
            deny(()->AgentTranscriptHandoff.send(other,conn,AgentTranscriptHandoff.Consent.explicit(other,conn,true),current,fresh,cold));yes(attempted[0]==1);
        }finally{try(java.util.stream.Stream<java.nio.file.Path> paths=java.nio.file.Files.walk(folder)){for(java.nio.file.Path f:(Iterable<java.nio.file.Path>)paths.sorted(java.util.Comparator.reverseOrder())::iterator)java.nio.file.Files.delete(f);}}
        System.out.println("CONFIGURED_AGENT_TRANSPORT checks="+checks);
    }
}
