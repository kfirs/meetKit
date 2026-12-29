package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.*;
import java.nio.charset.*;
import java.security.MessageDigest;
import java.util.Locale;

/** Isolated lab, exact synthetic Hebrew WAV only. No actual product runtime flag. */
final class FileHebrewProbe {
    static final String TENANT="f10e0000-0000-4000-8000-000000000001";
    static final String FIXTURE_SHA="b92abc43cd82afbb9bb8a876690cfcfc0c1ddd1e3123ac3cf6b7876d1715a838";
    static final int FIXTURE_BYTES=509624,FRAMES=254790,RATE=16000,CHUNK=4096;
    interface Gate {boolean allowed();}
    interface Lease extends AutoCloseable {File exactFile(String name)throws Exception;void close()throws Exception;}
    interface Pack {boolean isPinned();Lease acquire(Gate gate)throws Exception;}
    interface Engine extends AutoCloseable {void accept(float[] pcm)throws Exception;String finish()throws Exception;void close()throws Exception;}
    interface Factory {Engine open(Lease lease,Gate gate)throws Exception;}
    static final class Result {
        final String scope,transcript; final int frames;final boolean productRuntimeAvailable=false;
        Result(boolean host,String text){scope=host?"HOST_MOCK_ONLY":"SYNTHETIC_FILE_PROBE_ONLY";transcript=host?null:text;frames=FRAMES;}
    }
    static void need(boolean value,String code)throws IOException{if(!value)throw new IOException(code);}
    static void check(Gate gate)throws IOException{need(gate!=null&&gate.allowed()&&!Thread.currentThread().isInterrupted(),"lab_owner_visibility_or_cancel");}
    static String text(String value)throws Exception{
        need(value!=null&&!value.isEmpty()&&value.length()<=4096&&value.indexOf(0)<0&&value.indexOf(0xfffd)<0,"invalid_lab_text");
        StandardCharsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).encode(CharBuffer.wrap(value));return value;
    }
    static Result runPinned(Pack pack,String language,boolean explicit,InputStream fixture,Gate gate,Factory factory)throws Exception{return run(pack,language,explicit,fixture,gate,factory,false);}
    static Result runHostFixture(Pack pack,String language,boolean explicit,InputStream fixture,Gate gate,Factory factory)throws Exception{return run(pack,language,explicit,fixture,gate,factory,true);}
    private static Result run(Pack pack,String language,boolean explicit,InputStream fixture,Gate gate,Factory factory,boolean host)throws Exception{
        byte[] wav;
        try(InputStream in=fixture){need(explicit&&"he".equals(language),"explicit_hebrew_fixture_required");need(pack!=null&&pack.isPinned()!=host&&factory!=null,"lab_pack_scope_mismatch");check(gate);wav=readFixture(in,gate);}
        ByteBuffer pcm=pcm(wav);String transcript;
        // Verified exact private-model lease wraps both load and native close.
        try(Lease lease=pack.acquire(gate)){
            need(lease!=null,"file_lease_unavailable");check(gate);try(Engine engine=factory.open(lease,gate)){
                need(engine!=null,"file_runtime_unavailable");check(gate);
                while(pcm.hasRemaining()){check(gate);float[] chunk=new float[Math.min(CHUNK,pcm.remaining()/2)];for(int i=0;i<chunk.length;i++)chunk[i]=pcm.getShort()/32768f;engine.accept(chunk);check(gate);}
                transcript=text(engine.finish());check(gate);
            }
            check(gate);
        }catch(LinkageError unavailable){throw new IOException("pinned_file_runtime_unavailable");}
        check(gate);return new Result(host,transcript);
    }
    private static byte[] readFixture(InputStream in,Gate gate)throws Exception{
        need(in!=null,"synthetic_fixture_missing");byte[] wav=new byte[FIXTURE_BYTES];int off=0;
        while(off<wav.length){check(gate);int n=in.read(wav,off,Math.min(65536,wav.length-off));need(n>0,"synthetic_fixture_size");off+=n;}
        need(in.read()==-1,"synthetic_fixture_size");check(gate);StringBuilder digest=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(wav))digest.append(String.format(Locale.ROOT,"%02x",b&255));need(FIXTURE_SHA.equals(digest.toString()),"synthetic_fixture_hash");return wav;
    }
    private static String tag(byte[] bytes,int i){return new String(bytes,i,4,StandardCharsets.US_ASCII);}
    private static ByteBuffer pcm(byte[] wav)throws Exception{
        ByteBuffer b=ByteBuffer.wrap(wav).order(ByteOrder.LITTLE_ENDIAN);need(wav.length==FIXTURE_BYTES&&"RIFF".equals(tag(wav,0))&&"WAVE".equals(tag(wav,8))&&Integer.toUnsignedLong(b.getInt(4))==wav.length-8L,"wav_header");boolean format=false;ByteBuffer result=null;
        for(int i=12;i+8<=wav.length;){String kind=tag(wav,i);long n=Integer.toUnsignedLong(b.getInt(i+4));int start=i+8;need(n<=wav.length-start,"wav_chunk");int end=start+(int)n;need(end+(n&1)<=wav.length,"wav_padding");
            if("fmt ".equals(kind)){need(!format&&n>=16&&b.getShort(start)==1&&b.getShort(start+2)==1&&b.getInt(start+4)==RATE&&b.getInt(start+8)==RATE*2&&b.getShort(start+12)==2&&b.getShort(start+14)==16,"wav_format");format=true;}
            else if("data".equals(kind)){need(format&&result==null&&n==FRAMES*2L,"wav_frames");result=ByteBuffer.wrap(wav,start,(int)n).slice().order(ByteOrder.LITTLE_ENDIAN);}
            i=end+(int)(n&1);
        }
        need(result!=null,"wav_data");return result;
    }
}
