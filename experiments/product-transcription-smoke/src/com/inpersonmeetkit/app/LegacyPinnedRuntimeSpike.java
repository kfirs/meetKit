package com.inpersonmeetkit.app;

import android.content.res.AssetManager;
import com.k2fsa.sherpa.onnx.FeatureConfig;
import com.k2fsa.sherpa.onnx.OnlineModelConfig;
import com.k2fsa.sherpa.onnx.OnlineRecognizer;
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig;
import com.k2fsa.sherpa.onnx.OnlineStream;
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;

/** Unregistered legacy-shaped typed JNI seam from proven synthetic x86 probe. No product call site. */
final class LegacyPinnedRuntimeSpike implements LegacyTranscriptWorkerSpike.Runtime {
    private static final AtomicBoolean POISONED=new AtomicBoolean();
    private final LocalHebrewModelPack.Pack pack;
    LegacyPinnedRuntimeSpike(LocalHebrewModelPack.Pack pack){this.pack=pack;}
    public boolean healthy(){return !POISONED.get();}
    private static boolean allowed(Gate gate){try{gate.check();return true;}catch(Exception stopped){return false;}}
    @Override public PackLease lease(Selection selection,Gate gate)throws Exception{
        gate.check();need(pack!=null&&pack.matches(selection.installation,false)&&!POISONED.get(),"pinned_pack_or_process_unavailable");
        LocalHebrewModelPack.Pack.VerifiedLease files=pack.lease(tenant->selection.installation.equals(tenant)&&allowed(gate),()->!allowed(gate));
        boolean accepted=false;
        try{gate.check();PackLease session=new PackLease(){boolean closed,released;
            @Override public Engine open(Selection s,Gate current)throws Exception{need(!closed&&s==selection&&current==gate,"lease_scope");return openNative(files,s,current);}
            @Override public void close()throws Exception{if(!closed){closed=true;try{files.close();released=true;}catch(Exception|Error failure){POISONED.set(true);throw failure;}}}
            public boolean released(){return released;}
        };accepted=true;return session;}finally{if(!accepted)try{files.close();}catch(Exception|Error cleanup){POISONED.set(true);throw cleanup;}}
    }
    private static Engine openNative(LocalHebrewModelPack.Pack.VerifiedLease files,Selection s,Gate gate)throws Exception{
        gate.check();need(!POISONED.get(),"native_process_restart_required");OnlineTransducerModelConfig trans=new OnlineTransducerModelConfig();
        trans.setEncoder(files.exactFile("encoder.int8.onnx").getAbsolutePath());trans.setDecoder(files.exactFile("decoder.int8.onnx").getAbsolutePath());trans.setJoiner(files.exactFile("joiner.int8.onnx").getAbsolutePath());
        OnlineModelConfig model=new OnlineModelConfig();model.setTransducer(trans);model.setTokens(files.exactFile("tokens.txt").getAbsolutePath());model.setModelType("zipformer2");model.setProvider("cpu");model.setNumThreads(4);
        FeatureConfig features=new FeatureConfig();features.setSampleRate(RATE);features.setFeatureDim(80);features.setDither(0f);
        OnlineRecognizerConfig config=new OnlineRecognizerConfig();config.setModelConfig(model);config.setFeatConfig(features);config.setEnableEndpoint(false);config.setDecodingMethod("greedy_search");
        gate.check();OnlineRecognizer recognizer;
        try{recognizer=new OnlineRecognizer((AssetManager)null,config);}catch(Exception|Error uncertain){POISONED.set(true);throw uncertain;}
        OnlineStream stream=null;
        try{gate.check();stream=recognizer.createStream("");need(stream!=null,"native_stream_unavailable");gate.check();return new NativeEngine(recognizer,stream,s,gate);}
        catch(Exception|Error failure){try{if(stream!=null)stream.release();}catch(Exception|Error cleanup){POISONED.set(true);if(cleanup!=failure)failure.addSuppressed(cleanup);}
            finally{try{recognizer.release();}catch(Exception|Error cleanup){POISONED.set(true);if(cleanup!=failure)failure.addSuppressed(cleanup);}}throw failure;}
    }
    private static final class NativeEngine implements Engine {
        final OnlineRecognizer recognizer;final OnlineStream stream;final Gate gate;boolean finished,closed,released;
        NativeEngine(OnlineRecognizer r,OnlineStream st,Selection s,Gate g){recognizer=r;stream=st;gate=g;}
        private void drain()throws Exception{int n=0;while(recognizer.isReady(stream)){gate.check();need(++n<=2048,"native_decode_stalled");recognizer.decode(stream);}gate.check();}
        @Override public void accept(float[] pcm)throws Exception{need(!closed&&!finished&&pcm!=null&&pcm.length>0&&pcm.length<=CHUNK,"invalid_pcm_chunk");gate.check();stream.acceptWaveform(pcm,RATE);drain();}
        @Override public String finish()throws Exception{need(!closed&&!finished,"native_stream_finished");finished=true;gate.check();stream.acceptWaveform(new float[24000],RATE);stream.inputFinished();drain();
            // Empty result is real native "no speech transcribed", not an invented placeholder.
            return text(recognizer.getResult(stream).getText(),12000);
        }
        @Override public void close(){if(closed)return;closed=true;try{try{stream.release();}finally{recognizer.release();}released=true;}catch(RuntimeException|Error cleanup){POISONED.set(true);throw cleanup;}}
        public boolean released(){return released;}
    }
}
