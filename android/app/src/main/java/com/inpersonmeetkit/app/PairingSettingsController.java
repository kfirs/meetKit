package com.inpersonmeetkit.app;
import java.io.IOException;
import java.util.function.LongSupplier;
import java.util.*;
import org.json.*;

/** Pure, unregistered owner Settings state machine. Only an authenticated
 * host-supplied verified connector offer may enter this boundary. Journal is
 * app-private metadata-only compare-and-set (not OS Bundle or secret storage).
 * The controller does not provide trust, persistent storage, UI, provider,
 * HTTP, or automatic sharing. Worker operations must not run on UI.
 */
final class PairingSettingsController {
    enum Phase { EMPTY, BEGIN_UNCERTAIN, WAITING_AGENT, WAITING_OWNER, CONFIRM_UNCERTAIN,
        ACTIVE, CANCEL_UNCERTAIN, CANCELED, EXPIRED, HOLD }
    enum Action { BEGIN, CHECK, RETRY_BEGIN, CONFIRM, DISCONNECT }
    interface Gate {
        /** Authoritative current owner, approved HTTPS origin and verified connector subject.
         * Host must invalidate local attached UI and dispatch on account/selection change. */
        boolean current(AgentTranscriptHandoff.Connection recipient,String origin)throws Exception;
    }
    interface Journal {
        Entry read()throws Exception;
        /** Linearizable immutable private metadata transaction, no credentials.
         * expectedRevision is 0 only for a new never-before-staged config. */
        boolean compareAndSet(long expectedRevision,Entry next)throws Exception;
    }
    interface Remote {
        ConfiguredAgentEnrollment.Slot begin(long duration)throws Exception;
        /** Metadata-only exact proposal lookup, null=unknown. Never creates a grant. */
        ConfiguredAgentEnrollment.Slot lookup(long duration)throws Exception;
        ConfiguredAgentEnrollment.Slot status(ConfiguredAgentEnrollment.Slot prior)throws Exception;
        ConfiguredAgentEnrollment.Slot confirm(ConfiguredAgentEnrollment.Slot prior)throws Exception;
        ConfiguredAgentEnrollment.Slot cancel(ConfiguredAgentEnrollment.Slot prior)throws Exception;
        /** Metadata-only exact proposal tombstone, linearized with late begin.
         * Required if initial begin response is uncertain and slot ID absent. */
        ConfiguredAgentEnrollment.Slot cancelProposal(long duration)throws Exception;
    }
    static final class Entry {
        final long revision,term,observedAt,slotObservedAt;
        final String owner,config,principal,origin;
        final Phase phase;
        final ConfiguredAgentEnrollment.Slot slot;
        final boolean localConfirmIntent,lookupUnknown;
        private Entry(long rev,long term,long observedAt,long slotObservedAt,AgentTranscriptHandoff.Connection recipient,String origin,Phase phase,
                ConfiguredAgentEnrollment.Slot slot,boolean localConfirmIntent,boolean lookupUnknown){
            this.revision=rev;this.term=term;this.observedAt=observedAt;this.slotObservedAt=slotObservedAt;owner=recipient.owner;config=recipient.config;principal=recipient.principal;
            this.origin=origin;this.phase=phase;this.slot=slot;this.localConfirmIntent=localConfirmIntent;this.lookupUnknown=lookupUnknown;
        }
    }
    /** Canonical nonsecret Journal encoding; storage implementation must
     * protect private CAS transaction and never infer send authority from it. */
    static byte[] encode(Entry e)throws Exception{
        need(e!=null);
        JSONObject j=new JSONObject().put("schema","meetmekit.owner-pairing-settings.v1").put("revision",e.revision)
            .put("duration_seconds",e.term).put("observed_at",e.observedAt).put("slot_observed_at",e.slotObservedAt)
            .put("owner_id",e.owner).put("agent_config_id",e.config).put("agent_principal",e.principal).put("origin",e.origin)
            .put("phase",e.phase.name()).put("local_confirm_intent",e.localConfirmIntent).put("lookup_unknown",e.lookupUnknown);
        if(e.slot==null)j.put("slot",JSONObject.NULL);
        else j.put("slot",e.slot.reference().put("state",e.slot.state).put("confirm_by",e.slot.confirmBy)
            .put("expires_at",e.slot.expires).put("duration_seconds",e.slot.duration));
        return AgentTranscriptHandoff.canonicalBytes(j);
    }
    private static long integer(JSONObject j,String k)throws Exception{
        Object n=j.get(k);need(n instanceof Integer||n instanceof Long);long v=((Number)n).longValue();need(v>=0&&v<9007199254740992L);return v;
    }
    /** Reopen exact previous nonsecret receipt metadata. Historical slot
     * observation is not fresh server status; the caller must check remotely. */
    static Entry decode(byte[] raw,AgentTranscriptHandoff.Connection expected,String approvedOrigin,long now)throws Exception{
        need(expected!=null&&now>0&&now<9007199254740992L);String origin=ServerOrigin.parse(approvedOrigin);
        JSONObject j=AgentTranscriptHandoff.parseCanonical(raw,8192);
        Set<String> keys=new HashSet<>();j.keys().forEachRemaining(keys::add);
        need(keys.equals(new HashSet<>(Arrays.asList("schema","revision","duration_seconds","observed_at","slot_observed_at","owner_id","agent_config_id","agent_principal","origin","phase","local_confirm_intent","lookup_unknown","slot"))));
        need("meetmekit.owner-pairing-settings.v1".equals(j.get("schema"))&&expected.owner.equals(j.get("owner_id"))&&expected.config.equals(j.get("agent_config_id"))&&expected.principal.equals(j.get("agent_principal"))&&origin.equals(j.get("origin")));
        long rev=integer(j,"revision"),term=integer(j,"duration_seconds"),observed=integer(j,"observed_at"),slotAt=integer(j,"slot_observed_at");
        need(rev>0&&term>=60&&term<=ConfiguredAgentEnrollment.MAX_TERM&&observed>0&&observed<=now&&slotAt<=observed);
        Object phaseValue=j.get("phase");need(phaseValue instanceof String);
        Phase phase=Phase.valueOf((String)phaseValue);need(phase!=Phase.EMPTY);
        Object intent=j.get("local_confirm_intent"),unknown=j.get("lookup_unknown");
        need(intent instanceof Boolean&&unknown instanceof Boolean);
        Object value=j.get("slot");ConfiguredAgentEnrollment.Slot slot=null;
        if(value==JSONObject.NULL)need(slotAt==0);
        else{
            need(value instanceof JSONObject&&slotAt>0);
            slot=ConfiguredAgentEnrollment.parseSlot(AgentTranscriptHandoff.canonicalBytes((JSONObject)value),expected,null,term,slotAt);
        }
        Entry e=new Entry(rev,term,observed,slotAt,expected,origin,phase,slot,(Boolean)intent,(Boolean)unknown);
        validate(e,expected,origin,now);need(java.util.Arrays.equals(raw,encode(e)));return e;
    }
    private static void validate(Entry e,AgentTranscriptHandoff.Connection recipient,String origin,long now)throws Exception{
        need(e!=null&&e.revision>0&&e.term>=60&&e.term<=ConfiguredAgentEnrollment.MAX_TERM&&e.observedAt>0&&e.observedAt<=now&&e.owner.equals(recipient.owner)&&e.config.equals(recipient.config)&&e.principal.equals(recipient.principal)&&e.origin.equals(origin)&&e.phase!=Phase.EMPTY);
        if(e.slot!=null)need(e.slotObservedAt>0&&e.slotObservedAt==e.slot.validatedAt&&e.slotObservedAt<=e.observedAt&&same(e.slot.connection,recipient)&&e.slot.duration==e.term);
        else need(e.slotObservedAt==0);
        if(e.localConfirmIntent)need(e.slot!=null);
        if(e.phase==Phase.ACTIVE)need(e.localConfirmIntent&&e.slot!=null&&"active".equals(e.slot.state));
        if(e.phase==Phase.WAITING_AGENT)need(e.slot!=null&&"pending_agent".equals(e.slot.state)&&!e.localConfirmIntent);
        if(e.phase==Phase.WAITING_OWNER||e.phase==Phase.CONFIRM_UNCERTAIN)need(e.slot!=null&&"pending_owner".equals(e.slot.state));
        if(e.phase==Phase.CONFIRM_UNCERTAIN)need(e.localConfirmIntent);
        if(e.phase==Phase.BEGIN_UNCERTAIN)need(e.slot==null&&!e.localConfirmIntent);
        if(e.phase==Phase.CANCELED)need(e.slot!=null&&"canceled".equals(e.slot.state));
        if(e.phase==Phase.EXPIRED)need(e.slot!=null&&"expired".equals(e.slot.state));
        if(e.lookupUnknown)need(e.phase==Phase.BEGIN_UNCERTAIN&&e.slot==null);
    }
    static final class View {
        final Phase phase;final boolean connectedLastVerified;final java.util.Set<Action> actions;
        private View(Phase p,boolean connected,Action... allowed){
            phase=p;connectedLastVerified=connected;
            java.util.EnumSet<Action> set=java.util.EnumSet.noneOf(Action.class);
            java.util.Collections.addAll(set,allowed);actions=java.util.Collections.unmodifiableSet(set);
        }
    }
    private final AgentTranscriptHandoff.Connection recipient;
    private final String origin;
    private final Gate gate;private final Journal journal;private final Remote remote;private final LongSupplier clock;
    PairingSettingsController(AgentTranscriptHandoff.Connection expected,String approvedOrigin,Gate gate,Journal journal,Remote remote,LongSupplier clock)throws Exception{
        need(expected!=null&&expected.principal.matches("[A-Za-z0-9_.:@-]{1,256}")&&gate!=null&&journal!=null&&remote!=null&&clock!=null);
        recipient=expected;origin=ServerOrigin.parse(approvedOrigin);this.gate=gate;this.journal=journal;this.remote=remote;this.clock=clock;
    }
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("pairing_settings_unavailable");}
    private void current()throws Exception{need(gate.current(recipient,origin));}
    private long now()throws Exception{long v=clock.getAsLong();need(v>0&&v<9007199254740992L);return v;}
    private static boolean same(AgentTranscriptHandoff.Connection a,AgentTranscriptHandoff.Connection b){return a!=null&&b!=null&&a.owner.equals(b.owner)&&a.config.equals(b.config)&&a.principal.equals(b.principal);}
    private Entry load()throws Exception{
        current();Entry e=journal.read();
        if(e!=null)validate(e,recipient,origin,now());
        current();return e;
    }
    private Entry next(Entry old,long term,Phase phase,ConfiguredAgentEnrollment.Slot slot,boolean confirmIntent,boolean lookupUnknown)throws Exception{
        current();long rev=old==null?1:Math.addExact(old.revision,1);
        long observed=now();need(old==null||observed>=old.observedAt);
        // Preserve the actual validation timestamp from parseSlot, never
        // substitute a later UI/journal clock. A delayed response may be
        // expired for current use but remains decodable as prior metadata.
        long slotAt=slot==null?0:slot.validatedAt;
        need(slotAt<=observed&&(old==null||slot==null||old.slot==null||slotAt>=old.slotObservedAt));
        Entry n=new Entry(rev,term,observed,slotAt,recipient,origin,phase,slot,confirmIntent,lookupUnknown);
        validate(n,recipient,origin,observed);need(journal.compareAndSet(old==null?0:old.revision,n));current();return n;
    }
    private Phase phase(Entry e)throws Exception{
        if(e==null)return Phase.EMPTY;
        if(e.phase==Phase.ACTIVE&&e.slot.expires<=now())return Phase.EXPIRED;
        if((e.phase==Phase.WAITING_AGENT||e.phase==Phase.WAITING_OWNER||e.phase==Phase.CONFIRM_UNCERTAIN)&&e.slot.confirmBy<=now())return Phase.HOLD;
        return e.phase;
    }
    /** Read-only UI projection. ACTIVE is last verified metadata, never a
     * send grant; actual send/pull rechecks authenticated status + consent. */
    View view(){
        try{
            Entry e=load();Phase p=phase(e);
            switch(p){
                case EMPTY:return new View(p,false,Action.BEGIN);
                case BEGIN_UNCERTAIN:return e.lookupUnknown?new View(p,false,Action.CHECK,Action.RETRY_BEGIN,Action.DISCONNECT):new View(p,false,Action.CHECK,Action.DISCONNECT);
                case WAITING_AGENT:return new View(p,false,Action.CHECK,Action.DISCONNECT);
                case WAITING_OWNER:return new View(p,false,Action.CHECK,Action.CONFIRM,Action.DISCONNECT);
                case CONFIRM_UNCERTAIN:return new View(p,false,Action.CHECK,Action.DISCONNECT);
                case ACTIVE:return new View(p,true,Action.CHECK,Action.DISCONNECT);
                case CANCEL_UNCERTAIN:return new View(p,false,Action.CHECK,Action.DISCONNECT);
                case HOLD:return new View(p,false,Action.CHECK,Action.DISCONNECT);
                default:return new View(p,false);
            }
        }catch(Exception held){return new View(Phase.HOLD,false);}
    }
    private void match(Entry expected,ConfiguredAgentEnrollment.Slot slot)throws Exception{
        need(slot!=null&&same(recipient,slot.connection)&&slot.duration==expected.term);
        if(expected.slot!=null){
            need(expected.slot.id.equals(slot.id)&&expected.slot.confirmBy==slot.confirmBy);
            if(expected.slot.expires>0)need(expected.slot.expires==slot.expires);
        }
    }
    private Entry apply(Entry expected,ConfiguredAgentEnrollment.Slot slot)throws Exception{
        current();match(expected,slot);
        Phase p;
        if(expected.phase==Phase.CANCEL_UNCERTAIN){
            // Never reopen a locally disconnected pair because an uncertain
            // remote cancellation is still in flight. Only tombstone closes.
            p="canceled".equals(slot.state)?Phase.CANCELED:"expired".equals(slot.state)?Phase.EXPIRED:Phase.CANCEL_UNCERTAIN;
        }else switch(slot.state){
            case "pending_agent":p=slot.confirmBy<=now()||expected.localConfirmIntent||expected.slot!=null&&"pending_owner".equals(expected.slot.state)?Phase.HOLD:Phase.WAITING_AGENT;break;
            case "pending_owner":p=slot.confirmBy<=now()?Phase.HOLD:Phase.WAITING_OWNER;break;
            case "active":p=expected.localConfirmIntent&&slot.expires>now()?Phase.ACTIVE:Phase.HOLD;break;
            case "canceled":p=Phase.CANCELED;break;
            case "expired":p=Phase.EXPIRED;break;
            default:p=Phase.HOLD;
        }
        return next(expected,expected.term,p,slot,expected.localConfirmIntent,false);
    }
    /** Last accepted exact metadata only. A downstream selected-send
     * adapter still needs fresh server status and independent share consent. */
    final class PairingPermit {
        private final long revision,expires;private final String enrollmentId;
        private PairingPermit(Entry e){revision=e.revision;expires=e.slot.expires;enrollmentId=e.slot.id;}
        boolean current(){
            try{Entry e=load();return e!=null&&e.revision==revision&&phase(e)==Phase.ACTIVE&&e.localConfirmIntent
                &&e.slot!=null&&enrollmentId.equals(e.slot.id)&&expires==e.slot.expires;}
            catch(Exception held){return false;}
        }
        /** Worker-only metadata equality, never an independent grant. */
        boolean matchesRoute(String exactEnrollment,long exactRevision){
            return enrollmentId.equals(exactEnrollment)&&revision==exactRevision&&current();
        }
        ConfiguredAgentEnrollment.Slot slot()throws Exception{
            need(current());Entry e=load();need(e!=null&&e.revision==revision&&phase(e)==Phase.ACTIVE);return e.slot;
        }
    }
    PairingPermit confirmedSlotForFreshCheck()throws Exception{
        Entry e=load();need(e!=null&&phase(e)==Phase.ACTIVE&&e.localConfirmIntent&&e.slot!=null);
        PairingPermit permit=new PairingPermit(e);need(permit.current());return permit;
    }
    /** An explicit Create connection action, no auto invocation or transfer. */
    void begin(long term,boolean explicitOwnerAction)throws Exception{
        need(explicitOwnerAction&&term>=60&&term<=ConfiguredAgentEnrollment.MAX_TERM);
        Entry e=load();need(e==null);Entry intent=next(null,term,Phase.BEGIN_UNCERTAIN,null,false,false);
        current();apply(intent,remote.begin(term));
    }
    /** Only after read-only lookup observed no slot, and new explicit owner
     * action. Same immutable configuration & duration, idempotent remotely. */
    void retryBegin(boolean explicitOwnerAction)throws Exception{
        need(explicitOwnerAction);Entry e=load();
        need(e!=null&&e.phase==Phase.BEGIN_UNCERTAIN&&e.lookupUnknown&&e.slot==null);
        Entry intent=next(e,e.term,Phase.BEGIN_UNCERTAIN,null,false,false);current();apply(intent,remote.begin(e.term));
    }
    void check()throws Exception{
        Entry e=load();need(e!=null);if(e.phase==Phase.CANCELED||e.phase==Phase.EXPIRED)return;
        current();ConfiguredAgentEnrollment.Slot slot=e.slot==null?remote.lookup(e.term):remote.status(e.slot);
        if(slot==null){
            need(e.slot==null&&(e.phase==Phase.BEGIN_UNCERTAIN||e.phase==Phase.CANCEL_UNCERTAIN));
            current();if(e.phase==Phase.BEGIN_UNCERTAIN)next(e,e.term,e.phase,null,false,true);
            return;
        }
        apply(e,slot);
    }
    /** Exact accepted slot + explicit owner tap; durable intent precedes
     * remote confirmation. A lost response cannot imply that no grant exists. */
    void confirm(boolean explicitOwnerAction)throws Exception{
        need(explicitOwnerAction);Entry e=load();need(e!=null&&e.phase==Phase.WAITING_OWNER&&e.slot!=null&&"pending_owner".equals(e.slot.state)&&e.slot.confirmBy>now());
        Entry intent=next(e,e.term,Phase.CONFIRM_UNCERTAIN,e.slot,true,false);
        current();apply(intent,remote.confirm(e.slot));
    }
    /** Immediate local disconnect before remote cancel. Metadata-only unknown
     * proposal cancellation must tombstone even if earlier begin not visible. */
    void disconnect(boolean explicitOwnerAction)throws Exception{
        need(explicitOwnerAction);Entry e=load();need(e!=null&&e.phase!=Phase.CANCELED&&e.phase!=Phase.EXPIRED);
        Entry intent=next(e,e.term,Phase.CANCEL_UNCERTAIN,e.slot,e.localConfirmIntent,false);
        current();ConfiguredAgentEnrollment.Slot r=e.slot==null?remote.cancelProposal(e.term):remote.cancel(e.slot);
        apply(intent,r);
    }
}
