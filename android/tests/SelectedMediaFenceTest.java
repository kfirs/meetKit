package com.inpersonmeetkit.app;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
final class SelectedMediaFenceTest{
    static int checks;
    static void check(boolean value){checks++;if(!value)throw new AssertionError("check "+checks);}
    static void await(CountDownLatch l){try{if(!l.await(5,TimeUnit.SECONDS))throw new AssertionError("timeout");}catch(InterruptedException e){Thread.currentThread().interrupt();throw new AssertionError(e);}}
    public static void main(String[] args)throws Exception{
        SelectedMediaFence fence=new SelectedMediaFence();
        ExecutorService worker=Executors.newSingleThreadExecutor();AtomicInteger starts=new AtomicInteger(),shows=new AtomicInteger(),discards=new AtomicInteger();
        try{
            for(int mode=0;mode<3;mode++){
                long ticket=fence.open("original");
                CountDownLatch queued=new CountDownLatch(1),ready=new CountDownLatch(1);
                Future<Boolean> media=worker.submit(()->{queued.countDown();await(ready);return fence.startIfCurrent("original",ticket,starts::incrementAndGet);});
                await(queued);
                fence.invalidate(); // back/refresh/change invalidates before the async completion
                if(mode==1)fence.open("original"); // refresh same exact meeting
                if(mode==2)fence.open("other");
                if(fence.current("original",ticket))shows.incrementAndGet();else discards.incrementAndGet(); // decoded image callback guard
                ready.countDown();check(!media.get(5,TimeUnit.SECONDS));check(!fence.current("original",ticket));
            }
            check(starts.get()==0&&shows.get()==0&&discards.get()==3);
            long current=fence.open("same");check(fence.current("same",current));check(fence.startIfCurrent("same",current,starts::incrementAndGet));
            check(starts.get()==1);
            long newer=fence.open("same");check(!fence.current("same",current)&&fence.current("same",newer));
            check(!fence.startIfCurrent("wrong",newer,starts::incrementAndGet));
            fence.invalidate();check(!fence.startIfCurrent("same",newer,starts::incrementAndGet));
            // Invalidation and actual admission are serialized, so a queued job
            // released after close can never enter start. An already admitted
            // job precedes invalidation (Activity then stops it).
            long live=fence.open("live");CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);
            Future<Boolean> admitted=worker.submit(()->fence.startIfCurrent("live",live,()->{entered.countDown();await(release);starts.incrementAndGet();}));
            await(entered);CountDownLatch attempted=new CountDownLatch(1),closed=new CountDownLatch(1);
            Thread closer=new Thread(()->{attempted.countDown();fence.invalidate();closed.countDown();});closer.start();await(attempted);
            check(closed.getCount()==1);release.countDown();check(admitted.get(5,TimeUnit.SECONDS));await(closed);closer.join();
            check(!fence.current("live",live)&&starts.get()==2);
            System.out.println("SelectedMediaFence: "+checks+" checks passed");
        }finally{worker.shutdownNow();}
    }
}
