package com.inpersonmeetkit.app;

import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/**
 * Candidate-independent R2 quality evidence binding. Metadata only: no release
 * authority, signature, model execution, owner consent or runtime qualification.
 * The independently reviewed expected binding must not be copied from a result.
 * ASR R2 metrics only; diarization requires its own future reviewed policy.
 */
final class VoiceModelQualityEvidence {
    static final String SCHEMA = "voice-quality-receipt-draft-v2";
    static final String POLICY = "he-en-meeting-quality-draft-v2";
    enum OutputMode {
        CONTINUOUS("continuous-start-only"), ADAPTIVE_REVIEW("adaptive-review-draft");
        final String wire;
        OutputMode(String value){wire=value;}
    }
    private static final Set<String> DIGESTS = Collections.unmodifiableSet(new TreeSet<>(Arrays.asList(
        "model_sha","runtime_sha","execution_sha","pack_sha","source_tree_sha256","package_sha",
        "protocol_sha","smoke_manifest_sha","human_suite_manifest_sha","reference_manifest_sha",
        "development_disjoint_receipt_sha","scorer_sha","normalization_sha","device_protocol_sha")));
    static final class ExpectedBinding {
        private final SortedMap<String,String> fields;
        final String digest;
        private ExpectedBinding(SortedMap<String,String> exact)throws Exception {
            fields=Collections.unmodifiableSortedMap(new TreeMap<>(exact));
            digest=hex(java.security.MessageDigest.getInstance("SHA-256").digest(canonicalBytes()));
        }
        /** Canonical sorted ASCII JSON, fixed keys, restricted ASCII values only.
         * Body format matches the R2 host verifier's exact expected binding bytes. */
        byte[] canonicalBytes(){
            StringBuilder b=new StringBuilder("{");boolean first=true;
            for(Map.Entry<String,String> item:fields.entrySet()){
                if(!first)b.append(',');first=false;
                b.append('"').append(item.getKey()).append("\":\"").append(item.getValue()).append('"');
            }
            return b.append('}').toString().getBytes(StandardCharsets.US_ASCII);
        }
    }
    /** Inputs other than descriptor/runtime identity must be independently
     * reviewed exact digests. In particular execution_sha binds actual geometry,
     * configuration, adapter/schema, flush and preprocessing; descriptor alone
     * is not evidence that adaptive composition or a target device ran. */
    static ExpectedBinding expected(Descriptor d,String explicitLanguage,OutputMode output,
                                    Map<String,String> independentlyExpectedDigests)throws Exception{
        need(d!=null&&d.kind==Kind.ASR&&d.output==Output.TOKEN_STARTS_ONLY_V1&&
            "arm64-v8a".equals(d.runtime.abi)&&d.input==Input.PCM_MONO_16K_FLOAT32,
            "quality_descriptor_scope");
        need(("he".equals(explicitLanguage)||"en".equals(explicitLanguage))&&
            d.languages.contains(explicitLanguage)&&output!=null,"quality_language_scope");
        need((output==OutputMode.CONTINUOUS&&d.mode==Mode.CONTINUOUS_STREAMING)||
            (output==OutputMode.ADAPTIVE_REVIEW&&d.mode==Mode.BOUNDED_OFFLINE),"quality_geometry_scope");
        need(independentlyExpectedDigests!=null&&independentlyExpectedDigests.size()==DIGESTS.size()
            &&independentlyExpectedDigests.keySet().equals(DIGESTS),"quality_binding_fields");
        SortedMap<String,String> exact=new TreeMap<>();
        for(String key:DIGESTS)exact.put(key,sha(independentlyExpectedDigests.get(key)));
        need(d.digest.equals(exact.get("model_sha"))&&d.runtime.digest.equals(exact.get("runtime_sha")),
            "quality_descriptor_identity");
        exact.put("language",explicitLanguage); exact.put("abi",d.runtime.abi); exact.put("output_mode",output.wire);
        return new ExpectedBinding(exact);
    }
}
