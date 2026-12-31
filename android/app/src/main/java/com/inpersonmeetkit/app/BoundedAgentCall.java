package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

/** Bounded caller-visible remote I/O, without queuing uncontrolled requests.
 * An already admitted socket can have accepted bytes before cancellation; never
 * infer failure means no remote request. The durable intent/receipt is the
 * source of truth. A blocked native operation is not allowed to strand the
 * capture-priority worker. At most two daemon I/O workers may be outstanding;
 * cancellation hooks execute independently, never on the UI/capture worker. */
final class BoundedAgentCall {
    private static ThreadPoolExecutor pool(String label){
        AtomicInteger n=new AtomicInteger();
        ThreadPoolExecutor result=new ThreadPoolExecutor(2,2,30,TimeUnit.SECONDS,
            new SynchronousQueue<>(),work->{Thread t=new Thread(work,label+n.incrementAndGet());t.setDaemon(true);return t;});
        result.allowCoreThreadTimeOut(true);return result;
    }
    private static final ThreadPoolExecutor IO=pool("selected-agent-io-"),ABORT=pool("selected-agent-abort-");
    private static final AtomicBoolean ABORT_UNAVAILABLE=new AtomicBoolean();
    private static final AtomicInteger ABORTING=new AtomicInteger();
    private BoundedAgentCall(){}
    interface Work {byte[] run(Cancellation cancellation)throws Exception;}
    static final class Cancellation {
        private final long deadline;
        private final SelectedTranscriptDispatchFence fence;
        private final AtomicBoolean canceled=new AtomicBoolean(),registered=new AtomicBoolean();
        private final AtomicReference<Runnable> abort=new AtomicReference<>();
        Cancellation(long deadline,SelectedTranscriptDispatchFence fence){this.deadline=deadline;this.fence=fence;}
        boolean current(){return !canceled.get()&&fence.active()&&deadline-System.nanoTime()>0;}
        void check()throws IOException{if(!current()||Thread.currentThread().isInterrupted())throw unavailable();}
        void register(Runnable close)throws IOException{
            if(close==null||!registered.compareAndSet(false,true))throw unavailable();
            abort.set(close);
            if(!current()){cancel();dispatchAbort();throw unavailable();}
        }
        void cancel(){canceled.set(true);dispatchAbort();}
        private void dispatchAbort(){
            Runnable close=abort.getAndSet(null);if(close==null)return;
            ABORTING.incrementAndGet();
            try{ABORT.execute(()->{try{close.run();}catch(RuntimeException failure){ABORT_UNAVAILABLE.set(true);}finally{ABORTING.decrementAndGet();}});}
            catch(RejectedExecutionException unavailable){ABORT_UNAVAILABLE.set(true);ABORTING.decrementAndGet();}
        }
    }
    private static IOException unavailable(){return new IOException("configured_agent_io_unavailable");}
    static byte[] execute(SelectedTranscriptDispatchFence fence,long timeoutMillis,Work work)throws IOException{
        if(fence==null||work==null||timeoutMillis<1||timeoutMillis>120000||!fence.active()||ABORT_UNAVAILABLE.get()||ABORTING.get()!=0)throw unavailable();
        long end=System.nanoTime()+TimeUnit.MILLISECONDS.toNanos(timeoutMillis);
        Cancellation cancellation=new Cancellation(end,fence);
        FutureTask<byte[]> future=new FutureTask<>(()->{cancellation.check();byte[] result=work.run(cancellation);cancellation.check();return result;});
        boolean completed=false;
        try{
            IO.execute(future);
            while(cancellation.current()){
                long remaining=end-System.nanoTime();if(remaining<=0)break;
                try{byte[] result=future.get(Math.min(remaining,TimeUnit.MILLISECONDS.toNanos(50)),TimeUnit.NANOSECONDS);cancellation.check();completed=true;return result;}
                catch(TimeoutException waiting){/* bounded poll for deadline or revocation */}
            }
            throw unavailable();
        }catch(InterruptedException interrupted){Thread.currentThread().interrupt();throw unavailable();}
        catch(ExecutionException|RejectedExecutionException|CancellationException held){throw unavailable();}
        finally{
            if(!completed){
                // Retire this dispatch permanently. A timeout is uncertain; only
                // a fresh explicit session can reopen a *stored* receipt.
                fence.revoke();cancellation.cancel();future.cancel(true);
            }
        }
    }
}
