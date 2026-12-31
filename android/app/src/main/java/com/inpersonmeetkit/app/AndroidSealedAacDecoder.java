package com.inpersonmeetkit.app;

import android.media.*;
import java.io.*;
import java.nio.*;
import static com.inpersonmeetkit.app.SealedAacPcm.*;

/**
 * Disabled file-only MediaExtractor/MediaCodec adapter. No microphone or
 * Android service/UI entrypoint. Caller holds authorized sealed-media lease,
 * runs on a dedicated bounded worker and supplies transactional private sink.
 */
final class AndroidSealedAacDecoder {
    private static final int MAX_AAC_PACKET=256*1024;
    private static final long POLL_US=10000,MAX_IDLE_NANOS=10_000_000_000L;
    static Receipt decode(File privateMediaDirectory,Segment segment,Cancellation cancel,Sink sink)throws Exception{
        require(android.os.Build.VERSION.SDK_INT>=28,"decoder_requires_api28");
        return runVerified(privateMediaDirectory,segment,cancel,sink,AndroidSealedAacDecoder::decodeFd);
    }

    private static Receipt decodeFd(FileInputStream in,Segment segment,Cancellation cancel,Sink sink)throws Exception{
        if(android.os.Build.VERSION.SDK_INT<28)throw new IOException("decoder_requires_api28");
        MediaExtractor extractor=new MediaExtractor();MediaCodec codec=null;boolean started=false;
        try{
            check(cancel);extractor.setDataSource(in.getFD(),0,segment.size);
            require(extractor.getTrackCount()==1,"unsupported_container_tracks");MediaFormat input=extractor.getTrackFormat(0);
            require("audio/mp4a-latm".equals(input.getString(MediaFormat.KEY_MIME)),"not_aac_track");
            int inputRate=input.getInteger(MediaFormat.KEY_SAMPLE_RATE),inputChannels=input.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
            require(inputRate>=8000&&inputRate<=96000&&(inputChannels==1||inputChannels==2),"unsupported_aac_format");extractor.selectTrack(0);
            long firstInputPts=extractor.getSampleTime();require(firstInputPts>=0,"empty_aac_track");
            input.setInteger(MediaFormat.KEY_PCM_ENCODING,AudioFormat.ENCODING_PCM_16BIT);
            codec=MediaCodec.createDecoderByType("audio/mp4a-latm");codec.configure(input,null,null,0);codec.start();started=true;
            boolean inputDone=false,outputDone=false;Converter converter=null;int rate=0,channels=0;
            MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();long progress=System.nanoTime();long lastInputPts=-1;
            while(!outputDone){
                check(cancel);boolean moved=false;
                if(!inputDone){int index=codec.dequeueInputBuffer(POLL_US);
                    if(index>=0){
                        ByteBuffer buffer=codec.getInputBuffer(index);require(buffer!=null,"missing_codec_buffer");buffer.clear();
                        long sampleSize=extractor.getSampleSize();
                        if(sampleSize<0){codec.queueInputBuffer(index,0,0,Math.max(0,lastInputPts),MediaCodec.BUFFER_FLAG_END_OF_STREAM);inputDone=true;}
                        else{
                            long pts=extractor.getSampleTime();require(pts>=0&&pts<=9007199254740991L&&pts>lastInputPts&&sampleSize>0&&sampleSize<=MAX_AAC_PACKET&&sampleSize<=buffer.remaining(),"invalid_aac_packet");
                            int flags=extractor.getSampleFlags();require((flags&(MediaExtractor.SAMPLE_FLAG_ENCRYPTED|MediaExtractor.SAMPLE_FLAG_PARTIAL_FRAME))==0,"unsupported_aac_sample_flags");
                            int n=extractor.readSampleData(buffer,0);require(n==sampleSize,"truncated_aac_packet");
                            codec.queueInputBuffer(index,0,n,pts,0);lastInputPts=pts;extractor.advance();
                        }
                        moved=true;
                    }
                }
                int out=codec.dequeueOutputBuffer(info,POLL_US);
                if(out==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){
                    MediaFormat f=codec.getOutputFormat();int newRate=f.getInteger(MediaFormat.KEY_SAMPLE_RATE),newChannels=f.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                    int encoding=f.containsKey(MediaFormat.KEY_PCM_ENCODING)?f.getInteger(MediaFormat.KEY_PCM_ENCODING):AudioFormat.ENCODING_PCM_16BIT;
                    require("audio/raw".equals(f.getString(MediaFormat.KEY_MIME))&&encoding==AudioFormat.ENCODING_PCM_16BIT,"unsupported_decoder_format");
                    if(converter==null){converter=new Converter(segment,newRate,newChannels,sink,cancel);rate=newRate;channels=newChannels;}
                    else require(rate==newRate&&channels==newChannels,"decoder_format_changed");moved=true;
                }else if(out>=0){
                    try{
                        if((info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)!=0)require(info.size==0,"unexpected_pcm_config");
                        if(info.size>0){
                            require(converter!=null&&info.size<=MAX_PCM_BYTES&&info.offset>=0,"missing_or_invalid_decoder_format");
                            ByteBuffer pcm=codec.getOutputBuffer(out);require(pcm!=null&&((long)info.offset+info.size)<=pcm.capacity(),"invalid_decoder_buffer");
                            pcm=pcm.duplicate();pcm.clear();pcm.position(info.offset);pcm.limit(info.offset+info.size);
                            converter.accept(pcm,info.size,info.presentationTimeUs);
                        }
                        if((info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0){require(inputDone,"premature_decoder_eos");outputDone=true;}
                    }finally{codec.releaseOutputBuffer(out,false);}
                    moved|=info.size>0||outputDone;
                }
                if(moved)progress=System.nanoTime();else require(System.nanoTime()-progress<MAX_IDLE_NANOS,"decoder_stalled");
            }
            require(converter!=null,"empty_decoder_output");Receipt receipt=converter.finish();
            require(Math.abs(receipt.initialPtsUs-firstInputPts)<=2000,"unverified_initial_pts");
            return receipt;
        }finally{
            try{if(codec!=null){try{if(started)codec.stop();}finally{codec.release();}}}
            finally{extractor.release();}
        }
    }
}
