package com.inpersonmeetkit.app;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicBoolean;

public final class SelectedTranscriptDispatchFenceTest {
    static int count;static void yes(boolean b){count++;if(!b)throw new AssertionError("case "+count);}
    public static void main(String[] args)throws Exception{
        SelectedTranscriptDispatchFence prior=new SelectedTranscriptDispatchFence();prior.revoke();yes(!prior.begin()&&!prior.active());prior.finish();yes(!prior.begin());
        SelectedTranscriptDispatchFence completed=new SelectedTranscriptDispatchFence();yes(completed.begin()&&completed.active());yes(!completed.begin());completed.finish();yes(completed.begin());completed.finish();yes(!completed.active());
        SelectedTranscriptDispatchFence inFlight=new SelectedTranscriptDispatchFence();CountDownLatch claim=new CountDownLatch(1),retire=new CountDownLatch(1);AtomicBoolean allowed=new AtomicBoolean();Thread w=new Thread(()->{allowed.set(inFlight.begin());claim.countDown();try{retire.await();}catch(InterruptedException x){Thread.currentThread().interrupt();}inFlight.finish();});w.start();claim.await();yes(allowed.get()&&inFlight.active());inFlight.revoke();yes(!inFlight.active()&&!inFlight.begin());retire.countDown();w.join(1000);yes(!w.isAlive()&&!inFlight.begin());
        System.out.println("SELECTED_TRANSCRIPT_DISPATCH_FENCE checks="+count);
    }
}
