package com.inpersonmeetkit.app;

import java.util.UUID;

/** Platform-free decisions used by capture, recovery and delivery. */
final class FoundationPolicy {
    private FoundationPolicy(){}
    static boolean validId(String s){try{return UUID.fromString(s).toString().equals(s);}catch(Exception e){return false;}}
    static boolean validAsset(String name){
        return name!=null&&name.length()==40&&validId(name.substring(0,36))&&(name.endsWith(".m4a")||name.endsWith(".jpg"));
    }
    static boolean canBegin(String action,String state,boolean hasMeeting,boolean ownsMeeting,boolean recorderPresent,boolean consent){
        return consent&&!recorderPresent&&(("start".equals(action)&&"starting".equals(state)&&!hasMeeting)||
            ("resume".equals(action)&&"paused".equals(state)&&ownsMeeting));
    }
    /** Independent from camera/UI busy state: exact live microphone can always be paused. */
    static boolean pauseAvailable(String activeMeeting,String microphoneMeeting){
        return validId(activeMeeting)&&activeMeeting.equals(microphoneMeeting);
    }
    static boolean canPause(String state,boolean ownsMeeting,boolean microphoneActive){
        return "recording".equals(state)&&ownsMeeting&&microphoneActive;
    }
    static boolean abandoned(String state,boolean serviceRunning,boolean launchPending){
        return !serviceRunning&&!launchPending&&!"finished".equals(state)&&!"interrupted".equals(state);
    }
    static boolean uploadEligible(String state,boolean optedIn,boolean recoveryRequired,boolean openSegment,String delivery){
        return "finished".equals(state)&&optedIn&&!recoveryRequired&&!openSegment&&"pending".equals(delivery);
    }
    static boolean waitForSeal(String state,boolean serviceRunning,boolean activeMeeting){
        return "finishing".equals(state)&&serviceRunning&&activeMeeting;
    }
    static boolean acceptedServerState(String state){
        return "queued".equals(state)||"processing".equals(state)||"ready".equals(state)||"processing_failed".equals(state);
    }
    static int nextJobId(int next,int legacy){
        if(next<=0||next==Integer.MAX_VALUE)throw new IllegalArgumentException("Job IDs exhausted");
        return next==legacy?nextJobId(next+1,legacy):next;
    }
}
