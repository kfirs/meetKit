package com.inpersonmeetkit.app;
import java.io.IOException;
import java.util.*;
import java.util.function.LongSupplier;
import org.json.*;

/** Unregistered owner-side enrollment wire and live pairing capability.
 * Host must separately authenticate the owner and selected verified connector
 * subject, and supply a bounded cancellable private HTTPS channel. A display
 * name, recording-upload token, or local installation is never authority.
 * No provider, route, credential persistence, automatic notification or UI
 * registration is provided. A failed/lost confirmation remains uncertain;
 * a fresh explicit client may query the exact prior enrollment metadata.
 */
final class ConfiguredAgentEnrollment {
    static final String ENROLLMENT="/v1/selected-transcript-enrollment/";
    static final String TRANSPORT="/v1/selected-transcript/";
    static final long MAX_TERM=7*86400L,CONFIRM_WINDOW=600L;
    private static final long TIMEOUT=30000L;
    interface VerifiedOwnerAccess {
        boolean current(String approvedOrigin,AgentTranscriptHandoff.Connection expected)throws Exception;
        String ownerBearer(String approvedOrigin,AgentTranscriptHandoff.Connection expected)throws Exception;
    }
    interface Wire {
        /** Host must bind to the exact TLS origin/path, no redirects or
         * unapproved destinations; cancellation hook must close pending I/O. */
        byte[] post(String origin,String path,String bearer,byte[] canonicalBody,String idempotencyKey,BoundedAgentCall.Cancellation cancellation)throws Exception;
    }
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("configured_agent_enrollment_unavailable");}
    private static boolean same(AgentTranscriptHandoff.Connection a,AgentTranscriptHandoff.Connection b){
        return a!=null&&b!=null&&a.owner.equals(b.owner)&&a.config.equals(b.config)&&a.principal.equals(b.principal)&&a.label.equals(b.label);
    }
    private static long integral(JSONObject o,String key)throws Exception{
        Object n=o.get(key);need(n instanceof Integer||n instanceof Long);long v=((Number)n).longValue();
        need(v>=0&&v<9007199254740992L);return v;
    }
    private static String string(JSONObject o,String key)throws Exception{Object v=o.get(key);need(v instanceof String);return (String)v;}
    private static Set<String> keys(JSONObject o){Set<String> r=new HashSet<>();o.keys().forEachRemaining(r::add);return r;}
    static JSONObject beginBody(AgentTranscriptHandoff.Connection c,long duration)throws Exception{
        need(c!=null&&c.principal.matches("[A-Za-z0-9_.:@-]{1,256}")&&duration>=60&&duration<=MAX_TERM);
        return ConfiguredAgentPairingStatus.request(c).put("duration_seconds",duration);
    }
    static final class Slot {
        final AgentTranscriptHandoff.Connection connection;
        final String id,state;final long confirmBy,expires,duration,validatedAt;
        private Slot(AgentTranscriptHandoff.Connection c,String id,String state,long confirmBy,long expires,long duration,long validatedAt){
            connection=c;this.id=id;this.state=state;this.confirmBy=confirmBy;this.expires=expires;this.duration=duration;this.validatedAt=validatedAt;
        }
        JSONObject reference()throws Exception{return ConfiguredAgentPairingStatus.request(connection).put("enrollment_id",id);}
    }
    static Slot parseSlot(byte[] raw,AgentTranscriptHandoff.Connection expected,String oldId,long term,long now)throws Exception{
        need(expected!=null&&term>=60&&term<=MAX_TERM&&now>0&&now<9007199254740992L);
        JSONObject o=AgentTranscriptHandoff.parseCanonical(raw,4096);
        need(keys(o).equals(new HashSet<>(Arrays.asList("owner_id","agent_config_id","agent_principal","enrollment_id","state","confirm_by","expires_at","duration_seconds"))));
        need(expected.owner.equals(string(o,"owner_id"))&&expected.config.equals(string(o,"agent_config_id"))&&expected.principal.equals(string(o,"agent_principal")));
        String id=string(o,"enrollment_id"),state=string(o,"state");
        need(!"00000000-0000-0000-0000-000000000000".equals(id)&&UUID.fromString(id).toString().equals(id)&&(oldId==null||oldId.equals(id)));
        long confirm=integral(o,"confirm_by"),expire=integral(o,"expires_at"),duration=integral(o,"duration_seconds");
        need(duration==term&&confirm>0&&confirm<=now+CONFIRM_WINDOW);
        if("pending_agent".equals(state)||"pending_owner".equals(state))need(confirm>now&&expire==0);
        else if("active".equals(state))need(expire>now&&expire-now<=term);
        else if("expired".equals(state))need(expire==0?now>=confirm:expire<=now);
        else if("canceled".equals(state))need(expire==0||expire-now<=term);
        else throw new IOException("configured_agent_enrollment_unavailable");
        return new Slot(expected,id,state,confirm,expire,duration,now);
    }
    /** One owner-controlled disposable client, exact immutable recipient
     * identity and approved origin. Every actual request is off the UI thread.
     * On timeout/cancel the client retires; no transparent retries. */
    static final class Client {
        private final String origin;
        private final AgentTranscriptHandoff.Connection recipient;
        private final VerifiedOwnerAccess access;private final Wire wire;private final LongSupplier clock;
        private final SelectedTranscriptDispatchFence fence=new SelectedTranscriptDispatchFence();
        Client(String approvedOrigin,AgentTranscriptHandoff.Connection expected,VerifiedOwnerAccess access,Wire wire,LongSupplier clock)throws Exception{
            origin=ServerOrigin.parse(approvedOrigin);
            need(expected!=null&&expected.principal.matches("[A-Za-z0-9_.:@-]{1,256}")&&access!=null&&wire!=null&&clock!=null);
            this.recipient=expected;this.access=access;this.wire=wire;this.clock=clock;
        }
        boolean boundTo(String approvedOrigin,AgentTranscriptHandoff.Connection expected)throws Exception{
            return same(recipient,expected)&&origin.equals(ServerOrigin.parse(approvedOrigin));
        }
        void retire(){fence.revoke();}
        private long now()throws Exception{long n=clock.getAsLong();need(n>0&&n<9007199254740992L);return n;}
        private void owner()throws Exception{need(access.current(origin,recipient));}
        private String bearer()throws Exception{
            owner();String t=access.ownerBearer(origin,recipient);need(t!=null&&t.matches("[A-Za-z0-9_-]{43,128}"));owner();return t;
        }
        private byte[] call(String path,JSONObject body)throws Exception{
            need(path.equals(TRANSPORT+"pairing")||Arrays.asList("begin","lookup","status","confirm","cancel","cancel-proposal").stream().anyMatch(op->path.equals(ENROLLMENT+op)));
            need(fence.begin());try{
                byte[] raw=AgentTranscriptHandoff.canonicalBytes(body);need(raw.length>0&&raw.length<=4096);
                String key=NativeTimeline.digest(body);
                // The trust callbacks and wire run inside the total bounded
                // worker call, so even a stalled verifier cannot hold caller.
                byte[] reply=BoundedAgentCall.execute(fence,TIMEOUT,cancel->{
                    cancel.check();String token=bearer();cancel.check();owner();cancel.check();
                    byte[] got=wire.post(origin,path,token,raw,key,cancel);
                    cancel.check();owner();cancel.check();return got;
                });
                need(fence.active()&&reply!=null&&reply.length>0&&reply.length<=4096);return reply;
            }finally{fence.finish();}
        }
        Slot begin(long term,boolean explicitOwnerApproval)throws Exception{
            need(explicitOwnerApproval);
            return parseSlot(call(ENROLLMENT+"begin",beginBody(recipient,term)),recipient,null,term,now());
        }
        /** Exact proposal lookup after lost begin response, no slot creation. */
        Slot lookup(long term)throws Exception{
            JSONObject reply=AgentTranscriptHandoff.parseCanonical(call(ENROLLMENT+"lookup",beginBody(recipient,term)),4096);
            if(keys(reply).equals(Collections.singleton("state"))&&"unknown".equals(string(reply,"state")))return null;
            need(keys(reply).equals(new HashSet<>(Arrays.asList("state","slot")))&&"found".equals(string(reply,"state"))&&reply.get("slot") instanceof JSONObject);
            return parseSlot(AgentTranscriptHandoff.canonicalBytes(reply.getJSONObject("slot")),recipient,null,term,now());
        }
        /** Explicit unknown-proposal cancellation; remote tombstone is
         * linearized with any earlier in-flight begin. */
        Slot cancelProposal(long term,boolean explicitOwnerApproval)throws Exception{
            need(explicitOwnerApproval);
            Slot r=parseSlot(call(ENROLLMENT+"cancel-proposal",beginBody(recipient,term)),recipient,null,term,now());
            need("canceled".equals(r.state));retire();return r;
        }
        /** Query metadata for the exact prior slot. No new owner approval
         * or sharing. The caller must have retained the exact durable slot. */
        Slot status(Slot prior)throws Exception{
            need(prior!=null&&same(recipient,prior.connection));
            Slot next=parseSlot(call(ENROLLMENT+"status",prior.reference()),recipient,prior.id,prior.duration,now());
            need(next.confirmBy==prior.confirmBy);
            if(prior.expires>0)need(next.expires==prior.expires);return next;
        }
        Slot confirm(Slot reviewed,boolean explicitOwnerApproval)throws Exception{
            need(explicitOwnerApproval&&reviewed!=null&&same(recipient,reviewed.connection)&&"pending_owner".equals(reviewed.state)&&reviewed.confirmBy>now());
            Slot next=parseSlot(call(ENROLLMENT+"confirm",reviewed.reference()),recipient,reviewed.id,reviewed.duration,now());
            need("active".equals(next.state)&&next.confirmBy==reviewed.confirmBy);
            return next;
        }
        Slot cancel(Slot prior,boolean explicitOwnerApproval)throws Exception{
            need(explicitOwnerApproval&&prior!=null&&same(recipient,prior.connection));
            Slot next=parseSlot(call(ENROLLMENT+"cancel",prior.reference()),recipient,prior.id,prior.duration,now());
            need("canceled".equals(next.state)&&next.confirmBy==prior.confirmBy);
            retire();return next;
        }
        /** A fresh exact owner-approved ACTIVE slot, not a pending status
         * or arbitrary label. Each use performs a fresh authenticated status
         * check (no validity window/cache used to hide server revocation).
         * Trusted app must independently persist explicit enrollment consent
         * and exact slot before relying on this capability across restart. */
        ConfiguredAgentTransport.Pairing pairing(Slot accepted,boolean ownerApprovedExactSlot)throws Exception{
            need(ownerApprovedExactSlot&&accepted!=null&&same(recipient,accepted.connection)&&"active".equals(accepted.state)&&accepted.expires>now());
            return new ConfiguredAgentTransport.Pairing(){
                public String approvedOrigin(){return origin;}
                public AgentTranscriptHandoff.Connection verifiedRecipient(){return recipient;}
                public boolean current(AgentTranscriptHandoff.Connection c)throws Exception{
                    if(!same(recipient,c)||accepted.expires<=now())return false;
                    try{
                        long observed=now();
                        ConfiguredAgentPairingStatus.Proof p=ConfiguredAgentPairingStatus.verify(recipient,observed,(raw,key)->{
                            JSONObject b=AgentTranscriptHandoff.parseCanonical(raw,4096);
                            need(key.equals(NativeTimeline.digest(b)));return call(TRANSPORT+"pairing",b);
                        });
                        return p.expiresAt==accepted.expires&&p.current(recipient,now());
                    }catch(Exception held){return false;}
                }
                public String ownerBearer(AgentTranscriptHandoff.Connection c)throws Exception{
                    need(same(recipient,c)&&accepted.expires>now()&&current(c));
                    // Resolve role credential under a separate bounded worker;
                    // the caller cannot be stranded by a trust/keystore callback.
                    need(fence.begin());byte[] bytes=null;
                    try{
                        bytes=BoundedAgentCall.execute(fence,TIMEOUT,cancel->{
                            cancel.check();String t=bearer();cancel.check();owner();cancel.check();
                            return t.getBytes(java.nio.charset.StandardCharsets.US_ASCII);
                        });
                        need(fence.active()&&bytes!=null&&bytes.length>=43&&bytes.length<=128&&accepted.expires>now());
                        String t=new String(bytes,java.nio.charset.StandardCharsets.US_ASCII);
                        need(t.matches("[A-Za-z0-9_-]{43,128}"));return t;
                    }finally{if(bytes!=null)Arrays.fill(bytes,(byte)0);fence.finish();}
                }
            };
        }
    }
}
