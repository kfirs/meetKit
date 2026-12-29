package com.inpersonmeetkit.app;

import java.util.concurrent.*;
import static com.inpersonmeetkit.app.CaptureLabSession.*;

final class CaptureLabDispatchTest{
    static int n;
    static void check(boolean b){if(!b)throw new AssertionError("check "+(n+1));n++;}
    public static void main(String[] args)throws Exception{
        check(beginInspection());check(!beginInspection());check(newRun(new Gesture())==null);endInspection();
        Gesture g=new Gesture();Run r=newRun(g);check(r!=null);check(newRun(new Gesture())==null);check(!beginInspection());
        check(r.queueStop(false,false)&&!g.valid.get()&&r.stopping);check(!r.queueStop(false,false));check(r.completePauseIfNoEscalation()&&!r.stopping);
        r.gesture=new Gesture();check(r.queueStop(false,false)&&!r.gesture.valid.get());
        check(!r.queueStop(true,false)&&r.wantFinish);check(!r.completePauseIfNoEscalation()&&r.stopping);
        r.allowReleaseRetry();check(r.queueStop(false,true)&&r.wantFinish&&r.wantInterrupt);check(!r.completePauseIfNoEscalation());
        r.terminal=true;r.serviceStarted=true;check(newRun(new Gesture())==null&&!beginInspection());
        r.serviceStarted=false;check(beginInspection());endInspection();Run r2=newRun(new Gesture());check(r2!=null&&!r2.token.equals(r.token));
        CountDownLatch start=new CountDownLatch(1);java.util.concurrent.atomic.AtomicInteger schedules=new java.util.concurrent.atomic.AtomicInteger();
        Thread a=new Thread(()->{try{start.await();if(r2.queueStop(false,false))schedules.incrementAndGet();}catch(InterruptedException e){throw new AssertionError(e);}});
        Thread b=new Thread(()->{try{start.await();if(r2.queueStop(true,false))schedules.incrementAndGet();}catch(InterruptedException e){throw new AssertionError(e);}});
        a.start();b.start();start.countDown();a.join();b.join();check(schedules.get()==1&&r2.wantFinish&&!r2.completePauseIfNoEscalation());
        // During long decode a later interruption defeats Finish at final dispatch boundary.
        Run finishing=new Run(new Gesture());check(finishing.queueStop(true,false));
        check(!finishing.queueStop(false,true));check(!finishing.claimSeal(true));
        Run unknown=new Run(new Gesture());check(unknown.queueStop(true,false));check(!unknown.claimSeal(false)&&unknown.wantInterrupt);
        Run sealed=new Run(new Gesture());check(sealed.queueStop(true,false));check(sealed.claimSeal(true));check(!sealed.queueStop(false,true)&&!sealed.wantInterrupt);
        // Block callback worker: delivered silence then unsilenced snapshots before
        // stop must not turn into the current unsilenced state upon dequeue.
        java.util.concurrent.atomic.AtomicInteger faults=new java.util.concurrent.atomic.AtomicInteger();
        CaptureLabInputSignals signal=new CaptureLabInputSignals(x->faults.incrementAndGet());signal.confirmed();
        CountDownLatch entered=new CountDownLatch(1),unblock=new CountDownLatch(1);
        signal.executor().execute(()->{entered.countDown();try{unblock.await();}catch(InterruptedException e){throw new AssertionError(e);}});
        check(entered.await(2,TimeUnit.SECONDS));
        signal.executor().execute(()->signal.delivered(true,true));
        signal.executor().execute(()->signal.delivered(true,false));
        signal.stopping();signal.executor().execute(()->signal.delivered(false,false));signal.close();unblock.countDown();
        check(!signal.drain(2000)&&signal.faulted()&&faults.get()==1);
        // After unregister's admission fence, old generation callback cannot
        // run or cause a new recorder generation's stop.
        signal.executor().execute(()->{throw new AssertionError("closed_admission");});
        CaptureLabInputSignals next=new CaptureLabInputSignals(x->faults.incrementAndGet());next.confirmed();
        next.stopping();next.executor().execute(()->next.delivered(false,false));next.close();
        check(next.drain(2000)&&!next.faulted()&&faults.get()==1);
        CaptureLabInputSignals absent=new CaptureLabInputSignals(x->faults.incrementAndGet());absent.confirmed();
        absent.executor().execute(()->absent.delivered(false,false));absent.stopping();absent.close();check(!absent.drain(2000)&&faults.get()==2);
        CaptureLabInputSignals error=new CaptureLabInputSignals(x->faults.incrementAndGet());error.confirmed();error.stopping();error.fail();error.fail();error.close();
        check(!error.drain(2000)&&faults.get()==3);
        System.out.println("CaptureLabDispatchTest: "+n+" host checks; no Android service or hardware invoked.");
    }
}
