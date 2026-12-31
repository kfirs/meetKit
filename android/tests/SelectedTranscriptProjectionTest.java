package com.inpersonmeetkit.app;
import java.util.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpikeTest.A;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpikeTest.B;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpikeTest.OTHER;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpikeTest.*;
public final class SelectedTranscriptProjectionTest {
 public static void main(String[] args)throws Exception{
  try(Case c=new Case()){
   Result r=c.run();
   SelectedTranscriptProjection first=SelectedTranscriptProjection.fromCurrent(r,r.key,Collections.singletonList(A));
   SelectedTranscriptProjection second=SelectedTranscriptProjection.fromCurrent(r,r.key,Collections.singletonList(B));
   SelectedTranscriptProjection both=SelectedTranscriptProjection.fromCurrent(r,r.key,Arrays.asList(A,B));
   yes(!r.shareable&&!r.wholeMeetingComplete&&first.language.equals("he")&&first.meeting.equals(r.meeting)&&first.installation.equals(r.installation));
   yes(!first.version.equals(second.version)&&!first.version.equals(both.version)&&first.seal.equals(both.seal));
   yes(both.text.equals("synthetic text\n\nsynthetic text")&&both.segmentIds.equals(Arrays.asList(A,B)));
   yes(first.same(SelectedTranscriptProjection.fromCurrent(r,r.key,Collections.singletonList(A))));
   reject(()->SelectedTranscriptProjection.fromCurrent(r,"bad",Collections.singletonList(A)));
   reject(()->SelectedTranscriptProjection.fromCurrent(r,r.key,Collections.emptyList()));
   reject(()->SelectedTranscriptProjection.fromCurrent(r,r.key,Arrays.asList(A,A)));
   reject(()->SelectedTranscriptProjection.fromCurrent(r,r.key,Arrays.asList(B,A)));
   reject(()->SelectedTranscriptProjection.fromCurrent(r,r.key,Collections.singletonList(OTHER)));
   List<Segment> empty=new ArrayList<>(r.ordered);empty.set(0,new Segment(A,4,16000,1,4,"  "));
   reject(()->SelectedTranscriptProjection.fromCurrent(new Result(c.s,empty,12),r.key,Collections.singletonList(A)));
   List<Segment> changed=new ArrayList<>(r.ordered);changed.set(0,new Segment(A,4,16000,1,4,"changed actual text"));
   yes(!first.same(SelectedTranscriptProjection.fromCurrent(new Result(c.s,changed,12),r.key,Collections.singletonList(A))));
  }
  System.out.println("SELECTED_TRANSCRIPT_PROJECTION checks="+checks);
 }
}
