package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.*;
import java.nio.charset.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptAdmissionSpike.*;

/** Unregistered product-shaped processing reference. Never instantiate from
 * app UI without qualified owner/store/native authority. No actual meeting data. */
final class LegacyTranscriptWorkerSpike {
 static final int RATE=16000,CHUNK=4096,MAX_TEXT=60000,MAX_SEGMENT_TEXT=12000;
 static final long MAX_BYTES=MAX_AUDIO_BYTES;
 interface Gate {void check()throws Exception;}
 interface Pcm {void accept(long offset,float[] samples)throws Exception;}
 static final class Decoded {
  final long sourceFrames,resampledFrames;final int sourceRate,sourceChannels;
  Decoded(long sourceFrames,int sourceRate,int channels,long resampledFrames){this.sourceFrames=sourceFrames;this.sourceRate=sourceRate;sourceChannels=channels;this.resampledFrames=resampledFrames;}
 }
 interface Decoder {Decoded decode(FileInputStream exact,long bytes,Selection selection,Gate gate,Pcm sink)throws Exception;boolean released();}
 interface Engine extends AutoCloseable {void accept(float[] samples)throws Exception;String finish()throws Exception;void close()throws Exception;boolean released();}
 interface PackLease extends AutoCloseable {Engine open(Selection exact,Gate gate)throws Exception;void close()throws Exception;boolean released();}
 interface Runtime {PackLease lease(Selection exact,Gate gate)throws Exception;boolean healthy();}
 interface Descriptor extends AutoCloseable {FileInputStream stream();void exactPathStillBound()throws Exception;void close()throws Exception;}
 interface Source {Descriptor open(Selection exact,Audio item)throws Exception;}
 /** Integration must pin actual install/selection generation, capture exclusion,
  * store/raw file state and sidecar CAS atomically; exclude every source
  * mutation, replacement/deletion and competing sidecar writer for the full
  * callback, including final descriptor revalidation through publication.
  * No real implementation here. */
 interface TrustedAuthority extends CurrentAuthority {
   boolean currentLease(JobToken exact)throws Exception;
   <T>T withCurrent(Selection exact,Permit permit,CurrentWork<T> work)throws Exception;
 }
 interface CurrentWork<T>{T run(LegacyTranscriptWorkerSpike.TrustedAuthority pinned)throws Exception;}
 static final class Segment {
  final String id,text;final long sourceFrames,frames;final int rate,channels;
  Segment(String id,long sourceFrames,int rate,int channels,long frames,String text){this.id=id;this.sourceFrames=sourceFrames;this.rate=rate;this.channels=channels;this.frames=frames;this.text=text;}
 }
 static final class Result {
  final String key,sourceDigest,installation,meeting,audioSeal;final List<Segment> ordered;final long frames;final boolean shareable=false,wholeMeetingComplete=false;
  Result(Selection s,List<Segment> ordered,long frames){key=s.key;sourceDigest=s.sourceDigest;installation=s.installation;meeting=s.meeting;audioSeal=s.audioSeal;this.ordered=Collections.unmodifiableList(new ArrayList<>(ordered));this.frames=frames;}
 }
 static String text(String value,int cap)throws Exception{need(value!=null&&value.length()<=cap&&value.indexOf(0)<0&&value.indexOf(0xfffd)<0,"result_text_bound");StandardCharsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).encode(CharBuffer.wrap(value));return value;}
 static String hex(byte[] bytes){StringBuilder s=new StringBuilder();for(byte b:bytes)s.append(String.format(Locale.ROOT,"%02x",b&255));return s.toString();}
 static void hashDescriptor(FileInputStream input,Audio item,Gate gate)throws Exception{
  need(input!=null,"descriptor_unavailable");input.getChannel().position(0);MessageDigest digest=MessageDigest.getInstance("SHA-256");byte[] buffer=new byte[65536];long n=0;
  for(;;){gate.check();int count=input.read(buffer);if(count<0)break;need(count>0&&count<=item.bytes-n,"descriptor_size");digest.update(buffer,0,count);n+=count;}
  need(n==item.bytes&&hex(digest.digest()).equals(item.digest),"descriptor_digest");input.getChannel().position(0);gate.check();
 }
 /** Fixture-only path source. Production must separately bind exact private
  * root and descriptor under trusted current source authority. */
 static final class FixtureSource implements Source {
  final Selection selected;final File dir;
  FixtureSource(Selection exact,File explicitlySyntheticDirectory)throws Exception{selected=Objects.requireNonNull(exact);dir=Objects.requireNonNull(explicitlySyntheticDirectory);need(dir.isAbsolute()&&dir.isDirectory()&&!Files.isSymbolicLink(dir.toPath())&&dir.getCanonicalFile().equals(dir),"fixture_root");}
  private File path(Audio a)throws Exception{File f=new File(dir,a.name);need(f.isFile()&&!Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f)&&f.getParentFile().equals(dir)&&f.length()==a.bytes,"fixture_path");return f;}
  public Descriptor open(Selection exact,Audio a)throws Exception{need(exact==selected&&selected.ordered.contains(a),"fixture_scope");File f=path(a);FileInputStream in=new FileInputStream(f);return new Descriptor(){boolean closed;public FileInputStream stream(){return in;}public void exactPathStillBound()throws Exception{need(!closed&&path(a).equals(f),"fixture_path_changed");}public void close()throws Exception{if(!closed){in.close();closed=true;}}};}
 }
 /** Only exact committed audio descriptors are opened. Caller must hold
  * actual source mutation exclusion through the ensuing sidecar operation. */
 static void verifyCurrentAudio(Selection exact,Source source,Gate gate)throws Exception{
  need(exact.verifiedClosedAudioSet,"verified_audio_completion_required");
  for(Audio a:exact.ordered)try(Descriptor d=source.open(exact,a)){
   need(d!=null,"descriptor_unavailable");d.exactPathStillBound();
   hashDescriptor(d.stream(),a,gate);d.exactPathStillBound();
  }
  gate.check();
 }
 static Result run(JobToken job,Permit permit,LegacyTranscriptAdmissionSpike admission,TrustedAuthority authority,Source source,Decoder decoder,Runtime runtime,LegacyTranscriptSidecarSpike sidecar)throws Exception{return run(job,permit,admission,authority,source,decoder,runtime,sidecar,()->{});}
 static Result run(JobToken job,Permit permit,LegacyTranscriptAdmissionSpike admission,TrustedAuthority authority,Source source,Decoder decoder,Runtime runtime,LegacyTranscriptSidecarSpike sidecar,LegacyTranscriptSidecarSpike.PublishClaim publication)throws Exception{
  need(job!=null&&permit!=null&&admission!=null&&authority!=null&&source!=null&&decoder!=null&&runtime!=null&&sidecar!=null&&publication!=null,"worker_scope");
  admission.claimWorker(job);Selection s=job.selected;
  final Gate gate=()->{if(Thread.currentThread().isInterrupted()||!admission.current(job)||!authority.currentLease(job))throw new InterruptedIOException("processing_canceled_or_stale");};
  boolean decoderOpened=false,recognizerOpened=false,packAttempt=false,packClosed=true,engineClosed=true;
  Result proposed=null;Exception error=null;
  try{
   // Narrow initial adapter: exact verified audio-completion set only. A
   // legacy saved-fragments route must be separately designed and qualified.
   need(s.verifiedClosedAudioSet,"verified_audio_completion_required");requireSameAtCommit(s,permit,authority);gate.check();
   verifyCurrentAudio(s,source,gate);
   List<Segment> rows=new ArrayList<>();long total=0;int chars=0;
   packAttempt=true;packClosed=false;PackLease lease=runtime.lease(s,gate);need(lease!=null,"pack_lease_unavailable");
   try{
    for(Audio a:s.ordered){gate.check();long max=MAX_FRAMES-total;need(max>0,"decoded_duration_limit");long[] samples={0};Decoded receipt;String value;
     try(Descriptor d=source.open(s,a)){
      need(d!=null,"descriptor_unavailable");d.exactPathStillBound();FileInputStream input=d.stream();hashDescriptor(input,a,gate);
      recognizerOpened=true;engineClosed=false;Engine engine=lease.open(s,gate);need(engine!=null,"engine_unavailable");
      try{
       decoderOpened=true;receipt=decoder.decode(input,a.bytes,s,gate,(offset,pcm)->{
        gate.check();need(pcm!=null&&pcm.length>0&&pcm.length<=CHUNK&&offset==samples[0]&&pcm.length<=max-samples[0],"pcm_bounds");
        for(float f:pcm)need(Float.isFinite(f)&&f>=-1f&&f<=1f,"pcm_bounds");engine.accept(pcm);samples[0]+=pcm.length;gate.check();
       });
       need(decoder.released()&&receipt!=null&&receipt.resampledFrames==samples[0]&&samples[0]>0,"decoder_or_frames_unverified");
       need(receipt.sourceRate>=8000&&receipt.sourceRate<=48000&&receipt.sourceFrames>0&&receipt.sourceFrames<=900L*receipt.sourceRate&&receipt.sourceChannels==1&&receipt.resampledFrames==receipt.sourceFrames*RATE/receipt.sourceRate,"decoder_format_or_resample_mismatch");
       a.verifySealedDecode(a.id,a.name,a.digest,a.bytes,receipt.sourceFrames,receipt.sourceRate,receipt.sourceChannels);
       hashDescriptor(input,a,gate);d.exactPathStillBound();gate.check();value=text(engine.finish(),MAX_SEGMENT_TEXT);gate.check();
      }finally{try{engine.close();}finally{engineClosed=engine.released();}}
      need(engineClosed&&runtime.healthy(),"recognizer_release_unknown");
     }
     total+=samples[0];chars+=value.length();need(chars<=MAX_TEXT,"result_text_bound");rows.add(new Segment(a.id,receipt.sourceFrames,receipt.sourceRate,receipt.sourceChannels,samples[0],value));gate.check();
    }
   }finally{try{lease.close();}finally{packClosed=lease.released();}}
   proposed=new Result(s,rows,total);gate.check();
  }catch(Exception failure){error=failure;}catch(Error failure){error=new IOException("native_processing_failed",failure);}
  // All three resource domains must positively close before publication.
  boolean decodedReleased=false,recognizedReleased=false,modelReleased=false;
  try{decodedReleased=!decoderOpened||decoder.released();recognizedReleased=!recognizerOpened||engineClosed&&runtime.healthy();modelReleased=!packAttempt||packClosed&&runtime.healthy();}catch(RuntimeException|Error uncertain){decodedReleased=false;recognizedReleased=false;modelReleased=false;}
  try{admission.markNativeReleased(job,new NativeReleaseEvidence(job,s.installation,s.meeting,s.key,s.generation,decodedReleased,recognizedReleased,modelReleased));}
  catch(Exception cleanup){admission.cancel(job);throw new IOException("processing_restart_required",cleanup);}
  try{
   if(error!=null)throw error;gate.check();final Result candidate=proposed;need(candidate!=null,"result_unavailable");
   CommitReceipt r=admission.commitIfCurrent(job,permit,authority,expected->authority.withCurrent(expected,permit,pinned->{
    need(pinned!=null&&pinned.currentLease(job),"atomic_authority_missing");requireSameAtCommit(expected,permit,pinned);
    verifyCurrentAudio(expected,source,gate);requireSameAtCommit(expected,permit,pinned);gate.check();
    return sidecar.commitUnderCurrentAuthority(expected,candidate,()->{gate.check();publication.claim();});
   }));need(r!=null&&r.key.equals(candidate.key)&&r.sourceDigest.equals(candidate.sourceDigest),"result_receipt_mismatch");return candidate;
  }catch(Exception failed){admission.cancel(job);throw failed;}
  catch(Error failed){admission.cancel(job);throw new IOException("worker_terminal_error",failed);}
  finally{admission.releaseJob(job);}
 }
 /** Explicit local readback under real trusted current selection authority.
  * No pack/inference/start/upload or native job is triggered by reopen. */
 static Result reopen(Selection selected,Permit permit,TrustedAuthority authority,Source source,LegacyTranscriptSidecarSpike sidecar)throws Exception{
  need(selected!=null&&permit!=null&&authority!=null&&source!=null&&sidecar!=null,"worker_scope");
  return authority.withCurrent(selected,permit,pinned->{need(pinned!=null,"atomic_authority_missing");requireSameAtCommit(selected,permit,pinned);verifyCurrentAudio(selected,source,()->{if(Thread.currentThread().isInterrupted())throw new InterruptedIOException("reopen_interrupted");});requireSameAtCommit(selected,permit,pinned);return sidecar.reopenUnderCurrentAuthority(selected);});
 }
}
