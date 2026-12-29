package com.inpersonmeetkit.app;

/** Plain labels for observed legacy local metadata; never convert upload status into agent receipt. */
final class LivingProductState {
    static final int PAGE_SIZE=20,HISTORY_CAP=1000;
    static int pageIndex(int requested,int count){return Math.max(0,Math.min(requested,Math.max(0,count-1)/PAGE_SIZE));}
    static boolean uploadMatches(String approvedOrigin,String approvedKey,String savedOrigin,String savedKey,String enteredOrigin,boolean unsavedToken){
        try{return !unsavedToken&&!approvedOrigin.isEmpty()&&!approvedKey.isEmpty()&&approvedOrigin.equals(savedOrigin)&&approvedKey.equals(savedKey)&&approvedOrigin.equals(ServerOrigin.parse(enteredOrigin))&&approvedOrigin.equals(ServerOrigin.parse(savedOrigin));}
        catch(Exception invalid){return false;}
    }
    static boolean mustShowCapture(boolean active,boolean live,boolean starting){return active||live||starting;}
    static String captureStatus(String state,boolean actualMic,boolean available){
        if(actualMic)return "Microphone recording";
        if(!available)return "Capture status unavailable";
        if("pausing".equals(state))return "Microphone stopped · saving segment";
        if("finishing".equals(state))return "Microphone stopped · saving meeting";
        if("paused".equals(state))return "Paused · microphone off";
        if("interrupted".equals(state))return "Interrupted · review local evidence";
        if("recording".equals(state)||"starting".equals(state))return "Capture not confirmed · microphone not observed";
        return "Microphone not observed";
    }
    static String delivery(String s){
        if(s==null||s.isEmpty())return "Delivery status unavailable";
        if(s.startsWith("local ("))return "Local only · recovery required";
        if(s.equals("local"))return "Stored locally";
        if(s.equals("pending"))return "Upload pending";
        if(s.startsWith("blocked"))return "Upload blocked · review or retry";
        if(s.equals("processing"))return "Server processing reported · agent insights unverified";
        if(s.startsWith("uploaded (server accepted: ")&&s.endsWith(")"))return "Server upload reported · agent insights unverified";
        return "Delivery status unverified";
    }
}
