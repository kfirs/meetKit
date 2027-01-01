package com.inpersonmeetkit.app;

import java.util.Objects;
import java.util.concurrent.Executor;

/** Single process-wide owner; one work task or reserved disposal. The executor
 * is a dedicated serial worker with a one-slot queue, never a UI executor.
 * No unbounded retire queue, no fallback to caller-thread close. */
final class SpeakerReviewWorker {
    interface Resource {boolean available();void retire();void close();}
    interface Work {void run()throws Exception;}
    interface Finished {void done(boolean failed);}
    private final Executor serial;
    private Resource owner;private boolean running,retiring,held;
    private Runnable notice;
    SpeakerReviewWorker(Executor serial){this.serial=Objects.requireNonNull(serial);}
    synchronized boolean cleanupHeld(){return held;}
    synchronized boolean submit(Resource r,Work work,Finished finished){
        if(held||r==null||!r.available()||running||retiring||owner!=null&&owner!=r)return false;
        owner=r;running=true;
        try{serial.execute(()->perform(r,work,finished));return true;}
        catch(RuntimeException rejected){r.retire();held=true;running=false;return false;}
    }
    /** UI thread: revoke immediately. If work is active, its worker takes
     * responsibility for closing. Otherwise reserve the sole cleanup slot. */
    void retire(Resource r,Runnable onHeld){
        if(r==null)return;r.retire();boolean rejected=false;
        synchronized(this){
            if(owner!=r)return;
            if(held){rejected=true;}
            else{
                retiring=true;notice=onHeld;
                if(running)return;
                running=true;
                try{serial.execute(()->dispose(r));}
                catch(RuntimeException denied){held=true;running=false;rejected=true;}
            }
        }
        if(rejected)report(onHeld);
    }
    private void perform(Resource r,Work work,Finished finished){
        boolean failed=false;
        try{work.run();}
        catch(Exception|LinkageError denied){failed=true;r.retire();}
        boolean dispose;
        synchronized(this){
            dispose=retiring||!r.available()||failed;
            if(!dispose)running=false;
        }
        if(dispose)failed=dispose(r)||failed;
        // Even if close threw, caller receives a completion and can clear UI.
        finished.done(failed);
    }
    private static void report(Runnable notice){if(notice!=null)try{notice.run();}catch(RuntimeException ignored){/* held state survives failed UI delivery */}}
    private boolean dispose(Resource r){
        boolean failed=false;Runnable report;
        try{r.close();}catch(RuntimeException|LinkageError uncertain){failed=true;}
        synchronized(this){
            report=notice;notice=null;running=false;retiring=false;
            if(failed)held=true;else owner=null;
        }
        if(failed)report(report);
        return failed;
    }
}
