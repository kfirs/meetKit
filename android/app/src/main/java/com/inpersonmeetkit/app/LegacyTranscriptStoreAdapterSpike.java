package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptAdmissionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;

/** Unregistered app-shaped reference. No product enable or writer provenance
 * inferred from JSON. Caller must compose all actual capture writer admission. */
final class LegacyTranscriptStoreAdapterSpike {
 interface TerminalAuthority {
  // Current trusted install + selected normal-Finish provenance + actual
  // capture release proof. Null holds. Executed only under monitor.
  VerifiedAudioCompletionSpike.Seal verifiedFinished(Permit p)throws Exception;
 }
 private final Object monitor;
 private final File root,results;
 interface LiveLease {boolean current(Permit p)throws Exception;}
 private final TerminalAuthority terminal;private final LiveLease liveLease;
 private Permit selected; private Selection bound; private long generation; private boolean retired;
 LegacyTranscriptStoreAdapterSpike(Object monitor,File root,File results,TerminalAuthority terminal)throws Exception{this(monitor,root,results,terminal,null);}
 LegacyTranscriptStoreAdapterSpike(Object monitor,File root,File results,TerminalAuthority terminal,LiveLease liveLease)throws Exception{
  this.liveLease=liveLease;this.monitor=Objects.requireNonNull(monitor);this.root=directory(root);this.results=directory(results);this.terminal=Objects.requireNonNull(terminal);
  need(!this.root.toPath().startsWith(this.results.toPath())&&!this.results.toPath().startsWith(this.root.toPath()),"private_roots_overlap");
 }
 private static File directory(File f)throws Exception{need(f!=null&&f.isAbsolute()&&f.equals(f.getCanonicalFile())&&Files.isDirectory(f.toPath(),LinkOption.NOFOLLOW_LINKS),"private_directory_unavailable");return f;}
 private static File child(File parent,String name,boolean dir)throws Exception{
  need(name!=null&&!name.isEmpty()&&!name.equals(".")&&!name.equals("..")&&!name.contains("/")&&!name.contains("\\"),"private_leaf_scope");
  File f=new File(directory(parent),name);need(f.equals(f.getCanonicalFile())&&!Files.isSymbolicLink(f.toPath())&&f.getParentFile().equals(parent),"private_leaf_scope");
  if(dir)return directory(f);need(Files.isRegularFile(f.toPath(),LinkOption.NOFOLLOW_LINKS),"private_file_unavailable");return f;
 }
 /** Must be called only after current explicit local UI action; caller must
  * verify installation independently. UI booleans alone not authority. */
 Permit select(String installation,String meeting,boolean explicit,boolean foreground,boolean verifiedPack)throws Exception{
  synchronized(monitor){selected=null;bound=null;need(!retired&&generation<Long.MAX_VALUE&&id(installation)&&id(meeting)&&explicit&&foreground&&verifiedPack,"explicit_local_selection_required");
   Permit p=new Permit(installation,meeting,"he",++generation,true,true,true,true);
   proof(p);selected=p;return p;}
 }
 void invalidate(){synchronized(monitor){selected=null;bound=null;}}
 void retireProcess(){synchronized(monitor){selected=null;bound=null;retired=true;}}
 private VerifiedAudioCompletionSpike.Seal proof(Permit p)throws Exception{
  need(Thread.holdsLock(monitor),"store_monitor_required");
  VerifiedAudioCompletionSpike.Seal seal=terminal.verifiedFinished(p);
  need(seal!=null&&seal.installation.equals(p.installation)&&seal.meeting.equals(p.meeting),"verified_finished_authority_required");return seal;
 }
 private VerifiedAudioCompletionSpike.Seal current(Permit p)throws Exception{
  need(!retired&&p!=null&&selected==p,"selection_lease_stale");return proof(p);
 }
 private Snapshot snapshot(Permit p)throws Exception{
  VerifiedAudioCompletionSpike.Seal seal=current(p);File d=child(root,p.meeting,true),f=child(d,"meeting.json",false);
  List<String> names=new ArrayList<>();try(DirectoryStream<Path> entries=Files.newDirectoryStream(d.toPath())){for(Path entry:entries){
   need(names.size()<MAX_DIRECTORY&&!Files.isSymbolicLink(entry)&&Files.isRegularFile(entry,LinkOption.NOFOLLOW_LINKS),"selected_inventory_unavailable");names.add(entry.getFileName().toString());}}
  need(!names.contains("meeting.json.bak")&&!names.contains("meeting.json.new"),"unresolved_atomic_manifest");
  byte[] raw;try(FileInputStream in=new FileInputStream(f)){long length=in.getChannel().size();need(length>0&&length<=MAX_MANIFEST,"selected_manifest_bound");raw=new byte[(int)length];DataInputStream input=new DataInputStream(in);input.readFully(raw);need(input.read()==-1,"selected_manifest_changed");}
  return new Snapshot(p.installation,p.meeting,p.generation,raw,names,seal);
 }
 /** Lock order admission -> product MeetingStore monitor. Never call into
  * admission from a UI/store lock. All actual audio/source writers must be
  * fenced; existing externally writable camera stages are NOT source audio. */
 Selection selection(Permit p)throws Exception{synchronized(monitor){current(p);bound=LegacyTranscriptSelectionSpike.bind(p,authority(p));return bound;}}
 TrustedAuthority authority(Permit p){
  return new TrustedAuthority(){
   public Snapshot current(Permit requested)throws Exception{synchronized(monitor){need(p==requested,"selection_lease_stale");return snapshot(p);}}
   public boolean currentLease(JobToken job)throws Exception{synchronized(monitor){if(retired||selected!=p||job==null||job.selected!=bound||job.selected.generation!=p.generation||!job.selected.meeting.equals(p.meeting)||!job.selected.installation.equals(p.installation))return false;if(liveLease!=null)return liveLease.current(p);LegacyTranscriptStoreAdapterSpike.this.current(p);return true;}}
   public <T>T withCurrent(Selection s,Permit requested,CurrentWork<T> work)throws Exception{synchronized(monitor){need(requested==p&&s==bound&&work!=null,"selection_lease_stale");requireSameAtCommit(s,p,this);return work.run(this);}}
  };
 }
 Source source(Permit p,Selection exact){
  return (s,a)->{synchronized(monitor){current(p);need(s==exact&&s==bound&&s.verifiedClosedAudioSet&&s.generation==p.generation&&s.installation.equals(p.installation)&&s.meeting.equals(p.meeting)&&s.ordered.contains(a)&&a.name.equals(a.id+".m4a"),"descriptor_scope");
   File d=child(root,s.meeting,true),f=child(d,a.name,false);
   BasicFileAttributes before=Files.readAttributes(f.toPath(),BasicFileAttributes.class,LinkOption.NOFOLLOW_LINKS);
   need(before.isRegularFile()&&before.fileKey()!=null&&before.size()==a.bytes,"descriptor_identity_unavailable");
   FileInputStream in=new FileInputStream(f);
   try{Descriptor desc=new Descriptor(){boolean closed;
    public FileInputStream stream(){return in;}
    public void exactPathStillBound()throws Exception{synchronized(monitor){current(p);need(!closed&&child(d,a.name,false).equals(f),"descriptor_scope");BasicFileAttributes now=Files.readAttributes(f.toPath(),BasicFileAttributes.class,LinkOption.NOFOLLOW_LINKS);need(now.isRegularFile()&&before.fileKey().equals(now.fileKey())&&now.size()==a.bytes&&in.getChannel().size()==a.bytes,"descriptor_identity_changed");}}
    public void close()throws Exception{if(!closed){in.close();closed=true;}}
   };desc.exactPathStillBound();return desc;}catch(Exception|Error fail){in.close();throw fail;}
  }};
 }
 LegacyTranscriptSidecarSpike sidecar(Permit p)throws Exception{
  synchronized(monitor){current(p);return new LegacyTranscriptSidecarSpike(child(child(results,p.installation,true),p.meeting,true),p.installation,p.meeting);}
 }
}
