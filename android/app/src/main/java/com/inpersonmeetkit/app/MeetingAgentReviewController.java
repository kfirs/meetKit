package com.inpersonmeetkit.app;

import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** Shared local meeting-detail presenter; inert until a qualified host binds
 * actual selected source, current recipient and durable Handoff operations.
 * UI owns create/complete/retire; serialized worker owns execute. */
final class MeetingAgentReviewController {
    enum Phase { HELD, LOADING, READY, PREVIEW, SENDING, PENDING, CHECKING, RESULT, UNKNOWN, RETIRED }
    enum Operation { LOAD, SEND, CHECK }
    interface Host {
        /** No I/O; current selected source, owner, pair revision and UI lifecycle. */
        boolean fast();
        /** Worker-only exact current source and recipient; no default trust. */
        boolean current()throws Exception;
        /** Synchronous exact publication fence, one callback on caller thread only. */
        boolean publish(Runnable action)throws Exception;
        /** Read local durable receipt/result only, never dispatch or infer grant. */
        Outcome load()throws Exception;
        /** Actual Handoff with fresh consume-once explicit share consent;
         * durable reserve before transport, no automatic retries. */
        Outcome send(Confirmation exact)throws Exception;
        /** Explicit result retrieval bound to existing durable receipt. */
        Outcome check()throws Exception;
        void retire();
    }
    static final class Outcome {
        final Phase phase;final String result;
        private Outcome(Phase p,String r){phase=p;result=r;}
        static Outcome ready(){return new Outcome(Phase.READY,"");}
        static Outcome pending(){return new Outcome(Phase.PENDING,"");}
        static Outcome unknown(){return new Outcome(Phase.UNKNOWN,"");}
        static Outcome result(String value)throws IOException{
            if(!bounded(value,64*1024))throw new IOException("agent_review_held");
            return new Outcome(Phase.RESULT,value);
        }
    }
    static final class View {
        final Phase phase; final String destination,verifiedPrincipal,preview,result;
        private View(Phase p,String d,String v,String text,String result){phase=p;destination=d;verifiedPrincipal=v;preview=text;this.result=result;}
        boolean canPreview(){return phase==Phase.READY;}
        boolean canConfirm(){return phase==Phase.PREVIEW;}
        boolean canCheck(){return phase==Phase.PENDING||phase==Phase.RESULT;}
    }
    static final class Confirmation {
        private final MeetingAgentRecipientRoute.Preview route;
        private boolean consumed;
        private Confirmation(MeetingAgentRecipientRoute.Preview route){this.route=route;}
        synchronized boolean consume(MeetingAgentRecipientRoute.Preview expected){
            if(consumed||route!=expected)return false;consumed=true;return true;
        }
    }
    static final class Ticket {
        final Operation operation;private boolean started;
        private Ticket(Operation op){operation=op;}
        private synchronized boolean claim(){if(started)return false;started=true;return true;}
    }
    static final class Completion {
        private final Ticket ticket;private final Outcome outcome;
        private Completion(Ticket t,Outcome o){ticket=t;outcome=o;}
    }
    private final Host host;
    private final MeetingAgentRecipientRoute.Preview route;
    private final String label,selectedText;
    private Phase phase=Phase.HELD;
    private volatile Ticket active;
    private String result="";
    private volatile boolean retired;
    private static boolean bounded(String s,int max){
        if(s==null||s.trim().isEmpty()||s.length()>max)return false;
        for(int i=0;i<s.length();i++){
            char c=s.charAt(i);
            if(Character.isHighSurrogate(c)){if(++i==s.length()||!Character.isLowSurrogate(s.charAt(i)))return false;}
            else if(Character.isLowSurrogate(c))return false;
        }
        return s.getBytes(StandardCharsets.UTF_8).length<=max;
    }
    MeetingAgentReviewController(MeetingAgentRecipientRoute.Preview route,String verifiedLabel,String exactSelectedText,Host host)throws IOException{
        if(route==null||host==null||!bounded(verifiedLabel,120)||!bounded(exactSelectedText,64*1024))throw new IOException("agent_review_held");
        this.route=route;this.label=verifiedLabel;selectedText=exactSelectedText;this.host=host;
    }
    /** UI-only; if host fast authority disappears, clear, never revive. */
    View view(){
        if(!liveFast())retire();
        return new View(phase,retired?"":label,retired?"":route.recipient.principal,
                        phase==Phase.PREVIEW?selectedText:"",phase==Phase.RESULT?result:"");
    }
    private boolean liveFast(){
        try{return !retired&&route.notRetired()&&host.fast()&&!retired&&route.notRetired();}catch(RuntimeException held){return false;}
    }
    private boolean publish(Runnable action){
        if(!liveFast()){retire();return false;}
        final Thread caller=Thread.currentThread();final boolean[] used={false},open={true};
        try{
            boolean accepted=host.publish(()->{
                if(open[0]&&!used[0]&&Thread.currentThread()==caller&&liveFast()){used[0]=true;action.run();}
            });
            if(accepted&&used[0]&&liveFast())return true;
        }catch(Exception held){}finally{open[0]=false;}
        retire();return false;
    }
    private Ticket begin(Operation op,Phase next){
        if(active!=null)return null;
        Ticket t=new Ticket(op);
        return publish(()->{result="";phase=next;active=t;})?t:null;
    }
    Ticket load(){return phase==Phase.HELD?begin(Operation.LOAD,Phase.LOADING):null;}
    boolean preview(){return phase==Phase.READY&&publish(()->phase=Phase.PREVIEW);}
    void cancelPreview(){if(phase==Phase.PREVIEW)publish(()->phase=Phase.READY);}
    /** Call only from explicit positive confirmation of this exact visible preview. */
    Ticket confirm(boolean deliberate){
        return deliberate&&phase==Phase.PREVIEW?begin(Operation.SEND,Phase.SENDING):null;
    }
    Ticket check(){return phase==Phase.PENDING||phase==Phase.RESULT?begin(Operation.CHECK,Phase.CHECKING):null;}
    /** Worker only, serialized. The route does not grant transmission; actual
     * host send must still perform AgentTranscriptHandoff.Consent.explicit
     * and worker current/receipt checks. Lost/unknown never retransmits. */
    Completion execute(Ticket t){
        if(t==null||t!=active||!t.claim())return null;
        Outcome out=Outcome.unknown();
        try{
            if(retired||!host.current()||!route.current()||retired)throw new IOException();
            switch(t.operation){
                case LOAD:out=host.load();break;
                case SEND:
                    if(!route.confirm(route.selected,route.recipient,true)||retired||!host.current())throw new IOException();
                    out=host.send(new Confirmation(route));break;
                case CHECK:out=host.check();break;
            }
            if(out==null||!host.current()||!route.current()||retired)throw new IOException();
            if(t.operation!=Operation.LOAD&&out.phase==Phase.READY)throw new IOException();
        }catch(Exception held){out=Outcome.unknown();}
        return new Completion(t,out);
    }
    /** UI only. Stale completion cannot repopulate old result or controls. */
    boolean complete(Completion completion){
        if(completion==null||completion.ticket!=active||retired)return false;
        return publish(()->{active=null;phase=completion.outcome.phase;result=completion.outcome.result;});
    }
    /** Host invokes on every selection/tab/pause/capture/revoke transition.
     * Worker observes retire synchronously; UI state must clear on UI thread. */
    void retire(){
        if(!retired){retired=true;route.retire();try{host.retire();}finally{active=null;result="";phase=Phase.RETIRED;}}
    }
}
