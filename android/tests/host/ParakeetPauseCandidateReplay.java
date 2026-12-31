package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;

/** Bounded synthetic file-only geometry receipt; no recording or native JVM
 * runtime. Separate Python CPU inference consumes every exact planned window. */
public final class ParakeetPauseCandidateReplay {
    public static void main(String[] args)throws Exception{
        if(args.length!=2)throw new IOException("path");
        Path p=Paths.get(args[0]),out=Paths.get(args[1]);long bytes=Files.size(p),samples=bytes/2;
        if(bytes%2!=0||samples<=0||samples>15L*60*16000)throw new IOException("size");
        float[] data=new float[ParakeetPauseCandidate.WINDOW];byte[] pcm=new byte[data.length*2];
        long start=0,lastEnd=0;int count=0;
        try(RandomAccessFile in=new RandomAccessFile(p.toFile(),"r");
            PrintWriter w=new PrintWriter(Files.newBufferedWriter(out,StandardCharsets.US_ASCII,StandardOpenOption.CREATE_NEW))){
            while(start<samples){
                long available=samples-start;
                if(++count>45||start>lastEnd)throw new IOException("coverage");
                if(available<=data.length){w.println(start+"\t"+samples+"\tfinal");lastEnd=samples;break;}
                in.seek(start*2);in.readFully(pcm);
                for(int i=0;i<data.length;i++)data[i]=(short)((pcm[2*i]&255)|((pcm[2*i+1]&255)<<8))/32768f;
                ParakeetPauseCandidate.Cut cut=ParakeetPauseCandidate.choose(data,()->{});
                long end=start+cut.end,next=start+cut.nextStart;
                if(next<=start||next>=end||end>samples||end<=lastEnd)throw new IOException("geometry");
                w.println(start+"\t"+end+"\t"+(cut.energyCandidate?"energy":"fixed")+"\t"+cut.rmsThreshold+"\t"+cut.peakThreshold+"\t"+cut.lowRunFrames);
                lastEnd=end;start=next;
            }
            if(lastEnd!=samples||w.checkError())throw new IOException("coverage");
        }finally{java.util.Arrays.fill(data,0f);java.util.Arrays.fill(pcm,(byte)0);}
    }
}
