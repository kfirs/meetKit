package com.inpersonmeetkit.app;

import java.util.Objects;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/** Process-local invalidation signal, never a state snapshot or authority.
 * The dispatcher must enqueue asynchronously on the owner thread; it must not run
 * callbacks inline. Subscribe, close and callbacks run only on that owner thread.
 * Producers may signal while holding store or native ownership locks. */
final class LocalChangeBus {
    static final int CAPTURE=1, JOURNAL=2, CONFIG=4, PROCESSING=8, ALL=15;
    interface Dispatcher { boolean post(Runnable task); }
    interface Listener { void invalidated(int domains); }
    interface Failure { void retired(); }
    private final Dispatcher dispatcher;
    private final AtomicLong epoch=new AtomicLong();private final AtomicLong journalEpoch=new AtomicLong();
    private final AtomicInteger pending=new AtomicInteger();
    private final AtomicBoolean scheduled=new AtomicBoolean();
    private final CopyOnWriteArrayList<Subscription> subscriptions=new CopyOnWriteArrayList<>();
    LocalChangeBus(Dispatcher dispatcher){this.dispatcher=Objects.requireNonNull(dispatcher);}
    long epoch(){return epoch.get();}
    long journalEpoch(){return journalEpoch.get();}
    private static void validate(int mask){if(mask==0||(mask&~ALL)!=0)throw new IllegalArgumentException("invalid_domains");}
    void signal(int mask){
        validate(mask);
        if((mask&(JOURNAL|CONFIG))!=0)journalEpoch.incrementAndGet();
        epoch.incrementAndGet();
        pending.getAndUpdate(old->old|mask);
        schedule();
    }
    /** Explicit recovery after a rejected post, e.g. when a fresh Activity starts. */
    void retryPending(){schedule();}
    private void schedule(){
        if(subscriptions.isEmpty()||pending.get()==0||!scheduled.compareAndSet(false,true))return;
        boolean posted=false;
        try{posted=dispatcher.post(this::drain);}catch(RuntimeException unavailable){/* Retain dirty bits; never make a committed journal write appear failed. */}finally{if(!posted)scheduled.set(false);}
    }
    private void drain(){
        int mask=pending.getAndSet(0);
        scheduled.set(false);
        try{
            if(mask!=0)for(Subscription s:subscriptions)if(!s.closed){
                try{s.listener.invalidated(mask);}
                catch(RuntimeException failed){
                    // A broken view is retired, not immediately retried forever.
                    // Failure handler must mark that view unavailable/disable
                    // stale readiness, then require an explicit fresh read/new subscription.
                    s.close();
                    try{s.failure.retired();}catch(RuntimeException unavailable){/* Isolate even failed view recovery. */}
                }
            }
        }finally{
            // A signal between getAndSet and scheduled=false was not posted by that producer.
            schedule();
        }
    }
    Subscription subscribe(Listener listener,Failure failure){
        Subscription s=new Subscription(Objects.requireNonNull(listener),Objects.requireNonNull(failure));
        subscriptions.add(s);schedule();return s;
    }
    final class Subscription implements AutoCloseable {
        private final Listener listener;private final Failure failure;private boolean closed;
        private Subscription(Listener listener,Failure failure){this.listener=listener;this.failure=failure;}
        boolean retired(){return closed;}
        public void close(){if(!closed){closed=true;subscriptions.remove(this);}}
    }
}
