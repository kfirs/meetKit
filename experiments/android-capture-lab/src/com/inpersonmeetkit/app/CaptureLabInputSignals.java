package com.inpersonmeetkit.app;

import java.util.concurrent.*;
import java.util.function.Consumer;

/** Pure, per-native-recorder event admission/drain fence. Never contains audio. */
final class CaptureLabInputSignals {
    private final ExecutorService queue=Executors.newSingleThreadExecutor(r->new Thread(r,"capture-lab-input-signals"));
    private final Consumer<CaptureLabInputSignals> fault;
    private final ThreadLocal<Boolean> activeAtAdmission=new ThreadLocal<>();
    private boolean confirmed,stopping,closed,faulted;
    CaptureLabInputSignals(Consumer<CaptureLabInputSignals> fault){this.fault=fault;}
    synchronized void confirmed(){confirmed=true;}
    synchronized void stopping(){stopping=true;}
    synchronized boolean faulted(){return faulted;}
    Executor executor(){return command->{
        synchronized(this){
            // After unregister's admission fence, late old-generation tasks
            // cannot contaminate a resumed recorder.
            if(closed)return;
            boolean active=confirmed&&!stopping;
            queue.execute(()->{
                activeAtAdmission.set(active);
                try{command.run();}catch(RuntimeException failure){fail();}
                finally{activeAtAdmission.remove();}
            });
        }
    };}
    void delivered(boolean ownPresent,boolean ownSilenced){
        // A delivered silenced snapshot is material even if queued before
        // normal stop and executed afterward. Empty post-stop is expected.
        if(ownSilenced||(!ownPresent&&Boolean.TRUE.equals(activeAtAdmission.get())))fail();
    }
    void fail(){
        synchronized(this){if(faulted)return;faulted=true;}
        fault.accept(this); // notification to safety lane, not source of truth
    }
    synchronized void close(){closed=true;queue.shutdown();}
    boolean drain(long millis)throws InterruptedException{
        if(!queue.awaitTermination(millis,TimeUnit.MILLISECONDS)){fail();return false;}
        return !faulted();
    }
}
