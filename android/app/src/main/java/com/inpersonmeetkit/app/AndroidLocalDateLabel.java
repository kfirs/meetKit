package com.inpersonmeetkit.app;

import android.content.Context;
import android.text.format.DateFormat;
import android.text.BidiFormatter;
import java.time.ZoneId;
import java.util.Locale;

/** Unwired presentation adapter. Activity integration is reviewed separately. */
final class AndroidLocalDateLabel {
    private AndroidLocalDateLabel(){}
    private static Locale locale(Context c){return c.getResources().getConfiguration().getLocales().get(0);}
    static String format(Context context,String instant){
        Locale locale=locale(context);
        boolean use24Hour=DateFormat.is24HourFormat(context);
        int unknownId=context.getResources().getIdentifier("local_time_unverified","string",context.getPackageName());
        String unknown=unknownId==0?"Time not verified":context.getString(unknownId);
        return LocalDateLabel.format(instant,ZoneId.systemDefault(),locale,use24Hour,DateFormat::getBestDateTimePattern,unknown);
    }
    private static String text(Context c,String key,String fallback,Object... args){
        int id=c.getResources().getIdentifier(key,"string",c.getPackageName());
        return id==0?String.format(locale(c),fallback,args):c.getString(id,args);
    }
    /** These wrappers affect presentation only; stored title/evidence strings remain exact. */
    static String started(Context c,String instant){
        BidiFormatter bidi=BidiFormatter.getInstance(locale(c));
        return text(c,"local_date_started","Started: %1$s",bidi.unicodeWrap(format(c,instant)));
    }
    static String evidence(Context c,String label,String instant){
        BidiFormatter bidi=BidiFormatter.getInstance(locale(c));
        return text(c,"local_evidence_date","%1$s · %2$s",bidi.unicodeWrap(label==null?"":label),bidi.unicodeWrap(format(c,instant)));
    }
}
