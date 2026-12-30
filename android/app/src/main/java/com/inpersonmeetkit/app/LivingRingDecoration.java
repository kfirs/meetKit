package com.inpersonmeetkit.app;
/** Deterministic decorative geometry; independent of samples, audio level, elapsed or meeting evidence. */
final class LivingRingDecoration {
    private static final float[] OUTER=new float[64];
    static {
        for(int i=0;i<OUTER.length;i++){
            double a=2*Math.PI*i/OUTER.length;
            // Fixed, asymmetric lobes create a sculpted ring, not a sample waveform.
            OUTER[i]=(float)(.385+.024*Math.sin(3*a+.4)+.018*Math.sin(5*a+1.6)+.009*Math.cos(8*a+.2));
        }
    }
    private LivingRingDecoration(){}
    static float outerFraction(int index,float decorativePulse){
        if(index<0||index>=OUTER.length)throw new IllegalArgumentException("ray index");
        float pulse=Float.isFinite(decorativePulse)?Math.max(0,Math.min(1,decorativePulse)):0;
        return Math.max(.325f,Math.min(.452f,OUTER[index]+.013f*pulse));
    }
}
