package com.inpersonmeetkit.app;

import java.util.*;
import java.util.concurrent.Executor;

/** Real presenter + real reviewed controller/canonical wire/handoff, with
 * explicitly local fixture actors. No Android runtime or external provider. */
public final class PairingPanelSessionTest {
    static int checks;
    static void need(boolean allowed){checks++;if(!allowed)throw new AssertionError("panel_test_"+checks);}
    static final class Data implements PairingFixtureBinding.Data{
        final Map<String,byte[]> values=new HashMap<>();
        public synchronized byte[] read(String k){byte[] b=values.get(k);return b==null?null:b.clone();}
        public synchronized boolean cas(String k,byte[] old,byte[] next){if(!Arrays.equals(old,values.get(k)))return false;values.put(k,next.clone());return true;}
    }
    static final class Queue implements Executor{
        final ArrayDeque<Runnable> q=new ArrayDeque<>();public void execute(Runnable x){q.add(x);}
        void drain(){int n=0;while(!q.isEmpty()){if(++n>20)throw new AssertionError();q.removeFirst().run();}}
    }
    public static void main(String[] args)throws Exception{
        Queue q=new Queue();PairingPanelSession.State[] visible={null};
        PairingPanelSession off=new PairingPanelSession(null,q,Runnable::run,s->visible[0]=s);
        off.attach();need(visible[0].status.equals(PairingPanelSession.UNAVAILABLE)&&q.q.isEmpty());off.act(PairingSettingsController.Action.BEGIN);need(q.q.isEmpty());need(off.preview()==null);off.detach();
        Data data=new Data();PairingFixtureBinding f=new PairingFixtureBinding(data);
        PairingPanelSession u=new PairingPanelSession(f,q,Runnable::run,s->visible[0]=s);
        u.attach();need(visible[0].busy);q.drain();need(visible[0].allows(PairingSettingsController.Action.BEGIN));need(u.preview()==null);
        u.act(PairingSettingsController.Action.BEGIN);u.detach();u.attach();q.drain();need(data.read("owner")==null);need(visible[0].allows(PairingSettingsController.Action.BEGIN));
        u.act(PairingSettingsController.Action.BEGIN);q.drain();need(visible[0].pairing.phase==PairingSettingsController.Phase.WAITING_AGENT);need(!visible[0].allows(PairingSettingsController.Action.CONFIRM));
        u.act(PairingSettingsController.Action.CONFIRM);need(q.q.isEmpty());
        try{f.acceptAsFixtureAgent(()->false);need(false);}catch(java.io.IOException held){need(true);}
        f.acceptAsFixtureAgent();u.act(PairingSettingsController.Action.CHECK);q.drain();need(visible[0].pairing.phase==PairingSettingsController.Phase.WAITING_OWNER);
        u.act(PairingSettingsController.Action.CONFIRM);q.drain();need(visible[0].canShare()&&data.read("intent")==null&&data.read("remote_receipt")==null);
        PairingPanelSession.Proposal canceled=u.preview();need(canceled!=null&&canceled.recipient==f.c&&canceled.selection==f.s);u.cancel(canceled);u.accept(canceled);need(data.read("intent")==null&&q.q.isEmpty());
        PairingPanelSession.Proposal lost=u.preview();f.visible(false);u.accept(lost);need(data.read("intent")==null&&visible[0].status.equals(PairingPanelSession.UNAVAILABLE));u.attach();q.drain();u.accept(lost);need(data.read("intent")==null&&q.q.isEmpty());
        PairingPanelSession.Proposal stale=u.preview();u.detach();u.attach();q.drain();u.accept(stale);need(data.read("intent")==null&&q.q.isEmpty());
        PairingPanelSession.Proposal p=u.preview();u.accept(p);u.accept(p);q.drain();need(visible[0].review.phase==PairingPanelSession.ReviewPhase.RECEIPT);need(data.read("receipt")!=null&&data.read("remote_receipt")!=null);
        byte[] receipt=data.read("receipt");u.pull();q.drain();need(visible[0].review.phase==PairingPanelSession.ReviewPhase.RECEIPT&&data.read("result")==null);
        try{f.returnScriptedResult(()->false);need(false);}catch(java.io.IOException held){need(true);}
        f.returnScriptedResult();u.pull();q.drain();need(visible[0].review.phase==PairingPanelSession.ReviewPhase.RESULT&&visible[0].review.summary.contains("Scripted fixture result"));byte[] returned=data.read("result");u.detach();
        PairingFixtureBinding cold=new PairingFixtureBinding(data);PairingPanelSession v=new PairingPanelSession(cold,q,Runnable::run,s->visible[0]=s);
        v.attach();q.drain();need(visible[0].review.phase==PairingPanelSession.ReviewPhase.RESULT&&Arrays.equals(receipt,data.read("receipt"))&&Arrays.equals(returned,data.read("result")));
        v.act(PairingSettingsController.Action.DISCONNECT);need(!visible[0].canShare()&&visible[0].review.summary.isEmpty());q.drain();need(visible[0].pairing.phase==PairingSettingsController.Phase.CANCELED&&visible[0].review.summary.isEmpty());
        need(Arrays.equals(returned,data.read("result"))&&v.preview()==null);v.detach();
        System.out.println("PAIRING_SHARED_UI_SESSION checks="+checks);
    }
}
