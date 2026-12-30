package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

/** Controlled actual fence races. No Android JobScheduler, network or credentials. */
public final class UploadAttemptFenceTest {
    private static int checks;
    private static void check(boolean value,String label){checks++;if(!value)throw new AssertionError(label);}
    private static void fails(UploadAttemptFence fence,UploadAttemptFence.Lease lease,UploadAttemptFence.Action action,String label)throws Exception{
        try{fence.commit(lease,action);throw new AssertionError(label);}catch(IOException expected){checks++;}
    }
    private static void await(CountDownLatch l)throws InterruptedException{if(!l.await(5,TimeUnit.SECONDS))throw new AssertionError("timeout");}
    public static void main(String[] args)throws Exception{
        UploadAttemptFence fence=new UploadAttemptFence();
        AtomicReference<String> state=new AtomicReference<>("pending"),persisted=new AtomicReference<>("A");
        UploadAttemptFence.Lease a=new UploadAttemptFence.Lease("A");
        check(fence.activate(a,persisted.get()),"first durable attempt");
        fence.commit(a,()->state.set("manifest accepted"));
        CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1),replacementStarted=new CountDownLatch(1),replaced=new CountDownLatch(1);
        ExecutorService workers=Executors.newFixedThreadPool(2);
        try{
            Future<?> old=workers.submit(()->{try{fence.commit(a,()->{entered.countDown();await(release);state.set("blocked A");});}catch(Exception e){throw new AssertionError(e);}});
            await(entered);
            UploadAttemptFence.Lease b=new UploadAttemptFence.Lease("B");
            a.cancel(); // non-blocking JobService stop signal
            Future<?> replacement=workers.submit(()->{try{
                replacementStarted.countDown();fence.replace("B",()->persisted.set("B"));check(fence.activate(b,persisted.get()),"replacement activates after admitted write");
                fence.commit(b,()->state.set("uploaded B"));replaced.countDown();
            }catch(Exception e){throw new AssertionError(e);}});
            await(replacementStarted);check(replaced.getCount()==1,"replacement cannot overtake admitted commit");
            release.countDown();old.get(5,TimeUnit.SECONDS);replacement.get(5,TimeUnit.SECONDS);await(replaced);
            check("uploaded B".equals(state.get()),"newer success wins");
            fails(fence,a,()->state.set("late blocked A"),"old late write rejected");
            check("uploaded B".equals(state.get()),"late callback did not overwrite");
            b.cancel();fails(fence,b,()->state.set("late item B"),"stopped lease rejected");
            UploadAttemptFence.Lease b2=new UploadAttemptFence.Lease("B");
            check(fence.activate(b2,persisted.get()),"OS retry gets separate lease");
            fails(fence,b,()->state.set("old B"),"older same-generation instance rejected");
            fence.commit(b2,()->state.set("retry B accepted"));
            fence.retire(()->{persisted.set(null);state.set("pending manual retry");});
            check(!fence.activate(new UploadAttemptFence.Lease("B"),"B"),"retired generation cannot re-activate on late OS callback");
            fails(fence,b2,()->state.set("late B"),"retired lease cannot commit");
            fence.replace("C",()->persisted.set("C"));
            check(!fence.mayActivate("B")&&fence.mayActivate("C"),"stale start callback rejected before run replacement");
            check(!fence.activate(new UploadAttemptFence.Lease("B"),persisted.get()),"persisted generation mismatch denied");
            UploadAttemptFence.Lease c=new UploadAttemptFence.Lease("C");check(fence.activate(c,persisted.get()),"manual retry activates");
            fence.commit(c,()->state.set("uploaded C"));check("uploaded C".equals(state.get()),"new receipt preserved");
        }finally{release.countDown();workers.shutdownNow();}
        System.out.println("UploadAttemptFence: "+checks+" controlled checks passed.");
    }
}
