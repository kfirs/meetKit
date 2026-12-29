package com.inpersonmeetkit.app;
import java.util.*;
/** Device-like lifecycle double: released native recorder rejects unregister. */
final class CaptureLabRecorderTeardownTest {
 static int checks;
 static void check(boolean test){if(!test)throw new AssertionError("check "+checks);checks++;}
 static final class Recorder {
   boolean stopped, released, failDetach, failRelease; int faults;
   final List<String> calls=new ArrayList<>();
   void stop(){calls.add("stop");stopped=true;}
   void detach(){calls.add("detach");if(released||!stopped||failDetach)throw new IllegalStateException("invalid native recorder state");}
   void release(){calls.add("release");if(failRelease)throw new IllegalStateException("release_uncertain");released=true;}
   void fault(RuntimeException e){faults++;calls.add("fault");}
 }
 public static void main(String[] args){
   Recorder original=new Recorder();original.stop();original.release();
   try{original.detach();throw new AssertionError("old order accepted");}catch(IllegalStateException expected){checks++;}
   Recorder fixed=new Recorder();fixed.stop();
   CaptureLabRecorderTeardown.detachThenRelease(fixed::detach,fixed::release,fixed::fault);
   check(fixed.released&&fixed.faults==0&&fixed.calls.equals(Arrays.asList("stop","detach","release")));
   Recorder failure=new Recorder();failure.stop();failure.failDetach=true;
   CaptureLabRecorderTeardown.detachThenRelease(failure::detach,failure::release,failure::fault);
   check(failure.released&&failure.faults==1&&failure.calls.equals(Arrays.asList("stop","detach","fault","release")));
   Recorder unknown=new Recorder();unknown.stop();unknown.failRelease=true;
   try{CaptureLabRecorderTeardown.detachThenRelease(unknown::detach,unknown::release,unknown::fault);throw new AssertionError("release uncertainty was suppressed");}catch(IllegalStateException expected){checks++;}
   check(!unknown.released&&unknown.calls.equals(Arrays.asList("stop","detach","release")));
   Recorder both=new Recorder();both.stop();both.failDetach=true;both.failRelease=true;
   try{CaptureLabRecorderTeardown.detachThenRelease(both::detach,both::release,both::fault);throw new AssertionError("release uncertainty was suppressed");}catch(IllegalStateException expected){checks++;}
   check(!both.released&&both.faults==1&&both.calls.equals(Arrays.asList("stop","detach","fault","release")));
   System.out.println("CaptureLabRecorderTeardownTest: "+checks+" native-lifecycle double checks; no hardware.");
 }
}
