package com.inpersonmeetkit.app;
import java.time.*;
import java.util.*;
final class AdaptiveCaptureLayoutTest {
    private static int n;
    private static void check(boolean yes){n++;if(!yes)throw new AssertionError("case "+n);}
    private static int ring(int width,int viewport,int measured,int currentBottom,boolean allowed){return AdaptiveCaptureLayout.ringSize(160,192,62,6,16,width,viewport,measured,currentBottom,allowed);}
    public static void main(String[] args){
        check(ring(328,450,160,402,true)==192); // exactly sufficient
        check(ring(328,449,160,402,true)==160);
        check(ring(327,1000,160,350,true)==160);
        check(ring(328,450,192,434,true)==192); // stable after enlargement
        check(ring(328,449,192,434,true)==160); // actual viewport shrank
        check(ring(328,900,160,350,false)==160); // large font or note editor
        check(ring(0,450,160,402,true)==160);
        check(ring(328,450,88,402,true)==160); // stale idle measure
        check(ring(328,450,160,0,true)==160);
        check(AdaptiveCaptureLayout.ringSize(320,384,124,12,32,656,900,320,804,true)==384);
        check(ring(Integer.MAX_VALUE,Integer.MAX_VALUE,160,Integer.MAX_VALUE,true)==160); // no overflow
        Instant observed=Instant.parse("2026-12-29T12:00:00Z");
        LivingEvidenceOrbit orbit=new LivingEvidenceOrbit("2026-12-29T10:00:00Z",observed);
        orbit.add("audio","2026-12-29T10:00:01Z");check(orbit.snapshot().isEmpty());
        orbit.add("photo","2026-12-29T10:00:12Z");
        orbit.add("note","2026-12-29T10:02:13Z");orbit.add("highlight","2026-12-29T10:10:00Z");
        List<LivingEvidenceOrbit.Marker> first=orbit.snapshot();check(first.size()==3);
        check(first.get(0).label(true).equals("Photo\n+00:12"));
        check(first.get(1).label(true).equals("Note\n+02:13"));
        check(first.get(2).description(true).equals("Persisted highlight entry, meeting elapsed 600 seconds including breaks"));
        check(first.get(0).label(false).equals("Photo\nTime ?"));
        orbit.add("note","2026-12-29T11:40:00Z");check(orbit.snapshot().get(3).label(true).equals("Note\n+1h40m"));
        orbit.add("photo","broken");check(orbit.snapshot().size()==4&&orbit.snapshot().get(0).type.equals("Note"));
        check(orbit.snapshot().get(3).label(true).equals("Photo\nTime ?"));
        orbit.add("note","2026-12-29T09:59:59Z");check(orbit.snapshot().get(3).seconds==null);
        orbit.add("highlight","2026-12-29T12:00:01Z");check(orbit.snapshot().get(3).seconds==null);
        check(first.size()==3);try{first.clear();throw new AssertionError("mutable evidence");}catch(UnsupportedOperationException yes){n++;}
        LivingEvidenceOrbit bad=new LivingEvidenceOrbit("bad",observed);bad.add("photo","2026-12-29T10:00:12Z");check(bad.snapshot().get(0).seconds==null);
        System.out.println("AdaptiveCaptureLayout and orbit markers: "+n+" checks passed");
    }
}
