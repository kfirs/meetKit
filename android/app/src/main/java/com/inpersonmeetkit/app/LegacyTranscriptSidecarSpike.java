package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.*;
import java.nio.charset.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptAdmissionSpike.*;
/** Single-process private filesystem reference. Caller MUST use real trusted
 * current store CAS with all writers excluded. No actual product path/authority,
 * cross-process transaction or power-loss/directory-fsync guarantee. */
final class LegacyTranscriptSidecarSpike {
 private static final int MAGIC=0x4d4b4c32,MAX_PAYLOAD=300000;
 private final File dir;private final String installation,meeting;
 LegacyTranscriptSidecarSpike(File exactPrivateSyntheticDirectory,String installation,String meeting)throws Exception{
  dir=Objects.requireNonNull(exactPrivateSyntheticDirectory);need(dir.isAbsolute()&&dir.isDirectory()&&!Files.isSymbolicLink(dir.toPath())&&dir.getCanonicalFile().equals(dir)&&id(installation)&&id(meeting),"sidecar_scope");this.installation=installation;this.meeting=meeting;
 }
 private File path(Selection s)throws Exception{need(s!=null&&s.verifiedClosedAudioSet&&installation.equals(s.installation)&&meeting.equals(s.meeting)&&s.key.matches("[0-9a-f]{64}"),"sidecar_scope");File f=new File(dir,s.key+".ready");need(f.getCanonicalFile().equals(f)&&f.getParentFile().equals(dir)&&!Files.isSymbolicLink(f.toPath()),"sidecar_path");return f;}
 private static void put(DataOutputStream out,String s,int cap)throws Exception{byte[] b=text(s,cap).getBytes(StandardCharsets.UTF_8);need(b.length<=cap*4,"sidecar_text_bound");out.writeInt(b.length);out.write(b);}
 private static String get(DataInputStream in,int cap)throws Exception{int n=in.readInt();need(n>=0&&n<=cap*4,"sidecar_text_bound");byte[] b=new byte[n];in.readFully(b);return text(StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(b)).toString(),cap);}
 private static byte[] encode(Selection s,Result r)throws Exception{
  need(r!=null&&!r.shareable&&!r.wholeMeetingComplete&&s.key.equals(r.key)&&s.sourceDigest.equals(r.sourceDigest)&&s.installation.equals(r.installation)&&s.meeting.equals(r.meeting)&&r.ordered.size()==s.ordered.size(),"sidecar_identity");
  ByteArrayOutputStream bytes=new ByteArrayOutputStream();try(DataOutputStream out=new DataOutputStream(bytes)){
   out.writeInt(MAGIC);put(out,r.key,64);put(out,r.sourceDigest,64);put(out,r.installation,36);put(out,r.meeting,36);put(out,s.audioSeal,64);out.writeInt(r.ordered.size());long total=0;int chars=0;
   for(int i=0;i<r.ordered.size();i++){Audio a=s.ordered.get(i);Segment g=r.ordered.get(i);need(g!=null&&a.id.equals(g.id)&&g.frames>0&&g.frames<=MAX_FRAMES-total,"sidecar_order_or_frames");a.verifySealedDecode(g.id,a.name,a.digest,a.bytes,g.sourceFrames,g.rate,g.channels);need(g.rate>0&&g.sourceFrames<=900L*g.rate&&g.frames==g.sourceFrames*RATE/g.rate,"sidecar_frames");put(out,g.id,36);out.writeLong(g.sourceFrames);out.writeInt(g.rate);out.writeInt(g.channels);out.writeLong(g.frames);put(out,g.text,MAX_SEGMENT_TEXT);chars+=g.text.length();need(chars<=MAX_TEXT,"sidecar_text_bound");total+=g.frames;}
   need(total==r.frames&&total>0,"sidecar_frames");out.writeLong(total);
  }
  byte[] payload=bytes.toByteArray();need(payload.length<=MAX_PAYLOAD,"sidecar_bound");bytes.write(MessageDigest.getInstance("SHA-256").digest(payload));return bytes.toByteArray();
 }
 private static Result decode(Selection s,byte[] raw)throws Exception{
  need(raw.length>32&&raw.length<=MAX_PAYLOAD+32,"sidecar_bound");byte[] body=Arrays.copyOf(raw,raw.length-32),digest=Arrays.copyOfRange(raw,raw.length-32,raw.length);need(MessageDigest.isEqual(digest,MessageDigest.getInstance("SHA-256").digest(body)),"sidecar_digest");
  try(DataInputStream in=new DataInputStream(new ByteArrayInputStream(body))){need(in.readInt()==MAGIC&&get(in,64).equals(s.key)&&get(in,64).equals(s.sourceDigest)&&get(in,36).equals(s.installation)&&get(in,36).equals(s.meeting)&&get(in,64).equals(s.audioSeal),"sidecar_identity");int n=in.readInt();need(n==s.ordered.size(),"sidecar_order_or_frames");List<Segment> entries=new ArrayList<>();for(int i=0;i<n;i++)entries.add(new Segment(get(in,36),in.readLong(),in.readInt(),in.readInt(),in.readLong(),get(in,MAX_SEGMENT_TEXT)));long total=in.readLong();need(in.read()==-1,"sidecar_trailing_bytes");Result r=new Result(s,entries,total);need(Arrays.equals(raw,encode(s,r)),"sidecar_noncanonical");return r;}
 }
 private byte[] read(File f)throws Exception{need(f.isFile()&&!Files.isSymbolicLink(f.toPath())&&f.length()>32&&f.length()<=MAX_PAYLOAD+32,"sidecar_file_bound");byte[] raw=new byte[(int)f.length()];try(DataInputStream in=new DataInputStream(new FileInputStream(f))){in.readFully(raw);need(in.read()==-1,"sidecar_file_bound");}return raw;}
 interface PublishClaim {void claim() throws Exception;}
 CommitReceipt commitUnderCurrentAuthority(Selection exact,Result candidate)throws Exception{return commitUnderCurrentAuthority(exact,candidate,()->{});}
 CommitReceipt commitUnderCurrentAuthority(Selection exact,Result candidate,PublishClaim publication)throws Exception{
  need(publication!=null,"publication_claim_required");
  // Requires caller's authoritative CAS: no untrusted external path or other writer.
  File f=path(exact);byte[] bytes=encode(exact,candidate);if(f.exists()){byte[] stored=read(f);decode(exact,stored);need(Arrays.equals(bytes,stored),"immutable_sidecar_conflict");publication.claim();return new CommitReceipt(exact.key,exact.sourceDigest);}
  File tmp=File.createTempFile("pending-", ".tmp",dir);try{try(FileOutputStream out=new FileOutputStream(tmp)){out.write(bytes);out.getFD().sync();}need(!f.exists()&&!Files.isSymbolicLink(f.toPath()),"immutable_sidecar_conflict");publication.claim();Files.move(tmp.toPath(),f.toPath(),StandardCopyOption.ATOMIC_MOVE);byte[] stored=read(f);decode(exact,stored);need(Arrays.equals(bytes,stored),"sidecar_readback");return new CommitReceipt(exact.key,exact.sourceDigest);}finally{Files.deleteIfExists(tmp.toPath());}
 }
 Result reopenUnderCurrentAuthority(Selection exact)throws Exception{File f=path(exact);return f.exists()?decode(exact,read(f)):null;}
}
