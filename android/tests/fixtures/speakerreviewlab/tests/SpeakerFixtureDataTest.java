package com.inpersonmeetkit.app;
public final class SpeakerFixtureDataTest {
 static int n;static void yes(boolean b){if(!b)throw new AssertionError("check "+n);n++;}
 public static void main(String[] args)throws Exception{
  SpeakerReviewSelection.Scope s=SpeakerFixtureData.scope(1);
  final boolean[] active={true};final int[] calls={0};
  SpeakerReviewSelection.Binding b=new SpeakerReviewSelection.Binding(){
   public boolean current(SpeakerReviewSelection.Scope x){return active[0]&&x==s;}
   public SpeakerTimelineSidecar.Timeline openExisting(SpeakerReviewSelection.Scope x)throws Exception{calls[0]++;return SpeakerFixtureData.create(()->{if(!current(x))throw new IllegalStateException();});}
  };
  SpeakerReviewSelection f=new SpeakerReviewSelection(s,b);
  yes(calls[0]==0);
  SpeakerReviewSelection.Page p=f.open(true);
  yes(calls[0]==1&&p.rows.size()==3&&p.unknownWords==3&&p.overlapWords==1);
  yes(p.rows.get(0).anonymousLabel.equals("Section 1 · Speaker 1")&&p.rows.get(0).sampleText.contains("Approve"));
  yes(p.rows.get(1).anonymousLabel.equals("Section 1 · Speaker 2"));
  yes(p.rows.get(2).anonymousLabel.equals("Section 2 · Speaker 1"));
  SpeakerAliasModel.Key key=p.rows.get(0).key;
  p=f.assign(key,"Example Alex",true,0);yes(p.rows.get(0).displayLabel.endsWith("Example Alex"));
  yes(!p.rows.get(2).displayLabel.contains("Example Alex"));
  p=f.assign(key,null,true,0);yes(p.rows.get(0).displayLabel.equals(p.rows.get(0).anonymousLabel));
  f.assign(key,"Example Alex",true,0);active[0]=false;f.retire();
  try{f.page(0);throw new AssertionError();}catch(IllegalStateException expected){n++;}
  yes(!f.available());f.close();
  active[0]=true;SpeakerReviewSelection another=new SpeakerReviewSelection(s,b);p=another.open(true);
  yes(p.rows.get(0).displayLabel.equals(p.rows.get(0).anonymousLabel));another.close();
  System.out.println("SPEAKER_FIXTURE_DATA PASS "+n);
 }
}
