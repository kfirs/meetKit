package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.VerifiedAudioCompletionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptAdmissionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpikeTest.*;
/** Synthetic bytes/fake codec/recognizer only; no actual JNI, meeting or Android service. */
public final class LegacyTranscriptWorkerSpikeTest {
 static int checks;interface Call{void run()throws Exception;}static void yes(boolean b){if(!b)throw new AssertionError();checks++;}static void reject(Call c)throws Exception{try{c.run();throw new AssertionError("expected rejection");}catch(Exception hold){checks++;}}
 static final class Authority implements TrustedAuthority {
  final File dir;final Seal seal;boolean active=true,deny=false;Runnable beforeCas=()->{};int cas;
  Authority(File synthetic,Seal seal){dir=synthetic;this.seal=seal;}
  public synchronized Snapshot current(Permit p)throws Exception{
   if(!active)return null;need(dir.getCanonicalFile().equals(dir)&&!Files.isSymbolicLink(dir.toPath()),"fixture_root");
   Path manifest=dir.toPath().resolve("meeting.json");need(Files.isRegularFile(manifest,LinkOption.NOFOLLOW_LINKS)&&Files.size(manifest)<=MAX_MANIFEST,"fixture_manifest");List<String> names=new ArrayList<>();try(DirectoryStream<Path> stream=Files.newDirectoryStream(dir.toPath())){for(Path f:stream){need(names.size()<MAX_DIRECTORY&&!Files.isSymbolicLink(f),"fixture_inventory");names.add(f.getFileName().toString());}}
   byte[] raw=Files.readAllBytes(manifest);return new Snapshot(INSTALL,MEETING,1,raw,names,seal);
  }
  public synchronized boolean currentLease(JobToken job){return active;}
  public synchronized <T>T withCurrent(Selection s,Permit p,CurrentWork<T> action)throws Exception{beforeCas.run();need(!deny&&active,"fixture_CAS_denied");requireSameAtCommit(s,p,this);cas++;return action.run(this);}
 }
 static final class FakeDecoder implements Decoder {
  boolean released=true,failClose,wrongFrames,wrongRate,wrongChannel,badOffset;int calls;Runnable mid=()->{};
  public Decoded decode(FileInputStream in,long bytes,Selection s,Gate g,Pcm sink)throws Exception{released=false;try{g.check();int frames=++calls==1?4:8;need(in.read()!=-1,"fake_empty");mid.run();g.check();sink.accept(badOffset?1:0,new float[frames]);return new Decoded(wrongFrames?frames+1:frames,wrongRate?44100:16000,wrongChannel?2:1,frames);}finally{released=!failClose;}}
  public boolean released(){return released;}
 }
 static final class FakeRuntime implements LegacyTranscriptWorkerSpike.Runtime {
  boolean healthy=true,packReleased=true,engineReleased=true,failEngineClose,failPackClose;int open,close,packClose;
  public boolean healthy(){return healthy;}
  public PackLease lease(Selection s,Gate g)throws Exception{g.check();packReleased=false;return new PackLease(){public Engine open(Selection exact,Gate guard)throws Exception{g.check();open++;engineReleased=false;return new Engine(){public void accept(float[] samples)throws Exception{g.check();}public String finish()throws Exception{g.check();return "synthetic text";}public void close()throws Exception{close++;engineReleased=!failEngineClose;if(failEngineClose)throw new IOException("fake uncertain release");}public boolean released(){return engineReleased;}};}public void close()throws Exception{packClose++;packReleased=!failPackClose;if(failPackClose)throw new IOException("fake lock release");}public boolean released(){return packReleased;}};}
 }
 static final class Case implements AutoCloseable {
  final Path temp;final File media,result;final Permit p=permit();final Selection s;final Authority auth;final LegacyTranscriptAdmissionSpike admission=new LegacyTranscriptAdmissionSpike();final FakeDecoder decoder=new FakeDecoder();final FakeRuntime runtime=new FakeRuntime();final LegacyTranscriptSidecarSpike sidecar;final JobToken job;final FixtureSource source;
  Case()throws Exception{this(0);}
  Case(int camera)throws Exception{temp=Files.createTempDirectory("synthetic-worker-");media=Files.createDirectory(temp.resolve("inputs")).toFile();result=Files.createDirectory(temp.resolve("sidecar")).toFile();byte[] one={1,2,3,4},two={5,6,7,8,9};Files.write(media.toPath().resolve(A+".m4a"),one);Files.write(media.toPath().resolve(B+".m4a"),two);
   JSONObject j=fixture();JSONArray a=new JSONArray().put(media(A,"audio").put("sha256",hash(one)).put("size_bytes",one.length)).put(media(B,"audio").put("sha256",hash(two)).put("size_bytes",two.length));j.put("items",a);
   Seal proof=atNormalFinish(INSTALL,MEETING,Arrays.asList(afterValidatedClose(A,A+".m4a",hash(one),one.length,4,16000,1,true,true,true),afterValidatedClose(B,B+".m4a",hash(two),two.length,8,16000,1,true,true,true)),true,true,true,true);
   j.put("audio_completion_v1",proof.receipt());
   if(camera!=0){j.put("recovery_required",true).put("delivery","local (recovery)").put("camera_original_upload_opt_in",false).put("retained_camera_sources",new JSONArray().put(VerifiedAudioCompletionSpikeTest.retained(PHOTO,false)));
    Files.write(media.toPath().resolve(PHOTO+".camera.tmp"),new byte[]{42,43});
    if(camera==1){a.put(media(PHOTO,"photo").put("sha256",hash(new byte[]{9})).put("size_bytes",1));Files.write(media.toPath().resolve(PHOTO+".jpg"),new byte[]{9});}
   }
   Files.write(media.toPath().resolve("meeting.json"),j.toString().getBytes(StandardCharsets.UTF_8));auth=new Authority(media,proof);s=bind(p,auth);job=admission.begin(s,p,auth,true);source=new FixtureSource(s,media);sidecar=new LegacyTranscriptSidecarSpike(result,INSTALL,MEETING);
  }
  Result run()throws Exception{return LegacyTranscriptWorkerSpike.run(job,p,admission,auth,source,decoder,runtime,sidecar);}
  boolean ready()throws Exception{return sidecar.reopenUnderCurrentAuthority(s)!=null;}
  public void close()throws IOException{try(java.util.stream.Stream<Path> paths=Files.walk(temp)){List<Path> files=new ArrayList<>();paths.forEach(files::add);files.sort(Comparator.reverseOrder());for(Path f:files)Files.deleteIfExists(f);}}
 }
 public static void main(String[] args)throws Exception{
  try(Case c=new Case()){
   c.auth.beforeCas=()->{yes(c.decoder.released&&c.runtime.engineReleased&&c.runtime.packReleased&&c.admission.nativeReleased(c.job));yes(c.admission.processing());};Result r=c.run();yes(r.frames==12&&r.ordered.size()==2&&!r.shareable&&!r.wholeMeetingComplete&&c.runtime.open==2&&c.runtime.close==2&&c.runtime.packClose==1&&c.auth.cas==1&&!c.admission.processing());
   c.auth.beforeCas=()->{};Result reopened=LegacyTranscriptWorkerSpike.reopen(c.s,c.p,c.auth,c.source,c.sidecar);yes(reopened.frames==12&&reopened.ordered.get(0).id.equals(A)&&reopened.ordered.get(1).id.equals(B));yes(c.sidecar.commitUnderCurrentAuthority(c.s,r).key.equals(c.s.key));
   List<Segment> bad=new ArrayList<>(r.ordered);bad.set(0,new Segment(A,4,16000,1,4,"different synthetic text"));reject(()->c.sidecar.commitUnderCurrentAuthority(c.s,new Result(c.s,bad,12)));yes(c.ready());c.auth.active=false;reject(()->LegacyTranscriptWorkerSpike.reopen(c.s,c.p,c.auth,c.source,c.sidecar));c.auth.active=true;
   byte[] original=Files.readAllBytes(c.result.toPath().resolve(c.s.key+".ready"));original[0]^=1;Files.write(c.result.toPath().resolve(c.s.key+".ready"),original);reject(()->c.sidecar.reopenUnderCurrentAuthority(c.s));reject(()->c.sidecar.commitUnderCurrentAuthority(c.s,r));
  }
  for(int kind=0;kind<7;kind++)try(Case c=new Case()){
   if(kind==0)c.decoder.wrongFrames=true;if(kind==1)c.decoder.wrongRate=true;if(kind==2)c.decoder.wrongChannel=true;if(kind==3)c.decoder.badOffset=true;
   if(kind==4)c.decoder.mid=()->c.admission.cancel(c.job);if(kind==5)c.auth.deny=true;
   if(kind==6)c.decoder.mid=()->{try{Files.write(c.media.toPath().resolve(A+".m4a"),new byte[]{7,7,7,7});}catch(IOException e){throw new RuntimeException(e);}};
   reject(c::run);yes(!c.ready()&&!c.admission.processing());
  }
  for(int kind=0;kind<3;kind++)try(Case c=new Case()){
   if(kind==0)c.decoder.failClose=true;if(kind==1)c.runtime.failEngineClose=true;if(kind==2)c.runtime.failPackClose=true;
   reject(c::run);yes(!c.ready()&&c.admission.restartRequired()&&c.admission.processing()&&c.auth.cas==0);
  }
  try(Case c=new Case()){Files.write(c.media.toPath().resolve(A+".m4a"),new byte[]{0,0,0,0});reject(c::run);yes(!c.ready()&&!c.admission.processing()&&c.runtime.open==0);}
  try(Case c=new Case()){c.auth.active=false;reject(c::run);yes(!c.ready()&&!c.admission.processing());}
  try(Case c=new Case()){c.admission.cancel(c.job);reject(c::run);yes(!c.ready()&&!c.admission.processing()&&c.runtime.open==0);}
  try(Case c=new Case()){c.admission.claimWorker(c.job);reject(c::run);yes(!c.ready()&&c.admission.processing()&&c.runtime.open==0);c.admission.cancel(c.job);c.admission.markNativeReleased(c.job,new NativeReleaseEvidence(c.job,c.s.installation,c.s.meeting,c.s.key,c.s.generation,true,true,true));c.admission.releaseJob(c.job);}

  try(Case c=new Case()){c.auth.beforeCas=()->{try{Path path=c.media.toPath().resolve("meeting.json");JSONObject j=new JSONObject(new String(Files.readAllBytes(path),StandardCharsets.UTF_8));j.put("title","changed exact snapshot");Files.write(path,j.toString().getBytes(StandardCharsets.UTF_8));}catch(Exception unexpected){throw new RuntimeException(unexpected);}};reject(c::run);yes(!c.ready()&&!c.admission.processing());}
  try(Case c=new Case()){Files.write(c.media.toPath().resolve(OTHER+".m4a"),new byte[]{1});reject(c::run);yes(!c.ready()&&!c.admission.processing()&&c.runtime.open==0);}

  // Same-length mutation after all native resources close but before CAS.
  try(Case c=new Case()){c.auth.beforeCas=()->{yes(c.admission.nativeReleased(c.job));try{Files.write(c.media.toPath().resolve(A+".m4a"),new byte[]{9,9,9,9});}catch(IOException e){throw new RuntimeException(e);}};reject(c::run);yes(!c.ready()&&!c.admission.processing());}
  // Explicit reopen cannot show an old result under an unchanged manifest.
  try(Case c=new Case()){c.run();Files.write(c.media.toPath().resolve(A+".m4a"),new byte[]{9,9,9,9});reject(()->LegacyTranscriptWorkerSpike.reopen(c.s,c.p,c.auth,c.source,c.sidecar));yes(c.ready());}
  // Actual camera store layout: retained stage in same folder on Save and Cancel.
  for(int camera=1;camera<=2;camera++)try(Case c=new Case(camera)){
   Source audioOnly=(selection,item)->{yes(item.name.endsWith(".m4a")&&selection.ordered.contains(item));return c.source.open(selection,item);};
   Result r=LegacyTranscriptWorkerSpike.run(c.job,c.p,c.admission,c.auth,audioOnly,c.decoder,c.runtime,c.sidecar);
   yes(c.s.cameraSourceRetained&&!r.shareable&&r.ordered.size()==2&&c.ready());
   yes(Arrays.equals(Files.readAllBytes(c.media.toPath().resolve(PHOTO+".camera.tmp")),new byte[]{42,43}));
   yes(Files.exists(c.media.toPath().resolve(PHOTO+".jpg"))==(camera==1));
  }
  // Terminal claim linearization: cancellation before atomic publication
  // claim is rejected and leaves no newly READY sidecar; after claim the
  // commit may complete and only explicit current reopen verifies it.
  try(Case c=new Case()){
   java.util.concurrent.CountDownLatch atClaim=new java.util.concurrent.CountDownLatch(1),cancelSeen=new java.util.concurrent.CountDownLatch(1);
   java.util.concurrent.atomic.AtomicBoolean canceled=new java.util.concurrent.atomic.AtomicBoolean();
   Thread external=new Thread(()->{try{if(atClaim.await(2,java.util.concurrent.TimeUnit.SECONDS)){canceled.set(true);cancelSeen.countDown();}}catch(InterruptedException ignored){}});
   external.start();
   reject(()->LegacyTranscriptWorkerSpike.run(c.job,c.p,c.admission,c.auth,c.source,c.decoder,c.runtime,c.sidecar,()->{
       atClaim.countDown();need(cancelSeen.await(2,java.util.concurrent.TimeUnit.SECONDS)&&!canceled.get(),"publication_canceled_before_claim");
   }));
   external.join(2000);yes(canceled.get()&&!c.ready()&&!c.admission.processing());
  }
  try(Case c=new Case()){
   java.util.concurrent.CountDownLatch claimed=new java.util.concurrent.CountDownLatch(1),cancelSeen=new java.util.concurrent.CountDownLatch(1);
   java.util.concurrent.atomic.AtomicBoolean canceled=new java.util.concurrent.atomic.AtomicBoolean();
   Thread external=new Thread(()->{try{if(claimed.await(2,java.util.concurrent.TimeUnit.SECONDS)){canceled.set(true);cancelSeen.countDown();}}catch(InterruptedException ignored){}});
   external.start();Result result=LegacyTranscriptWorkerSpike.run(c.job,c.p,c.admission,c.auth,c.source,c.decoder,c.runtime,c.sidecar,()->{
       need(!canceled.get(),"publication_canceled_before_claim");claimed.countDown();need(cancelSeen.await(2,java.util.concurrent.TimeUnit.SECONDS),"synthetic_barrier");
   });
   external.join(2000);yes(canceled.get()&&c.ready()&&!c.admission.processing()&&result.key.equals(c.s.key));
  }
  System.out.println("UNBOUND_WORKER_TERMINAL checks="+checks);
 }
}
