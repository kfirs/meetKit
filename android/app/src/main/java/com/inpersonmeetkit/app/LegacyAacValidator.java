package com.inpersonmeetkit.app;

import android.media.*;
import java.io.*;
import java.nio.ByteBuffer;

/** Bounded, file-only pre-seal decode verification. No permanent PCM output. */
final class LegacyAacValidator {
    private static void need(boolean b,String error)throws IOException{if(!b)throw new IOException(error);}
    static long validate(File file)throws Exception{return observed(file,null).duration;}
    static final class Validation{final long duration;final LegacyAudioSealPlatform.Decoded decoded;final String originalDigest;private Validation(long duration,LegacyAudioSealPlatform.Decoded decoded,String originalDigest){this.duration=duration;this.decoded=decoded;this.originalDigest=originalDigest;}}
    // Optional same-descriptor proof uses the exact existing validated decoder.
    // Failure of optional identity/extra hash does not erase an otherwise valid
    // ordinary recording; a decoder/core duration failure still interrupts.
    static Validation observed(File file,File trustedProofTarget)throws Exception{
        // API 28 introduced exact sample size. Older devices cannot prove this
        // packet boundary; do not substitute a weaker read or seal receipt.
        if(android.os.Build.VERSION.SDK_INT<28)throw new IOException("decoder_requires_api28");

        need(file.isFile()&&file.length()>16&&file.length()<=64L*1024*1024,"invalid_audio");
        long expectedBytes=file.length(),expectedModified=file.lastModified();
        MediaExtractor x=new MediaExtractor();MediaCodec codec=null;boolean started=false;
        try(FileInputStream in=new FileInputStream(file)){
            LegacyAudioSealPlatform.Before before=null;
            if(trustedProofTarget!=null){
                try{if(file.getCanonicalFile().equals(trustedProofTarget))before=LegacyAudioSealPlatform.before(trustedProofTarget,in,expectedBytes);}catch(Exception unavailable){before=null;}
                in.getChannel().position(0);
            }
            byte[] header=new byte[12];need(in.read(header)==12&&header[4]=='f'&&header[5]=='t'&&header[6]=='y'&&header[7]=='p',"not_mp4");
            x.setDataSource(in.getFD(),0,expectedBytes);
            need(x.getTrackCount()==1,"unexpected_track_count");
            MediaFormat format=x.getTrackFormat(0);
            need("audio/mp4a-latm".equals(format.getString(MediaFormat.KEY_MIME)),"not_aac");
            int channels=format.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
            need(channels==1,"not_mono");
            int rate=format.getInteger(MediaFormat.KEY_SAMPLE_RATE);
            need(rate==44100,"configured_rate_unavailable");
            long declared=format.getLong(MediaFormat.KEY_DURATION);
            need(declared>0&&declared<=3601_000_000L,"invalid_track_duration");
            x.selectTrack(0);
            format.setInteger(MediaFormat.KEY_PCM_ENCODING,AudioFormat.ENCODING_PCM_16BIT);
            codec=MediaCodec.createDecoderByType("audio/mp4a-latm");codec.configure(format,null,null,0);codec.start();started=true;
            long frames=0,lastOutput=-1,progress=System.nanoTime(),start=progress;
            LegacyAacPacketTimeline timeline=new LegacyAacPacketTimeline(rate,declared);
            int outputRate=0;boolean inputDone=false,outputDone=false;
            MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            while(!outputDone){
                need(!Thread.currentThread().isInterrupted()&&System.nanoTime()-start<300_000_000_000L,"validation_canceled_or_timeout");
                boolean moved=false;
                if(!inputDone){

                    int i=codec.dequeueInputBuffer(10000);
                    if(i>=0){
                        ByteBuffer b=codec.getInputBuffer(i);need(b!=null,"missing_input_buffer");b.clear();
                        long size=x.getSampleSize(),pts=x.getSampleTime();int track=x.getSampleTrackIndex();
                        if(size<0){
                                codec.queueInputBuffer(i,0,0,timeline.end(size,track,pts),MediaCodec.BUFFER_FLAG_END_OF_STREAM);inputDone=true;
                        }else{
                                long codecPts=timeline.packet(size,b.remaining(),track,pts);
                                need((x.getSampleFlags()&(MediaExtractor.SAMPLE_FLAG_ENCRYPTED|MediaExtractor.SAMPLE_FLAG_PARTIAL_FRAME))==0,"unsupported_packet");
                                need(x.readSampleData(b,0)==size,"truncated_packet");codec.queueInputBuffer(i,0,(int)size,codecPts,0);x.advance();
                        }moved=true;
                    }
                }
                int o=codec.dequeueOutputBuffer(info,10000);
                if(o==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){
                    MediaFormat f=codec.getOutputFormat();int r=f.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                    int encoding=f.containsKey(MediaFormat.KEY_PCM_ENCODING)?f.getInteger(MediaFormat.KEY_PCM_ENCODING):AudioFormat.ENCODING_PCM_16BIT;
                    int outChannels=f.getInteger(MediaFormat.KEY_CHANNEL_COUNT);

                    need("audio/raw".equals(f.getString(MediaFormat.KEY_MIME))&&outChannels==1&&encoding==AudioFormat.ENCODING_PCM_16BIT&&r==rate,"invalid_pcm_format");
                    need(outputRate==0||outputRate==r,"decoder_rate_changed");outputRate=r;moved=true;
                }else if(o>=0){
                    try{
                        if((info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)!=0)need(info.size==0,"unexpected_pcm_config");
                        if(info.size>0){
                            ByteBuffer pcm=codec.getOutputBuffer(o);
                            need(outputRate>0&&pcm!=null&&info.offset>=0&&info.size<=262144&&(info.size&1)==0&&(long)info.offset+info.size<=pcm.capacity(),"invalid_pcm_buffer");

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

            need(outputRate>0&&frames>0&&timeline.seen(),"empty_decode");
            // Decoded frames, not wall clock. Padding/compressed-frame timing
            // discrepancies are held by strict canonical close validation.
            long decodedUs=(frames*1_000_000L)/outputRate;
            // Permit bounded encoder priming/padding discrepancy, never an
            // arbitrary duration or gap from file metadata.
            need(Math.abs(decodedUs-declared)<=Math.max(150000L,3072_000_000L/outputRate),"duration_disagreement");
            long duration=decodedUs/1000L;
            need(duration>0,"empty_duration");
            need(file.length()==expectedBytes&&file.lastModified()==expectedModified,"media_changed_during_validation");
            LegacyAudioSealPlatform.Decoded decoded=null;
            if(before!=null)try{decoded=LegacyAudioSealPlatform.after(before,in,frames,outputRate,1);}catch(Exception unavailable){decoded=null;}
            need(file.length()==expectedBytes&&file.lastModified()==expectedModified,"media_changed_during_validation");
            return new Validation(duration,decoded,before==null?null:before.sha);
        }
        finally{try{if(codec!=null){try{if(started)codec.stop();}finally{codec.release();}}}finally{x.release();}}
    }
}
