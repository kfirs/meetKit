package com.inpersonmeetkit.app;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

/** Bounded actual serialized worker with controllable UI-delivery race. */
public final class SpeakerReviewWorkerTest {
    static int n;static void yes(boolean b){if(!b)throw new AssertionError("check "+n);n++;}
    static class Resource implements SpeakerReviewWorker.Resource {
        final Thread ui=Thread.currentThread();volatile boolean live=true,throwClose;int closes;Thread closeThread;
        public boolean available(){return live;}
        public void retire(){live=false;}
        public void close(){if(Thread.currentThread()==ui)throw new AssertionError("UI close");closes++;closeThread=Thread.currentThread();if(throwClose)throw new IllegalStateException();}
    }
    public static void main(String[] args)throws Exception{
        ThreadPoolExecutor serial=new ThreadPoolExecutor(1,1,0,TimeUnit.SECONDS,new ArrayBlockingQueue<>(1));
        try{
            SpeakerReviewWorker gate=new SpeakerReviewWorker(serial);
            Resource old=new Resource(),other=new Resource();CountDownLatch workerReady=new CountDownLatch(1),deliver=new CountDownLatch(1);
            AtomicBoolean completed=new AtomicBoolean(),failed=new AtomicBoolean();
            yes(gate.submit(old,()->{},bad->{failed.set(bad);workerReady.countDown();try{if(!deliver.await(3,TimeUnit.SECONDS))throw new IllegalStateException();}catch(InterruptedException e){throw new IllegalStateException(e);}completed.set(true);}));
            yes(workerReady.await(3,TimeUnit.SECONDS)); // worker finished job but before UI callback returns
            gate.retire(old,()->{});yes(old.closes==0&&!gate.submit(other,()->{},bad->{}));deliver.countDown();
            serial.submit(()->{}).get(3,TimeUnit.SECONDS);
            yes(completed.get()&&!failed.get()&&old.closes==1&&old.closeThread!=old.ui&&!gate.cleanupHeld());
            // Detach during in-flight operation; worker drains and closes once.
            Resource active=new Resource();CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1),done=new CountDownLatch(1);
            yes(gate.submit(active,()->{entered.countDown();if(!release.await(3,TimeUnit.SECONDS))throw new IllegalStateException();},bad->done.countDown()));
            yes(entered.await(3,TimeUnit.SECONDS));gate.retire(active,()->{});gate.retire(active,()->{});yes(active.closes==0);
            release.countDown();yes(done.await(3,TimeUnit.SECONDS)&&active.closes==1&&active.closeThread!=active.ui);
            Resource throwing=new Resource();throwing.throwClose=true;CountDownLatch completion=new CountDownLatch(1);AtomicBoolean heldCompletion=new AtomicBoolean();
            yes(gate.submit(throwing,()->{throw new IllegalStateException("work failed");},bad->{heldCompletion.set(bad);completion.countDown();}));
            yes(completion.await(3,TimeUnit.SECONDS)&&heldCompletion.get()&&throwing.closes==1&&gate.cleanupHeld());
            yes(!gate.submit(new Resource(),()->{},bad->{}));
        }finally{serial.shutdownNow();}
        // Executor rejection at cleanup is a sticky HOLD; never caller-thread close.
        AtomicReference<Runnable> queued=new AtomicReference<>();AtomicBoolean reject=new AtomicBoolean();
        SpeakerReviewWorker gate=new SpeakerReviewWorker(r->{if(reject.get())throw new RejectedExecutionException();queued.set(r);});
        Resource old=new Resource();CountDownLatch done=new CountDownLatch(1);
        yes(gate.submit(old,()->{},bad->done.countDown()));
        Thread w=new Thread(queued.getAndSet(null));w.start();w.join(3000);yes(done.getCount()==0);
        reject.set(true);AtomicBoolean reported=new AtomicBoolean();gate.retire(old,()->reported.set(true));
        yes(reported.get()&&gate.cleanupHeld()&&old.closes==0&&!old.live);
        yes(!gate.submit(new Resource(),()->{},bad->{}));
        System.out.println("SPEAKER_REVIEW_WORKER PASS "+n);
    }
}
