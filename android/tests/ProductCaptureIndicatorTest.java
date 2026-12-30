package com.inpersonmeetkit.app;
final class ProductCaptureIndicatorTest {
 public static void main(String[] args){
  eq("Microphone recording\nREC details","REC · Mic on");eq("Paused · microphone off","Break · Mic off");eq("Microphone stopped · saving segment","Mic off · Saving audio");eq("Microphone stopped · saving meeting","Mic off · Saving meeting");eq("Microphone not observed","Mic not observed");eq("Interrupted · review local evidence","Interrupted · Review needed");eq("Microphone status unconfirmed · Pause available","Mic status: uncertain");eq("Capture not confirmed · microphone not observed","Mic status: uncertain");eq("Capture status unavailable","Mic status: uncertain");eq("unknown\nMicrophone recording","Mic status: uncertain");eq(null,"Mic status: uncertain");eq("Microphone recording\nCapture diagnostic: NOTICE_LOST","Mic on · Review needed");eq("Microphone recording\nMeeting data unavailable.","Mic on · Review needed");if(!"Mic on · Review needed".equals(ProductCaptureIndicator.fromObserved("Microphone recording\nReady",true)))throw new AssertionError("Review obscured");System.out.println("14 compact status projection checks PASS");
 }
 static void eq(String s,String expected){if(!expected.equals(ProductCaptureIndicator.fromObserved(s)))throw new AssertionError("Projection differs");}
}
