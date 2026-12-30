package com.inpersonmeetkit.app;

/** Compact display-only projection of the existing exact observed status line. */
final class ProductCaptureIndicator {
    private ProductCaptureIndicator(){}
    static String fromObserved(String status){return fromObserved(status,false);}
    static String fromObserved(String status,boolean needsReview){
        if(status==null)return "Mic status: uncertain";
        needsReview=needsReview||status.contains("\nCapture diagnostic:")||status.contains("Meeting data unavailable.");
        int split=status.indexOf('\n');String line=split<0?status:status.substring(0,split);
        switch(line){
            case "Microphone recording":return needsReview?"Mic on · Review needed":"REC · Mic on";
            case "Paused · microphone off":return needsReview?"Mic off · Review needed":"Break · Mic off";
            case "Microphone stopped · saving segment":return needsReview?"Mic off · Review needed":"Mic off · Saving audio";
            case "Microphone stopped · saving meeting":return needsReview?"Mic off · Review needed":"Mic off · Saving meeting";
            case "Microphone not observed":return needsReview?"Mic not observed · Review needed":"Mic not observed";
            case "Interrupted · review local evidence":return "Interrupted · Review needed";
            default:return needsReview?"Mic uncertain · Review needed":"Mic status: uncertain";
        }
    }
}
