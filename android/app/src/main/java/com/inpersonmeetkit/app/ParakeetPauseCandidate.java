package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.Arrays;

/** Inert bounded energy-only cut proposal, not VAD or a silence proof.
 * Samples are never removed. A future caller must retain all read-ahead PCM,
 * preserve exact original digest/coverage, and use overlap reconciliation. */
final class ParakeetPauseCandidate {
    static final String VERSION="parakeet-energy-cut-v1";
    static final int RATE=16000,WINDOW=30*RATE,FRAME=320,SEARCH=10*RATE;
    static final int OVERLAP_FRAMES=20,GUARD_FRAMES=4,MIN_FRAMES=OVERLAP_FRAMES+2*GUARD_FRAMES;
    static final int FIXED_OVERLAP=5*RATE;
    static final class Cut {
        final int nextStart,end,overlapSamples;final boolean energyCandidate;
        final double rmsThreshold,peakThreshold;final int lowRunFrames;
        private Cut(int s,int e,boolean detected,double rms,double peak,int run){
            nextStart=s;end=e;overlapSamples=e-s;energyCandidate=detected;rmsThreshold=rms;peakThreshold=peak;lowRunFrames=run;
        }
    }
    private static void need(boolean b,String reason)throws IOException{if(!b)throw new IOException(reason);}
    /** Offset proposal within exact full 30s buffer. Analyze only last 10s in
     * 20ms frames, latest contiguous low-energy run >=560ms, centered 400ms
     * overlap with >=80ms guard each side. No confidence or speech claim.
     * Validate analyzed PCM; source must have validated all original samples. */
    static Cut choose(float[] exactThirtySeconds,ParakeetOfflineWindow.Fence fence)throws Exception{
        need(exactThirtySeconds!=null&&exactThirtySeconds.length==WINDOW&&fence!=null,"pause_cut_input");
        int n=SEARCH/FRAME,offset=WINDOW-SEARCH;double[] rms=new double[n],peaks=new double[n];
        for(int i=0;i<n;i++){
            fence.check();double sum=0,peak=0;
            for(int j=0;j<FRAME;j++){float v=exactThirtySeconds[offset+i*FRAME+j];
                need(Float.isFinite(v)&&v>=-1f&&v<=1f,"pause_cut_pcm");double d=v;sum+=d*d;peak=Math.max(peak,Math.abs(d));}
            rms[i]=StrictMath.sqrt(sum/FRAME);peaks[i]=peak;
        }
        double[] sorted=rms.clone();Arrays.sort(sorted);
        double low=sorted[(n-1)*20/100],high=sorted[(n-1)*75/100];
        // Bounded threshold: lower-tail local energy, speech-relative cap,
        // absolute cap. Quiet speech may still be selected: no samples lost.
        double threshold=Math.min(.025,Math.min(Math.max(.0015,low*1.8),Math.max(.0015,high*.4)));
        double peakThreshold=Math.max(.009,threshold*5);
        int bestStart=-1,bestEnd=-1;
        for(int i=0;i<n;){
            fence.check();
            if(rms[i]>threshold||peaks[i]>peakThreshold){i++;continue;}
            int j=i+1;while(j<n&&rms[j]<=threshold&&peaks[j]<=peakThreshold)j++;
            if(j-i>=MIN_FRAMES){bestStart=i;bestEnd=j;}i=j;
        }
        fence.check();
        if(bestStart<0)return new Cut(WINDOW-FIXED_OVERLAP,WINDOW,false,threshold,peakThreshold,0);
        int center=(bestStart+bestEnd)/2;
        int startFrame=center-OVERLAP_FRAMES/2,endFrame=startFrame+OVERLAP_FRAMES;
        need(startFrame-bestStart>=GUARD_FRAMES&&bestEnd-endFrame>=GUARD_FRAMES,"pause_cut_geometry");
        int s=offset+startFrame*FRAME,e=offset+endFrame*FRAME;
        need(s>=WINDOW-SEARCH&&s<e&&e<=WINDOW&&s>0,"pause_cut_geometry");
        return new Cut(s,e,true,threshold,peakThreshold,bestEnd-bestStart);
    }
}
