package com.inpersonmeetkit.app;

import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Exact inert model candidate metadata. Never installed, loaded, granted, selected or registered.
 * CPU synthetic quality/cancellation gaps and upstream conversion review hold qualification. */
final class SpeakerDiarizationCandidate {
    static final String MODEL="pyannote3-int8-eres2net-base";
    static final String REVISION="seg197666131-embed766772087-observed-v1";
    static final String AAR_SHA="1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc";
    static final String SEGMENTATION_ARCHIVE_SHA="24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488"; // observed, no publisher digest
    static final String SEGMENTATION_SHA="d582f4b4c6b48205de7e0643c57df0df5615a3c176189be3fc461e9d18827b5d"; // observed
    static final String EMBEDDING_SHA="f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498"; // publisher match
    static final String ADAPTER="sherpa-diarization-optional-cpu1-v1";
    static final long MODEL_BYTES=41134268L;
    static boolean productAvailable(){return false;}
    /** Metadata only. English and Hebrew are intended explicit evaluation languages, not quality grants.
     * DIARIZATION_WINDOWS describes native segmentation windows over one bounded whole FloatArray,
     * not proof of streaming, cross-segment cluster identity or reliable cancellation. */
    static Descriptor descriptor()throws Exception{
        VoiceModelRegistry.Runtime rt=new VoiceModelRegistry.Runtime("sherpa-onnx","2.0.4","arm64-v8a",AAR_SHA);
        String cfg=digest(fields("meetmekit-diarization-optional-cpu1-v1","cpu",1,16000,"whole-float-array-single-segment",
            "window_shift_ratio","0.1","num_clusters",-1,"threshold","0.5","compute_confidence",false,"min_duration_on","0.3","min_duration_off","0.5"));
        return new Descriptor(Kind.DIARIZATION,MODEL,REVISION,"pyannote3-eres2net",ADAPTER,Mode.DIARIZATION_WINDOWS,cfg,rt,
            new HashSet<>(Arrays.asList("en","he")),Input.PCM_MONO_16K_FLOAT32,Output.SPEAKER_SPANS_ANONYMOUS_V1,"MIT-Apache-2.0",Arrays.asList(
            new Asset("pyannote-segmentation-3.0.int8.onnx",Role.MODEL_DATA,1540506L,SEGMENTATION_SHA),
            new Asset("3dspeaker-eres2net-base.onnx",Role.MODEL_DATA,39593762L,EMBEDDING_SHA),
            new Asset("pyannote-MIT.txt",Role.LICENSE,1061L,"14d7016ad68e7394d6e6b78d96cc2ae431c905287b89674cfdf021e79e62b8ba"),
            new Asset("3dspeaker-Apache-2.0.txt",Role.LICENSE,11357L,"c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4"),
            new Asset("diarization-candidate-NOTICES.txt",Role.NOTICE,1351L,"1a78e67cd6e12f0cdb00e77e11bf2752ce26e088aa21d5e4116cdb1e238db101")
        ),16000L*900,1,300L*1024*1024,16000,Qualification.CANDIDATE);
    }
}
