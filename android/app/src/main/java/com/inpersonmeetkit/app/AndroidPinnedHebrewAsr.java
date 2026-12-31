package com.inpersonmeetkit.app;

import android.content.Context;
import android.content.res.AssetManager;
import android.os.Looper;
import java.io.*;
import java.lang.reflect.*;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;

/**
 * Disabled post-seal synthetic lab only. The production app has no call site.
 * Fixed Sherpa 2.0.4 Java ABI bridge avoids adding a packaged runtime/model
 * to the capture APK; absence/mismatch of any required API fails closed.
 */
final class AndroidPinnedHebrewAsr {
    private static final String ABI="com.k2fsa.sherpa.onnx.";
    private static final int MAX_DECODE_STEPS=4096,TAIL_SAMPLES=24000;

    /** Must be invoked by a future explicit, non-main-thread lab controller
     * with a trusted current-seal/idle-capture lease. No automatic retries.
     */
    static JSONObjectResult run(Context context,Selection selection,Authority authority,
                                 SealedAacPcm.Cancellation stop,boolean explicitRetry)throws Exception{
        require(context!=null&&selection!=null&&selection.realLabFixture,"pinned_synthetic_fixture_required");
        require(Looper.myLooper()!=Looper.getMainLooper(),"dedicated_worker_required");
        require(android.os.Build.VERSION.SDK_INT>=28,"decoder_requires_api28");
        authorize(selection,authority,stop);
        Context app=context.getApplicationContext();require(app!=null,"private_context_required");
        LocalTranscriptVersions.Store store=new LocalTranscriptVersions.Store(app.getNoBackupFilesDir());
        store.initialize();authorize(selection,authority,stop);
        File mediaRoot=new File(app.getFilesDir(),"canonical-media-v1");
        return new JSONObjectResult(LocalTranscriptLab.process(selection,store,mediaRoot,authority,stop,
                cancel->open(app.getAssets(),cancel,()->authorize(selection,authority,cancel)),AndroidSealedAacDecoder::decode,explicitRetry));
    }
    // Value object remains package-private; caller must keep it private.
    static final class JSONObjectResult {
        final org.json.JSONObject privateVersion;
        JSONObjectResult(org.json.JSONObject value){privateVersion=value;}
    }

    private static Class<?> type(String shortName)throws Exception{
        // Entire class/method namespace is fixed below, never user/provider input.
        try{return Class.forName(ABI+shortName);}
        catch(ClassNotFoundException|LinkageError e){throw new IOException("pinned_sherpa_runtime_unavailable");}
    }
    private static Object construct(Class<?> type)throws Exception{
        try{return type.getConstructor().newInstance();}
        catch(ReflectiveOperationException|LinkageError e){throw new IOException("pinned_sherpa_abi_unavailable");}
    }
    private static Object invoke(Object instance,String name,Class<?>[] types,Object...args)throws Exception{
        try{return instance.getClass().getMethod(name,types).invoke(instance,args);}
        catch(ReflectiveOperationException|LinkageError e){throw new IOException("pinned_sherpa_abi_or_inference_failed");}
    }
    private static void set(Object instance,String name,Class<?> type,Object value)throws Exception{
        invoke(instance,name,new Class<?>[]{type},value);
    }
    private static Object call(Object object,String name)throws Exception{return invoke(object,name,new Class<?>[0]);}

