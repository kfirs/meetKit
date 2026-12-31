package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import static com.inpersonmeetkit.app.ParakeetOfflineWindow.*;

public final class ParakeetOfflineWindowTest {
    private static int checks;
    interface Run{void run()throws Exception;}
    private static void yes(boolean condition){if(!condition)throw new AssertionError("check "+checks);checks++;}
    private static void deny(Run r)throws Exception{try{r.run();throw new AssertionError("expected hold");}catch(IOException expected){checks++;}}
    static final class In implements Source{
        final float[] values;int n;boolean closed,failClose;Runnable closeAction;
        In(float... a){values=a;}
        public int read(float[] buffer,int limit){if(n==values.length)return -1;int got=Math.min(limit,values.length-n);System.arraycopy(values,n,buffer,0,got);n+=got;return got;}
        public void close()throws IOException{closed=true;if(closeAction!=null)closeAction.run();if(failClose)throw new IOException("close");}
    }
    static final class Native implements Engine{
        final Raw raw;boolean closed,failClose;float[] accepted;Runnable duringDecode,closeAction;
        Native(Raw m){raw=m;}
        public Raw decode(float[] pcm,int rate){yes(rate==16000&&pcm.length==16000);accepted=pcm;if(duringDecode!=null)duringDecode.run();return raw;}
        public void close()throws IOException{closed=true;if(closeAction!=null)closeAction.run();if(failClose)throw new IOException("close");}
    }
    private static float[] pcm(){float[] v=new float[16000];Arrays.fill(v,.2f);return v;}
    private static Raw exact(){return new Raw("Do not deploy.",new String[]{"Do"," not"," deploy","."},new double[]{0,.1,.3,.3});}
    private static Result execute(Window w,In input,Native nativeEngine,Fence f)throws Exception{
        return ParakeetOfflineWindow.run(w,input,()->nativeEngine,f);
    }
    public static void main(String[] args)throws Exception{
        Window w=new Window(16000,1,32000,16000);yes(w.samples==16000&&w.duration()==1);
        deny(()->new Window(44100,1,0,16000));deny(()->new Window(16000,2,0,16000));
        deny(()->new Window(16000,1,0,0));deny(()->new Window(16000,1,-1,16000));
        deny(()->new Window(16000,1,0,480001));deny(()->new Window(16000,1,MAX_ORIGINAL_SAMPLES,1));
        deny(()->new Window(16000,1,Long.MAX_VALUE,1));
        yes(new Window(16000,1,MAX_ORIGINAL_SAMPLES-MAX_SAMPLES,MAX_SAMPLES).samples==MAX_SAMPLES);
        In input=new In(pcm());Native n=new Native(exact());AtomicInteger gates=new AtomicInteger();
        Result result=execute(w,input,n,()->gates.incrementAndGet());
        yes(input.closed&&n.closed&&gates.get()>10&&!result.noSpeech&&result.text.equals("Do not deploy."));
        yes(Arrays.equals(result.tokens(),new String[]{"Do"," not"," deploy","."}));
        yes(Arrays.equals(result.tokenStartSecondsInWindow(),new double[]{0,.1,.3,.3}));
        yes(result.tokenStartSecondsInOriginal(0)==2.0&&result.tokenStartSecondsInOriginal(2)==2.3);
        result.tokens()[0]="changed";result.tokenStartSecondsInWindow()[0]=99;
        n.raw.tokens[0]="changed";n.raw.starts[0]=90;
        yes(result.tokens()[0].equals("Do")&&result.tokenStartSecondsInWindow()[0]==0&&n.accepted[0]==0f);
        deny(()->execute(w,new In(.2f),new Native(exact()),()->{}));
        deny(()->execute(w,new In(new float[16001]),new Native(exact()),()->{}));
        float[] invalid=pcm();invalid[0]=Float.NaN;deny(()->execute(w,new In(invalid),new Native(exact()),()->{}));
        invalid[0]=Float.POSITIVE_INFINITY;deny(()->execute(w,new In(invalid),new Native(exact()),()->{}));
        invalid[0]=1.1f;deny(()->execute(w,new In(invalid),new Native(exact()),()->{}));
        deny(()->execute(w,new In(new float[16000]),new Native(exact()),()->{}));
        Result silent=execute(w,new In(new float[16000]),new Native(new Raw("",new String[0],new double[0])),()->{});
        yes(silent.noSpeech&&silent.tokens().length==0);
        for(Raw bad:new Raw[]{
            new Raw("Do",new String[]{"Do"},new double[0]),
            new Raw("Do",new String[]{},new double[]{}),
            new Raw("",new String[]{"Do"},new double[]{0}),
            new Raw("Do",new String[]{"Do"},new double[]{-0.1}),
            new Raw("Do",new String[]{"Do"},new double[]{Double.NaN}),
            new Raw("Do",new String[]{"Do"},new double[]{Double.POSITIVE_INFINITY}),
            new Raw("Do",new String[]{"Do"},new double[]{1.001}),
            new Raw("Do not",new String[]{"Do"," not"},new double[]{.5,.4}),
            new Raw("Do",new String[]{""},new double[]{0}),
            new Raw("Do\u0000",new String[]{"Do"},new double[]{0}),
            new Raw("x",new String[4097],new double[4097])
        })deny(()->execute(w,new In(pcm()),new Native(bad),()->{}));
        In badSource=new In(pcm());badSource.failClose=true;Native closeNative=new Native(exact());
        deny(()->execute(w,badSource,closeNative,()->{}));yes(badSource.closed&&closeNative.closed);
        In afterEngine=new In(pcm());Native badEngine=new Native(exact());badEngine.failClose=true;
        deny(()->execute(w,afterEngine,badEngine,()->{}));yes(afterEngine.closed&&badEngine.closed);
        In staleSource=new In(pcm());AtomicInteger opens=new AtomicInteger(),reads=new AtomicInteger();
        deny(()->ParakeetOfflineWindow.run(w,staleSource,()->{opens.incrementAndGet();return new Native(exact());},()->{if(reads.incrementAndGet()==3)throw new IOException("stale");}));
        yes(staleSource.closed&&opens.get()==0);
        AtomicBoolean canceled=new AtomicBoolean();In during=new In(pcm());Native running=new Native(exact());
        CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);running.duringDecode=()->{entered.countDown();try{if(!release.await(2,TimeUnit.SECONDS))throw new AssertionError();}catch(InterruptedException e){throw new AssertionError(e);}};
        AtomicReference<Result> late=new AtomicReference<>();AtomicReference<Throwable> error=new AtomicReference<>();
        Thread worker=new Thread(()->{try{late.set(execute(w,during,running,()->{if(canceled.get())throw new IOException("canceled");}));}catch(Throwable e){error.set(e);}});
        worker.start();yes(entered.await(2,TimeUnit.SECONDS));canceled.set(true);release.countDown();worker.join(2000);
        yes(!worker.isAlive()&&late.get()==null&&error.get() instanceof IOException&&during.closed&&running.closed&&running.accepted[0]==0f);
        AtomicBoolean afterClose=new AtomicBoolean();In closing=new In(pcm());closing.closeAction=()->afterClose.set(true);
        deny(()->execute(w,closing,new Native(exact()),()->{if(afterClose.get())throw new IOException("after close");}));yes(closing.closed);
        System.out.println("ParakeetOfflineWindowTest PASS "+checks+" no Android/native activation; exact bounded PCM/starts and late cancel");
    }
}
