package com.inpersonmeetkit.app;

/** Test-only lifecycle for one deliberate scripted actor operation. Pending
 * work stays reserved across pause/resume until its exact completion drains.
 * No automatic operation, retry or callback publication from an old epoch. */
final class FixtureActorGate {
    static final class Ticket {private final long epoch;private Ticket(long epoch){this.epoch=epoch;}}
    enum Completion { CURRENT, RETIRED, UNKNOWN }
    private long epoch;private boolean resumed,destroyed;private Ticket pending;
    synchronized void resume(){if(!destroyed){resumed=true;epoch++;}}
    synchronized void pause(){resumed=false;epoch++;}
    synchronized void destroy(){destroyed=true;resumed=false;epoch++;}
    synchronized boolean ready(){return resumed&&!destroyed&&pending==null;}
    synchronized Ticket begin(){if(!ready())return null;pending=new Ticket(epoch);return pending;}
    synchronized boolean current(Ticket t){return t!=null&&pending==t&&resumed&&!destroyed&&epoch==t.epoch;}
    synchronized Completion complete(Ticket t){
        if(t==null||pending!=t)return Completion.UNKNOWN;
        boolean active=current(t);pending=null;return active?Completion.CURRENT:Completion.RETIRED;
    }
}
