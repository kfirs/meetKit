package com.inpersonmeetkit.app;

import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;

/** Deterministic barrier: a restore/factory token obtained before retirement
 * must never publish after pending or known retirement, even if worker was
 * already queued. No real owner, disk, Android or network. */
public final class ProductHebrewRegistryFenceTest {
    private static int checks;
    private static void yes(boolean v){if(!v)throw new AssertionError("check "+checks);checks++;}
    public static void main(String[] args)throws Exception {
        ProductHebrewRegistryFence<Object> f=new ProductHebrewRegistryFence<>();
        Object old=new Object(),fresh=new Object();
        ProductHebrewRegistryFence.View<Object> empty=f.available();
        ProductHebrewRegistryFence.View<Object> active=f.publish(empty,old);
        yes(active!=null&&active.active==old);yes(!f.current(empty));
        CountDownLatch queued=new CountDownLatch(1),resume=new CountDownLatch(1);
        AtomicReference<ProductHebrewRegistryFence.View<Object>> observed=new AtomicReference<>();
        Thread worker=new Thread(()->{queued.countDown();try{if(!resume.await(2,TimeUnit.SECONDS))throw new AssertionError();observed.set(f.publish(active,fresh));}catch(InterruptedException e){throw new AssertionError(e);}});
        worker.start();yes(queued.await(2,TimeUnit.SECONDS));
        ProductHebrewRegistryFence.View<Object> pending=f.beginRetirement(old);
        yes(pending!=null&&pending.retiring);yes(f.available()==null);yes(!f.current(active));yes(!f.current(empty));
        yes(f.beginRetirement(old)==null);yes(f.beginRetirement(fresh)==null);
        yes(!f.completeRetirement(pending,false));yes(f.available()==null);
        resume.countDown();worker.join(2000);yes(!worker.isAlive());yes(observed.get()==null);
        yes(f.publish(empty,fresh)==null);yes(f.publish(active,fresh)==null);
        yes(f.completeRetirement(pending,true));yes(!f.completeRetirement(pending,true));
        ProductHebrewRegistryFence.View<Object> next=f.available();yes(next!=null&&next.active==null);
        yes(!f.current(active)&&!f.current(empty));yes(f.publish(empty,fresh)==null);
        ProductHebrewRegistryFence.View<Object> newActive=f.publish(next,fresh);yes(newActive!=null&&newActive.active==fresh);
        yes(f.beginRetirement(old)==null);yes(!f.completeRetirement(pending,true));yes(f.current(newActive));
        System.out.println("ProductHebrewRegistryFenceTest PASS "+checks);
    }
}
