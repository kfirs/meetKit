package com.inpersonmeetkit.app;

/** One selected meeting generation. Invalidate before closing, switching or refreshing.
 * A deferred action's check and start are serialized against invalidation. */
final class SelectedMediaFence {
    private String meeting="";
    private long generation;
    synchronized long open(String id){meeting=id;return ++generation;}
    synchronized void invalidate(){meeting="";generation++;}
    synchronized boolean current(String id,long ticket){return !meeting.isEmpty()&&meeting.equals(id)&&ticket==generation;}
    synchronized boolean startIfCurrent(String id,long ticket,Runnable action){
        if(!current(id,ticket))return false;
        action.run();return true;
    }
}
