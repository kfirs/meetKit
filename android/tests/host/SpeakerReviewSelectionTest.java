package com.inpersonmeetkit.app;
import java.util.*;
import static com.inpersonmeetkit.app.SpeakerTimelinePolicyTest.*;
public final class SpeakerReviewSelectionTest {
 public static void main(String[] args)throws Exception{
  String text="one two three";long n=64000;
  SpeakerTimestampAdapter.Result raw=SpeakerTimestampAdapter.capture(text,new String[]{"▁one","▁two","▁three"},new float[]{0,1,2},n);
  SpeakerTimelineSidecar.Expected e=expected(C,hash('b'),Collections.singletonList(new SpeakerTimelineSidecar.ExpectedSegment(D,text,n)));
  SpeakerTimelineSidecar.Section section=new SpeakerTimelineSidecar.Section(D,raw.words,Arrays.asList(sp(0,0,32000),sp(1,16000,32000)));
  SpeakerTimelineSidecar.Timeline t=SpeakerTimelineSidecar.decode(e,SpeakerTimelineSidecar.encode(e,Collections.singletonList(section),LIVE),LIVE);
  SpeakerReviewSelection.Scope scope=new SpeakerReviewSelection.Scope(e.owner,e.installation,e.meeting,e.epoch,e.witness,e.textResult,1);
  final boolean[] live={true};final int[] opens={0};
  SpeakerReviewSelection.Binding binding=new SpeakerReviewSelection.Binding(){
    public boolean current(SpeakerReviewSelection.Scope s){return live[0]&&s==scope;}
    public SpeakerTimelineSidecar.Timeline openExisting(SpeakerReviewSelection.Scope s){opens[0]++;return t;}
  };
  SpeakerReviewSelection none=new SpeakerReviewSelection(scope,null);yes(!none.available());denied(()->none.open(true));yes(opens[0]==0);
  SpeakerReviewSelection selected=new SpeakerReviewSelection(scope,binding);
  denied(()->selected.open(false));yes(opens[0]==0);
  SpeakerReviewSelection.Page p=selected.open(true);
  yes(opens[0]==1&&p.rows.size()==1&&p.unknownWords==2&&p.overlapWords==1);
  SpeakerAliasModel.Key k=p.rows.get(0).key;
  p=selected.assign(k,"Dana",true,0);yes(p.rows.get(0).displayLabel.endsWith(" · Dana"));
  selected.retire();denied(()->selected.page(0));yes(!selected.available());
  SpeakerReviewSelection stale=new SpeakerReviewSelection(scope,binding);live[0]=false;denied(()->stale.open(true));live[0]=true;yes(!stale.available());
  SpeakerReviewSelection.Scope wrong=new SpeakerReviewSelection.Scope(e.owner,e.installation,e.meeting,e.epoch,e.witness,hash('e'),2);
  SpeakerReviewSelection.Binding wrongBinding=new SpeakerReviewSelection.Binding(){public boolean current(SpeakerReviewSelection.Scope s){return true;}public SpeakerTimelineSidecar.Timeline openExisting(SpeakerReviewSelection.Scope s){return t;}};
  denied(()->new SpeakerReviewSelection(wrong,wrongBinding).open(true));
  SpeakerReviewSelection.Scope wrongEpoch=new SpeakerReviewSelection.Scope(e.owner,e.installation,e.meeting,e.epoch+1,e.witness,e.textResult,2);
  denied(()->new SpeakerReviewSelection(wrongEpoch,wrongBinding).open(true));
  System.out.println("SpeakerReviewSelectionTest PASS "+checks);
 }
}
