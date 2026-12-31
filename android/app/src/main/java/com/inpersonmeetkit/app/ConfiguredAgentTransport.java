package com.inpersonmeetkit.app;

import java.io.*;
import java.net.URL;
import java.util.Arrays;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

/** Provider-neutral owner side of the selected-transcript protocol.
 * No pairing implementation, route registration, credential store, or caller is
 * provided here. Do not construct from device-local display preferences or the
 * recording-upload writer token. Only a separately approved authenticated owner
 * pairing may supply this capability. Call exclusively through the existing
 * explicit-consent handoff with durable receipt/current held selected source. */
final class ConfiguredAgentTransport implements AgentTranscriptHandoff.Transport {
    private static final String PREFIX="/v1/selected-transcript/";
    private static final int MAX_WIRE=128*1024;
    private static final int TOTAL_EXCHANGE_MILLIS=30000;
    interface Pairing {
        /** Immutable owner-approved HTTPS origin and verified recipient identity.
         * Host must authenticate the owner/config/principal and verify revocation
         * and expiry; strings alone are never authority. */
        String approvedOrigin();
        AgentTranscriptHandoff.Connection verifiedRecipient();
        boolean current(AgentTranscriptHandoff.Connection recipient)throws Exception;
        /** Separate owner role credential, resolved from approved private storage
         * on the worker only. Never an agent/recording-upload credential. */
        String ownerBearer(AgentTranscriptHandoff.Connection recipient)throws Exception;
    }
    interface Exchange {
        byte[] post(String origin,String operation,String bearer,byte[] body,int responseLimit,BoundedAgentCall.Cancellation cancellation)throws Exception;
    }
    private final Pairing pairing;
    private final AgentTranscriptHandoff.Connection recipient;
    private final AgentTranscriptHandoff.Selection selection;
    private final AgentTranscriptHandoff.Authority authority;
    private final String origin;
    private final Exchange exchange;
    private final SelectedTranscriptDispatchFence dispatch;
    ConfiguredAgentTransport(Pairing paired,AgentTranscriptHandoff.Selection selection,
                             AgentTranscriptHandoff.Authority authority,SelectedTranscriptDispatchFence dispatch)throws Exception{
        this(paired,selection,authority,dispatch,ConfiguredAgentTransport::httpsPost);
    }
    ConfiguredAgentTransport(Pairing paired,AgentTranscriptHandoff.Selection selection,
                             AgentTranscriptHandoff.Authority authority,SelectedTranscriptDispatchFence dispatch,Exchange exchange)throws Exception{
        need(paired!=null&&selection!=null&&authority!=null&&dispatch!=null&&exchange!=null);
        this.pairing=paired;this.selection=selection;this.authority=authority;this.dispatch=dispatch;this.exchange=exchange;
        recipient=paired.verifiedRecipient();need(recipient!=null);origin=ServerOrigin.parse(paired.approvedOrigin());current();
    }
    AgentTranscriptHandoff.Connection recipient(){return recipient;}
    private static void need(boolean allowed)throws IOException{if(!allowed)throw new IOException("configured_agent_unavailable");}
    private static boolean same(AgentTranscriptHandoff.Connection a,AgentTranscriptHandoff.Connection b){
        return a!=null&&b!=null&&a.owner.equals(b.owner)&&a.config.equals(b.config)&&a.principal.equals(b.principal)&&a.label.equals(b.label);
    }
    private void current()throws Exception{
        need(same(recipient,pairing.verifiedRecipient())&&origin.equals(ServerOrigin.parse(pairing.approvedOrigin()))&&pairing.current(recipient));
        AgentTranscriptHandoff.check(selection,recipient,authority);
    }
    private byte[] request(String operation,JSONObject body,int limit)throws Exception{
        current();need(dispatch.begin());
        try{
            current();need(dispatch.active());String bearer=pairing.ownerBearer(recipient);
            need(bearer!=null&&bearer.matches("[A-Za-z0-9_-]{43,128}"));
            byte[] raw=AgentTranscriptHandoff.canonicalBytes(body);need(raw.length>0&&raw.length<=MAX_WIRE);
            current();need(dispatch.active());byte[] response=BoundedAgentCall.execute(dispatch,TOTAL_EXCHANGE_MILLIS,cancel->exchange.post(origin,operation,bearer,raw,limit,cancel));
            current();need(dispatch.active());need(response!=null&&response.length>0&&response.length<=limit);
            return response;
        }finally{dispatch.finish();}
    }
    @Override public byte[] prepare(JSONObject body)throws Exception{
        need(body!=null&&Arrays.equals(AgentTranscriptHandoff.canonicalBytes(body),AgentTranscriptHandoff.canonicalBytes(AgentTranscriptHandoff.envelope(selection,recipient))));
        byte[] response=request("prepare",body,4096);AgentTranscriptHandoff.validateReceipt(AgentTranscriptHandoff.parseCanonical(response,4096),selection,recipient);
        return response;
    }
    @Override public byte[] result(JSONObject receipt)throws Exception{
        AgentTranscriptHandoff.validateReceipt(receipt,selection,recipient);
        byte[] response=request("result",receipt,AgentTranscriptHandoff.MAX_RESULT);
        JSONObject parsed=AgentTranscriptHandoff.parseCanonical(response,AgentTranscriptHandoff.MAX_RESULT);
        if(parsed.length()==1&&parsed.opt("pending")==Boolean.TRUE)return null;
        AgentTranscriptHandoff.validateResult(parsed,receipt,selection,recipient);return response;
    }
    private static byte[] httpsPost(String origin,String operation,String bearer,byte[] body,int responseLimit,BoundedAgentCall.Cancellation cancellation)throws Exception{
        cancellation.check();
        need("prepare".equals(operation)||"result".equals(operation));
        HttpsURLConnection connection=(HttpsURLConnection)new URL(origin+PREFIX+operation).openConnection();
        try{
            cancellation.register(connection::disconnect);cancellation.check();
            connection.setInstanceFollowRedirects(false);connection.setUseCaches(false);
            connection.setConnectTimeout(10000);connection.setReadTimeout(15000);
            connection.setRequestMethod("POST");connection.setDoOutput(true);
            connection.setRequestProperty("Authorization","Bearer "+bearer);
            connection.setRequestProperty("Content-Type","application/json");
            connection.setRequestProperty("Accept","application/json");
            connection.setRequestProperty("Accept-Encoding","identity");
            connection.setRequestProperty("Cache-Control","no-store");
            // The selected service deduplicates canonical prepare by exact
            // selection key. This additional header is advisory, not authority.
            connection.setRequestProperty("Idempotency-Key",NativeTimeline.digest(AgentTranscriptHandoff.parseCanonical(body,MAX_WIRE)));
            connection.setFixedLengthStreamingMode(body.length);
            cancellation.check();try(OutputStream out=connection.getOutputStream()){
                for(int offset=0;offset<body.length;){cancellation.check();int n=Math.min(4096,body.length-offset);out.write(body,offset,n);offset+=n;}
                cancellation.check();
            }
            cancellation.check();
            need(connection.getResponseCode()==200);
            String content=connection.getContentType();need(content!=null&&content.split(";",2)[0].trim().equalsIgnoreCase("application/json"));
            String encoding=connection.getContentEncoding();need(encoding==null||encoding.equalsIgnoreCase("identity"));
            long expected=connection.getContentLengthLong();need(expected<0||expected<=responseLimit);
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            try(InputStream in=connection.getInputStream()){
                byte[] buf=new byte[4096];int n;
                while(true){cancellation.check();n=in.read(buf);cancellation.check();if(n==-1)break;need(n<=responseLimit-bytes.size());bytes.write(buf,0,n);}
            }
            cancellation.check();need(expected<0||expected==bytes.size());return bytes.toByteArray();
        }finally{connection.disconnect();}
    }
}
