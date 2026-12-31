package com.inpersonmeetkit.app;

import org.json.*;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;

/** Manual local processing settings. No automatic model selection/download or real-app activation. */
final class OfflineProcessingOptions {
    static void validateLanguage(String language)throws Exception{
        require("he".equals(language)||"en".equals(language)||"mixed".equals(language),"invalid_processing_language");
    }
    static JSONObject describe(String selected)throws Exception{
        if(selected!=null)validateLanguage(selected);
        JSONArray choices=new JSONArray();
        choices.put(new JSONObject().put("language","he").put("label","Hebrew").put("model_revision",MODEL_REVISION)
                .put("state","device_and_app_qualification_required").put("runtime_available",false)
                .put("runtime_status",LocalInstalledHebrewJob.availability("he").getString("state")).put("start_available",false));
        choices.put(new JSONObject().put("language","en").put("label","English").put("state","unqualified_model").put("start_available",false)
                .put("candidate_model_revision",EnglishModelCandidate.REVISION).put("candidate_model_bytes",EnglishModelCandidate.MODEL_BYTES)
                .put("candidate_model_type",EnglishModelCandidate.MODEL_TYPE).put("candidate_quality_and_device_qualification","pending")
                .put("runtime_available",EnglishModelCandidate.productAvailable()));
        choices.put(new JSONObject().put("language","mixed").put("label","Mixed Hebrew / English").put("state","unqualified_model").put("start_available",false));
        return new JSONObject().put("selected_language",selected==null?JSONObject.NULL:selected).put("choices",choices)
                .put("automatic_download",false).put("real_meeting_processing_available",false)
                .put("requires_explicit_integrity_check",true).put("requires_idle_owner_lease",true);
    }
    /** Exact existing pinned model bytes only. Success is integrity, not quality/device qualification. */
    static JSONObject verifyHebrewAssets(String selected,boolean explicitOwnerCheck,ModelAssets assets,SealedAacPcm.Cancellation cancel)throws Exception{
        require(explicitOwnerCheck,"explicit_model_check_required");require("he".equals(selected),"language_unqualified");
        verifyPinnedAssets(assets,cancel);
        return new JSONObject().put("integrity","verified").put("model_revision",MODEL_REVISION)
                .put("real_meeting_processing_available",false).put("device_qualification","pending");
    }
}
