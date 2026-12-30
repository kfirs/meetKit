package com.inpersonmeetkit.app;
import java.util.Arrays;
public final class LocalMediaPresentationTest{
    static void check(boolean b){if(!b)throw new AssertionError();}
    public static void main(String[] args){
        // Corners of a non-square image, transformed and normalized. EXIF 1..8.
        int[][] expected={{0,0,3,0,0,2,3,2},{3,0,0,0,3,2,0,2},{3,2,0,2,3,0,0,0},{0,2,3,2,0,0,3,0},
                {0,0,0,3,2,0,2,3},{2,0,2,3,0,0,0,3},{2,3,2,0,0,3,0,0},{0,3,0,0,2,3,2,0}};
        int[] corners={0,0,3,0,0,2,3,2};
        for(int o=1;o<=8;o++){
            float[] m=LocalMediaPresentation.orientationMatrix(o);int[] result=new int[8];int minx=0,miny=0;
            for(int i=0;i<8;i+=2){result[i]=(int)(m[0]*corners[i]+m[1]*corners[i+1]);result[i+1]=(int)(m[3]*corners[i]+m[4]*corners[i+1]);minx=Math.min(minx,result[i]);miny=Math.min(miny,result[i+1]);}
            for(int i=0;i<8;i+=2){result[i]-=minx;result[i+1]-=miny;}
            check(Arrays.equals(result,expected[o-1]));
        }
        check(LocalMediaPresentation.photoSample(4032,3024)==4);
        check(LocalMediaPresentation.photoSample(1025,600)==2);
        for(int[] dims:new int[][]{{0,10},{-1,2},{100_000,100_000}}){
            try{LocalMediaPresentation.photoSample(dims[0],dims[1]);throw new AssertionError();}catch(IllegalArgumentException good){}
        }
        LocalMediaPresentation.Playback ready=new LocalMediaPresentation.Playback(true,true,5000,62000,true,false);
        check(ready.canSeek(0)&&ready.canSeek(62000)&&!ready.canSeek(-1)&&!ready.canSeek(62001));
        check(ready.timeLabel().equals("Position 0:05 · Duration 1:02"));
        LocalMediaPresentation.Playback unknown=new LocalMediaPresentation.Playback(true,true,1000,0,true,false);
        check(!unknown.seekable&&unknown.durationMs==-1&&unknown.timeLabel().contains("Duration Unknown"));
        check(!new LocalMediaPresentation.Playback(true,false,100,50,true,false).seekable);
        check(!new LocalMediaPresentation.Playback(true,true,1,10,true,true).ready);
        check(LocalMediaPresentation.time(3_660_000).equals("1:01:00"));
        System.out.println("Local media orientation, dimensions, playback model PASS");
    }
}
