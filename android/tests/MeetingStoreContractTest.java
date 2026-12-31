package com.inpersonmeetkit.app;
import android.content.Context;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import org.json.*;
/** Executes real production MeetingStore with local test doubles and synthetic bytes. */
public final class MeetingStoreContractTest {
    private static int checks;
    private static void check(boolean b,String name){checks++;if(!b)throw new AssertionError(name);}
    private interface Work {void run()throws Exception;}
    private static void fails(Work w,String name)throws Exception{
        try{w.run();throw new AssertionError(name);}catch(IOException expected){checks++;}
    }
    public static void main(String[] args)throws Exception{
        Path dir=Files.createTempDirectory("meetkit-foundation-contract-");
        try{
            Context c=new Context(dir.toFile());JSONObject m=MeetingStore.create(c,"Synthetic","https://example.invalid","private-token-reference",true);
            String mid=m.getString("meeting_id"),part=MeetingStore.id(),when=MeetingStore.now();check(mid.equals(MeetingStore.active(c)),"active meeting saved");
            fails(()->MeetingStore.create(c,"Second","","",false),"no overlapping meeting");
            MeetingStore.openSegment(c,mid,part,when);JSONObject opened=MeetingStore.load(c,mid);
            check(part.equals(opened.getJSONObject("open_segment").getString("id")),"journal precedes raw bytes");
            File audio=MeetingStore.asset(c,mid,part+".m4a");Files.write(audio.toPath(),new byte[]{1,2,3,4});
            fails(()->MeetingStore.finish(c,mid),"cannot seal with unknown tail");
            JSONObject item=MeetingStore.media(part,"audio",audio,when);
            check("9f64a747e1b97f131fabb6b447296c9b6f0201e79fb3c5356e6c77e89b6a806a".equals(item.getString("sha256")),"exact checksum");
            MeetingStore.closeSegment(c,mid,item);JSONObject closed=MeetingStore.load(c,mid);
            check(!closed.has("open_segment")&&closed.getJSONArray("items").length()==1,"atomic commit and journal clear");
            MeetingStore.state(c,mid,"paused");String tail=MeetingStore.id();MeetingStore.openSegment(c,mid,tail,MeetingStore.now());
            File partial=MeetingStore.asset(c,mid,tail+".m4a");Files.write(partial.toPath(),new byte[]{9,8,7});
            MeetingStore.interrupt(c,mid);JSONObject interrupted=MeetingStore.load(c,mid);check(!interrupted.getBoolean("automatic_upload"),"auto delivery disabled immediately");
            MeetingStore.finishInterrupted(c,mid);JSONObject kept=MeetingStore.load(c,mid);
            check(kept.getBoolean("recovery_required")&&kept.has("open_segment"),"raw tail remains visible");
            check(kept.getJSONArray("items").length()==1,"unknown raw tail not promoted");
            check(MeetingStore.active(c).isEmpty(),"reviewed session cleared");
            check(MeetingStore.localMedia(c,mid).size()==2,"both complete and raw media retained");
            ByteArrayOutputStream output=new ByteArrayOutputStream();MeetingStore.exportLocal(c,mid,output);
            Map<String,byte[]> entries=new HashMap<>();try(ZipInputStream zip=new ZipInputStream(new ByteArrayInputStream(output.toByteArray()))){ZipEntry entry;while((entry=zip.getNextEntry())!=null){ByteArrayOutputStream data=new ByteArrayOutputStream();byte[] buf=new byte[128];int n;while((n=zip.read(buf))!=-1)data.write(buf,0,n);entries.put(entry.getName(),data.toByteArray());}}
            check(entries.size()==3&&Arrays.equals(new byte[]{9,8,7},entries.get(tail+".m4a")),"ZIP contains exact raw tail");
            String json=new String(entries.get("meeting.json"),StandardCharsets.UTF_8);check(!json.contains("private-token-reference")&&!json.contains("example.invalid"),"no server or credential reference exported");
            JSONObject exported=new JSONObject(json);check(exported.getJSONArray("unverified_local_media").length()==1,"raw tail explicitly unverified");
            JSONObject next=MeetingStore.create(c,"Next","https://example.invalid","private-token-reference",true);String nid=next.getString("meeting_id");
            String rid=MeetingStore.id();String nextWhen=MeetingStore.now();MeetingStore.openSegment(c,nid,rid,nextWhen);File nextAudio=MeetingStore.asset(c,nid,rid+".m4a");Files.write(nextAudio.toPath(),new byte[]{5,6});MeetingStore.state(c,nid,"recording");
            check(MeetingStore.beginFinishing(c,nid),"clean pre-seal reservation");fails(()->MeetingStore.finish(c,nid),"reserved seal waits for open audio segment");MeetingStore.closeSegment(c,nid,MeetingStore.media(rid,"audio",nextAudio,nextWhen));MeetingStore.finish(c,nid);check("pending".equals(MeetingStore.load(c,nid).getString("delivery")),"consented clean seal pending");
            fails(()->MeetingStore.markItemAccepted(c,nid,rid),"no item receipt without manifest ack");
            MeetingStore.markManifestAccepted(c,nid);fails(()->MeetingStore.markItemAccepted(c,nid,MeetingStore.id()),"unknown item receipt rejected");MeetingStore.markItemAccepted(c,nid,rid);MeetingStore.markItemAccepted(c,nid,rid);
            check(MeetingStore.manifestAccepted(c,nid)&&MeetingStore.acknowledgedItems(c,nid).size()==1,"durable idempotent local receipts");
            JSONObject manifest=MeetingStore.manifest(MeetingStore.load(c,nid));check(!manifest.has("acknowledged_items")&&!manifest.has("manifest_accepted"),"receipt state never sent as manifest");
            check(MeetingStore.recent(c,1).size()==1,"bounded history");
            // Separate Android Activity instances share this store contract.
            String photoMeeting=MeetingStore.create(c,"Photo race","","",true).getString("meeting_id");
            String photoAudio=MeetingStore.id(),photoWhen=MeetingStore.now();MeetingStore.openSegment(c,photoMeeting,photoAudio,photoWhen);File photoAudioFile=MeetingStore.asset(c,photoMeeting,photoAudio+".m4a");Files.write(photoAudioFile.toPath(),new byte[]{2,4,6});
            MeetingStore.state(c,photoMeeting,"recording");String photo=MeetingStore.id();int request=MeetingStore.openPhoto(c,photoMeeting,photo);
            check(MeetingStore.photoOpen(c,photoMeeting,photo),"camera ownership is durable");
            check(!MeetingStore.beginFinishing(c,photoMeeting),"second Activity cannot reserve finish before camera result");
            fails(()->MeetingStore.finish(c,photoMeeting),"second Activity cannot seal while photo pending");
            fails(()->MeetingStore.openPhoto(c,photoMeeting,MeetingStore.id()),"second photo command denied while camera pending");
            check(FoundationPolicy.canPause(MeetingStore.load(c,photoMeeting).getString("state"),true,true),"pause still allowed while camera pending");
            fails(()->MeetingStore.resolvePhotoAfterPause(c,photoMeeting,photo),"manual local photo resolution requires stopped microphone");
            MeetingStore.state(c,photoMeeting,"pausing");MeetingStore.closeSegment(c,photoMeeting,MeetingStore.media(photoAudio,"audio",photoAudioFile,photoWhen));
            MeetingStore.addText(c,photoMeeting,"break","Pause");MeetingStore.state(c,photoMeeting,"paused");
            check("paused".equals(MeetingStore.load(c,photoMeeting).getString("state"))&&MeetingStore.photoOpen(c,photoMeeting,photo),"pause preserves camera reservation");
            check(!MeetingStore.beginFinishing(c,photoMeeting),"paused meeting still cannot seal pending camera");
            File jpg=MeetingStore.asset(c,photoMeeting,photo+".jpg"),source=MeetingStore.cameraStage(c,photoMeeting,photo);
            check(!source.equals(jpg)&&!jpg.exists(),"camera sees staging inode only");
            Files.write(source.toPath(),new byte[]{10,11,12});
            try(RandomAccessFile lateWriter=new RandomAccessFile(source,"rw")){
                fails(()->MeetingStore.closePhoto(c,photoMeeting,MeetingStore.id(),request,f->{}),"unrelated camera callback rejected");
                fails(()->MeetingStore.closePhoto(c,photoMeeting,photo,request+1,f->{}),"wrong request rejected");
                File failedTemp=new File(source.getParentFile(),photo+".snapshot.tmp");
                fails(()->MeetingStore.closePhoto(c,photoMeeting,photo,request,f->{throw new IOException("synthetic validation failure");}),"validation failure");
                check(!failedTemp.exists()&&source.exists()&&MeetingStore.photoOpen(c,photoMeeting,photo),"only private failed snapshot removed");
                MeetingStore.closePhoto(c,photoMeeting,photo,request,f->check(Arrays.equals(Files.readAllBytes(f.toPath()),new byte[]{10,11,12}),"synthetic validator sees private snapshot"));
                lateWriter.seek(0);lateWriter.write(99);lateWriter.getFD().sync();
                check(source.exists()&&Arrays.equals(Files.readAllBytes(source.toPath()),new byte[]{99,11,12}),"late write retained");
                check(Arrays.equals(Files.readAllBytes(jpg.toPath()),new byte[]{10,11,12}),"committed photo independent of late write");
            }
            check(!MeetingStore.photoOpen(c,photoMeeting,photo),"photo and journal committed together");
            check(MeetingStore.beginFinishing(c,photoMeeting),"second Activity can finish only after photo result");
            fails(()->MeetingStore.openPhoto(c,photoMeeting,MeetingStore.id()),"photo cannot start after seal reserved");
            MeetingStore.finish(c,photoMeeting);JSONObject photoRecord=MeetingStore.load(c,photoMeeting);
            check(MeetingStore.manifest(photoRecord).getJSONArray("items").length()==3,"sealed manifest contains audio, break and photo");
            check(!photoRecord.optBoolean("automatic_upload")&&photoRecord.optBoolean("camera_original_upload_opt_in"),"retention local-only, original opt-in preserved");
            fails(()->MeetingStore.closePhoto(c,photoMeeting,photo,request,f->{}),"late duplicate cannot attach");
            String lost=MeetingStore.create(c,"Legacy lost camera","","",true).getString("meeting_id");MeetingStore.state(c,lost,"recording");
            String lostPhoto=MeetingStore.id();JSONObject old=MeetingStore.load(c,lost);
            old.put("open_photo",new JSONObject().put("id",lostPhoto).put("filename",lostPhoto+".jpg").put("opened_at",MeetingStore.now()));MeetingStore.save(c,old);
            File raw=MeetingStore.asset(c,lost,lostPhoto+".jpg");Files.write(raw.toPath(),new byte[]{13,14});
            fails(()->MeetingStore.cameraStage(c,lost,lostPhoto),"legacy receipt cannot grant again");
            check(!MeetingStore.beginFinishing(c,lost),"lost callback blocks finish");
            fails(()->MeetingStore.resolvePhotoAfterPause(c,lost,lostPhoto),"cannot recover while recording");MeetingStore.state(c,lost,"paused");MeetingStore.resolvePhotoAfterPause(c,lost,lostPhoto);
            check(!MeetingStore.load(c,lost).optBoolean("automatic_upload"),"paused explicit uncertain resolution disables upload");
            check(raw.exists()&&MeetingStore.localMedia(c,lost).isEmpty()&&MeetingStore.beginFinishing(c,lost),"legacy source retained not exposed as stable media");
            MeetingStore.finish(c,lost);check(MeetingStore.load(c,lost).optString("delivery").startsWith("local"),"lost camera cannot enter pending delivery");
            String canceled=MeetingStore.create(c,"Canceled photo","","",true).getString("meeting_id");MeetingStore.state(c,canceled,"recording");
            String empty=MeetingStore.id();int canceledRequest=MeetingStore.openPhoto(c,canceled,empty);check(canceledRequest>request,"request never reused");
            File pending=MeetingStore.cameraStage(c,canceled,empty);
            try(RandomAccessFile lateWriter=new RandomAccessFile(pending,"rw")){
                MeetingStore.cancelPhoto(c,canceled,empty,canceledRequest);
                lateWriter.write(new byte[]{13,14,15});lateWriter.getFD().sync();
                check(pending.exists()&&pending.length()==3,"empty cancel preserves late writer despite callback");
                check(!MeetingStore.load(c,canceled).optBoolean("automatic_upload"),"cancel local-only without closure proof");
            }
            String nextPhoto=MeetingStore.id();int nextRequest=MeetingStore.openPhoto(c,canceled,nextPhoto);Files.write(MeetingStore.cameraStage(c,canceled,nextPhoto).toPath(),new byte[]{2,3});
            fails(()->MeetingStore.cancelPhoto(c,canceled,nextPhoto,canceledRequest),"stale prior request cannot cancel new camera");
            MeetingStore.state(c,canceled,"paused");
            fails(()->MeetingStore.closePhoto(c,canceled,nextPhoto,nextRequest,f->MeetingStore.resolvePhotoAfterPause(c,canceled,nextPhoto)),"recovery during private validation fences exact stale result");
            check(!MeetingStore.asset(c,canceled,nextPhoto+".jpg").exists()&&!new File(c.getFilesDir(),"meetings/"+canceled+"/"+nextPhoto+".snapshot.tmp").exists(),"stale snapshot never installed or leaked");
            check(MeetingStore.beginFinishing(c,canceled),"recovery clears journal");MeetingStore.finish(c,canceled);
            String retry=MeetingStore.create(c,"Clean retry","","",true).getString("meeting_id");MeetingStore.state(c,retry,"recording");check(MeetingStore.beginFinishing(c,retry),"clean meeting reserve");MeetingStore.finish(c,retry);
            MeetingStore.delivery(c,retry,"blocked (HTTP 403)");check(MeetingStore.retryBlocked(c,retry),"explicit retry atomically resets blocked");
            check(!MeetingStore.retryBlocked(c,retry),"stale repeat does not reset pending or receipt");
            System.out.println("MeetingStoreContract: "+checks+" checks passed (host doubles, no Android/media execution).");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(dir)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.delete(p);}catch(IOException e){throw new UncheckedIOException(e);}});}}
    }
}
