package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.*;
import java.util.concurrent.Executor;
import org.json.JSONObject;

/** Product Settings presenter. No default binding, credentials, network or
 * selected scope. A host must supply exact authenticated identity, synchronous
 * retirement, a held selected-source lease and bounded worker operations. */
final class PairingPanelSession {
    enum ReviewPhase { NONE, AVAILABLE, PENDING, RECEIPT, RESULT, HOLD }
    interface Binding {
        AgentTranscriptHandoff.Connection recipient();
        PairingSettingsController controller();
        /** Lightweight current presentation/account lease; never I/O on UI. */
        boolean current();
        /** Invoke at most once, synchronously under the exact current presentation lease; no invocation if denied. */
        boolean publishCurrent(AgentTranscriptHandoff.Connection expected,Runnable action);
        /** Called on attach/detach, synchronously retire UI and dispatch lease on detach. */
        void visible(boolean enabled);
        /** Settings-only disconnect must synchronously retire selected review
         * dispatch/presentation before worker cancellation. No default grant. */
        default boolean retireSelectedReviews(){return false;}
        /** Read-only, exact selection/receipt, fresh authorization on worker. */
        Review read(PairingSettingsController.PairingPermit permit)throws Exception;
        /** Exact held selection; consent already one-use and bound to the displayed envelope. */
        void send(PairingSettingsController.PairingPermit permit,AgentTranscriptHandoff.Selection selection,
                  AgentTranscriptHandoff.Consent consent)throws Exception;
        void pull(PairingSettingsController.PairingPermit permit,AgentTranscriptHandoff.Selection selection)throws Exception;
    }
    static final class Review {
        final ReviewPhase phase;final AgentTranscriptHandoff.Selection selection;final String summary;
        Review(ReviewPhase phase,AgentTranscriptHandoff.Selection selected,String summary){
            this.phase=Objects.requireNonNull(phase);selection=selected;this.summary=summary==null?"":summary;
            if((phase==ReviewPhase.AVAILABLE||phase==ReviewPhase.RECEIPT||phase==ReviewPhase.RESULT)&&selected==null)throw new IllegalArgumentException();
            if(phase!=ReviewPhase.RESULT&&!this.summary.isEmpty())throw new IllegalArgumentException();
        }
        static Review none(){return new Review(ReviewPhase.NONE,null,"");}
    }
    static final class State {
        final String label,status;final PairingSettingsController.View pairing;final Review review;final boolean busy;
        State(String label,String status,PairingSettingsController.View pairing,Review review,boolean busy){
            this.label=label;this.status=status;this.pairing=pairing;this.review=review;this.busy=busy;
        }
        boolean allows(PairingSettingsController.Action action){return !busy&&pairing!=null&&pairing.actions.contains(action);}
        boolean canShare(){return !busy&&pairing!=null&&pairing.connectedLastVerified&&review.phase==ReviewPhase.AVAILABLE;}
        boolean canPull(){return !busy&&pairing!=null&&pairing.connectedLastVerified&&review.phase==ReviewPhase.RECEIPT;}
    }
    static final class Proposal {
        final AgentTranscriptHandoff.Selection selection;final AgentTranscriptHandoff.Connection recipient;final long epoch;
        private boolean used;
        private Proposal(AgentTranscriptHandoff.Selection s,AgentTranscriptHandoff.Connection c,long e){selection=s;recipient=c;epoch=e;}
    }
    interface Listener {void changed(State value);}
    static final String UNAVAILABLE="No verified agent connection is available here yet. Names stay on this device; no sharing is granted.";
    private final Binding binding;private final boolean selectedReviewEnabled;private final Executor worker,publish;private final Listener listener;
    private volatile long epoch;private volatile boolean visible;private volatile AgentTranscriptHandoff.Connection attachedRecipient;
    private State state=unavailable();private Proposal proposal;private boolean inFlight;
    PairingPanelSession(Binding binding,Executor worker,Executor publish,Listener listener){
        this(binding,worker,publish,listener,true);
    }
    PairingPanelSession(Binding binding,Executor worker,Executor publish,Listener listener,boolean selectedReviewEnabled){
        this.binding=binding;this.selectedReviewEnabled=selectedReviewEnabled;this.worker=Objects.requireNonNull(worker);this.publish=Objects.requireNonNull(publish);this.listener=Objects.requireNonNull(listener);
    }
    private static State unavailable(){return new State("",UNAVAILABLE,null,Review.none(),false);}
    private State waiting(){return new State("","Checking verified connection…",null,Review.none(),true);}
    private void show(State s){state=s;listener.changed(s);}
    private boolean live(long e){return visible&&epoch==e&&binding!=null&&attachedRecipient!=null&&binding.recipient()==attachedRecipient&&binding.current();}
    void attach(){
        if(visible)return;visible=true;epoch++;proposal=null;
        if(binding==null){show(unavailable());return;}
        if(inFlight){show(waiting());return;}
        attachedRecipient=binding.recipient();binding.visible(true);if(!live(epoch)){show(unavailable());return;}
        launch(null,null,null);
    }
    void detach(){
        visible=false;epoch++;proposal=null;attachedRecipient=null;if(binding!=null)binding.visible(false);show(unavailable());
    }
    void refresh(){if(binding!=null&&!live(epoch)){detach();return;}if(visible&&!state.busy&&binding!=null)launch(null,null,null);}
    void act(PairingSettingsController.Action action){
        if(!live(epoch)){if(binding!=null)detach();return;}
        if(!visible||!state.allows(action))return;
        if(action==PairingSettingsController.Action.DISCONNECT&&!selectedReviewEnabled){
            try{if(!binding.retireSelectedReviews()){detach();return;}}catch(RuntimeException held){detach();return;}
        }
        proposal=null;launch(action,null,null);
    }
    Proposal preview(){
        if(!selectedReviewEnabled)return null;
        if(!live(epoch)){if(binding!=null)detach();return null;}
        if(!visible||!state.canShare())return null;
        proposal=new Proposal(state.review.selection,attachedRecipient,epoch);
        return proposal;
    }
    void cancel(Proposal p){if(proposal==p)proposal=null;}
    void accept(Proposal p){
        if(!selectedReviewEnabled)return;
        if(p==null||p!=proposal||p.used)return;
        if(p.epoch!=epoch||!visible||!state.canShare()||!live(epoch)
                ||p.selection!=state.review.selection||p.recipient!=binding.recipient()){p.used=true;proposal=null;if(binding!=null)detach();return;}
        p.used=true;proposal=null;
        try{launch(null,p.selection,AgentTranscriptHandoff.Consent.explicit(p.selection,p.recipient,true));}
        catch(Exception held){show(unavailable());}
    }
    void pull(){if(!selectedReviewEnabled)return;if(!live(epoch)){if(binding!=null)detach();return;}if(visible&&state.canPull()){proposal=null;launch(null,state.review.selection,null);}}
    private static String status(PairingSettingsController.Phase p){
        switch(p){
            case EMPTY:return "Verified recipient available. Create a connection to continue.";
            case WAITING_AGENT:return "Waiting for the selected agent to accept.";
            case WAITING_OWNER:return "Agent accepted. Confirm the exact selected recipient.";
            case ACTIVE:return "Connected (last verified). Sharing still requires separate consent.";
            case BEGIN_UNCERTAIN:case CONFIRM_UNCERTAIN:return "Connection outcome unknown. Check status before continuing.";
            case CANCEL_UNCERTAIN:return "Disconnected locally. Check remote cancellation status.";
            case CANCELED:return "Connection canceled. No sharing granted.";
            case EXPIRED:return "Connection expired. No sharing granted.";
            default:return "Connection unavailable. No sharing granted.";
        }
    }
    private State snapshot(long e)throws Exception{
        if(!live(e))throw new IOException();
        PairingSettingsController.View p=binding.controller().view();
        Review r=Review.none();
        if(selectedReviewEnabled&&p.connectedLastVerified){
            PairingSettingsController.PairingPermit permit=binding.controller().confirmedSlotForFreshCheck();
            if(live(e)&&permit.current())r=binding.read(permit);
            if(!permit.current())return unavailable();
        }
        if(!live(e))throw new IOException();
        return new State(binding.recipient().label,status(p.phase),p,r,false);
    }
    private void launch(PairingSettingsController.Action action,AgentTranscriptHandoff.Selection selected,AgentTranscriptHandoff.Consent consent){
        if(inFlight)return;inFlight=true;long e=epoch;show(waiting());
        try{worker.execute(()->{
            State next;
            try{
                if(!live(e))throw new IOException();
                PairingSettingsController c=binding.controller();
                if(action!=null)switch(action){
                    case BEGIN:c.begin(3600,true);break;
                    case CHECK:c.check();break;
                    case RETRY_BEGIN:c.retryBegin(true);break;
                    case CONFIRM:c.confirm(true);break;
                    case DISCONNECT:c.disconnect(true);break;
                }
                else if(selected!=null){
                    if(!selectedReviewEnabled)throw new IOException();
                    PairingSettingsController.PairingPermit permit=c.confirmedSlotForFreshCheck();
                    if(!live(e)||!permit.current())throw new IOException();
                    if(consent!=null)binding.send(permit,selected,consent);else binding.pull(permit,selected);
                }
                next=snapshot(e);
            }catch(Exception uncertain){
                // A remote call may have committed. Read durable phase, never retry automatically.
                try{next=snapshot(e);}catch(Exception held){next=unavailable();}
            }
            State value=next;
            publish.execute(()->{
                inFlight=false;
                if(live(e)){
                    final Thread caller=Thread.currentThread();final boolean[] open={true},used={false};
                    try{boolean approved=binding.publishCurrent(attachedRecipient,()->{if(open[0]&&!used[0]&&Thread.currentThread()==caller&&live(e)){used[0]=true;show(value);}});if(approved&&used[0]&&live(e))return;}catch(RuntimeException held){}finally{open[0]=false;}
                    detach();return;
                }
                if(visible&&epoch!=e&&binding!=null){attachedRecipient=binding.recipient();binding.visible(true);if(live(epoch))launch(null,null,null);else show(unavailable());}
                else show(unavailable());
            });
        });}catch(RuntimeException unavailable){inFlight=false;show(unavailable());}
    }
}
