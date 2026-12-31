package com.inpersonmeetkit.app;
import java.io.IOException;
import java.util.Set;
import java.util.HashSet;
import java.util.Arrays;
import org.json.*;

/** Unregistered owner-side pairing status parser. The caller supplies an already
 * approved account/config/principal from trusted identity enrollment and an
 * authenticated private channel, never user-entered names or route defaults.
 * This verifies status, not identity enrollment or device attestation. */
final class ConfiguredAgentPairingStatus {
    interface VerifiedOwnerChannel {
        // Must authenticate the exact owner with the separately approved owner
        // role credential, fixed HTTPS origin, /pairing route, bounded I/O.
        byte[] status(byte[] canonicalBody,String idempotencyKey)throws Exception;
    }
    static final class Proof {
        private final String owner,config,principal;final long observedAt,expiresAt;
        private Proof(AgentTranscriptHandoff.Connection c,long observed,long expires){
            owner=c.owner;config=c.config;principal=c.principal;observedAt=observed;expiresAt=expires;
        }
        boolean current(AgentTranscriptHandoff.Connection c,long now){
            return c!=null&&owner.equals(c.owner)&&config.equals(c.config)&&principal.equals(c.principal)
                    &&now>=observedAt&&now<expiresAt;
        }
    }
    private ConfiguredAgentPairingStatus(){}
    private static void need(boolean b)throws IOException{if(!b)throw new IOException("configured_agent_pairing_unavailable");}
    static JSONObject request(AgentTranscriptHandoff.Connection c)throws Exception{
        need(c!=null);return new JSONObject().put("owner_id",c.owner).put("agent_config_id",c.config).put("agent_principal",c.principal);
    }
    static Proof verify(AgentTranscriptHandoff.Connection expected,long now,VerifiedOwnerChannel channel)throws Exception{
        need(expected!=null&&now>0&&now<9007199254740992L&&channel!=null);
        JSONObject request=request(expected);
        byte[] raw=channel.status(AgentTranscriptHandoff.canonicalBytes(request),NativeTimeline.digest(request));
        JSONObject reply=AgentTranscriptHandoff.parseCanonical(raw,4096);
        Set<String> keys=new HashSet<>();reply.keys().forEachRemaining(keys::add);
        need(keys.equals(new HashSet<>(Arrays.asList("owner_id","agent_config_id","agent_principal","state","expires_at"))));
        for(String k:Arrays.asList("owner_id","agent_config_id","agent_principal"))need(reply.get(k) instanceof String&&request.get(k).equals(reply.get(k)));
        need(reply.get("state") instanceof String&&"active".equals(reply.get("state")));
        Object expiry=reply.get("expires_at");need(expiry instanceof Integer||expiry instanceof Long);long end=((Number)expiry).longValue();
        need(end>now&&end-now<=7*86400L);return new Proof(expected,now,end);
    }
}
