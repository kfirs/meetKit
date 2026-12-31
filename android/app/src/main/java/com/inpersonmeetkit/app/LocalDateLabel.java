package com.inpersonmeetkit.app;

import java.text.SimpleDateFormat;
import java.time.Instant;
import java.time.ZoneId;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/** Display-only clock formatter. The pattern source is Android CLDR in the app,
 * but the pure formatting and error paths can be checked using host fixtures. */
final class LocalDateLabel {
    interface PatternSource { String bestPattern(Locale locale,String skeleton); }
    private LocalDateLabel(){}
    static String format(String value,ZoneId zone,Locale locale,boolean use24Hour,
                         PatternSource patterns,String unknown){
        try{
            if(value==null||zone==null||locale==null||patterns==null)return unknown;
            Instant instant=Instant.parse(value);
            String pattern=patterns.bestPattern(locale,use24Hour?"yMMMdHm":"yMMMdhm");
            if(pattern==null||pattern.isEmpty())return unknown;
            SimpleDateFormat formatter=new SimpleDateFormat(pattern,locale);
            Date date=Date.from(instant);
            TimeZone actual=TimeZone.getTimeZone(zone);
            // TimeZone can silently fall back to GMT; do not display an incorrect time.
            if(actual.getOffset(date.getTime())!=zone.getRules().getOffset(instant).getTotalSeconds()*1000)return unknown;
            formatter.setTimeZone(actual);
            return formatter.format(date);
        }catch(RuntimeException invalid){return unknown;}
    }
}
