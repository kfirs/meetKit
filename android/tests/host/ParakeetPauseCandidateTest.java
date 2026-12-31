package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.Arrays;
import java.util.Random;

public final class ParakeetPauseCandidateTest {
    static int checks;static final int R=16000;
    static void ok(boolean x){checks++;if(!x)throw new AssertionError("check "+checks);}
    interface Run{void run()throws Exception;}
    static void denies(String why,Run r)throws Exception{checks++;try{r.run();throw new AssertionError("expected "+why);}catch(IOException e){if(!why.equals(e.getMessage()))throw e;}}
    static ParakeetPauseCandidate.Cut choose(float[] a)throws Exception{return ParakeetPauseCandidate.choose(a,()->{});}
    static float[] loud(){float[] a=new float[30*R];Arrays.fill(a,.1f);return a;}
    static void range(float[] a,double s,double e,float v){Arrays.fill(a,(int)(s*R),(int)(e*R),v);}
    public static void main(String[] args)throws Exception{
        float[] a=loud();ParakeetPauseCandidate.Cut fixed=choose(a);
        ok(!fixed.energyCandidate&&fixed.nextStart==25*R&&fixed.end==30*R&&fixed.overlapSamples==5*R);
        range(a,22,23,0);range(a,28,29,0);
        float[] copy=a.clone();ParakeetPauseCandidate.Cut c=choose(a);
        ok(c.energyCandidate&&c.nextStart==(int)(28.3*R)&&c.end==(int)(28.7*R)&&c.overlapSamples==6400);
        ok(c.lowRunFrames==50&&Arrays.equals(a,copy));ok(choose(a).nextStart==c.nextStart);
        // Too-short apparent pause: no unsafe narrow overlap.
        a=loud();range(a,26,26.54,0);ok(!choose(a).energyCandidate);
        // Early pause lies outside final ten seconds.
        a=loud();range(a,12,15,0);ok(!choose(a).energyCandidate);
        // A single click invalidates affected frame; neither side long enough.
        a=loud();range(a,27,27.8,0);a[(int)(27.4*R)]=1f;ok(!choose(a).energyCandidate);
        // Exact lower bound 560ms with guards accepted.
        a=loud();range(a,28,28.56,0);c=choose(a);ok(c.energyCandidate&&c.lowRunFrames==28&&c.overlapSamples==6400);
        // Background noise in a quiet gap: deterministic bounded candidate,
        // unlike requiring exact zero. This is not VAD or removal.
        a=loud();Random rng=new Random(124);
        for(int i=20*R;i<30*R;i++)a[i]=(float)(.06*Math.sin(i*.1)+.001*rng.nextGaussian());
        for(int i=27*R;i<28*R;i++)a[i]=(float)(.001*rng.nextGaussian());
        c=choose(a);ok(c.energyCandidate&&c.nextStart>=27*R&&c.end<=28*R);
        ok(c.rmsThreshold<=.025&&c.peakThreshold>=.009);
        // Nonfinite and out-of-range analyzed PCM held.
        float[] bad=loud();bad[29*R]=Float.NaN;denies("pause_cut_pcm",()->choose(bad));bad[29*R]=1.01f;denies("pause_cut_pcm",()->choose(bad));
        denies("pause_cut_input",()->choose(new float[29*R]));denies("pause_cut_input",()->choose(null));
        final int[] count={0};denies("cancelled",()->ParakeetPauseCandidate.choose(loud(),()->{if(++count[0]==20)throw new IOException("cancelled");}));
        System.out.println("energy pause candidate checks "+checks);
    }
}
