package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;

/** Actual Settings presenter drives the same pairing controller. No selected
 * text methods may run in the normal metadata-only mode. */
public final class SettingsOnlyAgentDisconnectTest {
    static int checks;
    static void yes(boolean b){checks++;if(!b)throw new AssertionError("settings_only_"+checks);}
    static final class Host implements PairingPanelSession.Binding {
        final PairingFixtureBinding delegate;boolean allow;int retired;
        Host(PairingFixtureBinding d,boolean allow){delegate=d;this.allow=allow;}
        public Connection recipient(){return delegate.recipient();}
        public PairingSettingsController controller(){return delegate.controller();}
        public boolean current(){return delegate.current();}
        public boolean publishCurrent(Connection expected,Runnable action){return delegate.publishCurrent(expected,action);}
        public void visible(boolean value){delegate.visible(value);}
        public boolean retireSelectedReviews(){retired++;return allow;}
        public PairingPanelSession.Review read(PairingSettingsController.PairingPermit p){throw new AssertionError("selected_read");}
        public void send(PairingSettingsController.PairingPermit p,Selection s,Consent c){throw new AssertionError("selected_send");}
        public void pull(PairingSettingsController.PairingPermit p,Selection s){throw new AssertionError("selected_pull");}
    }
    public static void main(String[] args)throws Exception{
        for(boolean allow:new boolean[]{false,true}){
            PairingFixtureBinding f=SelectedAgentDetailSessionTest.paired();Host h=new Host(f,allow);
            PairingPanelSessionTest.Queue q=new PairingPanelSessionTest.Queue();PairingPanelSession.State[] state={null};
            PairingPanelSession settings=new PairingPanelSession(h,q,Runnable::run,s->state[0]=s,false);
            settings.attach();q.drain();yes(state[0].pairing.phase==PairingSettingsController.Phase.ACTIVE);
            yes(!state[0].canShare()&&!state[0].canPull()&&settings.preview()==null);settings.pull();yes(q.q.isEmpty());
            settings.act(PairingSettingsController.Action.DISCONNECT);yes(h.retired==1);
            if(allow){
                // Local selected leases retired before sole explicit worker cancel.
                yes(q.q.size()==1&&f.controller().view().phase==PairingSettingsController.Phase.ACTIVE);
                q.drain();yes(state[0].pairing.phase==PairingSettingsController.Phase.CANCELED);
            }else{
                yes(q.q.isEmpty()&&!f.current()&&state[0].status.equals(PairingPanelSession.UNAVAILABLE));
                f.visible(true);yes(f.controller().view().phase==PairingSettingsController.Phase.ACTIVE);
            }
            settings.detach();
        }
        System.out.println("SETTINGS_ONLY_AGENT_DISCONNECT checks="+checks);
    }
}
