package com.inpersonmeetkit.app;

import java.util.concurrent.*;
import java.util.function.Consumer;
import java.util.function.Supplier;
import java.util.function.LongSupplier;

/** Pure, per-native-recorder event admission/drain fence. Never contains audio. */
final class CaptureLabInputSignals {
    private final ExecutorService queue=Executors.newSingleThreadExecutor(r->new Thread(r,"capture-lab-input-signals"));
    private final Consumer<CaptureLabInputSignals> fault;
    private final ThreadLocal<Boolean> activeAtAdmission=new ThreadLocal<>();
    private boolean confirmed,stopping,closed,faulted;
    private CaptureLabDiagnostics.Cause reason;
    CaptureLabInputSignals(Consumer<CaptureLabInputSignals> fault){this.fault=fault;}
    synchronized void confirmed(){confirmed=true;}
    enum OwnInput {PRESENT, ABSENT, SILENCED}
    interface Delay {void sleep(long millis)throws InterruptedException;}
    /** Only the recorder's own fresh configuration can confirm startup. No retry of start. */
    CaptureLabDiagnostics.Cause awaitOwnInput(Supplier<OwnInput> query,LongSupplier elapsed,Delay delay)throws InterruptedException{
        final long began=elapsed.getAsLong();
        for(int attempt=0;attempt<=15;attempt++){
            synchronized(this){if(faulted)return reason;if(stopping||closed)return CaptureLabDiagnostics.Cause.START_CANCELED;}
            if(elapsed.getAsLong()-began>1500)return CaptureLabDiagnostics.Cause.OWN_INPUT_NULL;
            OwnInput observed=query.get();
            synchronized(this){
                if(faulted)return reason;
                if(stopping||closed)return CaptureLabDiagnostics.Cause.START_CANCELED;
                if(observed==OwnInput.SILENCED)return CaptureLabDiagnostics.Cause.INPUT_SILENCED;
                if(observed==OwnInput.PRESENT&&elapsed.getAsLong()-began<=1500){confirmed=true;return null;}
            }
            long remaining=1500-(elapsed.getAsLong()-began);
            if(attempt==15||remaining<=0)break;
            delay.sleep(Math.min(100,remaining));
        }
        return CaptureLabDiagnostics.Cause.OWN_INPUT_NULL;
    }
    synchronized void stopping(){stopping=true;}
    synchronized boolean faulted(){return faulted;}
    synchronized CaptureLabDiagnostics.Cause reason(){return reason;}
    Executor executor(){return command->{
        synchronized(this){
            // After unregister's admission fence, late old-generation tasks
            // cannot contaminate a resumed recorder.
            if(closed)return;
            boolean active=confirmed&&!stopping;
            queue.execute(()->{
                activeAtAdmission.set(active);
                try{command.run();}catch(RuntimeException failure){fail(CaptureLabDiagnostics.Cause.INPUT_CALLBACK_ERROR);}
                finally{activeAtAdmission.remove();}
            });
        }
    };}
    void delivered(boolean ownPresent,boolean ownSilenced){
        // A delivered silenced snapshot is material even if queued before
        // normal stop and executed afterward. Empty post-stop is expected.
        if(ownSilenced)fail(CaptureLabDiagnostics.Cause.INPUT_SILENCED);
        else if(!ownPresent&&Boolean.TRUE.equals(activeAtAdmission.get()))fail(CaptureLabDiagnostics.Cause.INPUT_ABSENT);
    }
    void fail(){fail(CaptureLabDiagnostics.Cause.NATIVE_ERROR);}
    void fail(CaptureLabDiagnostics.Cause cause){
        synchronized(this){if(faulted)return;faulted=true;reason=cause;}
        fault.accept(this); // notification to safety lane, not source of truth
    }
    synchronized void close(){closed=true;queue.shutdown();}
    boolean drain(long millis)throws InterruptedException{
        if(!queue.awaitTermination(millis,TimeUnit.MILLISECONDS)){fail(CaptureLabDiagnostics.Cause.DRAIN_TIMEOUT);return false;}
        return !faulted();
    }
}
