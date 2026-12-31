package com.inpersonmeetkit.app;

/** Memory-only note editor state, not an authorization or journal write.
 * All draft mutations are Activity/main-thread confined. The only cross-thread
 * object is a text-free completion ticket for an already-admitted save. */
final class QuickNoteDraft {
    static final int MAX_TEXT=4000;
    static final class Scope {
        final String meeting,generation;
        private Scope(String meeting,String generation){this.meeting=meeting;this.generation=generation;}
        static Scope of(String meeting,String generation){
            return FoundationPolicy.validId(meeting)&&FoundationPolicy.validId(generation)?new Scope(meeting,generation):null;
        }
        boolean same(Scope other){return other!=null&&meeting.equals(other.meeting)&&generation.equals(other.generation);}
    }
    enum Outcome { PENDING,SAVED,UNKNOWN }
    static final class SaveTicket {
        final Scope scope;private volatile Outcome outcome=Outcome.PENDING;
        private SaveTicket(Scope scope){this.scope=scope;}
        synchronized void settle(boolean saved){if(outcome==Outcome.PENDING)outcome=saved?Outcome.SAVED:Outcome.UNKNOWN;}
        Outcome outcome(){return outcome;}
    }
    /** Android's nonconfiguration object only; one-shot, no serialization or
     * Activity/View/Context reference. A pending save carries no submitted text. */
    static final class Retained {
        private Scope scope;private String text;private boolean open,consumed;private SaveTicket save;
        private Retained(Scope scope,String text,boolean open,SaveTicket save){
            this.scope=scope;this.text=text;this.open=open;this.save=save;
        }
        private synchronized QuickNoteDraft take(){
            QuickNoteDraft out=new QuickNoteDraft();
            if(!consumed){consumed=true;out.scope=scope;out.text=text;out.open=open;out.save=save;out.revealAfterRestore=open&&save==null;}
            scope=null;text="";open=false;save=null;return out;
        }
    }
    private Scope scope;
    private String text="";
    private boolean open,verified,noticeShown,revealAfterRestore;
    private SaveTicket save;

    static QuickNoteDraft restore(Object object){return object instanceof Retained?((Retained)object).take():new QuickNoteDraft();}
    Scope scope(){return scope;}
    void suspend(){verified=false;}
    void clear(){scope=null;text="";open=false;verified=false;noticeShown=false;revealAfterRestore=false;save=null;}
    void retireUnless(Scope live){if(scope!=null&&!scope.same(live))clear();}
    /** Called only after an accepted fresh durable recording observation;
     * unverified refreshes hide but cannot reopen an editor. */
    void observe(Scope current,boolean confirmed){
        if(!confirmed){suspend();return;}
        if(scope==null||!scope.same(current)){clear();return;}
        verified=true;
        if(save!=null&&save.outcome()==Outcome.SAVED)clear();
    }
    boolean open(Scope current){
        if(current==null)return false;
        retireUnless(current);
        if(save!=null)return false;
        if(scope==null){scope=current;text="";}
        verified=true;open=true;return true;
    }
    boolean shown(Scope current){return verified&&open&&save==null&&scope!=null&&scope.same(current);}
    String text(Scope current){return shown(current)?text:"";}
    boolean takeRestoredReveal(Scope current){
        if(!shown(current)||!revealAfterRestore)return false;revealAfterRestore=false;return true;
    }
    boolean edit(Scope current,String raw){
        if(!shown(current)||raw==null||raw.length()>MAX_TEXT)return false;text=raw;return true;
    }
    boolean canSubmit(Scope current,String raw){
        return shown(current)&&raw!=null&&raw.equals(text)&&!raw.trim().isEmpty()&&raw.length()<=MAX_TEXT;
    }
    SaveTicket beginSave(Scope current,String raw){
        if(!canSubmit(current,raw))return null;
        save=new SaveTicket(scope);
        // Consume submitted text at admission: never copy it into a retained
        // payload or replay it even if commit acknowledgement is uncertain.
        text="";open=false;noticeShown=false;return save;
    }
    /** A late callback may clear only its own saved ticket, never another
     * draft. A recreated Activity may also observe the shared ticket normally. */
    boolean completeSaved(Scope current,SaveTicket ticket){
        if(ticket==null||ticket!=save||scope==null||!scope.same(current)||ticket.outcome()!=Outcome.SAVED)return false;
        clear();return true;
    }
    boolean unknown(Scope current){
        return verified&&scope!=null&&scope.same(current)&&save!=null&&save.outcome()==Outcome.UNKNOWN;
    }
    boolean takeUnknownNotice(Scope current){
        if(!unknown(current)||noticeShown)return false;noticeShown=true;return true;
    }
    boolean acknowledgeUnknownAndOpenBlank(Scope current){
        if(!unknown(current))return false;clear();return open(current);
    }
    Retained retain(Scope live){
        if(scope==null||!scope.same(live)||(!open&&save==null)){clear();return null;}
        Retained out=new Retained(scope,save==null?text:"",save==null&&open,save);
        clear();return out;
    }
}
