package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.CharBuffer;
import java.nio.charset.*;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.*;

/** Standalone synthetic selected-finished reference. NOT actual legacy/canonical authority. */
final class SelectedFinishedAacLab {
    static final int RATE=16000,CHUNK=4096,MAX_SEGMENTS=16,MAX_TEXT=60000;
    static final long MAX_BYTES=128L*1024*1024,MAX_FRAMES=RATE*900L;
    static final String DOMAIN="meetmekit.synthetic.selected-finished-aac.v1";
    private static final String UUID="[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
    interface Gate { boolean current(Selection exactly); }
    interface Decoder { long decode(FileInputStream verified,long size,Selection selected,Gate current,Pcm sink)throws Exception; }
    interface Pcm { void accept(long segmentOffset,float[] samples)throws Exception; }
    interface Engine extends AutoCloseable { void accept(float[] chunk)throws Exception;String finish()throws Exception;void close()throws Exception; }
    interface Session extends AutoCloseable { Engine open(Selection selected,Gate current)throws Exception;void close()throws Exception; }
    interface PinnedPack { Session lease(Selection s,Gate current)throws Exception; }
    /** Authority acceptance and publication must be serialized by a trusted caller. Synthetic implementation only. */
    interface Publisher { Result commitIfCurrent(Selection expected,Gate current,Result proposed)throws Exception; }
    static void need(boolean ok,String code)throws IOException{if(!ok)throw new IOException(code);}
    static void check(Selection s,Gate g)throws IOException{if(Thread.currentThread().isInterrupted()||g==null||!g.current(s))throw new InterruptedIOException("selection_cancelled_or_stale");}
    static String digest(byte[] bytes)throws Exception{return hex(MessageDigest.getInstance("SHA-256").digest(bytes));}
    static String hex(byte[] bytes){StringBuilder b=new StringBuilder();for(byte a:bytes)b.append(String.format(Locale.ROOT,"%02x",a&255));return b.toString();}
    static void exactUuid(String v)throws IOException{need(v!=null&&v.matches(UUID),"invalid_id");}
    static void exactSha(String v)throws IOException{need(v!=null&&v.matches("[0-9a-f]{64}"),"invalid_digest");}
    static String text(String v,int cap)throws Exception{need(v!=null&&v.length()<=cap&&v.indexOf(0)<0&&v.indexOf(0xfffd)<0,"invalid_text");StandardCharsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).encode(CharBuffer.wrap(v));return v;}
    static final class Item {
        final String id,name,sha;final long bytes;
        Item(String id,String name,String sha,long bytes)throws IOException{exactUuid(id);exactSha(sha);need((id+".m4a").equals(name)&&bytes>0&&bytes<=MAX_BYTES,"invalid_media");this.id=id;this.name=name;this.sha=sha;this.bytes=bytes;}
    }
    static final class Selection {
        final String owner,meeting,manifestSha,key;final List<Item> items;
        private Selection(String owner,String meeting,String manifestSha,List<Item> items)throws Exception{
            exactUuid(owner);exactUuid(meeting);exactSha(manifestSha);need(items!=null&&!items.isEmpty()&&items.size()<=MAX_SEGMENTS,"invalid_selection");
            this.owner=owner;this.meeting=meeting;this.manifestSha=manifestSha;this.items=Collections.unmodifiableList(new ArrayList<>(items));
            long sum=0;Set<String> ids=new HashSet<>();StringBuilder identity=new StringBuilder(DOMAIN).append('\n').append(owner).append('\n').append(meeting).append('\n').append(manifestSha).append("\nhe\nzipformer2-66m-streaming-he@6c07526ebfdfc71d12ed4ce6aaebe32774a2613a\nsherpa-2.0.4\nandroid-aac-v1\n");
            for(Item i:this.items){need(i!=null&&ids.add(i.id),"duplicate_media");sum=Math.addExact(sum,i.bytes);need(sum<=MAX_BYTES,"selected_byte_bound");identity.append(i.id).append('\n').append(i.sha).append('\n').append(i.bytes).append('\n');}
            this.key=digest(identity.toString().getBytes(StandardCharsets.UTF_8));
        }
    }
    /** Only synthetic lab caller with independently pinned manifest + media hashes. No general real record entry. */
    static Selection bindSynthetic(String owner,String meeting,String manifestSha,List<Item> items,Set<String> exactFixtureHashes,
                                   boolean finished,boolean consent,boolean localOnly,boolean noOpenOrRecovery,boolean explicit,String language)throws Exception{
        need(finished&&consent&&localOnly&&noOpenOrRecovery&&explicit&&"he".equals(language),"synthetic_finished_opt_in_required");
        need(exactFixtureHashes!=null&&items!=null,"synthetic_fixture_required");for(Item i:items)need(i!=null&&exactFixtureHashes.contains(i.sha),"synthetic_fixture_required");return new Selection(owner,meeting,manifestSha,items);
    }
    static final class Segment { final String mediaId,text;final long frames;Segment(String mediaId,long frames,String text){this.mediaId=mediaId;this.frames=frames;this.text=text;} }
    static final class Result { final String key;final List<Segment> segments;final long frames;final boolean productRuntimeAvailable=false;Result(String key,List<Segment> segments,long frames){this.key=key;this.segments=Collections.unmodifiableList(new ArrayList<>(segments));this.frames=frames;} }
    private static File path(File dir,Item i)throws Exception{
        need(dir!=null&&dir.isDirectory()&&!Files.isSymbolicLink(dir.toPath())&&dir.getCanonicalFile().equals(dir.getAbsoluteFile()),"private_fixture_scope");
        File p=new File(dir,i.name);need(p.isFile()&&!Files.isSymbolicLink(p.toPath())&&p.getCanonicalFile().equals(p.getAbsoluteFile())&&p.getParentFile().equals(dir)&&p.length()==i.bytes,"fixture_path_or_size");return p;
    }
    private static void verify(FileInputStream in,Item i,Selection s,Gate gate)throws Exception{
        in.getChannel().position(0);MessageDigest d=MessageDigest.getInstance("SHA-256");byte[] buffer=new byte[65536];long n=0;
        for(;;){check(s,gate);int count=in.read(buffer);if(count<0)break;need(count>0&&n+count<=i.bytes,"fixture_size");n+=count;d.update(buffer,0,count);}
        need(n==i.bytes&&hex(d.digest()).equals(i.sha),"fixture_digest");in.getChannel().position(0);check(s,gate);
    }
    static Result run(Selection s,File privateDir,Gate gate,PinnedPack pack,Decoder decoder,Publisher publisher)throws Exception{
        need(s!=null&&pack!=null&&decoder!=null&&publisher!=null,"invalid_request");check(s,gate);
        // Preverify all bytes before opening native model. Same descriptor rehash before/after each decode.
        for(Item i:s.items){File f=path(privateDir,i);try(FileInputStream in=new FileInputStream(f)){verify(in,i,s,gate);}}
        ArrayList<Segment> result=new ArrayList<>();long total=0;int textTotal=0;
        try(Session lease=pack.lease(s,gate)){
            need(lease!=null,"pack_lease_unavailable");check(s,gate);
            for(Item i:s.items){check(s,gate);File f=path(privateDir,i);long[] count={0};long max=MAX_FRAMES-total;String value;
                try(FileInputStream in=new FileInputStream(f)){
                    verify(in,i,s,gate);need(max>0,"decoded_duration_limit");
                    try(Engine e=lease.open(s,gate)){
                        need(e!=null,"engine_unavailable");check(s,gate);
                        long measured=decoder.decode(in,i.bytes,s,gate,(offset,pcm)->{
                            check(s,gate);need(offset==count[0]&&pcm!=null&&pcm.length>0&&pcm.length<=CHUNK&&pcm.length<=max-count[0],"invalid_or_oversized_pcm");
                            for(float sample:pcm)need(Float.isFinite(sample)&&sample>=-1f&&sample<=1f,"invalid_pcm");
                            e.accept(pcm);count[0]+=pcm.length;check(s,gate);
                        });
                        need(measured==count[0]&&measured>0,"decoded_frame_mismatch");check(s,gate);value=text(e.finish(),12000);check(s,gate);
                    }
                    verify(in,i,s,gate);need(path(privateDir,i).equals(f),"fixture_path_changed");
                }
                total+=count[0];textTotal+=value.length();need(textTotal<=MAX_TEXT,"text_limit");result.add(new Segment(i.id,count[0],value));check(s,gate);
            }
        }
        // Every segment, native close and model lease release must complete before local commit.
        check(s,gate);Result proposed=new Result(s.key,result,total);Result accepted=publisher.commitIfCurrent(s,gate,proposed);need(accepted==proposed,"publication_unconfirmed");return accepted;
    }
}
