package com.inpersonmeetkit.app;
import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpikeTest.*;
import static com.inpersonmeetkit.app.VerifiedAudioCompletionSpike.*;
public final class LocalTranscriptionAuthorityTest{
 static int checks;interface Call{void check()throws Exception;}
 static void yes(boolean b){if(!b)throw new AssertionError();checks++;}
 static void reject(Call c)throws Exception{try{c.check();throw new AssertionError("expected rejection");}catch(Exception expected){checks++;}}
 public static void main(String[] args)throws Exception{
  Path temp=Files.createTempDirectory("meetkit-local-authority-synth-");try{
   Context c=new Context(temp.toFile());Files.createDirectories(c.getNoBackupFilesDir().toPath());Path dir=Files.createDirectories(c.getFilesDir().toPath().resolve("meetings").resolve(MEETING));
   LegacyAudioSealPlatform.owner=INSTALL;Seal seal=atNormalFinish(INSTALL,MEETING,Arrays.asList(afterValidatedClose(A,A+".m4a",LegacyTranscriptSelectionSpike.hash(new byte[]{1}),1,44100,44100,1,true,true,true)),true,true,true,true);
   JSONObject j=fixture();JSONObject receipt=seal.receipt();j.put("audio_completion_v1",receipt);
   Path raw=dir.resolve("meeting.json");byte[] initial=j.toString().getBytes(StandardCharsets.UTF_8);Files.write(raw,initial);
   reject(()->LegacyAudioProvenance.publishFromNormalFinish(c,j,receipt));
   synchronized(MeetingStore.class){
    reject(()->LegacyAudioProvenance.readCurrent(c,permit())); // raw receipt alone cannot authorize
    reject(()->LegacyAudioProvenance.publishFromNormalFinish(c,j,new JSONObject(receipt.toString()))); // not exact trusted receipt
    LegacyAudioProvenance.publishFromNormalFinish(c,j,receipt);
    yes(seal.digest.equals(LegacyAudioProvenance.readCurrent(c,permit()).digest));
    reject(()->LegacyAudioProvenance.publishFromNormalFinish(c,j,receipt)); // immutable witness
    Files.write(raw,j.put("title","changed").toString().getBytes(StandardCharsets.UTF_8));
    reject(()->LegacyAudioProvenance.readCurrent(c,permit()));
    Files.write(raw,initial);LegacyAudioSealPlatform.owner=OTHER;reject(()->LegacyAudioProvenance.readCurrent(c,permit()));LegacyAudioSealPlatform.owner=INSTALL;
    Files.write(dir.resolve("meeting.json.new"),new byte[]{1});reject(()->LegacyAudioProvenance.readCurrent(c,permit()));Files.delete(dir.resolve("meeting.json.new"));
    yes(seal.digest.equals(LegacyAudioProvenance.readCurrent(c,permit()).digest));
   }
   reject(()->LocalAudioProcessingGate.begin(c,false));MeetingStore.active=MEETING;reject(()->LocalAudioProcessingGate.begin(c,true));MeetingStore.active="";
   CaptureOwnership.provisioned=true;CaptureOwnership.mode=CaptureOwnership.Mode.CANONICAL;reject(()->LocalAudioProcessingGate.begin(c,true));CaptureOwnership.mode=CaptureOwnership.Mode.NONE;
   CaptureService.idle=false;reject(()->LocalAudioProcessingGate.begin(c,true));CaptureService.idle=true;
   LocalAudioProcessingGate.Lease one=LocalAudioProcessingGate.begin(c,true);yes(LocalAudioProcessingGate.current(c,one));reject(()->LocalAudioProcessingGate.begin(c,true));
   synchronized(MeetingStore.class){reject(()->LocalAudioProcessingGate.requireCaptureAdmission());}
   yes(one.canceled()&&!LocalAudioProcessingGate.current(c,one));LocalAudioProcessingGate.release(one,true);
   synchronized(MeetingStore.class){LocalAudioProcessingGate.requireCaptureAdmission();}
   LocalAudioProcessingGate.Lease before=LocalAudioProcessingGate.begin(c,true);CountDownLatch ready=new CountDownLatch(1),go=new CountDownLatch(1);AtomicBoolean denied=new AtomicBoolean();
   Thread publisher=new Thread(()->{synchronized(MeetingStore.class){ready.countDown();try{if(!go.await(2,TimeUnit.SECONDS))return;LocalAudioProcessingGate.claimPublication(c,before);}catch(Exception expected){denied.set(true);}}});
   publisher.start();yes(ready.await(2,TimeUnit.SECONDS));yes(!LocalAudioProcessingGate.cancelBeforeCapture());go.countDown();publisher.join(2000);yes(!publisher.isAlive()&&denied.get()&&!before.publicationClaimed());LocalAudioProcessingGate.release(before,true);
   LocalAudioProcessingGate.Lease after=LocalAudioProcessingGate.begin(c,true);CountDownLatch claimed=new CountDownLatch(1),done=new CountDownLatch(1);AtomicBoolean won=new AtomicBoolean();
   Thread accepted=new Thread(()->{synchronized(MeetingStore.class){try{LocalAudioProcessingGate.claimPublication(c,after);won.set(true);claimed.countDown();done.await(2,TimeUnit.SECONDS);}catch(Exception ignored){}}});
   accepted.start();yes(claimed.await(2,TimeUnit.SECONDS)&&won.get());yes(!LocalAudioProcessingGate.cancelBeforeCapture()&&after.publicationClaimed()&&after.canceled());done.countDown();accepted.join(2000);yes(!accepted.isAlive());LocalAudioProcessingGate.release(after,true);
   LocalAudioProcessingGate.Lease two=LocalAudioProcessingGate.begin(c,true);reject(()->LocalAudioProcessingGate.release(one,true));yes(LocalAudioProcessingGate.current(c,two));
   reject(()->LocalAudioProcessingGate.release(two,false));yes(!LocalAudioProcessingGate.cancelBeforeCapture());reject(()->LocalAudioProcessingGate.begin(c,true));
  }finally{try(java.util.stream.Stream<Path> paths=Files.walk(temp)){List<Path> all=new ArrayList<>();paths.forEach(all::add);all.sort(Comparator.reverseOrder());for(Path x:all)Files.deleteIfExists(x);}}
  System.out.println("LOCAL_TRANSCRIPTION_AUTHORITY checks="+checks);
 }
}
