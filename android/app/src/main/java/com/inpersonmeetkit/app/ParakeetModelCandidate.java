package com.inpersonmeetkit.app;

import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Inert candidate descriptor against the common registry contract. No catalog
 * addition, model installer, Android engine, selection or release authority. */
final class ParakeetModelCandidate {
    static final String MODEL="parakeet-tdt110m-en-36000-int8";
    static final String ARCHIVE_SHA="f628312e9fdf8686374cb01a69425c41732529d540860311f16f37cbc32cfe9b";
    static final String REVISION="archive-sha256-"+ARCHIVE_SHA;
    static final String ADAPTER="sherpa-nemo-tdt-offline-cpu4-v1";
    static final long MODEL_BYTES=136490421L,ARCHIVE_BYTES=108035095L;
    private static final String AAR_SHA="1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc";
    private static Asset asset(String role,Role type,long size,String hash)throws Exception{return new Asset(role,type,size,hash);}
    static Descriptor descriptor()throws Exception{
        VoiceModelRegistry.Runtime runtime=new VoiceModelRegistry.Runtime("sherpa-onnx","2.0.4","arm64-v8a",AAR_SHA);
        String config=digest(fields(ADAPTER,"nemo_transducer","cpu",4,16000,80,"greedy_search",
            "one-complete-window","no-artificial-tail","no-vad","no-segmentation","raw-token-starts-only",
            ParakeetOfflineWindow.MAX_SAMPLES,1,ParakeetOfflineWindow.MAX_TOKENS));
        // Logical decoded/worker cap only. Native process RSS/thermal/ABI not
        // qualified; no inferred memory or speed guarantee from this metadata.
        return new Descriptor(Kind.ASR,MODEL,REVISION,"nemo-transducer-tdt",ADAPTER,Mode.BOUNDED_OFFLINE,config,runtime,
            Collections.singleton("en"),Input.PCM_MONO_16K_FLOAT32,Output.TOKEN_STARTS_ONLY_V1,"CC-BY-4.0",Arrays.asList(
                asset("encoder.int8.onnx",Role.MODEL_DATA,131113202,"0f35509ddeb9b39002fb077d979a9fe74f06eb0bc4dd5c34f512f82e5111d657"),
                asset("decoder.int8.onnx",Role.MODEL_DATA,3955863,"f7c331c5504c2e593c76ed22b728e3f554af6c4a383dde862e719ced08b1da19"),
                asset("joiner.int8.onnx",Role.MODEL_DATA,1411403,"bf7dff69e9f2cdbe9943d70da358f38b361c115ba0105bae7e908e0d6ec782f6"),
                asset("tokens.txt",Role.TOKEN_TABLE,9953,"450e56bd2f036fe5b6aa821865838cc5aa9d8b0106134ce9a9ba0664abe6cd10")
            ),ParakeetOfflineWindow.MAX_SAMPLES,1,128L*1024*1024,ParakeetOfflineWindow.MAX_TOKENS,Qualification.CANDIDATE);
    }
}
