package com.inpersonmeetkit.app;
/** Presentation gate only. An unknown or stale observation cannot authorize decoration. */
final class LivingCaptureOrbState {
    private LivingCaptureOrbState(){}
    static boolean willPulse(String status,boolean active,boolean uncertain,boolean foreground,boolean animationsEnabled){
        return active&&!uncertain&&foreground&&animationsEnabled&&status!=null&&status.startsWith("Microphone recording\n")&&!status.contains("\nCapture diagnostic:")&&!status.contains("Meeting data unavailable.");
    }
}
