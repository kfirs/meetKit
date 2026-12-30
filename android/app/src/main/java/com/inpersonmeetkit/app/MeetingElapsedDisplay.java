package com.inpersonmeetkit.app;

import java.time.Instant;
import java.util.Locale;

/** Wall elapsed since the exact persisted meeting start, NOT recorded audio duration. Main-thread presentation only. */
final class MeetingElapsedDisplay {
    static final String UNKNOWN="--:--";
    private String meeting="",started="";private long firstWall,firstMono,firstElapsed;private boolean anchored,invalid;
    String observe(String id,String start,long wallMs,long monotonicMs,boolean trusted){
        if(id==null||id.isEmpty()){meeting="";started="";anchored=false;invalid=false;return UNKNOWN;}
        if(!id.equals(meeting)){meeting=id;started="";anchored=false;invalid=false;}
        if(invalid)return UNKNOWN;
        if(!trusted)return UNKNOWN;
        try{
            long persisted=Instant.parse(start).toEpochMilli();long elapsed=Math.subtractExact(wallMs,persisted);
            if(monotonicMs<0||elapsed<0||elapsed>7L*24*60*60*1000){invalid=true;return UNKNOWN;}
            if(!anchored){started=start;firstWall=wallMs;firstMono=monotonicMs;firstElapsed=elapsed;anchored=true;}
            long monoDelta=Math.subtractExact(monotonicMs,firstMono),wallDelta=Math.subtractExact(wallMs,firstWall);
            long skew=Math.subtractExact(wallDelta,monoDelta);
            if(!started.equals(start)||monoDelta<0||skew>2000||skew< -2000){invalid=true;return UNKNOWN;}
            // Use observed wall+monotonic anchor to avoid live clock jumps;
            // prior clock changes before the observation cannot be inferred.
            long seconds=Math.addExact(firstElapsed,monoDelta)/1000;
            if(seconds<0||seconds>7L*24*60*60){invalid=true;return UNKNOWN;}
            return seconds>=3600?String.format(Locale.ROOT,"%d:%02d:%02d",seconds/3600,(seconds%3600)/60,seconds%60):String.format(Locale.ROOT,"%02d:%02d",seconds/60,seconds%60);
        }catch(RuntimeException bad){invalid=true;return UNKNOWN;}
    }
}
