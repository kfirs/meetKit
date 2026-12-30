package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.security.MessageDigest;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.VerifiedAudioCompletionSpike.*;

/** Compiled fixture facts from prior isolated 16k x86 lab, not actual writer proof. */
final class V7SyntheticFixture {
 static final String OWNER="f1800000-0000-4000-8000-000000000001",NOW="2026-01-01T00:00:00Z";
 static final class Part {
  final String asset,id,sha;final long bytes,frames;
  Part(String asset,String id,String sha,long bytes,long frames){this.asset=asset;this.id=id;this.sha=sha;this.bytes=bytes;this.frames=frames;}
 }
 static Part shortPart(String id){return new Part("short.m4a",id,"97243abbb19ea7ea29a044575aecde12347133a47c66e1f21bc61c86151177f7",105413,254976);}
 enum Scenario {
  SHORT("Short synthetic meeting","f1800000-0000-4000-8000-000000000010",shortPart("f1800000-0000-4000-8000-000000000011")),
  LONG("Long synthetic meeting","f1800000-0000-4000-8000-000000000020",new Part("long-a.m4a","f1800000-0000-4000-8000-000000000021","59b5b27431be78c22a1dad5c91d2563f15b8e982782b754657915315c426b438",425644,1019904),new Part("long-b.m4a","f1800000-0000-4000-8000-000000000022","6186cd20f5cad8d4127e5bd4a2a770d66c48f6f0d7cd5692f3a8f4aaeb7eb6fc",424915,1026048)),
  SILENCE("Silence synthetic meeting","f1800000-0000-4000-8000-000000000030",new Part("silence.m4a","f1800000-0000-4000-8000-000000000031","4525f85b23ea2dabf3162a67b39140b3eeb9b741c2d9b03be625bbb78e52e1e6",1126,80896)),
  MALFORMED("Malformed synthetic meeting","f1800000-0000-4000-8000-000000000040",new Part("malformed.m4a","f1800000-0000-4000-8000-000000000041","c2fd1506c09d5723b429f5d933ba0e82399552f0c5ef104639b80717d12282f3",55,0)),
  CHANGED("Changed synthetic source","f1800000-0000-4000-8000-000000000050",shortPart("f1800000-0000-4000-8000-000000000051")),
  UNKNOWN("Unverified cleanup fixture","f1800000-0000-4000-8000-000000000060",shortPart("f1800000-0000-4000-8000-000000000061"));
  final String label,meeting;final Part[] parts;
  Scenario(String l,String m,Part...p){label=l;meeting=m;parts=p;}
  Seal syntheticWitness()throws Exception{
   if(this==MALFORMED)return null;
   List<Closed> rows=new ArrayList<>();for(Part p:parts)rows.add(afterValidatedClose(p.id,p.id+".m4a",p.sha,p.bytes,p.frames,16000,1,true,true,true));
   return atNormalFinish(OWNER,meeting,rows,true,true,true,true);
  }
  String raw()throws Exception{
   StringJoiner items=new StringJoiner(",","[","]"),ordered=new StringJoiner(",","[","]");
   for(Part p:parts){
    String common="\"id\":\""+p.id+"\",\"filename\":\""+p.id+".m4a\",\"sha256\":\""+p.sha+"\",\"size_bytes\":"+p.bytes;
    items.add("{"+common+",\"kind\":\"audio\",\"captured_at\":\""+NOW+"\",\"mime\":\"audio/mp4\"}");
    ordered.add("{"+common+",\"decoded_frames\":"+p.frames+",\"sample_rate\":16000,\"channels\":1}");
   }
   Seal proof=syntheticWitness();
   String receipt=proof==null?"":",\"audio_completion_v1\":{\"schema_version\":1,\"domain\":\""+VerifiedAudioCompletionSpike.DOMAIN+"\",\"installation_id\":\""+OWNER+"\",\"meeting_id\":\""+meeting+"\",\"ordered_audio\":"+ordered+",\"audio_seal_sha256\":\""+proof.digest+"\"}";
   return "{\"meeting_id\":\""+meeting+"\",\"title\":\"Synthetic fixed fixture\",\"state\":\"finished\",\"started_at\":\""+NOW+"\",\"ended_at\":\""+NOW+"\",\"consent\":true,\"automatic_upload\":false,\"delivery\":\"local\",\"endpoint\":\"\",\"token_key\":\"\",\"items\":"+items+receipt+"}";
  }
 }
 interface Assets {InputStream open(String name)throws Exception;}
 static File dir(File root,String name)throws Exception{
  need(root!=null&&root.isDirectory()&&root.getCanonicalFile().equals(root)&&name.matches("[a-z0-9-]{1,64}"),"fixture_dir");
  File f=new File(root,name);need(!Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f),"fixture_dir");if(!f.exists())need(f.mkdir(),"fixture_dir");need(f.isDirectory(),"fixture_dir");return f;
 }
 static void exactFile(File f,long size,String sha)throws Exception{
  need(f.isFile()&&!Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f)&&f.length()==size,"fixture_file");
  MessageDigest d=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];long n=0;for(int count;(count=in.read(b))!=-1;){need(count>0&&count<=size-n,"fixture_size");n+=count;d.update(b,0,count);}need(n==size&&LegacyTranscriptWorkerSpike.hex(d.digest()).equals(sha),"fixture_hash");}
 }
 static void write(File f,InputStream in,long size,String sha)throws Exception{
  try(InputStream src=in){
   if(f.exists()){exactFile(f,size,sha);return;}
   File temp=File.createTempFile("fixture-",".tmp",f.getParentFile());try{
    try(FileOutputStream out=new FileOutputStream(temp)){byte[] b=new byte[65536];long n=0;for(int count;(count=src.read(b))!=-1;){need(count>0&&count<=size-n,"fixture_size");out.write(b,0,count);n+=count;}need(n==size,"fixture_size");out.getFD().sync();}
    exactFile(temp,size,sha);need(!f.exists()&&!Files.isSymbolicLink(f.toPath()),"fixture_collision");Files.move(temp.toPath(),f.toPath(),StandardCopyOption.ATOMIC_MOVE);
   }finally{Files.deleteIfExists(temp.toPath());}
  }
 }
 static final class Prepared{
  final File inputRoot,resultsRoot,input,output;
  Prepared(File i,File r,File input,File output){inputRoot=i;resultsRoot=r;this.input=input;this.output=output;}
  boolean absent()throws Exception{try(DirectoryStream<Path> entries=Files.newDirectoryStream(output.toPath())){return !entries.iterator().hasNext();}}
 }
 static Prepared prepare(File privateRoot,Scenario s,Assets assets)throws Exception{
  File inputs=dir(privateRoot,"v7-inputs"),results=dir(privateRoot,"v7-results"),input=dir(inputs,s.meeting),output=dir(dir(results,OWNER),s.meeting);
  for(Part p:s.parts)write(new File(input,p.id+".m4a"),assets.open("aac/"+p.asset),p.bytes,p.sha);
  byte[] raw=s.raw().getBytes(StandardCharsets.UTF_8);write(new File(input,"meeting.json"),new ByteArrayInputStream(raw),raw.length,hash(raw));
  return new Prepared(inputs,results,input,output);
 }
}
