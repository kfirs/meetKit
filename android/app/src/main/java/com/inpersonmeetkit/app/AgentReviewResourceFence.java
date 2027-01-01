package com.inpersonmeetkit.app;

/** Process-wide selected-read resource reservation. Identity tokens prevent
 * stale Activity callbacks from releasing an unrelated later reservation.
 * No I/O or automatic recovery; unknown cleanup is sticky. */
final class AgentReviewResourceFence {
    static final class Token {private Token(){}}
    private Token current;private boolean held;
    synchronized Token reserve(){if(current!=null||held)return null;return current=new Token();}
    synchronized boolean outstanding(){return current!=null||held;}
    synchronized boolean held(){return held;}
    synchronized boolean verifiedDrain(Token exact){if(held||exact==null||current!=exact)return false;current=null;return true;}
    synchronized void unknown(Token exact){if(exact==null||current==exact)held=true;}
}
