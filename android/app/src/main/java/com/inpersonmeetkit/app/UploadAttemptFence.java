package com.inpersonmeetkit.app;

import java.io.IOException;

/**
 * Single-process per-meeting generation fence. The same monitor orders durable
 * writes and replacement activation. Cancellation can signal immediately from
 * JobService main without waiting on I/O; an already-admitted write linearizes
 * before any replacement activation, never after a newer generation writes.
 */
final class UploadAttemptFence {
    interface Action {void run()throws Exception;}
    static final class Lease {
        final String attempt;private volatile boolean cancelled;
        Lease(String attempt){this.attempt=attempt;}
        void cancel(){cancelled=true;}
        boolean cancelled(){return cancelled;}
        void check()throws IOException{if(cancelled)throw new IOException("Cancelled attempt");}
    }
    private volatile String expected;
    private Lease current;
    synchronized void replace(String attempt,Action durableSchedule)throws Exception{
        invalidate(attempt);durableSchedule.run();
    }
    /** A retired generation is distinct from a fence not yet initialized from disk. */
    synchronized void retire(Action durableChange)throws Exception{
        invalidate("");durableChange.run();
    }
    private void invalidate(String next){if(current!=null)current.cancel();current=null;expected=next;}
    boolean mayActivate(String attempt){String expectedNow=expected;return expectedNow==null||attempt.equals(expectedNow);}
    synchronized boolean activate(Lease lease,String persistedAttempt){
        if(expected==null)expected=persistedAttempt==null?"":persistedAttempt;
        if(lease.cancelled()||!lease.attempt.equals(expected)||!lease.attempt.equals(persistedAttempt))return false;
        if(current!=null&&current!=lease)current.cancel();current=lease;return true;
    }
    synchronized void commit(Lease lease,Action write)throws Exception{
        if(current!=lease||!lease.attempt.equals(expected))throw new IOException("Replaced attempt");
        lease.check();write.run();
    }
}
