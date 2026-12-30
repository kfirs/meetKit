package com.inpersonmeetkit.app;

import java.io.IOException;

/** Signed extractor PTS, bounded AAC encoder priming and unchanged codec deltas.
 * A packet's existence is determined by its size and selected track, never its
 * signed timestamp. Only the leading priming window may have negative PTS. */
final class CaptureLabPacketTimeline {
    private final long primingUs,maxRawPts;
    private boolean seen,nonnegative,ended;
    private long lastRaw,offsetUs,lastCodec;
    CaptureLabPacketTimeline(int rate,long declaredUs)throws IOException{
        need(rate>=8000&&rate<=48000&&declaredUs>0&&declaredUs<=3601_000_000L);
        primingUs=3072_000_000L/rate;
        maxRawPts=declaredUs+500_000L;
    }
    private static void need(boolean value)throws IOException{
        if(!value)throw new IOException("invalid_aac_packet");
    }
    boolean seen(){return seen;}
    long lastRaw(){return lastRaw;}
    long packet(long size,int capacity,int track,long pts)throws IOException{
        need(!ended&&track==0&&size>0&&size<=262144&&size<=capacity);
        need(pts>=-primingUs&&pts<=maxRawPts);
        if(seen)need(pts>lastRaw&&pts-lastRaw<=500_000L);
        else offsetUs=pts<0?-pts:0;
        // No negative re-entry, even if metadata is contradictory.
        need(!nonnegative||pts>=0);
        long mapped=pts+offsetUs;
        need(mapped>=0&&(!seen||mapped>lastCodec));
        seen=true;nonnegative|=pts>=0;lastRaw=pts;lastCodec=mapped;
        return mapped;
    }
    boolean outputTimeAllowed(long pts){return seen&&pts>=0&&pts<=maxRawPts+offsetUs;}
    long end(long size,int track,long pts)throws IOException{
        // Java extractor reports -1 on all three queries at true EOF. A
        // negative PTS on a real sample is not EOF; empty/missing samples fail.
        need(!ended&&size==-1&&track==-1&&pts==-1&&seen&&nonnegative);
        ended=true;return lastCodec;
    }
}
