package com.inpersonmeetkit.app;

import java.io.IOException;
import org.json.JSONArray;
import org.json.JSONObject;

/** Unregistered actual selected-session adapter. The caller owns serialized
 * worker, lifecycle observation and disposal/closeWorker. This adapter does
 * not establish owner/launch trust or create a network endpoint. */
final class MeetingAgentReviewSessionHost implements MeetingAgentReviewController.Host {
    private final SelectedAgentDetailSession session;
    private final MeetingAgentRecipientRoute.Preview route;
    private MeetingAgentReviewSessionHost(SelectedAgentDetailSession s,MeetingAgentRecipientRoute.Preview route){session=s;this.route=route;}
    /** Worker-only construction. The route's separately trusted current
     * callback must verify exact pairing journal revision/launch proof. */
    static MeetingAgentReviewController bind(SelectedAgentDetailSession s,MeetingAgentRecipientRoute.Preview route)throws Exception{
        if(s==null||route==null)throw new IOException("agent_review_held");
        MeetingAgentReviewSessionHost h=new MeetingAgentReviewSessionHost(s,route);
        try{
            if(!h.current())throw new IOException("agent_review_held");
            return new MeetingAgentReviewController(route,s.recipient.label,s.selected.text,h);
        }catch(Exception unavailable){h.retire();throw unavailable;}
    }
    private boolean identity() {
        MeetingAgentRecipientRoute.Selection x=route.selected;
        MeetingAgentRecipientRoute.Recipient r=route.recipient;
        return x.owner.equals(session.recipient.owner)&&x.meeting.equals(session.selected.meeting)
            &&x.seal.equals(session.selected.seal)&&x.version.equals(session.selected.version)
            &&r.owner.equals(session.recipient.owner)&&r.config.equals(session.recipient.config)
            &&r.principal.equals(session.recipient.principal);
    }
    @Override public boolean fast(){
        try{return identity()&&session.publicationAuthority.current(session.selected,session.recipient);}
        catch(Exception unavailable){return false;}
    }
    @Override public boolean current()throws Exception{
        return fast()&&route.current()&&session.permit.matchesRoute(route.recipient.enrollment,route.recipient.revision)
            &&session.workerAuthority.current(session.selected,session.recipient)&&fast();
    }
    @Override public boolean publish(Runnable action)throws Exception{
        return fast()&&session.gate.withCurrent(session.selected,session.recipient,action)&&fast();
    }
    private void require()throws Exception{if(!current())throw new IOException("agent_review_held");}
    private JSONObject receipt()throws Exception{return session.store.readReceipt(session.selected,session.recipient,session.workerAuthority);}
    private MeetingAgentReviewController.Outcome readResult(JSONObject receipt,JSONObject result)throws Exception{
        require();
        if(result==null)return MeetingAgentReviewController.Outcome.pending();
        // Revalidate actual canonical result and exact durable receipt before
        // exposing bounded review-only text. No arbitrary renderable markup.
        JSONObject exact=session.store.requireReceipt(session.selected,session.recipient,receipt,session.workerAuthority);
        AgentTranscriptHandoff.validateResult(result,exact,session.selected,session.recipient);
        StringBuilder visible=new StringBuilder(result.getString("summary"));
        JSONArray rows=result.getJSONArray("entries");
        for(int i=0;i<rows.length();i++){JSONObject row=rows.getJSONObject(i);visible.append("\n\n").append(row.getString("kind")).append(": ").append(row.getString("text"));}
        require();return MeetingAgentReviewController.Outcome.result(visible.toString());
    }
    @Override public MeetingAgentReviewController.Outcome load()throws Exception{
        require();JSONObject r=receipt();
        if(r==null)return session.store.pending(session.selected,session.recipient,session.workerAuthority)
            ?MeetingAgentReviewController.Outcome.unknown():MeetingAgentReviewController.Outcome.ready();
        return readResult(r,session.store.read(session.selected,session.recipient,r,session.workerAuthority));
    }
    @Override public MeetingAgentReviewController.Outcome send(MeetingAgentReviewController.Confirmation exact)throws Exception{
        require();if(exact==null||!exact.consume(route)||receipt()!=null||session.store.pending(session.selected,session.recipient,session.workerAuthority))throw new IOException("agent_review_held");
        require();
        AgentTranscriptHandoff.send(session.selected,session.recipient,AgentTranscriptHandoff.Consent.explicit(session.selected,session.recipient,true),
            session.workerAuthority,session.transport,session.store);
        require();return MeetingAgentReviewController.Outcome.pending();
    }
    @Override public MeetingAgentReviewController.Outcome check()throws Exception{
        require();JSONObject r=receipt();if(r==null)throw new IOException("agent_review_held");
        return readResult(r,AgentTranscriptHandoff.pull(session.selected,session.recipient,r,session.workerAuthority,session.transport,session.store));
    }
    @Override public void retire(){session.retire();}
}
