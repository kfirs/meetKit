package com.inpersonmeetkit.app;

/** Exact qualification identity: never infer readiness from debuggable alone.
 * The normal app remains unavailable until recorder-to-ASR acceptance is earned. */
final class LocalFlowQualification {
    private LocalFlowQualification(){}
    static boolean admitted(String packageName,boolean debuggable){
        return debuggable&&"com.inpersonmeetkit.app.journeytest".equals(packageName);
    }
}
