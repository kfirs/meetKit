package com.inpersonmeetkit.app;
import java.time.Instant;
public final class MeetingElapsedDisplayTest {
    private static int n;private static void eq(String expected,String actual){n++;if(!expected.equals(actual))throw new AssertionError("elapsed case "+n);}
    public static void main(String[] ignored){
        String start="2026-12-29T22:00:00Z",other="2026-12-29T22:01:00Z";long wall=Instant.parse(start).toEpochMilli();MeetingElapsedDisplay x=new MeetingElapsedDisplay();
        eq("--:--",x.observe("",start,wall,0,true));
        eq("--:--",x.observe("one",start,wall,0,false));
        eq("00:05",x.observe("one",start,wall+5000,10000,true));
        eq("00:08",x.observe("one",start,wall+8000,13000,true));
        eq("--:--",x.observe("one",start,wall+9000,14000,false));
        eq("00:10",x.observe("one",start,wall+10000,15000,true));
        eq("--:--",x.observe("one",start,wall+24000,16000,true)); // wall jump
        eq("--:--",x.observe("one",start,wall+12000,17000,true)); // sticky, no fake recovery
        eq("1:00:00",x.observe("two",start,wall+3600000,18000,true));
        eq("--:--",x.observe("two",other,wall+3601000,19000,true)); // changed journal timestamp
        eq("--:--",x.observe("three",other,wall,20000,true)); // future
        eq("--:--",x.observe("four","invalid",wall,21000,true));
        eq("--:--",x.observe("five",null,wall,22000,true));
        eq("00:00",x.observe("six",start,wall,23000,true));
        eq("--:--",x.observe("six",start,wall+1000,22000,true)); // monotonic reversal
        eq("--:--",x.observe("seven",start,wall+8L*24*60*60*1000,24000,true)); // unreasonable age
        eq("00:01",x.observe("eight",start,wall+1000,25000,true));
        System.out.println(n+" meeting elapsed display cases passed");
    }
}
