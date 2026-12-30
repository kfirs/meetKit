package com.inpersonmeetkit.app;

import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.format.DecimalStyle;
import java.util.Locale;

/** Local draft title only. Does not establish consent, agent identity or a transfer grant. */
final class MeetingStartSetup {
    static final int MAX_TITLE=240; // Android EditText UTF-16 limit, not a routing identity.
    private static final DateTimeFormatter FORMAT=DateTimeFormatter.ofPattern("'Meeting-'uuuu-MM-dd-HH-mm",Locale.ROOT).withDecimalStyle(DecimalStyle.STANDARD);
    static String defaultTitle(long epochMs,ZoneId localZone){return FORMAT.withZone(localZone).format(Instant.ofEpochMilli(epochMs));}
    private static boolean space(int cp){return Character.isWhitespace(cp)||Character.isSpaceChar(cp);}
    static String normalizedTitle(String raw){
        if(raw==null||raw.length()>MAX_TITLE)return null;
        int from=0,to=raw.length();while(from<to){int cp=raw.codePointAt(from);if(!space(cp))break;from+=Character.charCount(cp);}
        while(to>from){int cp=raw.codePointBefore(to);if(!space(cp))break;to-=Character.charCount(cp);}
        if(from==to)return null;
        boolean visible=false;for(int i=from;i<to;){int cp=raw.codePointAt(i),kind=Character.getType(cp);if(!space(cp)&&kind!=Character.FORMAT&&kind!=Character.CONTROL&&kind!=Character.SURROGATE&&kind!=Character.NON_SPACING_MARK&&kind!=Character.ENCLOSING_MARK&&kind!=Character.COMBINING_SPACING_MARK){visible=true;break;}i+=Character.charCount(cp);}
        return visible?raw.substring(from,to):null;
    }
    private MeetingStartSetup(){}
}
