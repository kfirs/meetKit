package com.inpersonmeetkit.app;
import java.nio.*;import java.io.*;import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.SelectedFinishedAacLab.*;
/** Pure PCM conversion only. No MediaCodec/actual AAC runtime invoked. */
public class SelectedAacConverterTest {
 static int checks=0;interface Call{void run()throws Exception;}static void verify(boolean b){if(!b)throw new AssertionError();checks++;}static void reject(Call c)throws Exception{try{c.run();throw new AssertionError();}catch(IOException expected){checks++;}}
 static ByteBuffer pcm(int frames,int channels,short value){ByteBuffer b=ByteBuffer.allocate(frames*channels*2).order(ByteOrder.LITTLE_ENDIAN);for(int i=0;i<frames*channels;i++)b.putShort(value);b.flip();return b;}
 public static void main(String[] args)throws Exception{
  for(int rate:new int[]{8000,16000,44100,48000,96000})for(int channels:new int[]{1,2}){
   AtomicBoolean current=new AtomicBoolean(true);long[] n={0};AndroidSelectedAacDecoder.Converter c=new AndroidSelectedAacDecoder.Converter(rate,channels,null,s->current.get(),(off,data)->{verify(off==n[0]&&data.length<=CHUNK);for(float v:data)if(Math.abs(v-.5f)>1e-6)throw new AssertionError();n[0]+=data.length;});
   int first=rate/3,second=rate-first;c.accept(pcm(first,channels,(short)16384),first*channels*2,0);c.accept(pcm(second,channels,(short)16384),second*channels*2,first*1000000L/rate);verify(c.finish()==RATE&&n[0]==RATE);
  }
  AndroidSelectedAacDecoder.Converter wrong=new AndroidSelectedAacDecoder.Converter(16000,1,null,s->true,(o,a)->{});wrong.accept(pcm(160,1,(short)0),320,0);reject(()->wrong.accept(pcm(160,1,(short)0),320,20000));
  AtomicBoolean gate=new AtomicBoolean(true);AndroidSelectedAacDecoder.Converter stale=new AndroidSelectedAacDecoder.Converter(16000,1,null,s->gate.get(),(o,a)->{});gate.set(false);reject(()->stale.accept(pcm(160,1,(short)0),320,0));
  reject(()->new AndroidSelectedAacDecoder.Converter(96001,1,null,s->true,(o,a)->{}));reject(()->new AndroidSelectedAacDecoder.Converter(16000,3,null,s->true,(o,a)->{}));
  System.out.println("PURE_PCM_ONLY checks="+checks);
 }
}
