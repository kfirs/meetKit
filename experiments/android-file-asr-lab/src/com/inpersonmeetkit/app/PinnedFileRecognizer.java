package com.inpersonmeetkit.app;

import android.content.res.AssetManager;
import com.k2fsa.sherpa.onnx.FeatureConfig;
import com.k2fsa.sherpa.onnx.OnlineModelConfig;
import com.k2fsa.sherpa.onnx.OnlineRecognizer;
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig;
import com.k2fsa.sherpa.onnx.OnlineStream;
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig;
import static com.inpersonmeetkit.app.FileHebrewProbe.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Exact official Sherpa 2.0.4 Java API, to compile only with pinned AAR. */
final class PinnedFileRecognizer implements FileHebrewProbe.Engine {
    private static final AtomicBoolean POISONED=new AtomicBoolean();
    static boolean poisoned(){return POISONED.get();}
    private final OnlineRecognizer recognizer;private final OnlineStream stream;private final Gate gate;
    private boolean finished,closed;
    static PinnedFileRecognizer open(Lease lease,Gate gate)throws Exception{
        check(gate);need(!POISONED.get(),"native_process_restart_required");OnlineTransducerModelConfig trans=new OnlineTransducerModelConfig();
        trans.setEncoder(lease.exactFile("encoder.int8.onnx").getAbsolutePath());trans.setDecoder(lease.exactFile("decoder.int8.onnx").getAbsolutePath());trans.setJoiner(lease.exactFile("joiner.int8.onnx").getAbsolutePath());
        OnlineModelConfig model=new OnlineModelConfig();model.setTransducer(trans);model.setTokens(lease.exactFile("tokens.txt").getAbsolutePath());model.setModelType("zipformer2");model.setProvider("cpu");model.setNumThreads(4);
        FeatureConfig features=new FeatureConfig();features.setSampleRate(RATE);features.setFeatureDim(80);features.setDither(0f);
        OnlineRecognizerConfig config=new OnlineRecognizerConfig();config.setModelConfig(model);config.setFeatConfig(features);config.setEnableEndpoint(false);config.setDecodingMethod("greedy_search");
        check(gate);OnlineRecognizer recognizer;
        try{recognizer=new OnlineRecognizer((AssetManager)null,config);} // pinned DEX null branch calls native newFromFile
        catch(Exception|Error uncertain){POISONED.set(true);throw uncertain;}
        OnlineStream stream=null;
        try{check(gate);stream=recognizer.createStream("");need(stream!=null,"file_stream_unavailable");check(gate);return new PinnedFileRecognizer(recognizer,stream,gate);}
        catch(Exception|Error failure){try{if(stream!=null)stream.release();}catch(Exception|Error cleanup){POISONED.set(true);if(cleanup!=failure)failure.addSuppressed(cleanup);}
            finally{try{recognizer.release();}catch(Exception|Error cleanup){POISONED.set(true);if(cleanup!=failure)failure.addSuppressed(cleanup);}}throw failure;}
    }
    private PinnedFileRecognizer(OnlineRecognizer r,OnlineStream s,Gate gate){recognizer=r;stream=s;this.gate=gate;}
    private void drain()throws Exception{int n=0;while(recognizer.isReady(stream)){check(gate);need(++n<=2048,"native_decode_stalled");recognizer.decode(stream);}check(gate);}
    @Override public void accept(float[] pcm)throws Exception{need(!closed&&!finished&&pcm!=null&&pcm.length>0&&pcm.length<=CHUNK,"invalid_fixture_chunk");check(gate);stream.acceptWaveform(pcm,RATE);drain();}
    @Override public String finish()throws Exception{need(!closed&&!finished,"file_probe_finished");finished=true;check(gate);stream.acceptWaveform(new float[24000],RATE);stream.inputFinished();drain();return text(recognizer.getResult(stream).getText());}
    @Override public void close(){if(closed)return;closed=true;try{try{stream.release();}finally{recognizer.release();}}catch(RuntimeException|Error cleanup){POISONED.set(true);throw cleanup;}}
}
