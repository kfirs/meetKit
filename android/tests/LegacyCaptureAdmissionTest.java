package com.inpersonmeetkit.app;
import java.util.concurrent.*;
final class LegacyCaptureAdmissionTest {
    static int checks;static void check(boolean value){checks++;if(!value)throw new AssertionError("check "+checks);}
    static final String M="00000000-0000-0000-0000-000000000001",A="00000000-0000-0000-0000-000000000002",B="00000000-0000-0000-0000-000000000003";
    public static void main(String[] args)throws Exception{
        LegacyStartGesture g=new LegacyStartGesture(M,"start",A,10);
        check(g.pending(10));check(!g.matches(M,"start",B));check(g.pending(11));check(!g.matches(null,null,null));check(g.pending(11));
        check(!g.dispatch(M,"resume",A,11));check(!g.dispatch(M,"start",B,11));check(!g.dispatch(B,"start",A,11));check(g.dispatch(M,"start",A,11));check(!g.pending(11));check(!g.dispatch(M,"start",A,12));check(g.fresh(100));check(g.admit(100));check(!g.admit(100));g.revoke();check(!g.fresh(101));
        LegacyStartGesture hidden=new LegacyStartGesture(M,"start",A,10);hidden.revoke();check(!hidden.pending(11));check(!hidden.dispatch(M,"start",A,11));
        LegacyStartGesture queued=new LegacyStartGesture(M,"resume",B,10);check(queued.dispatch(M,"resume",B,11));queued.revoke();check(!queued.fresh(12));check(!queued.admit(12));
        LegacyStartGesture delayed=new LegacyStartGesture(M,"start",A,10);check(delayed.pending(5010));check(!delayed.pending(5011));check(delayed.dispatch(M,"start",A,11));check(delayed.fresh(5010));check(!delayed.admit(5011));
        LegacyStartGesture preparing=new LegacyStartGesture(M,"resume",B,10);check(preparing.dispatch(M,"resume",B,11));check(preparing.fresh(12));CountDownLatch beforeNative=new CountDownLatch(1),backgrounded=new CountDownLatch(1);FutureTask<Boolean> admission=new FutureTask<>(()->{beforeNative.countDown();backgrounded.await();return preparing.admit(15);});new Thread(admission).start();check(beforeNative.await(1,TimeUnit.SECONDS));preparing.revoke();backgrounded.countDown();check(!admission.get(1,TimeUnit.SECONDS));
        LegacyStartGesture.Tap original=new LegacyStartGesture.Tap(10);check(original.fresh(11));
        CountDownLatch createPending=new CountDownLatch(1),returnCreate=new CountDownLatch(1);FutureTask<LegacyStartGesture> creation=new FutureTask<>(()->{createPending.countDown();returnCreate.await();return original.bind(M,"start",A,15);});new Thread(creation).start();check(createPending.await(1,TimeUnit.SECONDS));original.revoke();returnCreate.countDown();check(creation.get(1,TimeUnit.SECONDS)==null);
        LegacyStartGesture.Tap slow=new LegacyStartGesture.Tap(10);check(slow.bind(M,"start",A,5011)==null);
        LegacyStartGesture.Tap retainedTap=new LegacyStartGesture.Tap(10);LegacyStartGesture fromTap=retainedTap.bind(M,"start",A,5000);check(fromTap!=null&&fromTap.dispatch(M,"start",A,5000));check(!fromTap.admit(5011));
        LegacyStartGesture.Tap revokedAfterBind=new LegacyStartGesture.Tap(10);LegacyStartGesture bound=revokedAfterBind.bind(M,"start",A,11);check(bound.dispatch(M,"start",A,12));revokedAfterBind.revoke();check(!bound.admit(13));
        LegacyProcessFence<Object> fence=new LegacyProcessFence<>();Object old=new Object(),replacement=new Object(),service1=new Object(),service2=new Object();check(fence.claim(old,service1));check(!fence.claim(replacement,service2));fence.poison(old,service1);check(fence.poisoned()&&fence.current()==old);check(!fence.retire(old,service1,false));check(fence.poisoned()&&fence.current()==old);check(!fence.claim(replacement,service2));check(!fence.retire(replacement,service2,true));
        Object recovered=fence.current();check(recovered==old);check(fence.adopt(recovered,service2));check(!fence.ownedBy(old,service1)&&fence.ownedBy(old,service2));check(!fence.retire(old,service1,true));check(fence.current()==old&&fence.poisoned());check(!fence.retire(recovered,service2,false));check(!fence.claim(replacement,service2));check(fence.retire(recovered,service2,true));check(!fence.poisoned()&&fence.current()==null);check(fence.claim(replacement,service2));fence.poison(old,service1);check(!fence.poisoned()&&fence.current()==replacement);check(!fence.retire(old,service1,true));check(fence.current()==replacement);
        System.out.println("LegacyCaptureAdmissionTest: "+checks+" synthetic gesture and process fence checks");
    }
}
