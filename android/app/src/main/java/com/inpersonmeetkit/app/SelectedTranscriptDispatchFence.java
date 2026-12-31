package com.inpersonmeetkit.app;

import java.util.concurrent.atomic.AtomicInteger;

/** Disposable host dispatch linearization. Revocation never blocks the UI.
 * An already claimed remote operation may have accepted; durable intent
 * prevents automatic retry and revoked results cannot be published. */
final class SelectedTranscriptDispatchFence {
    private static final int OPEN=0,IN_FLIGHT=1,REVOKED=2;
    private final AtomicInteger state=new AtomicInteger(OPEN);
    boolean begin(){return state.compareAndSet(OPEN,IN_FLIGHT);}
    boolean active(){return state.get()==IN_FLIGHT;}
    void finish(){state.compareAndSet(IN_FLIGHT,OPEN);}
    void revoke(){state.set(REVOKED);}
}
