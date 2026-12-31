package com.inpersonmeetkit.app;

import android.content.Context;
import android.util.AtomicFile;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyAudioCompletionWriter.*;

/** Host store+writer contract. Close/native/frame/identity verifier is a
 * synthetic double only; actual MediaCodec/MediaRecorder never invoked. */
public final class LegacyAudioCompletionWriterTest {
    static final String INSTALL="11111111-1111-4111-8111-111111111111",OTHER="22222222-2222-4222-8222-222222222222";
    static int checks;
    static void ok(boolean b,String name){checks++;if(!b)throw new AssertionError(name);}
    static class Fixture {
        final Context c;final String mid;final Session session;final List<Closed> proofs=new ArrayList<>();
        final Map<String,File> files=new LinkedHashMap<>();
        Fixture(Context c,boolean auto)throws Exception{this.c=c;mid=MeetingStore.create(c,"Synthetic",auto?"https://fixture.invalid":"",auto?"token-ref":"",auto).getString("meeting_id");session=new Session(INSTALL,mid);}
        void audio(byte[] data,boolean proof)throws Exception{
            String id=MeetingStore.id(),when=MeetingStore.now();MeetingStore.openSegment(c,mid,id,when);File f=MeetingStore.asset(c,mid,id+".m4a");Files.write(f.toPath(),data);JSONObject item=MeetingStore.media(id,"audio",f,when);MeetingStore.state(c,mid,"recording");MeetingStore.closeSegment(c,mid,item);
            Closed close=new Closed(mid,id,item.getString("sha256"),data.length,44100,44100,1,"synthetic-inode-"+id);files.put(id,f);proofs.add(close);session.committed(proof?close:null,item);
        }
        boolean verify(List<Closed> closed,boolean full)throws Exception{
            if(closed.size()!=files.size())return false;
            for(Closed p:closed){File f=files.get(p.id);if(f==null||f.length()!=p.bytes)return false;if(full&&!p.sha.equals(hex(java.security.MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(f.toPath())))))return false;}
            return true;
        }
        void finishing()throws Exception{ok(MeetingStore.beginFinishing(c,mid),"reserve finish");}
        JSONObject load()throws Exception{return MeetingStore.load(c,mid);}
        Prepared prepare(boolean stopped)throws Exception{return session.prepare(load(),MeetingStore.active(c),INSTALL,stopped,this::verify);}
        FinishGuard guard(String identity,boolean released,boolean current){return new FinishGuard(){public String installation(){return identity;}public boolean released(){return released;}public boolean current(List<Closed> exact,boolean hash)throws Exception{return current&&verify(exact,hash);}};}
        void finish(Prepared prepared,FinishGuard guard)throws Exception{MeetingStore.finish(c,mid,prepared,guard);}
    }
    public static void main(String[] args)throws Exception{
        Path parent=Files.createTempDirectory("meetkit-audio-seal-synthetic-");try{
            Context c=new Context(parent.toFile());
            Fixture valid=new Fixture(c,false);valid.audio(new byte[]{1,2,3},true);MeetingStore.state(c,valid.mid,"paused");valid.audio(new byte[]{4,5,6,7},true);valid.finishing();Prepared p=valid.prepare(true);ok(p!=null,"two exact closes prepared");valid.finish(p,valid.guard(INSTALL,true,true));
            JSONObject stored=valid.load(),receipt=stored.getJSONObject(FIELD);ok(stored.getString("state").equals("finished")&&stored.getString("delivery").equals("local"),"normal finished");ok(receipt.length()==6&&receipt.getString("domain").equals(DOMAIN)&&receipt.getString("installation_id").equals(INSTALL)&&receipt.getString("meeting_id").equals(valid.mid),"exact schema");
            StringBuilder independent=new StringBuilder(DOMAIN+"\n"+INSTALL+"\n"+valid.mid+"\n");for(Closed close:valid.proofs)independent.append(close.id+"\n"+close.name+"\n"+close.sha+"\n"+close.bytes+"\n"+close.frames+"\n"+close.rate+"\n"+close.channels+"\n");
            ok(receipt.getString("audio_seal_sha256").equals(hex(java.security.MessageDigest.getInstance("SHA-256").digest(independent.toString().getBytes(StandardCharsets.UTF_8)))),"V6 domain digest parity");
            synchronized(MeetingStore.class){LegacyTranscriptSelectionSpike.Permit selected=new LegacyTranscriptSelectionSpike.Permit(INSTALL,valid.mid,"he",1,true,true,true,true);ok(LegacyAudioProvenance.readCurrent(c,selected).digest.equals(receipt.getString("audio_seal_sha256")),"actual writer private witness roundtrip");}
            JSONArray rows=receipt.getJSONArray("ordered_audio");ok(rows.length()==2&&rows.getJSONObject(1).getLong("decoded_frames")==44100&&rows.getJSONObject(1).getInt("sample_rate")==44100&&rows.getJSONObject(1).getInt("channels")==1,"exact ordered PCM facts");
            ok(!MeetingStore.manifest(stored).has(FIELD)&&!MeetingStore.manifest(stored).toString().contains(INSTALL),"upload manifest excludes private seal");ByteArrayOutputStream out=new ByteArrayOutputStream();MeetingStore.exportLocal(c,valid.mid,out);try(ZipInputStream z=new ZipInputStream(new ByteArrayInputStream(out.toByteArray()))){ZipEntry e;boolean seen=false;while((e=z.getNextEntry())!=null)if(e.getName().equals("meeting.json")){JSONObject exported=new JSONObject(new String(z.readAllBytes(),StandardCharsets.UTF_8));ok(!exported.has(FIELD)&&!exported.toString().contains(INSTALL),"ZIP excludes seal identity");seen=true;}ok(seen,"actual ZIP manifest observed");}
            ok(p.receiptIfCurrent(stored,valid.mid,valid.guard(INSTALL,true,true))==null,"prepared proof not reusable");
            Fixture missing=new Fixture(c,true);missing.audio(new byte[]{7},false);missing.finishing();ok(missing.prepare(true)==null,"missing close unqualified");missing.finish(null,null);ok(!missing.load().has(FIELD)&&missing.load().getString("delivery").equals("pending"),"ordinary Finish/upload semantics unchanged");
            Fixture release=new Fixture(c,false);release.audio(new byte[]{8},true);release.finishing();ok(release.prepare(false)==null,"release unknown denies proof");release.finish(null,null);ok(!release.load().has(FIELD),"ordinary record retains no proof");
            Fixture stale=new Fixture(c,false);stale.audio(new byte[]{9},true);stale.finishing();Prepared staleProof=stale.prepare(true);ok(staleProof!=null,"stale case prepared");stale.finish(staleProof,stale.guard(OTHER,true,true));ok(!stale.load().has(FIELD),"installation mismatch no proof");
            Fixture changed=new Fixture(c,false);changed.audio(new byte[]{10},true);changed.finishing();Files.write(changed.files.values().iterator().next().toPath(),new byte[]{11});ok(changed.prepare(true)==null,"same-length changed source hash held");changed.finish(null,null);ok(changed.load().getString("state").equals("finished")&&!changed.load().has(FIELD),"optional held source ordinary finish");
            Fixture changedAfter=new Fixture(c,false);changedAfter.audio(new byte[]{12},true);changedAfter.finishing();Prepared after=changedAfter.prepare(true);ok(after!=null,"post-prepare case");changedAfter.finish(after,changedAfter.guard(INSTALL,true,false));ok(!changedAfter.load().has(FIELD),"identity/inventory changed after preparation");
            Fixture manifestChanged=new Fixture(c,false);manifestChanged.audio(new byte[]{13},true);manifestChanged.finishing();Prepared old=manifestChanged.prepare(true);JSONObject edited=manifestChanged.load();edited.put("title","Other synthetic title");MeetingStore.save(c,edited);manifestChanged.finish(old,manifestChanged.guard(INSTALL,true,true));ok(!manifestChanged.load().has(FIELD),"changed manifest denies receipt");
            Fixture interrupted=new Fixture(c,false);interrupted.audio(new byte[]{14},true);MeetingStore.interrupt(c,interrupted.mid);MeetingStore.finishInterrupted(c,interrupted.mid);ok(!interrupted.load().has(FIELD)&&interrupted.load().getBoolean("recovery_required"),"interrupted salvage never sealed");
            Fixture atomic=new Fixture(c,false);atomic.audio(new byte[]{15},true);atomic.finishing();Prepared prepared=atomic.prepare(true);AtomicFile.skipFinishForName="meeting.json";try{atomic.finish(prepared,atomic.guard(INSTALL,true,true));throw new AssertionError("ambiguous save admitted");}catch(IOException expected){checks++;}ok(atomic.load().getString("state").equals("finishing")&&!atomic.load().has(FIELD),"silent atomic nonreplacement no falsely published seal");atomic.finish(null,null);ok(!atomic.load().has(FIELD)&&atomic.load().getString("state").equals("finished"),"ordinary explicit subsequent host finish no stale proof");
            Fixture camera=new Fixture(c,false);camera.audio(new byte[]{16},true);String photo=MeetingStore.id();int request=MeetingStore.openPhoto(c,camera.mid,photo);File cameraStage=MeetingStore.cameraStage(c,camera.mid,photo);Files.write(cameraStage.toPath(),new byte[]{1,2,3});MeetingStore.cancelPhoto(c,camera.mid,photo,request);camera.finishing();Prepared cameraProof=camera.prepare(true);ok(cameraProof!=null,"camera-only recovery separate audio proof");camera.finish(cameraProof,camera.guard(INSTALL,true,true));JSONObject recovery=camera.load();ok(recovery.has(FIELD)&&recovery.getBoolean("recovery_required")&&recovery.getString("delivery").equals("local (recovery)")&&!recovery.getBoolean("automatic_upload")&&cameraStage.exists(),"camera retention remains local and untouched");ok(!MeetingStore.manifest(recovery).has(FIELD),"camera manifest remains private");
            Fixture raw=new Fixture(c,false);raw.audio(new byte[]{17},true);MeetingStore.state(c,raw.mid,"paused");String rawId=MeetingStore.id();MeetingStore.openSegment(c,raw.mid,rawId,MeetingStore.now());Files.write(MeetingStore.asset(c,raw.mid,rawId+".m4a").toPath(),new byte[]{18});raw.finishing();ok(raw.prepare(true)==null,"open tail never verified");MeetingStore.finishInterrupted(c,raw.mid);ok(!raw.load().has(FIELD)&&raw.load().has("open_segment"),"abandoned raw tail retained");
            Fixture reordered=new Fixture(c,false);reordered.audio(new byte[]{19},true);MeetingStore.state(c,reordered.mid,"paused");reordered.audio(new byte[]{20},true);reordered.finishing();JSONObject reorderedManifest=reordered.load();JSONArray all=reorderedManifest.getJSONArray("items");reorderedManifest.put("items",new JSONArray().put(all.getJSONObject(1)).put(all.getJSONObject(0)));MeetingStore.save(c,reorderedManifest);ok(reordered.prepare(true)==null,"manifest audio order mismatch denies completion");reordered.finish(null,null);
            try{new Session("00000000-0000-0000-0000-000000000000",valid.mid);throw new AssertionError("zero install accepted");}catch(IOException expected){checks++;}
            System.out.println("LegacyAudioCompletionWriter: "+checks+" host checks PASS (synthetic verifier and AtomicFile doubles; no Android decode/release)");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(parent)){paths.sorted(Comparator.reverseOrder()).forEach(f->{try{Files.delete(f);}catch(IOException e){throw new UncheckedIOException(e);}});}}
    }
}
