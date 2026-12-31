package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

public final class BoundedAgentCallTest {
    static int checks;
    static void yes(boolean ok){checks++;if(!ok)throw new AssertionError("case "+checks);}
    interface Checked{void run()throws Exception;}
    static void deny(Checked action)throws Exception{boolean blocked=false;try{action.run();}catch(IOException expected){blocked=true;}yes(blocked);}
    static void releaseAfterAbort(CountDownLatch start,CountDownLatch cancel,CountDownLatch release,AtomicInteger writes,BoundedAgentCall.Cancellation c)throws Exception{
        c.register(cancel::countDown);start.countDown();writes.incrementAndGet();
        // Simulate native write ignoring interrupt; cancel must return caller
        // while the native operation remains uncertain, then prevent next write.
        while(release.getCount()!=0){try{release.await(50,TimeUnit.MILLISECONDS);}catch(InterruptedException ignored){}}
        c.check();writes.incrementAndGet();
    }
    static SelectedTranscriptDispatchFence fence(){SelectedTranscriptDispatchFence f=new SelectedTranscriptDispatchFence();yes(f.begin());return f;}
    public static void main(String[] args)throws Exception{
        SelectedTranscriptDispatchFence first=fence();yes(BoundedAgentCall.execute(first,1000,c->new byte[]{1})[0]==1);first.finish();yes(first.begin());first.finish();
        SelectedTranscriptDispatchFence timeout=fence();CountDownLatch started=new CountDownLatch(1),aborted=new CountDownLatch(1),release=new CountDownLatch(1);AtomicInteger writes=new AtomicInteger();
        long before=System.nanoTime();
        try{
            deny(()->BoundedAgentCall.execute(timeout,150,c->{releaseAfterAbort(started,aborted,release,writes,c);return new byte[]{9};}));
            yes(System.nanoTime()-before<TimeUnit.SECONDS.toNanos(2));yes(started.getCount()==0);yes(aborted.await(1,TimeUnit.SECONDS));yes(!timeout.active()&&!timeout.begin()&&writes.get()==1);
            deny(()->BoundedAgentCall.execute(timeout,100,c->{throw new AssertionError("retired work");}));
        }finally{release.countDown();}
        Thread.sleep(100);yes(writes.get()==1);
        SelectedTranscriptDispatchFence revoked=fence();CountDownLatch live=new CountDownLatch(1),stop=new CountDownLatch(1),done=new CountDownLatch(1);AtomicBoolean late=new AtomicBoolean();
        Thread caller=new Thread(()->{try{BoundedAgentCall.execute(revoked,5000,c->{c.register(stop::countDown);live.countDown();while(done.getCount()!=0){try{done.await(20,TimeUnit.MILLISECONDS);}catch(InterruptedException ignored){}}return new byte[]{7};});late.set(true);}catch(IOException expected){}});
        caller.start();try{
            yes(live.await(1,TimeUnit.SECONDS));revoked.revoke();caller.join(1000);yes(!caller.isAlive()&&!late.get());yes(stop.await(1,TimeUnit.SECONDS));
        }finally{done.countDown();caller.join(1000);}
        Thread.sleep(100);yes(!late.get()&&!revoked.begin());
        SelectedTranscriptDispatchFence denied=fence();deny(()->BoundedAgentCall.execute(denied,1000,c->{throw new IOException("private detail");}));yes(!denied.begin());
        // Two stuck native operations exhaust the finite I/O pool; no queue
        // or unbounded third native worker. No hidden retry when rejected.
        SelectedTranscriptDispatchFence a=fence(),b=fence();CountDownLatch both=new CountDownLatch(2),unblock=new CountDownLatch(1);
        AtomicInteger nativeCalls=new AtomicInteger();AtomicBoolean leaked=new AtomicBoolean();
        Runnable stuck=()->{try{SelectedTranscriptDispatchFence which=Thread.currentThread().getName().equals("test-a")?a:b;BoundedAgentCall.execute(which,200,c->{nativeCalls.incrementAndGet();both.countDown();while(unblock.getCount()!=0){try{unblock.await(20,TimeUnit.MILLISECONDS);}catch(InterruptedException ignored){}}return new byte[]{2};});leaked.set(true);}catch(IOException expected){}};
        Thread ta=new Thread(stuck,"test-a"),tb=new Thread(stuck,"test-b");ta.start();tb.start();
        try{yes(both.await(1,TimeUnit.SECONDS));ta.join(1000);tb.join(1000);yes(!ta.isAlive()&&!tb.isAlive()&&!leaked.get());
            SelectedTranscriptDispatchFence third=fence();deny(()->BoundedAgentCall.execute(third,200,c->{nativeCalls.incrementAndGet();return new byte[]{3};}));yes(nativeCalls.get()==2&&!third.begin());
        }finally{unblock.countDown();ta.join(1000);tb.join(1000);}
        System.out.println("BOUNDED_AGENT_CALL checks="+checks);
    }
}
