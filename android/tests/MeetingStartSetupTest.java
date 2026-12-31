package com.inpersonmeetkit.app;

import java.time.Instant;
import java.time.ZoneId;
import java.util.Locale;

public final class MeetingStartSetupTest {
    private static int count;
    private static void same(String expected,String actual){count++;if(!java.util.Objects.equals(expected,actual))throw new AssertionError("case "+count);}
    public static void main(String[] args){
        long time=Instant.parse("2026-12-30T15:41:00Z").toEpochMilli();
        same("Meeting-2026-12-30-17-41",MeetingStartSetup.defaultTitle(time,ZoneId.of("Asia/Jerusalem")));
        same("Meeting-2026-12-30-10-41",MeetingStartSetup.defaultTitle(time,ZoneId.of("America/New_York")));
        same("Meeting-2027-01-01-01-00",MeetingStartSetup.defaultTitle(Instant.parse("2026-12-31T23:00:00Z").toEpochMilli(),ZoneId.of("Asia/Jerusalem")));
        same("Meeting-2026-07-01-03-00",MeetingStartSetup.defaultTitle(Instant.parse("2026-07-01T00:00:00Z").toEpochMilli(),ZoneId.of("Asia/Jerusalem")));
        Locale before=Locale.getDefault();try{Locale.setDefault(Locale.forLanguageTag("ar-EG"));same("Meeting-2026-12-30-17-41",MeetingStartSetup.defaultTitle(time,ZoneId.of("Asia/Jerusalem")));}finally{Locale.setDefault(before);}
        same(null,MeetingStartSetup.normalizedTitle(null));same(null,MeetingStartSetup.normalizedTitle(""));same(null,MeetingStartSetup.normalizedTitle(" \t\n\r"));same(null,MeetingStartSetup.normalizedTitle("\u00a0\u2003\u202f"));same(null,MeetingStartSetup.normalizedTitle("\u200b\u200f\u2060"));
        same("Budget review",MeetingStartSetup.normalizedTitle("  Budget review \t"));same("פגישה עם דורית",MeetingStartSetup.normalizedTitle("\u2003פגישה עם דורית\u00a0"));
        same("Planning 🚀",MeetingStartSetup.normalizedTitle(" Planning 🚀 "));same("a  b",MeetingStartSetup.normalizedTitle("a  b"));
        same(null,MeetingStartSetup.normalizedTitle("\u034f"));same(null,MeetingStartSetup.normalizedTitle("\ufe0f"));same(null,MeetingStartSetup.normalizedTitle(" \u034f\ufe0f\u200d "));
        same(null,MeetingStartSetup.normalizedTitle("\u20dd"));same(null,MeetingStartSetup.normalizedTitle("\u093e"));same(null,MeetingStartSetup.normalizedTitle("\u05b0\u05b7"));
        same("פְּגִישָׁה",MeetingStartSetup.normalizedTitle(" פְּגִישָׁה "));same("A\u0301",MeetingStartSetup.normalizedTitle(" A\u0301 "));same("☕\ufe0f",MeetingStartSetup.normalizedTitle(" ☕\ufe0f "));
        String max=new String(new char[240]).replace('\0','a');same(max,MeetingStartSetup.normalizedTitle(max));same(null,MeetingStartSetup.normalizedTitle(max+"x"));
        System.out.println("MeetingStartSetup: "+count+" local title checks passed");
    }
}
