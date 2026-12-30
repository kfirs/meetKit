package com.inpersonmeetkit.app;

import android.media.*;
import java.io.*;
import java.nio.ByteBuffer;
import static com.inpersonmeetkit.app.CaptureLabDiagnostics.*;

/** Bounded, file-only pre-seal decode verification. No permanent PCM output. */
final class CaptureLabValidator implements CanonicalCaptureLifecycle.Validator {
    private final CaptureLabDiagnostics diagnostic;
    CaptureLabValidator(CaptureLabDiagnostics diagnostic){this.diagnostic=diagnostic;}
    private static void need(boolean b,String error)throws IOException{if(!b)throw new IOException(error);}
    @Override public CanonicalCaptureLifecycle.Validation validate(File file,String kind)throws Exception{
        try{return validateStrict(file,kind);}
        catch(Exception e){diagnostic.failureCurrent(e);throw e;}
    }
    private CanonicalCaptureLifecycle.Validation validateStrict(File file,String kind)throws Exception{
        diagnostic.at(Step.AAC_FILE);
        need("audio".equals(kind)&&file.isFile()&&file.length()>16&&file.length()<=64L*1024*1024,"invalid_lab_audio");
        MediaExtractor x=new MediaExtractor();MediaCodec codec=null;boolean started=false;
        try(FileInputStream in=new FileInputStream(file)){
            byte[] header=new byte[12];need(in.read(header)==12&&header[4]=='f'&&header[5]=='t'&&header[6]=='y'&&header[7]=='p',"not_mp4");
            x.setDataSource(in.getFD(),0,file.length());diagnostic.at(Step.AAC_TRACK);
            need(x.getTrackCount()==1,"unexpected_track_count");
            MediaFormat format=x.getTrackFormat(0);
            need("audio/mp4a-latm".equals(format.getString(MediaFormat.KEY_MIME)),"not_aac");
            int channels=format.getInteger(MediaFormat.KEY_CHANNEL_COUNT);diagnostic.fact(Fact.INPUT_CHANNELS,channels);
            need(channels==1,"not_mono");
            int rate=format.getInteger(MediaFormat.KEY_SAMPLE_RATE);diagnostic.fact(Fact.INPUT_RATE_HZ,rate);
            need(rate>=8000&&rate<=48000,"unsupported_rate");
            long declared=format.getLong(MediaFormat.KEY_DURATION);diagnostic.fact(Fact.DECLARED_MS,declared/1000L);
            need(declared>0&&declared<=3601_000_000L,"invalid_track_duration");
            x.selectTrack(0);
            format.setInteger(MediaFormat.KEY_PCM_ENCODING,AudioFormat.ENCODING_PCM_16BIT);
            diagnostic.at(Step.AAC_CODEC);codec=MediaCodec.createDecoderByType("audio/mp4a-latm");codec.configure(format,null,null,0);codec.start();started=true;
            long frames=0,lastOutput=-1,progress=System.nanoTime(),start=progress;
            CaptureLabPacketTimeline timeline=new CaptureLabPacketTimeline(rate,declared);
            int outputRate=0;boolean inputDone=false,outputDone=false;
            MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            while(!outputDone){
                need(!Thread.currentThread().isInterrupted()&&System.nanoTime()-start<300_000_000_000L,"validation_canceled_or_timeout");
                boolean moved=false;
                if(!inputDone){
                    diagnostic.at(Step.AAC_PACKET);
                    int i=codec.dequeueInputBuffer(10000);
                    if(i>=0){
                        ByteBuffer b=codec.getInputBuffer(i);need(b!=null,"missing_input_buffer");b.clear();
                        long size=x.getSampleSize(),pts=x.getSampleTime();int track=x.getSampleTrackIndex();
                        try{
                            if(size<0){
                                codec.queueInputBuffer(i,0,0,timeline.end(size,track,pts),MediaCodec.BUFFER_FLAG_END_OF_STREAM);inputDone=true;
                            }else{
                                if(!timeline.seen())diagnostic.fact(Fact.FIRST_PACKET_PTS_US,pts);
                                long codecPts=timeline.packet(size,b.remaining(),track,pts);
                                need((x.getSampleFlags()&(MediaExtractor.SAMPLE_FLAG_ENCRYPTED|MediaExtractor.SAMPLE_FLAG_PARTIAL_FRAME))==0,"unsupported_packet");
                                need(x.readSampleData(b,0)==size,"truncated_packet");codec.queueInputBuffer(i,0,(int)size,codecPts,0);x.advance();
                            }
                        }catch(Exception invalid){diagnostic.fact(Fact.LAST_PACKET_PTS_US,pts);diagnostic.fact(Fact.LAST_PACKET_BYTES,size);throw invalid;}moved=true;
                    }
                }
                diagnostic.at(Step.AAC_PCM);int o=codec.dequeueOutputBuffer(info,10000);
                if(o==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){
                    MediaFormat f=codec.getOutputFormat();int r=f.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                    int encoding=f.containsKey(MediaFormat.KEY_PCM_ENCODING)?f.getInteger(MediaFormat.KEY_PCM_ENCODING):AudioFormat.ENCODING_PCM_16BIT;
                    int outChannels=f.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                    diagnostic.fact(Fact.OUTPUT_RATE_HZ,r);diagnostic.fact(Fact.OUTPUT_CHANNELS,outChannels);diagnostic.fact(Fact.PCM_ENCODING,encoding);
                    need("audio/raw".equals(f.getString(MediaFormat.KEY_MIME))&&outChannels==1&&encoding==AudioFormat.ENCODING_PCM_16BIT&&r==rate,"invalid_pcm_format");
                    need(outputRate==0||outputRate==r,"decoder_rate_changed");outputRate=r;moved=true;
                }else if(o>=0){
                    try{
                        if((info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)!=0)need(info.size==0,"unexpected_pcm_config");
                        if(info.size>0){
                            ByteBuffer pcm=codec.getOutputBuffer(o);
                            need(outputRate>0&&pcm!=null&&info.offset>=0&&info.size<=262144&&(info.size&1)==0&&(long)info.offset+info.size<=pcm.capacity(),"invalid_pcm_buffer");
                            if(info.presentationTimeUs<0||info.presentationTimeUs<lastOutput)diagnostic.fact(Fact.LAST_PCM_PTS_US,info.presentationTimeUs);
                            need(timeline.outputTimeAllowed(info.presentationTimeUs)&&info.presentationTimeUs>=lastOutput,"nonmonotonic_pcm");
                            lastOutput=info.presentationTimeUs;frames+=info.size/2;
                            need(frames<=outputRate*3600L+outputRate,"decoded_audio_too_long");
                        }
                        outputDone=(info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0;
                        need(!outputDone||inputDone,"premature_eos");
                    }finally{codec.releaseOutputBuffer(o,false);}
                    moved|=info.size>0||outputDone;
                }
                if(moved)progress=System.nanoTime();else need(System.nanoTime()-progress<10_000_000_000L,"decoder_stalled");
            }
            diagnostic.at(Step.AAC_DURATION);diagnostic.fact(Fact.DECODED_FRAMES,frames);diagnostic.fact(Fact.LAST_PACKET_PTS_US,timeline.lastRaw());diagnostic.fact(Fact.LAST_PCM_PTS_US,lastOutput);
            need(outputRate>0&&frames>0&&timeline.seen(),"empty_decode");
            // Decoded frames, not wall clock. Padding/compressed-frame timing
            // discrepancies are held by strict canonical close validation.
            long decodedUs=(frames*1_000_000L)/outputRate;diagnostic.fact(Fact.DECODED_MS,decodedUs/1000L);
            // Permit bounded encoder priming/padding discrepancy, never an
            // arbitrary duration or gap from file metadata.
            need(Math.abs(decodedUs-declared)<=Math.max(150000L,3072_000_000L/outputRate),"duration_disagreement");
            long duration=decodedUs/1000L;
            need(duration>0,"empty_duration");
            diagnostic.at(Step.AAC_VERIFIED);return new CanonicalCaptureLifecycle.Validation("audio/mp4",duration,true);
        }catch(Exception error){diagnostic.failureCurrent(error);throw error;}
        finally{
            try{
                try{if(codec!=null){try{if(started)codec.stop();}finally{codec.release();}}}
                finally{x.release();}
            }catch(Exception cleanup){diagnostic.failure(Step.AAC_CLEANUP,cleanup);throw cleanup;}
        }
    }
}
