package com.inpersonmeetkit.app;

import java.util.Locale;

/** Display-only local media facts. No source mutation or inferred duration. */
final class LocalMediaPresentation {
    private LocalMediaPresentation(){}
    /** EXIF orientation's orthogonal linear transform, row-major 3x3.
     * Bitmap.createBitmap normalizes transformed bounds to the output origin. */
    static float[] orientationMatrix(int orientation){
        switch(orientation){
            case 2:return new float[]{-1,0,0,0,1,0,0,0,1};
            case 3:return new float[]{-1,0,0,0,-1,0,0,0,1};
            case 4:return new float[]{1,0,0,0,-1,0,0,0,1};
            case 5:return new float[]{0,1,0,1,0,0,0,0,1};
            case 6:return new float[]{0,-1,0,1,0,0,0,0,1};
            case 7:return new float[]{0,-1,0,-1,0,0,0,0,1};
            case 8:return new float[]{0,1,0,-1,0,0,0,0,1};
            default:return new float[]{1,0,0,0,1,0,0,0,1};
        }
    }
    static int photoSample(int width,int height){
        if(width<=0||height<=0||(long)width*height>100_000_000L)throw new IllegalArgumentException("Invalid photo dimensions");
        int sample=1;while((Math.max(width,height)+(long)sample-1)/sample>1024)sample*=2;
        return sample;
    }
    static String time(int ms){
        if(ms<0)return "Unknown";
        int seconds=ms/1000,hours=seconds/3600,minutes=(seconds/60)%60;
        return hours==0?String.format(Locale.ROOT,"%d:%02d",minutes,seconds%60):
                String.format(Locale.ROOT,"%d:%02d:%02d",hours,minutes,seconds%60);
    }
    static final class Playback{
        final boolean ready,playing,seekable,failed;
        final int positionMs,durationMs;
        Playback(boolean ready,boolean playing,int positionMs,int durationMs,boolean seekable,boolean failed){
            this.failed=failed;this.ready=ready&&!failed;this.playing=this.ready&&playing;
            this.durationMs=this.ready&&durationMs>0?durationMs:-1;
            this.positionMs=this.ready&&positionMs>=0&&(this.durationMs<0||positionMs<=this.durationMs)?positionMs:-1;
            this.seekable=this.ready&&seekable&&this.durationMs>0&&this.positionMs>=0;
        }
        String timeLabel(){return "Position "+time(positionMs)+" · Duration "+time(durationMs);}
        boolean canSeek(int ms){return seekable&&ms>=0&&ms<=durationMs;}
    }
}
