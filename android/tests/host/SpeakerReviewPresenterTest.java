package com.inpersonmeetkit.app;
import java.util.*;
import static com.inpersonmeetkit.app.SpeakerTimelinePolicyTest.*;
public final class SpeakerReviewPresenterTest {
 public static void main(String[] args)throws Exception{
  String text="one two three";long n=4*16000;
  SpeakerTimestampAdapter.Result raw=SpeakerTimestampAdapter.capture(text,new String[]{"▁one","▁two","▁three"},new float[]{0,1.0f,2.0f},n);
  SpeakerTimelineSidecar.Expected e=expected(C,hash('b'),Arrays.asList(new SpeakerTimelineSidecar.ExpectedSegment(C,text,n),new SpeakerTimelineSidecar.ExpectedSegment(D,text,n)));
  SpeakerTimelineSidecar.Section s=new SpeakerTimelineSidecar.Section(C,raw.words,Arrays.asList(sp(0,0,32000),sp(1,16000,32000)));
  SpeakerTimelineSidecar.Section s2=new SpeakerTimelineSidecar.Section(D,raw.words,Collections.singletonList(sp(0,0,32000)));
  SpeakerTimelineSidecar.Timeline t=SpeakerTimelineSidecar.decode(e,SpeakerTimelineSidecar.encode(e,Arrays.asList(s,s2),LIVE),LIVE);
  SpeakerReviewPresenter p=new SpeakerReviewPresenter(t,LIVE),other=new SpeakerReviewPresenter(t,LIVE);
  List<SpeakerReviewPresenter.Row> rows=p.page(t.identity,0,LIVE);
  yes(rows.size()==2&&rows.get(0).anonymousLabel.equals("Section 1 · Speaker 1")&&rows.get(1).anonymousLabel.equals("Section 2 · Speaker 1"));
  yes(rows.get(0).canListen&&rows.get(0).startFrame==0&&rows.get(0).endFrame==16000);
  yes(rows.get(0).sampleText.equals("one")&&!rows.get(0).sampleText.contains("two"));
  List<SpeakerReviewPresenter.Turn> turns=p.turns(t.identity,0,0,LIVE);
  yes(turns.size()==3&&turns.get(1).reason==SpeakerAlignmentPolicy.Reason.OVERLAP&&turns.get(1).label.contains("overlapping"));
  yes(turns.get(2).reason==SpeakerAlignmentPolicy.Reason.TIMING_UNAVAILABLE&&turns.get(2).startFrame==-1);
  SpeakerAliasModel.Key key=rows.get(0).key;
  denied(()->p.listen(t.identity,key,false,LIVE));
  SpeakerAliasModel.Preview preview=p.listen(t.identity,key,true,LIVE);
  yes(p.listenCurrent(t.identity,preview,LIVE));
  denied(()->other.listen(t.identity,key,true,LIVE));
  denied(()->p.name(t.identity,key,"Dana",false,LIVE));
  p.name(t.identity,key,"Dana",true,LIVE);
  yes(p.page(t.identity,0,LIVE).get(0).displayLabel.endsWith(" · Dana"));
  yes(p.page(t.identity,0,LIVE).get(1).displayLabel.equals("Section 2 · Speaker 1"));
  yes(p.turns(t.identity,0,0,LIVE).get(0).label.endsWith(" · Dana"));
  yes(p.turns(t.identity,0,0,LIVE).get(1).label.contains("Unknown"));
  p.name(t.identity,key,null,true,LIVE);
  yes(p.page(t.identity,0,LIVE).get(0).displayLabel.equals("Section 1 · Speaker 1"));
  denied(()->p.page(t.identity,-1,LIVE));
  denied(()->p.turns(t.identity,0,4,LIVE));
  denied(()->p.page(t.identity,0,()->{throw new java.io.IOException("cancel");}));
  p.retire();denied(()->p.listenCurrent(t.identity,preview,LIVE));
  System.out.println("SpeakerReviewPresenterTest PASS "+checks);
 }
}
