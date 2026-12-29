package com.inpersonmeetkit.app;
public final class LivingCaptureOrbStateTest {
    private static int n;
    private static void require(boolean expected,String status,boolean active,boolean uncertain,boolean foreground,boolean enabled){
        n++;if(LivingCaptureOrbState.willPulse(status,active,uncertain,foreground,enabled)!=expected)throw new AssertionError("orb gate case "+n);
    }
    public static void main(String[] args){
        String live="Microphone recording\nRecording";
        require(true,live,true,false,true,true);
        require(false,live,false,false,true,true);
        require(false,live,true,true,true,true);
        require(false,live,true,false,false,true);
        require(false,live,true,false,true,false);
        require(false,"Paused · microphone off\nPaused",true,false,true,true);
        require(false,"Microphone stopped · saving meeting\nFinishing",true,false,true,true);
        require(false,"Microphone status unconfirmed · Pause available\nRecording",true,false,true,true);
        require(false,"Microphone not observed\nReady",true,false,true,true);
        require(false,live+"\nCapture diagnostic: failure",true,false,true,true);
        require(false,live+"\nMeeting data unavailable.",true,false,true,true);
        require(false,null,true,false,true,true);
        System.out.println(n+" living orb state gates passed");
    }
}
