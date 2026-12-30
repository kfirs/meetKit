package com.inpersonmeetkit.app;

import java.util.function.Consumer;

/** Native handle must still be valid while its callback is detached.
 * Caller has already attempted physical stop. Release ALWAYS runs. */
final class CaptureLabRecorderTeardown {
    static void detachThenRelease(Runnable detach,Runnable release,Consumer<RuntimeException> detachedFailed){
        try{detach.run();}
        catch(RuntimeException e){detachedFailed.accept(e);}
        finally{release.run();}
    }
}
