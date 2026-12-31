package com.inpersonmeetkit.app;

import java.time.ZoneId;
import java.util.Locale;

/** Host patterns are fixtures, not Android ICU/CLDR or TalkBack runtime evidence. */
public final class LocalDateLabelTest {
    private static int checks;
    private static final String UNKNOWN="Time not verified";
    private static final String ISO="2026-12-30T20:45:00Z";
    private static final Locale HE=Locale.forLanguageTag("he-IL");
    private static final ZoneId JERUSALEM=ZoneId.of("Asia/Jerusalem");
    private static final ZoneId UTC=ZoneId.of("UTC");
    private static void check(boolean ok){checks++;if(!ok)throw new AssertionError("check "+checks);}
    private static String fixture(Locale locale,String skeleton){
        if(!"yMMMdHm".equals(skeleton)&&!"yMMMdhm".equals(skeleton))throw new AssertionError("unexpected skeleton");
        String date=locale.equals(HE)?"d MMM y":"MMM d, y";
        return date+(skeleton.equals("yMMMdHm")?" HH:mm":" h:mm a");
    }
    private static String label(String time,ZoneId zone,Locale locale,boolean clock24){
        return LocalDateLabel.format(time,zone,locale,clock24,LocalDateLabelTest::fixture,UNKNOWN);
    }
    public static void main(String[] args){
        check(label(ISO,UTC,Locale.US,true).equals("Dec 30, 2026 20:45"));
        check(label(ISO,UTC,Locale.US,false).equals("Dec 30, 2026 8:45 PM"));
        check(label(ISO,JERUSALEM,Locale.US,true).equals("Dec 30, 2026 22:45"));
        check(label(ISO,JERUSALEM,Locale.US,false).equals("Dec 30, 2026 10:45 PM"));
        check(label(ISO,JERUSALEM,HE,true).endsWith("22:45"));
        check(label(ISO,JERUSALEM,HE,false).contains("10:45"));
        check(!label(ISO,JERUSALEM,HE,true).equals(label(ISO,JERUSALEM,Locale.US,true)));
        check(label("2026-06-30T22:30:00Z",JERUSALEM,Locale.US,true).equals("Jul 1, 2026 01:30"));
        check(label("2026-12-31T23:30:00Z",JERUSALEM,Locale.US,true).equals("Jan 1, 2027 01:30"));
        check(label(ISO,ZoneId.of("+05:30"),Locale.US,true).equals("Dec 31, 2026 02:15"));
        check(label("2026-03-26T23:59:00Z",JERUSALEM,Locale.US,true).endsWith("01:59"));
        check(label("2026-03-27T00:00:00Z",JERUSALEM,Locale.US,true).endsWith("03:00"));
        for(String invalid:new String[]{null,"","2026-12-30","yesterday","2026-02-30T01:00:00Z","+1000000000-01-01T00:00:00Z"})check(label(invalid,UTC,HE,true).equals(UNKNOWN));
        check(label(ISO,null,HE,true).equals(UNKNOWN));check(label(ISO,UTC,null,true).equals(UNKNOWN));
        check(LocalDateLabel.format(ISO,UTC,HE,true,(l,s)->null,"השעה לא אומתה").equals("השעה לא אומתה"));
        check(LocalDateLabel.format(ISO,UTC,HE,false,(l,s)->{throw new IllegalArgumentException();},UNKNOWN).equals(UNKNOWN));
        check(ISO.equals("2026-12-30T20:45:00Z")); // unchanged immutable original input
        System.out.println("Local date label: "+checks+" checks passed");
    }
}
