package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import static com.inpersonmeetkit.app.SpeakerTimelinePolicyTest.*;

/** Actual temp-file persistence using a controlled host Store contract. Native
 * Android SQLite transaction, fsync, schema/descriptor authority are separate gates. */
public final class PrivateSpeakerAliasCoreTest {
 static final String E="55555555-5555-4555-8555-555555555555";
 static SpeakerTimelineSidecar.Timeline timeline(String owner,String version)throws Exception{return timeline(owner,B,version);}
 static SpeakerTimelineSidecar.Timeline timeline(String owner,String meeting,String version)throws Exception{
  String t="one two three";long frames=64000;
  SpeakerTimestampAdapter.Result words=SpeakerTimestampAdapter.capture(t,new String[]{"▁one","▁two","▁three"},new float[]{0,1,2},frames);
  SpeakerTimelineSidecar.Expected e=new SpeakerTimelineSidecar.Expected(owner,A,meeting,1,hash('a'),version,
    model("asr.synthetic","1",SpeakerTimelineSidecar.OutputContract.TOKEN_START_V1),model("diar.synthetic","1",SpeakerTimelineSidecar.OutputContract.DIARIZATION_SPAN_V1),hash('d'),Arrays.asList(new SpeakerTimelineSidecar.ExpectedSegment(C,t,frames),new SpeakerTimelineSidecar.ExpectedSegment(D,t,frames)));
  // Cluster 2 has a unique span but no unique timed word support (last word unaligned): reject naming.
  SpeakerTimelineSidecar.Section a=new SpeakerTimelineSidecar.Section(C,words.words,Arrays.asList(sp(0,0,16000),sp(1,16000,32000),sp(2,32000,64000)));
  SpeakerTimelineSidecar.Section b=new SpeakerTimelineSidecar.Section(D,words.words,Arrays.asList(sp(0,0,16000),sp(1,16000,32000),sp(2,16000,32000),sp(3,32000,64000)));
  return SpeakerTimelineSidecar.decode(e,SpeakerTimelineSidecar.encode(e,Arrays.asList(a,b),LIVE),LIVE);
 }
 static SpeakerReviewSelection.Scope scope(SpeakerTimelineSidecar.Timeline t,long g){SpeakerTimelineSidecar.Expected e=t.expected;return new SpeakerReviewSelection.Scope(e.owner,e.installation,e.meeting,e.epoch,e.witness,e.textResult,g);}
 static class Authority implements PrivateSpeakerAliasCore.Authority {
  final SpeakerReviewSelection.Scope exact;final SpeakerTimelineSidecar.Timeline t;volatile boolean active=true;
  Authority(SpeakerTimelineSidecar.Timeline t,long g){this.t=t;exact=scope(t,g);}
  public void requireCurrent(SpeakerReviewSelection.Scope s,SpeakerTimelineSidecar.Timeline v)throws IOException{if(!active||s!=exact||v!=t)throw new IOException("stale");}
 }
 static class Disk implements PrivateSpeakerAliasCore.Store {
  final Path root;int writes;boolean uncertain;volatile CountDownLatch entered,release;
  Disk(Path p){root=p;}
  Path path(String key){if(!SpeakerTimelineSidecar.digest(key))throw new IllegalArgumentException();return root.resolve(key);}
  public synchronized byte[] read(String key)throws IOException{Path p=path(key);return Files.exists(p)?Files.readAllBytes(p):null;}
  public synchronized boolean compareAndSet(String k,byte[] expected,byte[] next,SpeakerAlignmentPolicy.Check gate)throws Exception{
   if(!Arrays.equals(read(k),expected))return false;gate.current();
   Path stage=root.resolve("stage");Files.write(stage,next);
   try{
    if(entered!=null){entered.countDown();if(!release.await(3,TimeUnit.SECONDS))throw new IOException("test_timeout");}
    gate.current();Files.move(stage,path(k),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);writes++;
    if(uncertain)throw new IOException("uncertain");return Arrays.equals(read(k),next);
   }finally{Files.deleteIfExists(stage);}
  }
 }
 static PrivateSpeakerAliasCore open(Authority a,Disk d)throws Exception{return PrivateSpeakerAliasCore.open(a.exact,a.t,a,d,true);}
 static SpeakerAliasModel.Key find(List<SpeakerReviewPresenter.Row> rows,String segment,int speaker){for(SpeakerReviewPresenter.Row r:rows)if(r.key.segment.equals(segment)&&r.key.speaker==speaker)return r.key;throw new AssertionError("missing row");}
 static String name(List<SpeakerReviewPresenter.Row> rows,String segment,int speaker){for(SpeakerReviewPresenter.Row r:rows)if(r.key.segment.equals(segment)&&r.key.speaker==speaker)return r.localAlias;throw new AssertionError();}
 public static void main(String[] args)throws Exception {
  Path dir=Files.createTempDirectory("private-speaker-host");Disk disk=new Disk(dir);SpeakerTimelineSidecar.Timeline t=timeline(E,hash('b'));
  try {
   Authority first=new Authority(t,1);
   denied(()->PrivateSpeakerAliasCore.open(first.exact,t,first,disk,false));yes(disk.writes==0);
   PrivateSpeakerAliasCore a=open(first,disk);List<SpeakerReviewPresenter.Row> rows=a.page(0);
   SpeakerAliasModel.Key k=find(rows,C,0),onlySample=find(rows,C,2);yes(a.canName(k)&&!a.canName(onlySample));
   // Same numeric cluster in distinct section has a separate positive key.
   yes(a.canName(find(rows,D,0))&&!a.canName(find(rows,D,3)));
   for(SpeakerReviewPresenter.Row row:rows)if(row.key.segment.equals(D)&&row.key.speaker!=0)yes(!a.canName(row.key));
   denied(()->a.assign(onlySample,"synthetic wrong",true,0));yes(disk.writes==0);a.close();
   Authority second=new Authority(t,2);PrivateSpeakerAliasCore b=open(second,disk);rows=b.page(0);
   SpeakerAliasModel.Key old=find(rows,C,0),other=find(rows,C,1);
   rows=b.assign(old,"Example English",true,0);rows=b.assign(other,"דובר בדוי",true,0);
   yes(name(rows,C,0).equals("Example English")&&name(rows,C,1).equals("דובר בדוי")&&name(rows,D,0)==null&&disk.writes==2);b.close();
   Authority third=new Authority(t,3);PrivateSpeakerAliasCore c=open(third,disk);rows=c.page(0);
   yes(name(rows,C,0).equals("Example English")&&name(rows,C,1).equals("דובר בדוי"));
   denied(()->c.assign(old,"stale issuer",true,0));yes(disk.writes==2);c.close();
   Authority fourth=new Authority(t,4);PrivateSpeakerAliasCore d=open(fourth,disk);SpeakerAliasModel.Key current=find(d.page(0),C,0);
   denied(()->d.assign(current,"unsaved",false,0));yes(disk.writes==2);d.close();
   // Wrong owner and version cannot reopen prior aliases, even with same cluster IDs.
   SpeakerTimelineSidecar.Timeline changedVersion=timeline(E,hash('f')),changedOwner=timeline(C,hash('b')),changedMeeting=timeline(E,D,hash('b'));
   for(SpeakerTimelineSidecar.Timeline changed:Arrays.asList(changedVersion,changedOwner,changedMeeting)){
     PrivateSpeakerAliasCore otherCore=open(new Authority(changed,5),disk);yes(name(otherCore.page(0),C,0)==null);otherCore.close();
   }
   denied(()->PrivateSpeakerAliasCore.open(fourth.exact,changedVersion,fourth,disk,true));
   PrivateSpeakerAliasCore d1=open(new Authority(t,6),disk),d2=open(new Authority(t,7),disk);
   SpeakerAliasModel.Key c1=find(d1.page(0),C,0),c2=find(d2.page(0),C,0);
   CountDownLatch go=new CountDownLatch(1);AtomicInteger accepted=new AtomicInteger(),held=new AtomicInteger();
   Thread a1=new Thread(()->{try{go.await();d1.assign(c1,null,true,0);accepted.incrementAndGet();}catch(Exception fail){held.incrementAndGet();}});
   Thread a2=new Thread(()->{try{go.await();d2.assign(c2,null,true,0);accepted.incrementAndGet();}catch(Exception fail){held.incrementAndGet();}});
   a1.start();a2.start();go.countDown();a1.join(4000);a2.join(4000);yes(!a1.isAlive()&&!a2.isAlive()&&accepted.get()==1&&held.get()==1&&disk.writes==3);
   PrivateSpeakerAliasCore latest=open(new Authority(t,8),disk);yes(name(latest.page(0),C,0)==null&&name(latest.page(0),C,1).equals("דובר בדוי"));latest.close();
   PrivateSpeakerAliasCore retiring=open(new Authority(t,9),disk);SpeakerAliasModel.Key r=find(retiring.page(0),C,1);
   disk.entered=new CountDownLatch(1);disk.release=new CountDownLatch(1);AtomicBoolean rejected=new AtomicBoolean();
   Thread worker=new Thread(()->{try{retiring.assign(r,null,true,0);}catch(Exception fail){rejected.set(true);}});
   worker.start();yes(disk.entered.await(3,TimeUnit.SECONDS));retiring.retire();disk.release.countDown();worker.join(4000);yes(rejected.get()&&disk.writes==3);disk.entered=null;disk.release=null;
   PrivateSpeakerAliasCore u=open(new Authority(t,10),disk);SpeakerAliasModel.Key uk=find(u.page(0),C,1);disk.uncertain=true;
   denied(()->u.assign(uk,null,true,0));disk.uncertain=false;yes(disk.writes==4);
   PrivateSpeakerAliasCore reopened=open(new Authority(t,11),disk);yes(name(reopened.page(0),C,1)==null);reopened.close();
   String scope=PrivateSpeakerAliasCore.scopeDigest(scope(t,12),t.identity);
   byte[] raw=disk.read(scope);yes(PrivateSpeakerAliasCore.decode(scope,raw).revision==4);
   byte[] corrupted=raw.clone();corrupted[10]^=1;Files.write(disk.path(scope),corrupted);
   denied(()->open(new Authority(t,12),disk));yes(Arrays.equals(corrupted,disk.read(scope)));
   denied(()->PrivateSpeakerAliasCore.decode(scope,new byte[PrivateSpeakerAliasCore.MAX_BYTES+1]));
   denied(()->PrivateSpeakerAliasCore.decode(PrivateSpeakerAliasCore.scopeDigest(scope(changedOwner,1),changedOwner.identity),raw));
   for(String invalid:Arrays.asList("  ","\u200f","\u05b0","bad\nname",String.join("",Collections.nCopies(81,"x"))))
      denied(()->PrivateSpeakerAliasCore.encode(scope,new PrivateSpeakerAliasCore.Snapshot(5,Collections.singletonMap(C+":0",invalid))));
   byte[] bad=PrivateSpeakerAliasCore.encode(scope,new PrivateSpeakerAliasCore.Snapshot(5,Collections.singletonMap(C+":2","unverified")));
   Files.write(disk.path(scope),bad);denied(()->open(new Authority(t,13),disk));yes(Arrays.equals(bad,disk.read(scope)));
   System.out.println("PRIVATE_SPEAKER_ALIAS_CORE PASS "+checks);
  }finally{try(DirectoryStream<Path> files=Files.newDirectoryStream(dir)){for(Path p:files)Files.deleteIfExists(p);}Files.deleteIfExists(dir);}
 }
}
