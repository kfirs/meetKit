package com.inpersonmeetkit.app;
/** Pure bounded decision from measured inset-safe viewport, current content and geometry. */
final class AdaptiveCaptureLayout {
    private AdaptiveCaptureLayout(){}
    static int ringSize(int base,int large,int badge,int gap,int safety,int width,int viewport,int measured,int currentBottom,boolean allowed){
        if(!allowed||base<=0||large<=base||badge<=0||gap<0||safety<0||width<=0||viewport<=0||currentBottom<=0||(measured!=base&&measured!=large))return base;
        long neededWidth=(long)large+2L*(badge+gap);
        // Normalize to base geometry; expansion does not feed back into an expanding loop.
        long baseBottom=(long)currentBottom-(measured-base);
        return width>=neededWidth&&baseBottom>=base&&baseBottom+(large-base)+safety<=viewport?large:base;
    }
}
