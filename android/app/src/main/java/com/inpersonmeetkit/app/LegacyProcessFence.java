package com.inpersonmeetkit.app;

/** Process-lifetime exclusive handle fence, including an indeterminate destroyed service.
 * The old handle is retained until positive native release or process death. */
final class LegacyProcessFence<T> {
    private T current;private Object owner;private boolean poisoned;
    synchronized boolean claim(T candidate,Object owner){if(candidate==null||owner==null||current!=null)return false;current=candidate;this.owner=owner;poisoned=false;return true;}
    synchronized boolean adopt(T expected,Object nextOwner){if(current!=expected||expected==null||nextOwner==null)return false;owner=nextOwner;poisoned=true;return true;}
    synchronized boolean ownedBy(T expected,Object actor){return current==expected&&expected!=null&&owner==actor;}
    synchronized T current(){return current;}
    synchronized boolean poisoned(){return poisoned;}
    synchronized void poison(T expected,Object actor){if(ownedBy(expected,actor))poisoned=true;}
    synchronized boolean retire(T expected,Object actor,boolean released){
        if(!ownedBy(expected,actor))return false;
        if(!released){poisoned=true;return false;}
        current=null;owner=null;poisoned=false;return true;
    }
}
