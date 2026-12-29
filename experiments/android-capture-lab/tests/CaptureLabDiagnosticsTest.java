package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.CaptureLabDiagnostics.*;
final class CaptureLabDiagnosticsTest{
    static int checks;
    static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    public static void main(String[] args){
        CaptureLabDiagnostics d=new CaptureLabDiagnostics();
        check(d.display().equals("Phase: IDLE"));
        d.at(Step.AAC_PACKET);d.fact(Fact.FIRST_PACKET_PTS_US,-32000);d.fact(Fact.LAST_PACKET_BYTES,100);
        d.failureCurrent(new java.io.IOException("invalid_aac_packet"));
        d.failure(Step.AAC_CLEANUP,new IllegalStateException("/private/user/audio-name-123"));
        check(d.brief().equals("First hold: AAC_PACKET / AAC_PACKET_INVALID"));
        String text=d.display();
        check(text.contains("LAST_PACKET_BYTES: 100")&&text.contains("FIRST_PACKET_PTS_US: -32000"));
        check(text.contains("Last hold: AAC_CLEANUP / ANDROID_STATE")&&!text.contains("private")&&!text.contains("audio-name-123"));
        d.fact(Fact.DECODED_MS,Long.MAX_VALUE);check(!d.display().contains("DECODED_MS"));
        check(classify(new java.io.IOException("invalid_media_duration"))==Cause.CANONICAL_DURATION);
        check(classify(new java.io.IOException("duration_disagreement"))==Cause.AAC_DURATION_DISAGREEMENT);
        check(classify(new java.io.IOException("unvalidated_recorder_stop"))==Cause.RECORDER_STOP_NOT_FINALIZED);
        check(classify(new java.io.IOException("arbitrary e-mail john@example.com"))==Cause.IO_OTHER);
        check(classify(new SecurityException("permission with identifier"))==Cause.ANDROID_SECURITY);
        check(classify(new IllegalArgumentException("unexpected raw path"))==Cause.ANDROID_ARGUMENT);
        CaptureLabInputSignals s=new CaptureLabInputSignals(x->d.failure(Step.INPUT_SIGNAL,x.reason()));
        s.executor().execute(()->s.delivered(true,true));s.stopping();s.close();
        try{check(!s.drain(2000)&&s.reason()==Cause.INPUT_SILENCED);}catch(InterruptedException e){throw new AssertionError(e);}
        check(d.display().contains("Last hold: INPUT_SIGNAL / INPUT_SILENCED")&&d.brief().contains("AAC_PACKET_INVALID"));
        byte[] receipt=d.receipt(Outcome.REVIEW_REQUIRED,Durable.SEALED);
        String restored=renderReceipt(receipt);
        check(restored.contains("UI result: REVIEW_REQUIRED")&&restored.contains("journal state: SEALED")&&!restored.contains("private"));
        CaptureLabDiagnostics empty=new CaptureLabDiagnostics();check(renderReceipt(empty.receipt(Outcome.NOT_STARTED,Durable.UNKNOWN)).contains("journal state: UNKNOWN"));
        try{renderReceipt("MKCD1\nREVIEW_REQUIRED\nSEALED\nIDLE\n-\n-\n-\n-\nsecret=John@example.com\n".getBytes(java.nio.charset.StandardCharsets.US_ASCII));throw new AssertionError("unexpected receipt");}catch(IllegalArgumentException expected){checks++;}
        try{renderReceipt(new byte[4097]);throw new AssertionError("unexpected receipt");}catch(IllegalArgumentException expected){checks++;}
        System.out.println("CaptureLabDiagnosticsTest: "+checks+" privacy and cause checks; no device.");
    }
}
