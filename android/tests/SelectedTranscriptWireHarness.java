package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.*;

/** Synthetic cross-language protocol vector using actual mobile canonical code.
 * No credential, remote endpoint, file/media or provider access. */
public final class SelectedTranscriptWireHarness {
    private static final String OWNER="11111111-1111-4111-8111-111111111111",CONFIG="22222222-2222-4222-8222-222222222222",MEETING="33333333-3333-4333-8333-333333333333";
    private static final String SEAL=String.join("",Collections.nCopies(64,"a")),VERSION=String.join("",Collections.nCopies(64,"b"));
    static AgentTranscriptHandoff.Connection recipient()throws Exception{return new AgentTranscriptHandoff.Connection(OWNER,CONFIG,"fixture-agent","Fixture reviewer");}
    static AgentTranscriptHandoff.Selection selection()throws Exception{return new AgentTranscriptHandoff.Selection(MEETING,SEAL,VERSION,"he","דנה ביקשה לבדוק גיבוי.\nQuote: \"כן\" \\ folder 🎯\tא\u05b0");}
    public static void main(String[] args)throws Exception{
        if(args.length!=1)throw new IllegalArgumentException();
        AgentTranscriptHandoff.Connection c=recipient();AgentTranscriptHandoff.Selection s=selection();
        JSONObject envelope=AgentTranscriptHandoff.envelope(s,c);
        if("emit".equals(args[0])){
            System.out.write(AgentTranscriptHandoff.canonicalBytes(envelope));System.out.write('\n');return;
        }
        if(!"verify".equals(args[0]))throw new IllegalArgumentException();
        BufferedReader reader=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8));
        String rawPair=reader.readLine(),rawReceipt=reader.readLine(),rawResult=reader.readLine();
        if(rawPair==null||rawReceipt==null||rawResult==null||reader.readLine()!=null)throw new IllegalArgumentException();
        ConfiguredAgentPairingStatus.Proof proof=ConfiguredAgentPairingStatus.verify(c,1000,(body,key)->{JSONObject exact=ConfiguredAgentPairingStatus.request(c);if(!Arrays.equals(body,AgentTranscriptHandoff.canonicalBytes(exact))||!key.equals(NativeTimeline.digest(exact)))throw new IOException();return rawPair.getBytes(StandardCharsets.UTF_8);});
        if(!proof.current(c,1000)||proof.current(c,2000))throw new IOException();
        JSONObject receipt=AgentTranscriptHandoff.parseCanonical(rawReceipt.getBytes(StandardCharsets.UTF_8),4096);
        JSONObject result=AgentTranscriptHandoff.parseCanonical(rawResult.getBytes(StandardCharsets.UTF_8),AgentTranscriptHandoff.MAX_RESULT);
        AgentTranscriptHandoff.validateReceipt(receipt,s,c);AgentTranscriptHandoff.validateResult(result,receipt,s,c);
        System.out.println("SELECTED_TRANSCRIPT_MOBILE_WIRE:PASS");
    }
}
