package com.inpersonmeetkit.app;
import android.media.*;
import java.io.FileInputStream;
import java.nio.*;
import java.util.Arrays;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
/** Unregistered legacy-shaped typed decoder, derived from proven synthetic lab. No invented canonical or legacy wall duration. */
final class LegacyAndroidAacDecoderSpike implements Decoder {
    private boolean released=true;
    public boolean released(){return released;}
    private static final long POLL_US=10000,MAX_IDLE_NANOS=5_000_000_000L,MAX_RUN_NANOS=300_000_000_000L;
    private static final int MAX_AAC_PACKET=1024*1024,MAX_PCM_BYTES=1024*1024;
    public Decoded decode(FileInputStream verified,long size,Selection selected,Gate gate,Pcm sink)throws Exception{
        if(android.os.Build.VERSION.SDK_INT<28)throw new java.io.IOException("decoder_requires_api28");
        need(verified!=null&&size>0&&size<=MAX_BYTES,"invalid_decoder_input");
        need(released,"decoder_previous_release_unknown");released=false;MediaExtractor extractor=new MediaExtractor();MediaCodec codec=null;boolean started=false;
        try{
            gate.check();extractor.setDataSource(verified.getFD(),0,size);need(extractor.getTrackCount()==1,"unsupported_track_count");
            MediaFormat input=extractor.getTrackFormat(0);need("audio/mp4a-latm".equals(input.getString(MediaFormat.KEY_MIME)),"aac_track_required");
            int sr=input.getInteger(MediaFormat.KEY_SAMPLE_RATE),sc=input.getInteger(MediaFormat.KEY_CHANNEL_COUNT);need(sr>=8000&&sr<=48000&&(sc==1||sc==2),"unsupported_audio_format");
            long declared=input.getLong(MediaFormat.KEY_DURATION);need(declared>0&&declared<=900_000_000L,"invalid_aac_duration");
            LegacyAacPacketTimeline timeline=new LegacyAacPacketTimeline(sr,declared);extractor.selectTrack(0);
            input.setInteger(MediaFormat.KEY_PCM_ENCODING,AudioFormat.ENCODING_PCM_16BIT);
            codec=MediaCodec.createDecoderByType("audio/mp4a-latm");codec.configure(input,null,null,0);codec.start();started=true;
            boolean inputDone=false,outputDone=false;Converter converter=null;int rate=0,channels=0;long firstMapped=-1,progress=System.nanoTime(),start=progress;MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            while(!outputDone){gate.check();need(System.nanoTime()-start<MAX_RUN_NANOS,"decoder_timeout");boolean moved=false;
                if(!inputDone){int ix=codec.dequeueInputBuffer(POLL_US);if(ix>=0){ByteBuffer buf=codec.getInputBuffer(ix);need(buf!=null,"missing_codec_buffer");buf.clear();long n=extractor.getSampleSize(),pts=extractor.getSampleTime();int track=extractor.getSampleTrackIndex();
                    if(n<0){codec.queueInputBuffer(ix,0,0,timeline.end(n,track,pts),MediaCodec.BUFFER_FLAG_END_OF_STREAM);inputDone=true;}
                    else{long mapped=timeline.packet(n,buf.remaining(),track,pts);if(firstMapped<0)firstMapped=mapped;int flags=extractor.getSampleFlags();need(n<=MAX_AAC_PACKET&&(flags&(MediaExtractor.SAMPLE_FLAG_ENCRYPTED|MediaExtractor.SAMPLE_FLAG_PARTIAL_FRAME))==0,"invalid_aac_packet");int read=extractor.readSampleData(buf,0);need(read==n,"truncated_aac_packet");codec.queueInputBuffer(ix,0,read,mapped,0);extractor.advance();}moved=true;}}
                int out=codec.dequeueOutputBuffer(info,POLL_US);
                if(out==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){MediaFormat f=codec.getOutputFormat();int nr=f.getInteger(MediaFormat.KEY_SAMPLE_RATE),nc=f.getInteger(MediaFormat.KEY_CHANNEL_COUNT);int enc=f.containsKey(MediaFormat.KEY_PCM_ENCODING)?f.getInteger(MediaFormat.KEY_PCM_ENCODING):AudioFormat.ENCODING_PCM_16BIT;need("audio/raw".equals(f.getString(MediaFormat.KEY_MIME))&&enc==AudioFormat.ENCODING_PCM_16BIT&&nr==sr&&nc==sc,"unsupported_decoder_output");if(converter==null){converter=new Converter(nr,nc,selected,gate,sink);rate=nr;channels=nc;}else need(rate==nr&&channels==nc,"decoder_format_changed");moved=true;}
                else if(out>=0){try{if((info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)!=0)need(info.size==0,"unexpected_pcm_config");if(info.size>0){need(converter!=null&&info.size<=MAX_PCM_BYTES&&info.offset>=0&&timeline.outputTimeAllowed(info.presentationTimeUs),"invalid_pcm_buffer");ByteBuffer pcm=codec.getOutputBuffer(out);need(pcm!=null&&((long)info.offset+info.size)<=pcm.capacity(),"invalid_pcm_range");pcm=pcm.duplicate();pcm.clear();pcm.position(info.offset);pcm.limit(info.offset+info.size);converter.accept(pcm,info.size,info.presentationTimeUs);}if((info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0){need(inputDone,"premature_eos");outputDone=true;}}finally{codec.releaseOutputBuffer(out,false);}moved|=info.size>0||outputDone;}
                if(moved)progress=System.nanoTime();else need(System.nanoTime()-progress<MAX_IDLE_NANOS,"decoder_stalled");
            }
            need(converter!=null&&timeline.seen()&&firstMapped>=0&&Math.abs(converter.firstPts-firstMapped)<=Math.max(2000,3072_000_000L/sr),"initial_pcm_pts_unverified");
            long decodedUs=converter.inFrames*1_000_000L/rate;need(Math.abs(decodedUs-declared)<=Math.max(150000L,3072_000_000L/rate),"aac_duration_disagreement");long outputFrames=converter.finish();return new Decoded(converter.inFrames,rate,channels,outputFrames);
        }finally{try{if(codec!=null){try{if(started)codec.stop();}finally{codec.release();}}}finally{extractor.release();}released=true;}
    }
    static final class Converter {
        final int rate,channels;final Selection selected;final Gate gate;final Pcm sink;final float[] chunk=new float[CHUNK];
        int used,fill;double weighted;long inFrames,outFrames,firstPts=-1,lastPts=-1;
        Converter(int rate,int channels,Selection selected,Gate gate,Pcm sink)throws Exception{need(rate>=8000&&rate<=96000&&(channels==1||channels==2),"unsupported_pcm");this.rate=rate;this.channels=channels;this.selected=selected;this.gate=gate;this.sink=sink;}
        void accept(ByteBuffer raw,int bytes,long pts)throws Exception{gate.check();need(bytes>0&&bytes<=MAX_PCM_BYTES&&bytes<=raw.remaining()&&bytes%(2*channels)==0&&pts>=0&&pts<=9007199254740991L,"invalid_pcm");if(firstPts<0)firstPts=pts;long expected=firstPts+inFrames*1_000_000L/rate;need(pts>=lastPts&&Math.abs(pts-expected)<=2000,"noncontinuous_pcm_pts");lastPts=pts;ByteBuffer pcm=raw.slice().order(ByteOrder.LITTLE_ENDIAN);pcm.limit(bytes);int frames=bytes/(channels*2);need(inFrames+frames<=rate*900L,"decoded_duration_limit");
            for(int i=0;i<frames;i++){if((i&1023)==0)gate.check();int sum=pcm.getShort();if(channels==2)sum+=pcm.getShort();double sample=sum/(32768.0*channels);int units=RATE;
                while(units>0){int take=Math.min(units,rate-fill);weighted+=sample*take;units-=take;fill+=take;if(fill==rate){need(outFrames<MAX_FRAMES,"resampled_duration_limit");chunk[used++]=(float)(weighted/rate);weighted=0;fill=0;outFrames++;if(used==chunk.length)flush();}}inFrames++;}
        }
        void flush()throws Exception{if(used==0)return;gate.check();sink.accept(outFrames-used,Arrays.copyOf(chunk,used));used=0;}
        long finish()throws Exception{gate.check();need(firstPts>=0&&inFrames>0&&outFrames>0&&outFrames==inFrames*RATE/rate,"resampled_frame_mismatch");flush();return outFrames;}
    }
}
