package com.inpersonmeetkit.app;

import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Read-only candidate catalog. No qualified release or trusted engine is registered.
 * Existing Hebrew pack/writer/result identities remain byte-for-byte unchanged. */
final class VoiceModelCatalog {
    private static Asset asset(String name,Role role,long bytes,String sha)throws Exception{return new Asset(name,role,bytes,sha);}
    static List<Descriptor> candidates()throws Exception{
        VoiceModelRegistry.Runtime rt=new VoiceModelRegistry.Runtime("sherpa-onnx","2.0.4","arm64-v8a","1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc");
        String config=digest(fields("sherpa-zipformer2-cpu4-v1","cpu",4,16000,80,"greedy_search",false,24000));
        Descriptor he=new Descriptor(Kind.ASR,"zipformer2-int8-ivrit-he","6c07526ebfdfc71d12ed4ce6aaebe32774a2613a","zipformer2","sherpa-zipformer2-cpu4-v1",Mode.CONTINUOUS_STREAMING,config,rt,
            Collections.singleton("he"),Input.PCM_MONO_16K_FLOAT32,Output.TOKEN_STARTS_ONLY_V1,"CC-BY-4.0",Arrays.asList(
            asset("encoder.int8.onnx",Role.MODEL_DATA,70478964,"6c6febcb74a09435315a1d872a6539f6e7fc2c333533f14c74edc0e85c49ffcd"),
            asset("decoder.int8.onnx",Role.MODEL_DATA,1049105,"feb03e7c8aa761593a9284a6fa1e91259be3702de75f630062256c1a59c5a906"),
            asset("joiner.int8.onnx",Role.MODEL_DATA,771805,"1d2c6d8e6dabc5eb52de52e95718e9bdfbffbfe7ead3808fb5ffd74e83bd9cae"),
            asset("tokens.txt",Role.TOKEN_TABLE,17086,"e4ebb5e72a6aeef47437a55fa2308ebbedb7c51c557de7a89bf965c23ea9af4a"),
            asset("CC-BY-4.0.txt",Role.LICENSE,17023,"d557539df68e771cc1eedcc91d13f70fca930e508d11eedcafa4b15db49e3744"),
            asset("NOTICES.txt",Role.NOTICE,1020,"4dfa4599e0505cb52f5a526f1f542adba2699b91e519ab2f9ab44886e5c784e3")
        ),16000L*900,16,128L*1024*1024,20000,Qualification.CANDIDATE);
        Descriptor en=new Descriptor(Kind.ASR,EnglishModelCandidate.FAMILY,EnglishModelCandidate.REVISION,"zipformer2","sherpa-zipformer2-cpu4-v1",Mode.CONTINUOUS_STREAMING,config,rt,
            Collections.singleton("en"),Input.PCM_MONO_16K_FLOAT32,Output.TOKEN_STARTS_ONLY_V1,"Apache-2.0",Arrays.asList(
            asset("encoder.int8.onnx",Role.MODEL_DATA,71083163,"563fde436d16cf7607cf408cd6b30909819d03162652ef389c2450ced3f45ac1"),
            asset("decoder.int8.onnx",Role.MODEL_DATA,1307236,"98da299f471e38bb4e1a8df579b8cc9122d6039576a77e357b3c60f17dd83b02"),
            asset("joiner.int8.onnx",Role.MODEL_DATA,259335,"d944208d660d67c8d72cd2acaeac971fa5ceb8c80e76c1968148846fedd6e297"),
            asset("tokens.txt",Role.TOKEN_TABLE,5048,"49e3c2646595fd907228b3c6787069658f67b17377c60aeb8619c4551b2316fb")
        ),16000L*900,16,128L*1024*1024,20000,Qualification.CANDIDATE);
        return Collections.unmodifiableList(Arrays.asList(he,en));
    }
    /** Discovery only: preference remains independent of setup/authority. No 'mixed' or guessing. */
    static List<Descriptor> forExplicitLanguage(Kind kind,String language)throws Exception{
        List<Descriptor> matched=new ArrayList<>();for(Descriptor d:candidates())if(d.kind==kind&&d.languages.contains(language))matched.add(d);
        return Collections.unmodifiableList(matched);
    }
}
