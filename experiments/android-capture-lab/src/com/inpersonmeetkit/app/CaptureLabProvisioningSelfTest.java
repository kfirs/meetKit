package com.inpersonmeetkit.app;

import android.content.Context;
import android.content.ContextWrapper;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import org.json.*;
import static com.inpersonmeetkit.app.CaptureLabSession.*;

/** Explicit no-mic proof: actual app root plus isolated synthetic journal. */
final class CaptureLabProvisioningSelfTest {
    private static void need(boolean test)throws IOException{if(!test)throw new IOException("selftest_invariant");}
    private static CanonicalCaptureLifecycle lane(CanonicalMeetingStore s)throws IOException{
        return new CanonicalCaptureLifecycle(s,CLOCK,new CanonicalCaptureLifecycle.Recorder(){
            public void start(File f){throw new AssertionError("selftest_no_mic");}
            public boolean stopAndRelease(){throw new AssertionError("selftest_no_mic");}
            public void emergencyRelease(){throw new AssertionError("selftest_no_mic");}
            public boolean microphoneActive(){return false;}
        },t->{throw new AssertionError("selftest_no_camera");},(f,k)->{throw new AssertionError("selftest_no_media");},Thread.currentThread());
    }
    static String run(Context context){
        String phase="TRUSTED_ROOT";boolean alias=false;Path temporary=null;String result;
        try{
            File provided=context.getFilesDir();File trusted=provided.getCanonicalFile();
            alias=!provided.getAbsoluteFile().equals(trusted);need(trusted.isDirectory());
            phase="ACTUAL_STORE_PROVISION";CanonicalMeetingStore actual=store(context);actual.initializeNewStore(true);
            need(CaptureOwnership.current(context).mode==CaptureOwnership.Mode.NONE);
            phase="ACTUAL_RUNTIME_PATH";lane(actual).verifyRuntimePath();
            phase="ISOLATED_JOURNAL";temporary=Files.createTempDirectory(trusted.toPath(),"capture-selftest-");
            final File sandbox=temporary.toFile();
            Context isolated=new ContextWrapper(context){@Override public File getFilesDir(){return sandbox;}};
            CanonicalMeetingStore test=store(isolated);test.initializeNewStore(true);lane(test).verifyRuntimePath();
            String id=UUID.randomUUID().toString();JSONObject view=test.createLocal(id,"Synthetic storage self-test",true,true);
            need(view.getInt("revision")==3&&CaptureOwnership.current(isolated).matches(CaptureOwnership.Mode.CANONICAL,id));
            test.note(id,3,UUID.randomUUID().toString(),"Synthetic storage probe");
            test.seal(id,4,true);
            need("SEALED".equals(test.readView(id).getString("status"))&&CanonicalMeetingStore.persistedSealed(isolated,id)&&CaptureOwnership.current(isolated).mode==CaptureOwnership.Mode.NONE);
            result="PASS · no microphone. Owner/schema, runtime path, synthetic journal and atomic readback verified.";
        }catch(Exception|AssertionError e){result="HOLD · "+phase+" / "+CaptureLabDiagnostics.classify(e).name()+". No microphone opened.";}
        if(temporary!=null){
            // Delete only the newly-created self-test tree, never real files.
            try(java.util.stream.Stream<Path> paths=Files.walk(temporary)){
                Path[] all=paths.sorted(Comparator.reverseOrder()).toArray(Path[]::new);
                for(Path p:all){need(p.startsWith(temporary)&&!Files.isSymbolicLink(p));}
                for(Path p:all)Files.delete(p);
            }catch(Exception e){result="HOLD · SELFTEST_CLEANUP. No microphone opened.";}
        }
        provisioningPassed=result.startsWith("PASS");
        return result+"\nTrusted Context root alias: "+alias;
    }
}
