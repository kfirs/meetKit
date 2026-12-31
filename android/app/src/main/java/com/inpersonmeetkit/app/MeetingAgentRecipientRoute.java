package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;

/** Local recipient policy for a separately authorized host. Metadata only:
 * does not create pairing authority, launch, consent to recording, perform I/O
 * or send a transcript. Normal app has no registered provider. */
final class MeetingAgentRecipientRoute {
    enum Origin { ORDINARY, VERIFIED_AGENT_INITIATED }
    private static void need(boolean ok)throws IOException {
        if(!ok)throw new IOException("meeting_agent_route_unavailable");
    }
    private static String id(String raw)throws IOException {
        try { UUID u=UUID.fromString(raw);need(raw.equals(u.toString())&&(u.getMostSignificantBits()!=0||u.getLeastSignificantBits()!=0));return raw; }
        catch(IllegalArgumentException|NullPointerException bad){throw new IOException("meeting_agent_route_unavailable");}
    }
    private static String digest(String raw)throws IOException{
        need(raw!=null&&raw.matches("[a-f0-9]{64}"));return raw;
    }
    static final class Selection {
        final String owner,meeting,seal,version;
        Selection(String owner,String meeting,String seal,String version)throws IOException{
            this.owner=id(owner);this.meeting=id(meeting);this.seal=digest(seal);this.version=digest(version);
        }
        boolean same(Selection other){return other!=null&&owner.equals(other.owner)&&meeting.equals(other.meeting)&&seal.equals(other.seal)&&version.equals(other.version);}
    }
    static final class Recipient {
        final String owner,config,principal,enrollment;
        final long revision;
        Recipient(String owner,String config,String principal,String enrollment,long revision)throws IOException{
            this.owner=id(owner);this.config=id(config);this.enrollment=id(enrollment);
            need(principal!=null&&principal.matches("[A-Za-z0-9_.:@-]{1,256}")&&revision>0);
            this.principal=principal;this.revision=revision;
        }
        boolean same(Recipient other){return other!=null&&owner.equals(other.owner)&&config.equals(other.config)&&principal.equals(other.principal)&&enrollment.equals(other.enrollment)&&revision==other.revision;}
    }
    /** Initiation must be retrieved by trusted host from an already verified
     * app-open/meeting binding, never title, label, Intent extra or model text.
     * This class doesn't establish that proof. No launch expiry is inferred:
     * the host verifies actual association and current pairing separately. */
    static final class Initiation {
        final String meeting,proofDigest;final Recipient recipient;
        Initiation(String meeting,String proofDigest,Recipient recipient)throws IOException{
            this.meeting=id(meeting);this.proofDigest=digest(proofDigest);need(recipient!=null);this.recipient=recipient;
        }
    }
    interface Current {
        /** Worker-only exact current selected source, verified owner, active
         * pairing and current enrollment revision. Must verify initiation
         * proof binding too when non-null. Host owns dispatch/lease fence. */
        boolean check(Selection selected,Recipient recipient,Initiation initiation)throws Exception;
    }
    static final class Preview {
        final Selection selected;final Recipient recipient;final Origin origin;
        final Initiation initiation;
        private final Current authority;
        private final AtomicBoolean retired=new AtomicBoolean(),used=new AtomicBoolean();
        private Preview(Selection s,Recipient r,Origin o,Initiation i,Current a){selected=s;recipient=r;origin=o;initiation=i;authority=a;}
        /** A changed source/pair/lifecycle must retire before visible publication.
         * This preview is not a transfer capability and may never mint consent. */
        void retire(){retired.set(true);}
        boolean notRetired(){return !retired.get();}
        boolean current()throws Exception{
            if(retired.get())return false;
            try{
                boolean ok=authority.check(selected,recipient,initiation)&&!retired.get();
                if(!ok)retire();return ok;
            }catch(Exception unavailable){retire();throw unavailable;}
        }
        /** Only called in an explicit visible confirmation handler; final
         * selected Handoff Consent and current worker/dispatch gate remain
         * mandatory. Exact comparison protects stale presentation changes. */
        boolean confirm(Selection shown,Recipient shownRecipient,boolean explicitTap)throws Exception{
            if(!explicitTap||!selected.same(shown)||!recipient.same(shownRecipient))return false;
            if(!current()||!used.compareAndSet(false,true))return false;
            return current();
        }
    }
    static Preview preview(Selection selected,Origin origin,Recipient explicitlySelected,Initiation verifiedInitiation,Current authority)throws Exception{
        need(selected!=null&&origin!=null&&explicitlySelected!=null&&authority!=null);
        need(selected.owner.equals(explicitlySelected.owner));
        if(origin==Origin.ORDINARY)need(verifiedInitiation==null);
        else need(verifiedInitiation!=null&&selected.meeting.equals(verifiedInitiation.meeting)
            &&explicitlySelected.same(verifiedInitiation.recipient));
        Preview p=new Preview(selected,explicitlySelected,origin,verifiedInitiation,authority);
        need(p.current());return p;
    }
}
