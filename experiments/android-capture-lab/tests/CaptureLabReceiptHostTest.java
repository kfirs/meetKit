package com.inpersonmeetkit.app;

import android.content.Context;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import static com.inpersonmeetkit.app.CaptureLabDiagnostics.*;
import static com.inpersonmeetkit.app.CaptureLabSession.*;

/** Isolated host AtomicFile double. No Android service, owner or microphone. */
final class CaptureLabReceiptHostTest{
    static int checks;
    static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("capture-lab-receipt-host-");
        try{
            Context context=new Context(root.toFile());
            check(CaptureLabDiagnosticReceipt.read(context).contains("No stopped diagnostic"));
            Run first=newRun(new Gesture());first.diagnostics.at(Step.JOURNAL_SEAL);
            first.diagnostics.failure(Step.JOURNAL_SEAL,new java.io.IOException("invalid_media_duration"));
            first.diagnostics.fact(Fact.VERIFIED_SEGMENTS,2);
            check(CaptureLabDiagnosticReceipt.save(context,first,Outcome.REVIEW_REQUIRED,Durable.SEALED));
            String result=CaptureLabDiagnosticReceipt.read(context);
            check(result.contains("UI result: REVIEW_REQUIRED")&&result.contains("journal state: SEALED")&&result.contains("CANONICAL_DURATION"));
            check(!Files.exists(root.resolve("capture-owner-v1.json")));
            first.terminal=true;Run next=newRun(new Gesture());check(next!=null);
            check(!CaptureLabDiagnosticReceipt.save(context,first,Outcome.SEALED,Durable.SEALED));
            check(CaptureLabDiagnosticReceipt.read(context).equals(result));
            next.diagnostics.at(Step.START_GESTURE);
            check(CaptureLabDiagnosticReceipt.save(context,next,Outcome.NOT_STARTED,Durable.UNKNOWN));
            check(CaptureLabDiagnosticReceipt.read(context).contains("journal state: UNKNOWN"));
            Files.write(root.resolve("capture-lab-last-diagnostic-v1.txt"),"private-path: /owner@example.com/private.m4a".getBytes(StandardCharsets.US_ASCII));
            String invalid=CaptureLabDiagnosticReceipt.read(context);check(invalid.contains("unavailable or invalid")&&!invalid.contains("owner@example.com"));
            System.out.println("CaptureLabReceiptHostTest: "+checks+" isolated fake AtomicFile checks.");
        }finally{try(java.util.stream.Stream<Path> s=Files.walk(root)){s.sorted(java.util.Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(java.io.IOException ignored){}});}}
    }
}
