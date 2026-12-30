package com.inpersonmeetkit.app;

import java.util.concurrent.*;
import java.util.function.Consumer;
import java.util.function.Supplier;
import java.util.function.LongSupplier;

/** Pure, per-native-recorder event admission/drain fence. Never contains audio. */
final class LegacyInputSignals {
    private final ExecutorService queue=Executors.newSingleThreadExecutor(r->new Thread(r,"meeting-input-signals"));
    private final Consumer<LegacyInputSignals> fault;
    private final ThreadLocal<Boolean> activeAtAdmission=new ThreadLocal<>();
    private boolean confirmed,stopping,closed,faulted;
    enum Cause {START_CANCELED,OWN_INPUT_NULL,INPUT_SILENCED,INPUT_ABSENT,INPUT_CONFIG_INVALID,INPUT_CALLBACK_ERROR,NATIVE_ERROR,NATIVE_LIMIT,NOTICE_LOST,CALLBACK_UNREGISTER,DRAIN_TIMEOUT}
    private Cause reason;
    LegacyInputSignals(Consumer<LegacyInputSignals> fault){this.fault=fault;}
    synchronized void confirmed(){confirmed=true;}
    enum OwnInput {PRESENT, ABSENT, SILENCED}
    interface Delay {void sleep(long millis)throws InterruptedException;}
    /** Only the recorder's own fresh configuration can confirm startup. No retry of start. */
    Cause awaitOwnInput(Supplier<OwnInput> query,LongSupplier elapsed,Delay delay)throws InterruptedException{
        final long began=elapsed.getAsLong();
        for(int attempt=0;attempt<=15;attempt++){
            synchronized(this){if(faulted)return reason;if(stopping||closed)return Cause.START_CANCELED;}
            if(elapsed.getAsLong()-began>1500)return Cause.OWN_INPUT_NULL;
            OwnInput observed=query.get();
            synchronized(this){
                if(faulted)return reason;
                if(stopping||closed)return Cause.START_CANCELED;
                if(observed==OwnInput.SILENCED)return Cause.INPUT_SILENCED;
                if(observed==OwnInput.PRESENT&&elapsed.getAsLong()-began<=1500){confirmed=true;return null;}
            }
            long remaining=1500-(elapsed.getAsLong()-began);
            if(attempt==15||remaining<=0)break;
            delay.sleep(Math.min(100,remaining));
        }
        return Cause.OWN_INPUT_NULL;
    }
    synchronized void stopping(){stopping=true;}
    synchronized boolean faulted(){return faulted;}
    synchronized Cause reason(){return reason;}
    Executor executor(){return command->{
        synchronized(this){
            // After unregister's admission fence, late old-generation tasks
            // cannot contaminate a resumed recorder.
            if(closed)return;
            boolean active=confirmed&&!stopping;
            queue.execute(()->{
                activeAtAdmission.set(active);
                try{command.run();}catch(RuntimeException failure){fail(Cause.INPUT_CALLBACK_ERROR);}
                finally{activeAtAdmission.remove();}
            });
        }
    };}
    void delivered(boolean ownPresent,boolean ownSilenced){
        // A delivered silenced snapshot is material even if queued before
        // normal stop and executed afterward. Empty post-stop is expected.
        if(ownSilenced)fail(Cause.INPUT_SILENCED);
        else if(!ownPresent&&Boolean.TRUE.equals(activeAtAdmission.get()))fail(Cause.INPUT_ABSENT);
    }
    void fail(){fail(Cause.NATIVE_ERROR);}
    void fail(Cause cause){
        synchronized(this){if(faulted)return;faulted=true;reason=cause;}
        fault.accept(this); // notification to safety lane, not source of truth
    }
    synchronized void close(){closed=true;queue.shutdown();}
    boolean drain(long millis)throws InterruptedException{
        if(!queue.awaitTermination(millis,TimeUnit.MILLISECONDS)){fail(Cause.DRAIN_TIMEOUT);return false;}
        return !faulted();
    }
}
