package com.inpersonmeetkit.app;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import static com.inpersonmeetkit.app.CaptureDiagnostic.*;
final class CaptureDiagnosticTest {
    static int checks;static void yes(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    public static void main(String[] args)throws Exception{
        Latch first=new Latch();yes(first.first()==Code.NONE&&line(Code.NONE).isEmpty());yes(first.record(Code.NONE)==Code.NONE);
        for(Code code:Code.values()){if(code==Code.NONE)continue;first.reset();yes(first.record(code)==code);yes(first.record(Code.UNKNOWN)==code);yes(line(code).equals("\nCapture diagnostic: "+code.name()));yes(classify(new Hold(code),Code.UNKNOWN)==code);}
        first.reset();yes(classify(new IllegalStateException("private/path/email@example.com"),Code.RECORDER_PREPARE_FAILED)==Code.RECORDER_PREPARE_FAILED);yes(!line(Code.RECORDER_PREPARE_FAILED).contains("private"));
        Code[] expected={Code.START_CANCELED,Code.OWN_INPUT_UNCONFIRMED,Code.OWN_INPUT_SILENCED,Code.OWN_INPUT_ABSENT,Code.INPUT_CONFIG_INVALID,Code.INPUT_CALLBACK_ERROR,Code.NATIVE_ERROR,Code.NATIVE_LIMIT,Code.NOTICE_LOST,Code.STOP_OR_INPUT_DRAIN_FAILED,Code.STOP_OR_INPUT_DRAIN_FAILED};
        LegacyInputSignals.Cause[] causes=LegacyInputSignals.Cause.values();yes(expected.length==causes.length);for(int i=0;i<expected.length;i++)yes(fromInput(causes[i])==expected[i]);
        // First actual hold is latched across delayed asynchronous callback and generic interrupt.
        CountDownLatch primary=new CountDownLatch(1),lateDone=new CountDownLatch(1);Thread late=new Thread(()->{try{primary.await();first.record(Code.NOTICE_LOST);lateDone.countDown();}catch(InterruptedException e){throw new AssertionError(e);}});late.start();first.record(Code.GESTURE_EXPIRED_AT_NATIVE_ADMISSION);primary.countDown();yes(lateDone.await(1,TimeUnit.SECONDS));yes(first.record(Code.UNKNOWN)==Code.GESTURE_EXPIRED_AT_NATIVE_ADMISSION);yes(first.record(Code.RELEASE_UNCONFIRMED)==Code.GESTURE_EXPIRED_AT_NATIVE_ADMISSION);late.join();first.reset();yes(first.first()==Code.NONE);
        AtomicLong time=new AtomicLong();LegacyInputSignals signals=new LegacyInputSignals(g->first.record(fromInput(g.reason())));yes(fromInput(signals.awaitOwnInput(()->LegacyInputSignals.OwnInput.ABSENT,time::get,time::addAndGet))==Code.OWN_INPUT_UNCONFIRMED);signals.close();
        LegacyInputSignals silence=new LegacyInputSignals(g->first.record(fromInput(g.reason())));silence.confirmed();silence.executor().execute(()->silence.delivered(true,true));silence.stopping();silence.close();yes(!silence.drain(2000)&&first.first()==Code.OWN_INPUT_SILENCED);
        // A pre-confirmation empty callback is not failure; own positive config still required.
        first.reset();LegacyInputSignals empty=new LegacyInputSignals(g->first.record(fromInput(g.reason())));CountDownLatch emptyDelivered=new CountDownLatch(1);empty.executor().execute(()->{empty.delivered(false,false);emptyDelivered.countDown();});yes(emptyDelivered.await(1,TimeUnit.SECONDS));yes(!empty.faulted()&&first.first()==Code.NONE);time.set(0);yes(empty.awaitOwnInput(()->LegacyInputSignals.OwnInput.PRESENT,time::get,time::addAndGet)==null);empty.stopping();empty.close();yes(empty.drain(2000));
        // A genuine own silenced snapshot before confirmation stays fail-closed.
        first.reset();LegacyInputSignals earlySilence=new LegacyInputSignals(g->first.record(fromInput(g.reason())));CountDownLatch earlyDelivered=new CountDownLatch(1);earlySilence.executor().execute(()->{earlySilence.delivered(true,true);earlyDelivered.countDown();});yes(earlyDelivered.await(1,TimeUnit.SECONDS));yes(earlySilence.faulted()&&first.first()==Code.OWN_INPUT_SILENCED);earlySilence.close();yes(!earlySilence.drain(2000));
        System.out.println("CaptureDiagnosticTest: "+checks+" finite first-reason and signal checks; no hardware");
    }
}
