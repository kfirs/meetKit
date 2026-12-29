package com.inpersonmeetkit.app;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
final class LegacyRecorderSafetyTest {
    static int checks;static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    static class Port implements LegacyStopFence.Native {
        List<String> calls=Collections.synchronizedList(new ArrayList<>());boolean badStop,badDetach,badRelease,fatalStop;
        public void stop(){calls.add("stop");if(fatalStop)throw new AssertionError("fatal stop");if(badStop)throw new IllegalStateException();}
        public void detach(){calls.add("detach");if(badDetach)throw new IllegalStateException();}
        public void release(){calls.add("release");if(badRelease)throw new IllegalStateException();}
    }
    public static void main(String[] args)throws Exception{
        Port p=new Port();LegacyStopFence f=new LegacyStopFence(p);f.started();f.stop();f.stop();check(f.released()&&f.clean());check(p.calls.equals(Arrays.asList("stop","detach","release")));
        p=new Port();p.badStop=true;f=new LegacyStopFence(p);f.started();f.stop();check(f.released()&&!f.clean());check(p.calls.equals(Arrays.asList("stop","detach","release")));
        p=new Port();p.badDetach=true;f=new LegacyStopFence(p);f.started();f.stop();check(f.released()&&!f.clean());check(p.calls.equals(Arrays.asList("stop","detach","release")));
        p=new Port();p.badRelease=true;f=new LegacyStopFence(p);f.started();f.stop();check(!f.released()&&!f.clean());p.badRelease=false;f.stop();check(f.released()&&!f.clean());check(p.calls.equals(Arrays.asList("stop","detach","release","release")));
        p=new Port();f=new LegacyStopFence(p);f.stop();check(f.released()&&!f.clean());check(p.calls.equals(Arrays.asList("detach","release")));try{f.started();throw new AssertionError();}catch(IllegalStateException expected){checks++;}
        p=new Port();p.fatalStop=true;f=new LegacyStopFence(p);f.started();try{f.stop();throw new AssertionError("missing fatal");}catch(AssertionError expected){check(expected.getMessage().equals("fatal stop"));}check(f.released()&&!f.clean());check(p.calls.equals(Arrays.asList("stop","detach","release")));
        // Hardware fence has no store operation or dependency: while a synthetic
        // metadata lane holds its own lock, independent stop still completes.
        Object store=new Object();CountDownLatch locked=new CountDownLatch(1),unblock=new CountDownLatch(1);
        Thread io=new Thread(()->{synchronized(store){locked.countDown();try{unblock.await();}catch(InterruptedException e){throw new AssertionError(e);}}});io.start();check(locked.await(1,TimeUnit.SECONDS));
        Port q=new Port();LegacyStopFence independent=new LegacyStopFence(q);independent.started();FutureTask<Boolean> stopping=new FutureTask<>(()->{independent.stop();return independent.clean();});new Thread(stopping).start();
        try{check(stopping.get(1,TimeUnit.SECONDS));check(q.calls.equals(Arrays.asList("stop","detach","release")));}finally{unblock.countDown();io.join();}
        AtomicInteger faults=new AtomicInteger();LegacyInputSignals a=new LegacyInputSignals(x->faults.incrementAndGet());AtomicLong t=new AtomicLong();AtomicInteger samples=new AtomicInteger();
        check(a.awaitOwnInput(()->samples.incrementAndGet()<4?LegacyInputSignals.OwnInput.ABSENT:LegacyInputSignals.OwnInput.PRESENT,t::get,t::addAndGet)==null&&t.get()==300);
        CountDownLatch entered=new CountDownLatch(1),go=new CountDownLatch(1);a.executor().execute(()->{entered.countDown();try{go.await();}catch(InterruptedException e){throw new AssertionError(e);}a.delivered(true,true);});check(entered.await(1,TimeUnit.SECONDS));a.executor().execute(()->a.delivered(true,false));a.stopping();a.close();go.countDown();check(!a.drain(2000));check(a.reason()==LegacyInputSignals.Cause.INPUT_SILENCED&&faults.get()==1);
        LegacyInputSignals b=new LegacyInputSignals(x->faults.incrementAndGet());b.confirmed();b.stopping();b.executor().execute(()->b.delivered(false,false));b.close();check(b.drain(2000));a.executor().execute(()->a.fail());check(faults.get()==1);
        LegacyInputSignals missing=new LegacyInputSignals(x->{});t.set(0);samples.set(0);check(missing.awaitOwnInput(()->{samples.incrementAndGet();return LegacyInputSignals.OwnInput.ABSENT;},t::get,t::addAndGet)==LegacyInputSignals.Cause.OWN_INPUT_NULL&&samples.get()==16&&t.get()==1500);missing.close();
        LegacyInputSignals silence=new LegacyInputSignals(x->{});t.set(0);check(silence.awaitOwnInput(()->LegacyInputSignals.OwnInput.SILENCED,t::get,t::addAndGet)==LegacyInputSignals.Cause.INPUT_SILENCED&&t.get()==0);silence.close();
        LegacyInputSignals cancel=new LegacyInputSignals(x->{});cancel.stopping();check(cancel.awaitOwnInput(()->{throw new AssertionError("query after stop");},t::get,t::addAndGet)==LegacyInputSignals.Cause.START_CANCELED);cancel.close();
        LegacyInputSignals prestart=new LegacyInputSignals(x->{});prestart.fail(LegacyInputSignals.Cause.INPUT_SILENCED);
        check(prestart.awaitOwnInput(()->{throw new AssertionError("query after fault");},t::get,t::addAndGet)==LegacyInputSignals.Cause.INPUT_SILENCED);prestart.close();
        System.out.println("LegacyRecorderSafetyTest: "+checks+" synthetic host checks; no hardware");
    }
}
