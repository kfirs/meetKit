package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
/** Pure unregistered reference for one-process capture/transcript admission.
 * Actual product must compose every capture Start path, canonical/legacy
 * owner and actual hardware/native-release proof under authoritative locks.
 * No Android services or real file/sidecar writer implemented here. */
final class LegacyTranscriptAdmissionSpike {
 enum CaptureStatus {RESERVED,CANCEL_PROCESSING_AND_TAP_AGAIN,UNAVAILABLE,RESTART_REQUIRED}
 static final class CaptureToken {private CaptureToken(){}}
 static final class CaptureDecision {final CaptureStatus status;final CaptureToken token;CaptureDecision(CaptureStatus s,CaptureToken t){status=s;token=t;}}
 static final class JobToken {final Selection selected;private boolean canceled,committed,commitUnknown,nativeReleased,workerClaimed;private JobToken(Selection s){selected=s;}}
 /** Typed current-worker receipt; real composition must obtain the three
  * positive closure observations from the actual decoder/recognizer/model lease.
  * Synthetic tests alone supply this unbound evidence. */
 static final class NativeReleaseEvidence {
  final JobToken owner;final String installation,meeting,key;final long generation;final boolean decoderClosed,recognizerClosed,packReleased;
  NativeReleaseEvidence(JobToken owner,String installation,String meeting,String key,long generation,boolean decoderClosed,boolean recognizerClosed,boolean packReleased){this.owner=owner;this.installation=installation;this.meeting=meeting;this.key=key;this.generation=generation;this.decoderClosed=decoderClosed;this.recognizerClosed=recognizerClosed;this.packReleased=packReleased;}
 }
 static final class CommitReceipt {final String key,sourceDigest;CommitReceipt(String key,String sourceDigest){this.key=key;this.sourceDigest=sourceDigest;}}
 interface AtomicLocalCommit {CommitReceipt commit(Selection expected)throws Exception;}
 private CaptureToken capture;
 private JobToken job;
 private boolean poisoned;
 synchronized CaptureDecision requestCapture(boolean explicitCurrentGesture,boolean actualIdleProof){
  if(poisoned)return new CaptureDecision(CaptureStatus.RESTART_REQUIRED,null);
  if(!explicitCurrentGesture||!actualIdleProof||capture!=null)return new CaptureDecision(CaptureStatus.UNAVAILABLE,null);
  if(job!=null){job.canceled=true;return new CaptureDecision(CaptureStatus.CANCEL_PROCESSING_AND_TAP_AGAIN,null);}
  capture=new CaptureToken();return new CaptureDecision(CaptureStatus.RESERVED,capture);
 }
 synchronized void releaseCapture(CaptureToken expected,boolean actualStoppedAndTerminalProof)throws Exception{
  need(expected!=null&&expected==capture&&actualStoppedAndTerminalProof,"capture_release_unverified");capture=null;
 }
 synchronized JobToken begin(Selection selected,Permit p,CurrentAuthority actualCurrent,boolean actualCaptureReleasedProof)throws Exception{
  need(!poisoned&&capture==null&&job==null&&actualCaptureReleasedProof,"processing_unavailable");
  requireSameAtCommit(selected,p,actualCurrent);job=new JobToken(selected);return job;
 }
 synchronized boolean current(JobToken expected){return !poisoned&&expected!=null&&expected==job&&!expected.canceled;}
 /** At most one worker may use a job lease, even if duplicate callbacks arrive. */
 synchronized void claimWorker(JobToken expected)throws Exception{
  need(!poisoned&&expected!=null&&expected==job&&!expected.workerClaimed&&!expected.nativeReleased,"processing_worker_already_claimed_or_stale");expected.workerClaimed=true;
 }
 /** No resource could have opened: retire only a canceled never-claimed job. */
 synchronized void retireUnstarted(JobToken expected)throws Exception{
  need(expected!=null&&expected==job&&expected.canceled&&!expected.workerClaimed&&!expected.nativeReleased,"processing_not_unstarted");job=null;
 }
 synchronized void cancel(JobToken expected){if(expected!=null&&expected==job)job.canceled=true;}
 synchronized void markNativeReleased(JobToken expected,NativeReleaseEvidence proof)throws Exception{
  need(expected!=null&&expected==job&&expected.workerClaimed&&!expected.nativeReleased,"processing_release_stale");
  Selection s=expected.selected;
  boolean exact=proof!=null&&proof.owner==expected&&s.installation.equals(proof.installation)&&s.meeting.equals(proof.meeting)&&s.key.equals(proof.key)&&s.generation==proof.generation;
  // A stale callback cannot mutate a newer job. An unknown or failed
  // exact current cleanup poisons/cancels before any publication.
  if(proof!=null)need(exact,"processing_release_stale");
  if(proof==null||!proof.decoderClosed||!proof.recognizerClosed||!proof.packReleased){expected.canceled=true;poisoned=true;throw new java.io.IOException("processing_restart_required");}
  expected.nativeReleased=true;
 }
 synchronized boolean nativeReleased(JobToken expected){return expected!=null&&expected==job&&expected.nativeReleased;}
 synchronized CommitReceipt commitIfCurrent(JobToken expected,Permit p,CurrentAuthority actualCurrent,AtomicLocalCommit sidecar)throws Exception{
  need(current(expected)&&expected.nativeReleased&&!expected.committed&&!expected.commitUnknown&&sidecar!=null,"processing_stale_or_unreleased");
  // Production must hold actual raw-store authority across rebind and disk
  // CAS. This lock only models cancel/admission; it cannot invent that store.
  requireSameAtCommit(expected.selected,p,actualCurrent);
  try{CommitReceipt receipt=sidecar.commit(expected.selected);need(receipt!=null&&expected.selected.key.equals(receipt.key)&&expected.selected.sourceDigest.equals(receipt.sourceDigest),"commit_receipt_mismatch");expected.committed=true;return receipt;}
  catch(Exception|Error failed){expected.commitUnknown=true;expected.canceled=true;throw new java.io.IOException("commit_unknown_explicit_reopen_required",failed);}
 }
 synchronized boolean committed(JobToken expected){return expected!=null&&expected==job&&expected.committed;}
 synchronized boolean commitUnknown(JobToken expected){return expected!=null&&expected==job&&expected.commitUnknown;}
 synchronized void releaseJob(JobToken expected)throws Exception{
  need(expected!=null&&expected==job&&expected.nativeReleased,"processing_release_unverified");
  // Native resources are gone but exclusion remains until a terminal outcome.
  need(expected.canceled||expected.committed||expected.commitUnknown,"processing_not_terminal");
  job=null;
 }
 synchronized boolean processing(){return job!=null;}
 synchronized boolean restartRequired(){return poisoned;}
}
