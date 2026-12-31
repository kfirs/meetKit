package com.inpersonmeetkit.app;

/** Main-thread-only coalescing policy. No I/O, Android callbacks or authority decisions. */
final class LocalRefreshGate {
    static final class Ticket {
        private final long lifecycle, revision;
        private Ticket(long lifecycle,long revision){this.lifecycle=lifecycle;this.revision=revision;}
    }
    private long lifecycle,revision;
    private boolean visible,dirty;
    private Ticket inFlight;
    void start(){visible=true;lifecycle++;invalidate();}
    void stop(){visible=false;lifecycle++;dirty=false;}
    void invalidate(){revision++;dirty=visible;}
    Ticket begin(boolean mutationBusy){
        if(!visible||!dirty||mutationBusy||inFlight!=null)return null;
        dirty=false;return inFlight=new Ticket(lifecycle,revision);
    }
    /** Only a current successful read may render; never clear a newer invalidation. */
    boolean complete(Ticket ticket,boolean success){
        if(ticket==null||inFlight!=ticket)return false;
        inFlight=null;
        boolean current=visible&&ticket.lifecycle==lifecycle&&ticket.revision==revision;
        return current&&success;
    }
    boolean reading(){return inFlight!=null;}
    boolean pending(){return visible&&dirty;}
}
