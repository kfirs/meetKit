package com.inpersonmeetkit.app;

import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

public final class SpeakerDiarizationCandidateTest {
    static int checks;
    static void yes(boolean x){checks++;if(!x)throw new AssertionError("diarization_candidate_"+checks);}
    public static void main(String[] args)throws Exception{
        Descriptor d=SpeakerDiarizationCandidate.descriptor();
        yes(!SpeakerDiarizationCandidate.productAvailable());
        yes(d.kind==Kind.DIARIZATION&&d.output==Output.SPEAKER_SPANS_ANONYMOUS_V1&&d.qualification==Qualification.CANDIDATE);
        yes(d.input==Input.PCM_MONO_16K_FLOAT32&&d.mode==Mode.DIARIZATION_WINDOWS);
        yes(d.languages.equals(new TreeSet<>(Arrays.asList("en","he"))));
        yes(d.frames==14400000L&&d.segments==1&&d.workingBytes==300L*1024*1024&&d.maxItems==16000);
        yes(d.runtime.abi.equals("arm64-v8a")&&d.runtime.version.equals("2.0.4")&&d.runtime.artifactSha.equals(SpeakerDiarizationCandidate.AAR_SHA));
        yes(d.assets.size()==5&&d.assets.get("pyannote-segmentation-3.0.int8.onnx").sha.equals(SpeakerDiarizationCandidate.SEGMENTATION_SHA));
        yes(d.assets.get("3dspeaker-eres2net-base.onnx").sha.equals(SpeakerDiarizationCandidate.EMBEDDING_SHA));
        long modelBytes=0;int licenses=0,notices=0;
        for(Asset a:d.assets.values()){
            if(a.role==Role.MODEL_DATA)modelBytes+=a.bytes;
            if(a.role==Role.LICENSE)licenses++;
            if(a.role==Role.NOTICE)notices++;
        }
        yes(modelBytes==SpeakerDiarizationCandidate.MODEL_BYTES&&licenses==2&&notices==1);
        yes(d.packBytes==modelBytes+1061+11357+1351&&d.digest.equals(SpeakerDiarizationCandidate.descriptor().digest));
        // Existing registry remains read-only ASR catalog, no diarization candidate discovery or grant.
        yes(VoiceModelCatalog.forExplicitLanguage(Kind.DIARIZATION,"en").isEmpty());
        yes(VoiceModelCatalog.forExplicitLanguage(Kind.DIARIZATION,"he").isEmpty());
        for(Descriptor existing:VoiceModelCatalog.candidates())yes(existing.kind==Kind.ASR&&!existing.digest.equals(d.digest)&&existing.qualification==Qualification.CANDIDATE);
        System.out.println("SPEAKER_DIARIZATION_CANDIDATE checks="+checks+" descriptor="+d.digest+" metadata only, no registry/worker grant");
    }
}
