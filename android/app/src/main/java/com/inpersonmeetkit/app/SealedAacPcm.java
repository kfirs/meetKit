package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.nio.*;
import java.security.MessageDigest;
import java.util.*;

/** Disabled, post-seal contract. Pure Java core; no capture, upload or Android state mutation. */
final class SealedAacPcm {
    static final int OUTPUT_RATE=16000,CHUNK_FRAMES=20480,MAX_PCM_BYTES=512*1024;
    static final long MAX_MEDIA_BYTES=1024L*1024*1024,MAX_DURATION_MS=86400000;
    interface Cancellation {boolean canceled();}
    interface Sink {
        // Stage privately; no valid transcript/receipt may escape before commit.
        // write() is synchronous and bounded; no unbounded queue or WAV.
        void begin(Segment segment)throws Exception;
        void write(long segmentFrame,long activeFrame,float[] mono)throws Exception;
        void commit(Receipt receipt)throws Exception;
        void abort()throws Exception;
    }
    static void check(Cancellation c)throws InterruptedIOException{if(c.canceled()||Thread.currentThread().isInterrupted())throw new InterruptedIOException("decode_canceled");}
    static void require(boolean ok,String reason)throws IOException{if(!ok)throw new IOException(reason);}
    private static String uid(String id)throws IOException{
        try{require(UUID.fromString(id).toString().equals(id)&&!id.equals("00000000-0000-0000-0000-000000000000"),"invalid_uuid");return id;}
        catch(IllegalArgumentException|NullPointerException e){throw new IOException("invalid_uuid");}
    }
    private static long integer(JSONObject obj,String key,long min,long max)throws Exception{
        Object val=obj.get(key);require(val instanceof Long||val instanceof Integer,"invalid_integer");long n=((Number)val).longValue();require(n>=min&&n<=max,"invalid_integer");return n;
    }
    private static String checksum(String sha)throws IOException{require(sha.matches("[a-f0-9]{64}"),"invalid_digest");return sha;}
    static final class Segment {
        final String meeting,tenant,source,segment,media,epoch,digest,sha;
        final long revision,size,durationMs,activeStartMs,clockStartMs,clockEndMs;
        private Segment(String meeting,String tenant,String source,long revision,String digest,JSONObject s)throws Exception{
            this.meeting=meeting;this.tenant=tenant;this.source=source;this.revision=revision;this.digest=digest;
            segment=uid(s.getString("segment_id"));media=uid(s.getString("media_id"));epoch=uid(s.getString("epoch"));
            require(Boolean.TRUE.equals(s.get("validated"))&&"audio/mp4".equals(s.getString("mime")),"unvalidated_or_unsupported_media");
            sha=checksum(s.getString("sha256"));size=integer(s,"size_bytes",1,MAX_MEDIA_BYTES);durationMs=integer(s,"duration_ms",1,MAX_DURATION_MS);
            activeStartMs=integer(s,"active_start_ms",0,9007199254740991L/OUTPUT_RATE);clockStartMs=integer(s,"start_ms",0,9007199254740991L);clockEndMs=integer(s,"end_ms",clockStartMs,9007199254740991L);
            require(clockEndMs-clockStartMs>=durationMs,"invalid_segment_timing");
        }
        long activeStartFrame(){return activeStartMs*16;}
        String fileName(){return media+".m4a";}
    }
    /** Digest+scope supplied by the authorized sealed-journal caller, never by untrusted agent text. */
    static Segment bind(JSONObject manifest,String expectedTenant,String expectedMeeting,String expectedSource,long revision,String expectedDigest,String segmentId,String mediaId)throws Exception{
        require(manifest!=null&&expectedDigest!=null,"sealed_digest_mismatch");
        manifest=new JSONObject(manifest.toString()); // bind a detached immutable observation
        require(NativeTimeline.digest(manifest).equals(checksum(expectedDigest)),"sealed_digest_mismatch");
        require(integer(manifest,"schema_version",2,2)==2&&"SEALED_LOCAL".equals(manifest.getString("capture_status"))&&integer(manifest,"sealed_revision",1,10000)==revision,"not_exact_seal");
        require(uid(expectedTenant).equals(manifest.getString("tenant_id"))&&uid(expectedMeeting).equals(manifest.getString("meeting_id"))&&uid(expectedSource).equals(manifest.getString("capture_source_id")),"seal_scope_mismatch");
        uid(segmentId);uid(mediaId);JSONArray all=manifest.getJSONArray("segments");require(all.length()>0&&all.length()<=10000,"invalid_segments");
        Set<String> ids=new HashSet<>();long offset=0;Segment match=null;
        for(int i=0;i<all.length();i++){
            Segment s=new Segment(expectedMeeting,expectedTenant,expectedSource,revision,expectedDigest,all.getJSONObject(i));
            require(ids.add(s.segment)&&ids.add(s.media),"duplicate_media");
            require(s.activeStartMs==offset,"noncontiguous_active_time");offset=Math.addExact(offset,s.durationMs);
            if(s.segment.equals(segmentId)&&s.media.equals(mediaId))match=s;
        }
        require(offset==integer(manifest,"active_duration_ms",1,9007199254740991L/OUTPUT_RATE)&&match!=null,"segment_not_in_exact_seal");return match;
    }
    static final class Receipt {
        final Segment segment;final long inputFrames,outputFrames,initialPtsUs;final int inputRate,channels;
        Receipt(Segment s,long in,long out,long pts,int rate,int channels){segment=s;inputFrames=in;outputFrames=out;initialPtsUs=pts;inputRate=rate;this.channels=channels;}
        // Offsets correspond to active decoded samples only; capture epoch and
        // clock interval are separate descriptors, not inferred replay times.
        long activeStartFrame(){return segment.activeStartFrame();}
    }
    static final class Converter {
        private final Segment segment;private final Sink sink;private final Cancellation cancel;
        private final int rate,channels;private final float[] chunk=new float[CHUNK_FRAMES];
        private int used,fill;private double weighted;private long inFrames,outFrames,firstPts=-1,lastPts=-1;
        Converter(Segment s,int rate,int channels,Sink sink,Cancellation cancel)throws Exception{
            require(rate>=8000&&rate<=96000&&(channels==1||channels==2),"unsupported_pcm_format");segment=s;this.rate=rate;this.channels=channels;this.sink=sink;this.cancel=cancel;
        }
        void accept(ByteBuffer raw,int bytes,long pts)throws Exception{
            check(cancel);require(bytes>0&&bytes<=MAX_PCM_BYTES&&bytes<=raw.remaining()&&bytes%(channels*2)==0&&pts>=0&&pts<=9007199254740991L,"invalid_pcm_buffer");
            if(firstPts<0)firstPts=pts;
            long expected=firstPts+inFrames*1000000L/rate;
            require(pts>=lastPts&&Math.abs(pts-expected)<=2000,"noncontinuous_pcm_pts");lastPts=pts;
            ByteBuffer pcm=raw.slice().order(ByteOrder.LITTLE_ENDIAN);pcm.limit(bytes);
            int frames=bytes/(channels*2);
            require(inFrames+frames<=((segment.durationMs+1)*rate+999)/1000,"pcm_exceeds_sealed_duration");
            for(int i=0;i<frames;i++){
                if((i&1023)==0)check(cancel);
                int sum=pcm.getShort();if(channels==2)sum+=pcm.getShort();
                double sample=sum/(32768.0*channels);int units=OUTPUT_RATE;
                // Fractional area conversion. One input sample occupies
                // OUTPUT_RATE units, one output sample occupies rate units.
                // State crosses codec buffer boundaries; no full segment buffer.
                while(units>0){int take=Math.min(units,rate-fill);weighted+=sample*take;fill+=take;units-=take;
                    if(fill==rate){chunk[used++]=(float)(weighted/rate);weighted=0;fill=0;outFrames++;if(used==chunk.length)flush();}
                }
                inFrames++;
            }
        }
        private void flush()throws Exception{
            if(used==0)return;check(cancel);long offset=outFrames-used;
            sink.write(offset,segment.activeStartFrame()+offset,Arrays.copyOf(chunk,used));used=0;
        }
        Receipt finish()throws Exception{
            check(cancel);require(inFrames>0&&firstPts>=0,"empty_pcm");
            require(Math.abs(inFrames*1000L-segment.durationMs*rate)<=rate,"decoded_duration_mismatch");
            require(outFrames==inFrames*OUTPUT_RATE/rate&&outFrames==segment.durationMs*16,"resampled_duration_mismatch");
            flush();return new Receipt(segment,inFrames,outFrames,firstPts,rate,channels);
        }
    }
    interface Decoder {Receipt decode(FileInputStream verified,Segment segment,Cancellation cancel,Sink sink)throws Exception;}
    static Receipt runVerified(File privateMediaDirectory,Segment segment,Cancellation cancel,Sink sink,Decoder decoder)throws Exception{
        File exact=verifiedPath(privateMediaDirectory,segment);
        boolean attempted=false,committed=false;Throwable failure=null;
        try(FileInputStream in=new FileInputStream(exact)){
            verifyBytes(in,segment,cancel,true);
            attempted=true;sink.begin(segment);
            Receipt result=decoder.decode(in,segment,cancel,sink);
            require(result!=null&&result.segment==segment&&result.inputFrames>0&&result.outputFrames==segment.durationMs*16,"invalid_decoder_receipt");
            verifyBytes(in,segment,cancel,true);check(cancel);
            sink.commit(result);committed=true;return result;
        }catch(Exception|Error e){failure=e;throw e;}
        finally{if(attempted&&!committed)try{sink.abort();}catch(Exception e){if(failure!=null)failure.addSuppressed(e);else throw e;}}
    }
    static File verifiedPath(File privateDir,Segment s)throws IOException{
        require(privateDir.isDirectory()&&privateDir.getCanonicalFile().equals(privateDir.getAbsoluteFile()),"noncanonical_media_directory");
        File p=new File(privateDir,s.fileName());require(p.isFile()&&p.getCanonicalFile().equals(p.getAbsoluteFile())&&p.length()==s.size,"media_file_identity_mismatch");return p;
    }
    static void verifyBytes(FileInputStream in,Segment s,Cancellation cancel,boolean container)throws Exception{
        check(cancel);require(in.getChannel().size()==s.size,"media_size_mismatch");in.getChannel().position(0);
        MessageDigest digest=MessageDigest.getInstance("SHA-256");byte[] bytes=new byte[65536];long total=0;int n;
        if(container){byte[] head=new byte[12];int off=0;while(off<head.length){n=in.read(head,off,head.length-off);require(n>0,"invalid_mp4_header");off+=n;}
            long box=((long)(head[0]&255)<<24)|((long)(head[1]&255)<<16)|((long)(head[2]&255)<<8)|(head[3]&255);
            require(box>=16&&box<=s.size&&head[4]=='f'&&head[5]=='t'&&head[6]=='y'&&head[7]=='p',"invalid_mp4_header");digest.update(head);total=12;
        }
        while((n=in.read(bytes))!=-1){check(cancel);total+=n;require(total<=s.size,"media_size_mismatch");digest.update(bytes,0,n);}
        StringBuilder hex=new StringBuilder();for(byte b:digest.digest())hex.append(String.format(Locale.ROOT,"%02x",b&255));
        require(total==s.size&&in.getChannel().size()==s.size&&hex.toString().equals(s.sha),"media_digest_mismatch");in.getChannel().position(0);
    }
}
