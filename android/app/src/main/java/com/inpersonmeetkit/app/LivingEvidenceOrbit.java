package com.inpersonmeetkit.app;
import java.time.*;
import java.util.*;
/** Selected active journal metadata only; no file bytes, content, identities or guessed timing. */
final class LivingEvidenceOrbit {
    static final int MAX=4;
    static final class Marker {
        final String type;final Long seconds;
        Marker(String type,Long seconds){this.type=type;this.seconds=seconds;}
        String label(boolean timingKnown){return type+"\n"+(timingKnown&&seconds!=null?"+"+offset(seconds):"Time ?");}
        String description(boolean timingKnown){return "Persisted "+(type.equals("Mark")?"highlight":type.toLowerCase(Locale.ROOT))+" entry"+(timingKnown&&seconds!=null?", meeting elapsed "+seconds+" seconds including breaks":", meeting elapsed unavailable");}
        private static String offset(long s){return s<3600?String.format(Locale.ROOT,"%02d:%02d",s/60,s%60):String.format(Locale.ROOT,"%dh%02dm",s/3600,(s%3600)/60);}
    }
    private final Instant start,observed;
    private final ArrayDeque<Marker> latest=new ArrayDeque<>();
    LivingEvidenceOrbit(String persistedStart,Instant observation){start=parse(persistedStart);observed=observation;}
    private static Instant parse(String raw){try{return Instant.parse(raw);}catch(RuntimeException e){return null;}}
    void add(String kind,String captured){
        String type="photo".equals(kind)?"Photo":"note".equals(kind)?"Note":"highlight".equals(kind)?"Mark":null;
        if(type==null)return;
        Long seconds=null;Instant time=parse(captured);
        if(start!=null&&observed!=null&&time!=null&&!time.isBefore(start)&&!time.isAfter(observed)){
            try{long s=Duration.between(start,time).getSeconds();if(s>=0&&s<360000)seconds=s;}catch(ArithmeticException ignored){}
        }
        if(latest.size()==MAX)latest.removeFirst();latest.addLast(new Marker(type,seconds));
    }
    List<Marker> snapshot(){return Collections.unmodifiableList(new ArrayList<>(latest));}
}
