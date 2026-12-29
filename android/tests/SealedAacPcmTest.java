package com.inpersonmeetkit.app;
import org.json.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import static com.inpersonmeetkit.app.SealedAacPcm.*;
final class SealedAacPcmTest {
 static int checks;
 static void check(boolean x){checks++;if(!x)throw new AssertionError("check "+checks);}
 interface Work{void run()throws Exception;}
 static void denied(Work work)throws Exception{try{work.run();throw new AssertionError("accepted invalid input");}catch(IOException|IllegalArgumentException|JSONException e){checks++;}}
 static String u(long n){return String.format("00000000-0000-0000-0000-%012d",n);}
 static String hash(byte[] b)throws Exception{StringBuilder out=new StringBuilder();for(byte x:MessageDigest.getInstance("SHA-256").digest(b))out.append(String.format("%02x",x&255));return out.toString();}
 static JSONObject seg(long n,int ms,long active,long clock,int size,String sha)throws Exception{return new JSONObject().put("segment_id",u(n)).put("media_id",u(n+1)).put("epoch",u(90)).put("mime","audio/mp4").put("validated",true).put("size_bytes",size).put("sha256",sha).put("duration_ms",ms).put("active_start_ms",active).put("start_ms",clock).put("end_ms",clock+ms);}
 static JSONObject manifest(JSONObject...s)throws Exception{JSONArray a=new JSONArray();long end=0;for(JSONObject x:s){a.put(x);end+=x.getLong("duration_ms");}return new JSONObject().put("schema_version",2).put("capture_status","SEALED_LOCAL").put("tenant_id",u(1)).put("meeting_id",u(2)).put("capture_source_id",u(3)).put("sealed_revision",10).put("active_duration_ms",end).put("segments",a);}
 static Segment bind(JSONObject m,long n)throws Exception{return SealedAacPcm.bind(m,u(1),u(2),u(3),10,NativeTimeline.digest(m),u(n),u(n+1));}
 static class Mem implements Sink{
   long frames,expectedStart;int chunks,maxChunk,began,committed,aborted;float min=1,max=-1;Receipt result;
   Mem(long offset){expectedStart=offset;}
   public void begin(Segment s){began++;}
   public void write(long offset,long active,float[] audio){if(offset!=frames||active!=expectedStart+offset||audio.length>CHUNK_FRAMES)throw new AssertionError("wrong offset/bound");for(float v:audio){min=Math.min(min,v);max=Math.max(max,v);}frames+=audio.length;chunks++;maxChunk=Math.max(audio.length,maxChunk);}
   public void commit(Receipt r){result=r;committed++;}
   public void abort(){aborted++;}
 }
 static ByteBuffer pcm(int frames,int channels,short value,short second){ByteBuffer b=ByteBuffer.allocate(frames*channels*2).order(ByteOrder.LITTLE_ENDIAN);for(int i=0;i<frames;i++){b.putShort(value);if(channels==2)b.putShort(second);}return (ByteBuffer)b.flip();}
 static void send(Converter c,int rate,int channels,int frames,long offset,short mono,short other)throws Exception{ByteBuffer b=pcm(frames,channels,mono,other);c.accept(b,b.remaining(),5000+offset*1000000L/rate);}
 public static void main(String[] args)throws Exception{
   // Synthetic ISO-BMFF header for file identity test only; never asserted actual AAC.
   byte[] f=new byte[24];f[3]=24;f[4]='f';f[5]='t';f[6]='y';f[7]='p';String sha=hash(f);
   JSONObject a=seg(10,1000,0,10000,f.length,sha),b=seg(20,3000,1000,30000,f.length,sha);JSONObject m=manifest(a,b);
   Segment s=bind(m,20);check(s.activeStartFrame()==16000&&s.clockStartMs==30000&&s.durationMs==3000&&s.fileName().equals(u(21)+".m4a"));
   denied(()->SealedAacPcm.bind(m,u(1),u(2),u(3),10,sha,u(20),u(21)));
   denied(()->SealedAacPcm.bind(m,u(1),u(99),u(3),10,NativeTimeline.digest(m),u(20),u(21)));
   denied(()->bind(m,11));
   JSONObject gap=manifest(a,new JSONObject(b.toString()).put("active_start_ms",1001));denied(()->bind(gap,20));
   JSONObject open=manifest(a,b).put("capture_status","OPEN_MEDIA");denied(()->bind(open,20));
   JSONObject duplicate=manifest(a,new JSONObject(b.toString()).put("media_id",u(11)));denied(()->bind(duplicate,20));
   // 44.1 kHz stereo constant samples, split arbitrarily across decoder buffers.
   Mem sink=new Mem(16000);Converter c=new Converter(s,44100,2,sink,()->false);long frames=132300;int sent=0;
   while(sent<frames){int n=(int)Math.min(931,frames-sent);send(c,44100,2,n,sent,(short)16384,(short)0);sent+=n;}
   Receipt r=c.finish();check(r.inputFrames==132300&&r.outputFrames==48000&&sink.frames==48000&&sink.chunks==3&&sink.maxChunk==CHUNK_FRAMES);
   check(Math.abs(sink.min-.25f)<1e-6&&Math.abs(sink.max-.25f)<1e-6&&r.initialPtsUs==5000&&r.activeStartFrame()==16000);
   // 48k downsample and 8k upsample; constant amplitude preserved.
   Segment one=bind(m,10);for(int rate:new int[]{48000,16000,8000}){
     Mem out=new Mem(0);Converter q=new Converter(one,rate,1,out,()->false);send(q,rate,1,rate,0,(short)-16384,(short)0);
     check(q.finish().outputFrames==16000&&Math.abs(out.min+.5f)<1e-6&&out.max==out.min);
   }
   denied(()->new Converter(one,44100,3,new Mem(0),()->false));denied(()->new Converter(one,4000,1,new Mem(0),()->false));
   Converter wrong=new Converter(one,16000,1,new Mem(0),()->false);send(wrong,16000,1,100,0,(short)0,(short)0);
   ByteBuffer data=pcm(100,1,(short)0,(short)0);denied(()->wrong.accept(data,data.remaining(),100000));
   denied(()->wrong.finish()); // incomplete duration must not qualify
   Converter tooLong=new Converter(one,16000,1,new Mem(0),()->false);denied(()->send(tooLong,16000,1,17000,0,(short)0,(short)0));
   Converter odd=new Converter(one,16000,1,new Mem(0),()->false);denied(()->odd.accept(ByteBuffer.allocate(3),3,0));denied(()->odd.accept(ByteBuffer.allocate(MAX_PCM_BYTES+2),MAX_PCM_BYTES+2,0));
   Converter cancel=new Converter(one,16000,1,new Mem(0),()->true);denied(()->send(cancel,16000,1,100,0,(short)0,(short)0));
   Path dir=Files.createTempDirectory("sealed-pcm-test-");try{
      File file=dir.resolve(s.fileName()).toFile();Files.write(file.toPath(),f);check(verifiedPath(dir.toFile(),s).equals(file));
      FileInputStream[] opened={null};Mem ok=new Mem(16000);
      Receipt committed=runVerified(dir.toFile(),s,()->false,ok,(in,id,flag,out)->{opened[0]=in;Converter convert=new Converter(id,16000,1,out,flag);send(convert,16000,1,48000,0,(short)0,(short)0);return convert.finish();});
      check(committed.outputFrames==48000&&ok.began==1&&ok.committed==1&&ok.aborted==0&&!opened[0].getChannel().isOpen());
      Mem fail=new Mem(16000);denied(()->runVerified(dir.toFile(),s,()->false,fail,(in,id,flag,out)->{opened[0]=in;throw new IOException("decode_failed");}));
      check(fail.began==1&&fail.aborted==1&&fail.committed==0&&!opened[0].getChannel().isOpen());
      Mem changed=new Mem(16000);denied(()->runVerified(dir.toFile(),s,()->false,changed,(in,id,flag,out)->{Converter convert=new Converter(id,16000,1,out,flag);send(convert,16000,1,48000,0,(short)0,(short)0);Receipt rr=convert.finish();Files.write(file.toPath(),new byte[f.length]);return rr;}));
      check(changed.began==1&&changed.aborted==1&&changed.committed==0);
      Files.write(file.toPath(),f);Mem canceled=new Mem(16000);boolean[] stop={false};
      denied(()->runVerified(dir.toFile(),s,()->stop[0],canceled,(in,id,flag,out)->{Converter convert=new Converter(id,16000,1,out,flag);send(convert,16000,1,48000,0,(short)0,(short)0);Receipt rr=convert.finish();stop[0]=true;return rr;}));
      check(canceled.began==1&&canceled.aborted==1&&canceled.committed==0);
      Mem unverified=new Mem(16000);Files.write(file.toPath(),new byte[f.length]);
      denied(()->runVerified(dir.toFile(),s,()->false,unverified,(in,id,flag,out)->{throw new AssertionError("decode before verification");}));check(unverified.began==0&&unverified.aborted==0);
      Files.write(file.toPath(),f);
      try(FileInputStream in=new FileInputStream(file)){verifyBytes(in,s,()->false,true);check(in.getChannel().position()==0);Files.write(file.toPath(),new byte[f.length]);denied(()->verifyBytes(in,s,()->false,true));}
      Files.write(file.toPath(),f);try(FileInputStream in=new FileInputStream(file)){denied(()->verifyBytes(in,s,()->true,true));}
      byte[] badHeader=new byte[f.length];Segment bad=bind(manifest(a,seg(20,3000,1000,30000,badHeader.length,hash(badHeader))),20);Files.write(file.toPath(),badHeader);try(FileInputStream in=new FileInputStream(file)){denied(()->verifyBytes(in,bad,()->false,true));}
      Files.delete(file.toPath());Path outside=dir.resolve("other.bin");Files.write(outside,f);Files.createSymbolicLink(file.toPath(),outside);denied(()->verifiedPath(dir.toFile(),s));
   }finally{try(java.util.stream.Stream<Path> paths=Files.walk(dir)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(IOException ignored){}});}}
   System.out.println("SealedAacPcm: "+checks+" checks passed; synthetic PCM/file contract only, no Android MediaCodec execution.");
 }
}
