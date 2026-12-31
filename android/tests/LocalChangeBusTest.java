package com.inpersonmeetkit.app;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
public final class LocalChangeBusTest {
    static int checks;
    static void check(boolean p){checks++;if(!p)throw new AssertionError("check "+checks);}
    public static void main(String[] args)throws Exception{
        ConcurrentLinkedQueue<Runnable> q=new ConcurrentLinkedQueue<>();
        AtomicBoolean rejected=new AtomicBoolean(false), throwing=new AtomicBoolean(false);
        LocalChangeBus bus=new LocalChangeBus(task->{if(throwing.get())throw new IllegalStateException("dispatcher");return !rejected.get()&&q.offer(task);});
        List<Integer> changes=new ArrayList<>();
        LocalChangeBus.Subscription s=bus.subscribe(changes::add,()->{throw new AssertionError("unexpected retirement");});
        for(int i=0;i<100;i++)bus.signal(LocalChangeBus.JOURNAL);
        check(bus.epoch()==100);check(q.size()==1);check(changes.isEmpty());
        bus.signal(LocalChangeBus.CAPTURE);bus.signal(LocalChangeBus.CONFIG);
        q.remove().run();check(changes.equals(Arrays.asList(7)));check(q.isEmpty());
        // Signal during callback schedules a fresh drain, not inline recursive render.
        LocalChangeBus.Subscription child=bus.subscribe(mask->{if((mask&LocalChangeBus.PROCESSING)!=0)bus.signal(LocalChangeBus.JOURNAL);},()->{throw new AssertionError("unexpected retirement");});
        bus.signal(LocalChangeBus.PROCESSING);q.remove().run();check(q.size()==1);q.remove().run();check(q.isEmpty());
        check(changes.equals(Arrays.asList(7,8,2)));child.close();
        bus.signal(LocalChangeBus.CAPTURE);s.close();q.remove().run();check(changes.size()==3);
        s=bus.subscribe(changes::add,()->{throw new AssertionError("unexpected retirement");});rejected.set(true);bus.signal(LocalChangeBus.CONFIG);check(q.isEmpty());rejected.set(false);bus.retryPending();check(q.size()==1);q.remove().run();check(changes.get(3)==4);
        // Concurrent producers with no owner drain yet must enqueue exactly once.
        Thread[] producers=new Thread[8];
        for(int j=0;j<8;j++){final int bit=1<<(j%4);producers[j]=new Thread(()->{for(int k=0;k<500;k++)bus.signal(bit);});producers[j].start();}
        for(Thread p:producers)p.join();check(q.size()==1);q.remove().run();check(changes.get(4)==LocalChangeBus.ALL);check(q.isEmpty());
        throwing.set(true);bus.signal(LocalChangeBus.JOURNAL);check(q.isEmpty());throwing.set(false);bus.retryPending();q.remove().run();check(changes.get(5)==2);
        long before=bus.epoch();try{bus.signal(16);throw new AssertionError();}catch(IllegalArgumentException e){check(bus.epoch()==before);}
        // Bridge ticket: event may have published while its main callback is still queued.
        LocalRefreshGate gate=new LocalRefreshGate();gate.start();long epoch=bus.epoch();
        LocalRefreshGate.Ticket read=gate.begin(false);bus.signal(LocalChangeBus.CAPTURE);
        if(bus.epoch()!=epoch)gate.invalidate();check(!gate.complete(read,true));check(gate.pending());
        q.remove().run();s.close();bus.signal(LocalChangeBus.CAPTURE);check(q.isEmpty());
        bus.subscribe(changes::add,()->{throw new AssertionError("unexpected retirement");});check(q.size()==1);q.remove().run();check(changes.get(changes.size()-1)==1);
        // A first failing subscriber cannot starve later healthy views or crash the owner loop.
        List<Integer> delivered=new ArrayList<>(); AtomicInteger retired=new AtomicInteger();
        ConcurrentLinkedQueue<Runnable> q2=new ConcurrentLinkedQueue<>();
        LocalChangeBus bus2=new LocalChangeBus(q2::offer);
        LocalChangeBus.Subscription failed=bus2.subscribe(mask->{throw new IllegalStateException("view");},retired::incrementAndGet);
        // Even a broken recovery callback is isolated.
        LocalChangeBus.Subscription failedRecovery=bus2.subscribe(mask->{throw new IllegalStateException("view");},()->{throw new IllegalStateException("recovery");});
        LocalChangeBus.Subscription healthy=bus2.subscribe(delivered::add,()->{throw new AssertionError("unexpected");});
        bus2.signal(LocalChangeBus.CONFIG|LocalChangeBus.JOURNAL);
        q2.remove().run();check(failed.retired());check(failedRecovery.retired());check(retired.get()==1);check(delivered.equals(Arrays.asList(6)));check(q2.isEmpty());
        bus2.signal(LocalChangeBus.CAPTURE);q2.remove().run();check(retired.get()==1);check(delivered.equals(Arrays.asList(6,1)));
        healthy.close();bus2.signal(LocalChangeBus.PROCESSING);check(q2.isEmpty());
        LocalChangeBus.Subscription fresh=bus2.subscribe(delivered::add,()->{throw new AssertionError("unexpected");});
        q2.remove().run();check(delivered.equals(Arrays.asList(6,1,8)));fresh.close();
        System.out.println("Change bus checks: "+checks);
    }
}