    private static Engine open(AssetManager assets,SealedAacPcm.Cancellation stop,LocalTranscriptVersions.Gate gate)throws Exception{
        require(assets!=null,"model_assets_required");
        // Assets are read-only packaged lab assets, not user paths, network or
        // downloadable model catalog. Check each exact size/hash before JNI.
        verifyPinnedAssets(name->assets.open("models/"+name,AssetManager.ACCESS_STREAMING),stop);gate.check();check(stop);
        return openFixed(assets,"models/encoder.int8.onnx","models/decoder.int8.onnx","models/joiner.int8.onnx","models/tokens.txt",stop,gate);
    }
    // Separate installed-product bridge; no package gate or caller changed.
    // The trusted caller must retain its current verified setup/pack lease
    // throughout JNI use and fail closed when it is lost.
    static Engine openInstalled(LocalHebrewModelPack.Pack.VerifiedLease pack,SealedAacPcm.Cancellation stop,LocalTranscriptVersions.Gate gate)throws Exception{
        require(pack!=null&&Looper.myLooper()!=Looper.getMainLooper(),"dedicated_worker_required");
        gate.check();check(stop);
        File encoder=pack.exactFile("encoder.int8.onnx"),decoder=pack.exactFile("decoder.int8.onnx"),joiner=pack.exactFile("joiner.int8.onnx"),tokens=pack.exactFile("tokens.txt");
        gate.check();return openFixed(null,encoder.getPath(),decoder.getPath(),joiner.getPath(),tokens.getPath(),stop,gate);
    }
    private static Engine openFixed(AssetManager assets,String encoder,String decoder,String joiner,String tokens,SealedAacPcm.Cancellation stop,LocalTranscriptVersions.Gate gate)throws Exception{
        Class<?> transType=type("OnlineTransducerModelConfig"),modelType=type("OnlineModelConfig"),
                featType=type("FeatureConfig"),configType=type("OnlineRecognizerConfig"),
                recognizerType=type("OnlineRecognizer"),streamType=type("OnlineStream");
        Object trans=construct(transType);set(trans,"setEncoder",String.class,encoder);
        set(trans,"setDecoder",String.class,decoder);
        set(trans,"setJoiner",String.class,joiner);
        Object model=construct(modelType);set(model,"setTransducer",transType,trans);
        set(model,"setTokens",String.class,tokens);set(model,"setModelType",String.class,"zipformer2");
        set(model,"setProvider",String.class,"cpu");set(model,"setNumThreads",int.class,4);
        Object features=construct(featType);set(features,"setSampleRate",int.class,16000);set(features,"setFeatureDim",int.class,80);
        Object config=construct(configType);set(config,"setModelConfig",modelType,model);
        set(config,"setFeatConfig",featType,features);set(config,"setDecodingMethod",String.class,"greedy_search");
        set(config,"setEnableEndpoint",boolean.class,false); // never segment/reset a continuous stream
        Object recognizer=null,stream=null;
        try{
            gate.check();check(stop);
            try{recognizer=recognizerType.getConstructor(AssetManager.class,configType).newInstance(assets,config);}
            catch(ReflectiveOperationException|LinkageError e){throw new IOException("pinned_sherpa_init_failed");}
            stream=invoke(recognizer,"createStream",new Class<?>[]{String.class},"");
            require(stream!=null&&streamType.isInstance(stream),"pinned_sherpa_stream_unavailable");
            gate.check();check(stop);return new StreamEngine(recognizer,stream,streamType,stop,gate);
        }catch(Exception|Error failure){
            releaseBoth(stream,recognizer);throw failure;
        }
    }
    private static void releaseBoth(Object stream,Object recognizer)throws Exception{
        Exception failure=null;
        if(stream!=null)try{call(stream,"release");}catch(Exception ex){failure=ex;}
        if(recognizer!=null)try{call(recognizer,"release");}catch(Exception ex){if(failure==null)failure=ex;}
        if(failure!=null)throw new IOException("pinned_sherpa_release_failed");
    }
    private static final class StreamEngine implements Engine {
        private final Object recognizer,stream;
        private final Class<?> streamType;
        private final SealedAacPcm.Cancellation stop;
        private final LocalTranscriptVersions.Gate gate;
        private long consumed;private boolean closed,finished;
        StreamEngine(Object recognizer,Object stream,Class<?> streamType,SealedAacPcm.Cancellation stop,LocalTranscriptVersions.Gate gate){
            this.recognizer=recognizer;this.stream=stream;this.streamType=streamType;this.stop=stop;this.gate=gate;
        }
        private void feed(float[] mono)throws Exception{
            gate.check();check(stop);invoke(stream,"acceptWaveform",new Class<?>[]{float[].class,int.class},mono,16000);drain();
        }
        private void drain()throws Exception{
            for(int attempts=0;;attempts++){
                gate.check();check(stop);Object ready=invoke(recognizer,"isReady",new Class<?>[]{streamType},stream);
                require(ready instanceof Boolean,"pinned_sherpa_abi_unavailable");
                if(!((Boolean)ready))return;
                require(attempts<MAX_DECODE_STEPS,"pinned_sherpa_decode_limit");
                invoke(recognizer,"decode",new Class<?>[]{streamType},stream);gate.check();check(stop);
            }
        }
        @Override public void accept(long offset,float[] mono)throws Exception{
            require(!closed&&!finished&&offset==consumed&&mono!=null&&mono.length>0&&mono.length<=SealedAacPcm.CHUNK_FRAMES,
                    "selected_pcm_offset_invalid");
            feed(mono);consumed+=mono.length;check(stop);
        }
        @Override public RawResult finish()throws Exception{
            require(!closed&&!finished&&consumed>0,"invalid_asr_finish");finished=true;gate.check();check(stop);
            // Lab recipe uses final synthetic silence for endpoint flushing only.
            // It is not capture audio and never contributes a mapped token start.
            feed(new float[TAIL_SAMPLES]);gate.check();call(stream,"inputFinished");drain();gate.check();check(stop);
            Object result=invoke(recognizer,"getResult",new Class<?>[]{streamType},stream);
            require(result!=null,"pinned_sherpa_result_unavailable");
            Object text=call(result,"getText"),tokens=call(result,"getTokens"),timestamps=call(result,"getTimestamps");
            // ABI must provide original token pieces and start array; cardinality
            // mismatch is explicitly marked unknown by core, never zipped/truncated.
            require(text instanceof String&&tokens instanceof String[]&&(timestamps==null||timestamps instanceof float[]),
                    "pinned_sherpa_timestamp_abi_unavailable");
            return new RawResult((String)text,(String[])tokens,(float[])timestamps);
        }
        @Override public void close()throws Exception{
            if(closed)return;closed=true;releaseBoth(stream,recognizer);
        }
    }
}

