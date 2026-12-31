package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptAdmissionSpike.*;
import java.util.concurrent.atomic.AtomicInteger;
/** Synthetic-only admission/commit order; no actual files, UI or hardware. */
public final class LegacyTranscriptAdmissionSpikeTest {
 static int n;interface Call{void run()throws Exception;}static void yes(boolean b){if(!b)throw new AssertionError();n++;}static void reject(Call c)throws Exception{try{c.run();throw new AssertionError();}catch(Exception e){n++;}}
 static NativeReleaseEvidence proof(JobToken j,boolean d,boolean r,boolean p){Selection s=j.selected;return new NativeReleaseEvidence(j,s.installation,s.meeting,s.key,s.generation,d,r,p);}
 static NativeReleaseEvidence proof(JobToken j){return proof(j,true,true,true);}
 public static void main(String[] args)throws Exception{
  Permit p=LegacyTranscriptSelectionSpikeTest.permit();CurrentAuthority authority=x->LegacyTranscriptSelectionSpikeTest.snapshot(LegacyTranscriptSelectionSpikeTest.fixture());Selection s=bind(p,authority);LegacyTranscriptAdmissionSpike g=new LegacyTranscriptAdmissionSpike();AtomicInteger published=new AtomicInteger();
  yes(g.requestCapture(false,true).status==CaptureStatus.UNAVAILABLE);yes(g.requestCapture(true,false).status==CaptureStatus.UNAVAILABLE);
  CaptureDecision c=g.requestCapture(true,true);yes(c.status==CaptureStatus.RESERVED&&c.token!=null);reject(()->g.begin(s,p,authority,true));reject(()->g.releaseCapture(c.token,false));g.releaseCapture(c.token,true);
  reject(()->g.begin(s,p,authority,false));JobToken job=g.begin(s,p,authority,true);g.claimWorker(job);reject(()->g.claimWorker(job));yes(g.current(job)&&g.processing());reject(()->g.begin(s,p,authority,true));reject(()->g.releaseJob(job));reject(()->g.commitIfCurrent(job,p,authority,x->{published.incrementAndGet();return new CommitReceipt(x.key,x.sourceDigest);}));yes(published.get()==0&&!g.nativeReleased(job)&&g.processing());
  CaptureDecision waiting=g.requestCapture(true,true);yes(waiting.status==CaptureStatus.CANCEL_PROCESSING_AND_TAP_AGAIN&&waiting.token==null&&!g.current(job)&&g.processing());reject(()->g.commitIfCurrent(job,p,authority,x->{published.incrementAndGet();return new CommitReceipt("bad","bad");}));yes(published.get()==0);g.markNativeReleased(job,proof(job));yes(g.nativeReleased(job)&&g.processing());reject(()->g.commitIfCurrent(job,p,authority,x->{published.incrementAndGet();return new CommitReceipt(x.key,x.sourceDigest);}));g.releaseJob(job);
  CaptureDecision newCapture=g.requestCapture(true,true);yes(newCapture.status==CaptureStatus.RESERVED&&newCapture.token!=c.token);reject(()->g.releaseCapture(c.token,true));g.releaseCapture(newCapture.token,true);
  JobToken never=g.begin(s,p,authority,true);reject(()->g.retireUnstarted(never));g.cancel(never);g.retireUnstarted(never);yes(!g.processing());
  JobToken fresh=g.begin(s,p,authority,true);g.claimWorker(fresh);reject(()->g.retireUnstarted(fresh));g.cancel(job);yes(g.current(fresh));reject(()->g.releaseJob(job));reject(()->g.markNativeReleased(job,proof(job)));reject(()->g.markNativeReleased(fresh,proof(job)));yes(g.current(fresh)&&!g.restartRequired()&&!g.nativeReleased(fresh));reject(()->g.markNativeReleased(fresh,new NativeReleaseEvidence(fresh,s.installation,s.meeting,"wrong",s.generation,true,true,true)));g.markNativeReleased(fresh,proof(fresh));yes(g.nativeReleased(fresh)&&g.processing());reject(()->g.markNativeReleased(fresh,proof(fresh)));reject(()->g.releaseJob(fresh));reject(()->g.commitIfCurrent(fresh,p,x->null,k->new CommitReceipt("bad","bad")));yes(g.current(fresh));
  yes(g.commitIfCurrent(fresh,p,authority,x->{published.incrementAndGet();return new CommitReceipt(x.key,x.sourceDigest);}).key.equals(s.key));yes(g.committed(fresh)&&published.get()==1);reject(()->g.commitIfCurrent(fresh,p,authority,x->new CommitReceipt(x.key,x.sourceDigest)));g.cancel(fresh);yes(g.committed(fresh)&&!g.current(fresh));g.releaseJob(fresh);
  JobToken unknown=g.begin(s,p,authority,true);g.claimWorker(unknown);g.markNativeReleased(unknown,proof(unknown));reject(()->g.commitIfCurrent(unknown,p,authority,x->new CommitReceipt("wrong",x.sourceDigest)));yes(g.commitUnknown(unknown)&&!g.current(unknown)&&!g.committed(unknown));reject(()->g.commitIfCurrent(unknown,p,authority,x->new CommitReceipt(x.key,x.sourceDigest)));g.releaseJob(unknown);
  JobToken lost=g.begin(s,p,authority,true);g.claimWorker(lost);g.markNativeReleased(lost,proof(lost));reject(()->g.commitIfCurrent(lost,p,authority,x->{throw new java.io.IOException("synthetic uncertain disk write");}));yes(g.commitUnknown(lost)&&!g.current(lost));g.releaseJob(lost);
  for(int part=0;part<4;part++){
    LegacyTranscriptAdmissionSpike bad=new LegacyTranscriptAdmissionSpike();JobToken poison=bad.begin(s,p,authority,true);bad.claimWorker(poison);
    NativeReleaseEvidence evidence=part==3?null:proof(poison,part!=0,part!=1,part!=2);
    reject(()->bad.markNativeReleased(poison,evidence));yes(bad.restartRequired()&&bad.processing()&&!bad.current(poison)&&!bad.nativeReleased(poison));
    reject(()->bad.commitIfCurrent(poison,p,authority,x->{published.incrementAndGet();return new CommitReceipt(x.key,x.sourceDigest);}));yes(published.get()==1);
    reject(()->bad.releaseJob(poison));yes(bad.requestCapture(true,true).status==CaptureStatus.RESTART_REQUIRED);reject(()->bad.begin(s,p,authority,true));
  }
  System.out.println("UNBOUND_LOCAL_ADMISSION checks="+n);
 }
}
