package com.inpersonmeetkit.app;

/** Single-use foreground owner gesture shared only in-process, never durable.
 * Backgrounding the initiating Activity revokes an unadmitted gesture. */
final class LegacyStartGesture {
    static final long MAX_AGE_MS=5000;
    final String meeting,action,generation;private final long issued;
    private boolean revoked,dispatched,admitted;
    /** Original UI tap exists before asynchronous meeting creation. */
    static final class Tap {
        private final long issued;private boolean revoked,bound;private LegacyStartGesture gesture;
        Tap(long issued){if(issued<0)throw new IllegalArgumentException("invalid tap");this.issued=issued;}
        synchronized boolean fresh(long now){return !revoked&&!bound&&now>=issued&&now-issued<=MAX_AGE_MS;}
        synchronized LegacyStartGesture bind(String meeting,String action,String generation,long now){if(!fresh(now))return null;bound=true;return gesture=new LegacyStartGesture(meeting,action,generation,issued);}
        synchronized void revoke(){revoked=true;if(gesture!=null)gesture.revoke();}
    }
    LegacyStartGesture(String meeting,String action,String generation,long issued){
        if(!FoundationPolicy.validId(meeting)||!FoundationPolicy.validId(generation)||!("start".equals(action)||"resume".equals(action))||issued<0)throw new IllegalArgumentException("invalid capture gesture");
        this.meeting=meeting;this.action=action;this.generation=generation;this.issued=issued;
    }
    private boolean alive(long now){return !revoked&&!admitted&&now>=issued&&now-issued<=MAX_AGE_MS;}
    synchronized boolean pending(long now){return !dispatched&&alive(now);}
    boolean matches(String meeting,String action,String generation){return this.meeting.equals(meeting)&&this.action.equals(action)&&this.generation.equals(generation);}
    synchronized boolean dispatch(String meeting,String action,String generation,long now){
        if(dispatched||!alive(now)||!matches(meeting,action,generation))return false;
        dispatched=true;return true;
    }
    synchronized boolean fresh(long now){return dispatched&&alive(now);}
    synchronized boolean spareForOptionalProof(long now,long budget,long reserve){
        return budget>=0&&reserve>=0&&budget<=MAX_AGE_MS&&reserve<=MAX_AGE_MS-budget&&fresh(now)&&now-issued<=MAX_AGE_MS-budget-reserve;
    }
    synchronized boolean admit(long now){if(!fresh(now))return false;admitted=true;return true;}
    synchronized void revoke(){if(!admitted)revoked=true;}
}
