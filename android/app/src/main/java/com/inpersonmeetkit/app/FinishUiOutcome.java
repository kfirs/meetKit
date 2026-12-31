package com.inpersonmeetkit.app;
import java.time.*;
import java.time.format.*;
import java.util.Locale;
/** Presentation only: exact requested meeting state is read off the UI thread; no capture authority. */
final class FinishUiOutcome {
    static final String SAVING="Saving and verifying audio…";
    static String localWhen(String instant,ZoneId zone,Locale locale){
        try{return DateTimeFormatter.ofPattern("MMM d, uuuu, h:mm a",locale).format(Instant.parse(instant).atZone(zone));}
        catch(RuntimeException invalid){return "Time not verified";}
    }
    static String localTiming(String started,String finished,ZoneId zone,Locale locale){
        String result="Started: "+localWhen(started,zone,locale)+"\nFinished: "+localWhen(finished,zone,locale);
        // Wall elapsed only: pauses are included, no inferred audio duration.
        try{long seconds=Duration.between(Instant.parse(started),Instant.parse(finished)).getSeconds();
            if(seconds<0)return result;
            long h=seconds/3600,m=(seconds%3600)/60,s=seconds%60;
            return result+"\nElapsed: "+(h>0?h+"h ":"")+(m>0?m+"m ":"")+s+"s (includes breaks)";
        }catch(RuntimeException invalid){return result;}
    }
    static boolean terminal(String state,boolean running,boolean busy,boolean launching,boolean microphoneObserved){
        return !running&&!busy&&!launching&&!microphoneObserved&&("finished".equals(state)||"interrupted".equals(state));
    }
    static String evaluate(String state,boolean running,boolean busy,boolean launching,boolean microphoneObserved,long elapsed){
        if(running||busy||launching||microphoneObserved){
            if(busy&&!launching&&!microphoneObserved&&("finishing".equals(state)||"pausing".equals(state)))return SAVING;
            if(!busy&&!launching&&elapsed>=3000&&("recording".equals(state)||"paused".equals(state)||"interrupted".equals(state)))
                return "Finish not confirmed. Check microphone status; use Pause if active, then review the meeting.";
            return "";
        }
        if("finished".equals(state))return "Meeting saved locally. Open Meetings to review.";
        if("interrupted".equals(state))return "Finish interrupted. Review retained local media; no automatic upload.";
        if(elapsed>=3000)return "Finish could not be confirmed. Check Meetings for retained local media; do not clear app data.";
        return "";
    }
}
