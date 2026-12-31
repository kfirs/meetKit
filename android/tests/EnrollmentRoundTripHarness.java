package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;
/** Synthetic private stdin/stdout adapter only; no credential printed,
 * no external network, recorder, Android runtime or provider.
 * Each real Java owner wire request is answered by local Python ASGI.
 */
public final class EnrollmentRoundTripHarness {
    static final String ORIGIN="https://fixture.invalid",TOKEN="O".repeat(48);
    static final BufferedReader reader=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8));
    static synchronized byte[] exchange(String origin,String path,String bearer,byte[] body,String key,BoundedAgentCall.Cancellation cancel)throws Exception{
        if(!ORIGIN.equals(origin)||!TOKEN.equals(bearer))throw new IOException();
        cancel.check();cancel.register(()->{try{reader.close();}catch(Exception ignored){}});
        JSONObject o=new JSONObject().put("path",path).put("body",AgentTranscriptHandoff.parseCanonical(body,128*1024)).put("idempotency_key",key);
        System.out.println(NativeTimeline.canonical(o));System.out.flush();
        String raw=reader.readLine();if(raw==null)throw new IOException();
        byte[] response=raw.getBytes(StandardCharsets.UTF_8);cancel.check();return response;
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=1)throw new IOException();
        AgentTranscriptHandoff.Connection c=SelectedTranscriptWireHarness.recipient();
        AgentTranscriptHandoff.Selection s=SelectedTranscriptWireHarness.selection();
        ConfiguredAgentEnrollment.VerifiedOwnerAccess access=new ConfiguredAgentEnrollment.VerifiedOwnerAccess(){
            public boolean current(String origin,AgentTranscriptHandoff.Connection expected){return ORIGIN.equals(origin)&&expected==c;}
            public String ownerBearer(String origin,AgentTranscriptHandoff.Connection expected){return TOKEN;}
        };
        ConfiguredAgentEnrollment.Client client=new ConfiguredAgentEnrollment.Client(ORIGIN,c,access,EnrollmentRoundTripHarness::exchange,()->1000L);
        ConfiguredAgentEnrollment.Slot opening=client.begin(3600,true);
        if(!"pending_agent".equals(opening.state))throw new IOException();
        ConfiguredAgentEnrollment.Slot pending=client.status(opening);
        if(!"pending_owner".equals(pending.state))throw new IOException();
        ConfiguredAgentEnrollment.Slot active=client.confirm(pending,true);
        ConfiguredAgentTransport.Pairing pairing=client.pairing(active,true);
        AgentTranscriptHandoff.Authority authority=(selected,recipient)->selected==s&&recipient==c;
        ConfiguredAgentTransport transport=new ConfiguredAgentTransport(pairing,s,authority,new SelectedTranscriptDispatchFence(),
            (origin,operation,bearer,body,max,cancel)->{
                byte[] result=exchange(origin,ConfiguredAgentEnrollment.TRANSPORT+operation,bearer,body,
                    NativeTimeline.digest(AgentTranscriptHandoff.parseCanonical(body,128*1024)),cancel);
                if(result.length>max)throw new IOException();return result;
            });
        AgentTranscriptHandoff.Store store=new AgentTranscriptHandoff.Store(new File(args[0]));store.initialize();
        JSONObject receipt=AgentTranscriptHandoff.send(s,c,AgentTranscriptHandoff.Consent.explicit(s,c,true),authority,transport,store);
        JSONObject result=AgentTranscriptHandoff.pull(s,c,receipt,authority,transport,store);
        if(result==null)throw new IOException();
        AgentTranscriptHandoff.Store cold=new AgentTranscriptHandoff.Store(new File(args[0]));
        if(!NativeTimeline.canonical(result).equals(NativeTimeline.canonical(cold.read(s,c,receipt,authority))))throw new IOException();
        client.retire();
        System.out.println("ENROLLMENT_MOBILE_SELECTED_RESULT_COLD:PASS");System.out.flush();
    }
}
