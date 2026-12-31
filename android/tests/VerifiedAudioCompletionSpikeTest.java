package com.inpersonmeetkit.app;
import java.util.*;
import java.nio.charset.StandardCharsets;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.VerifiedAudioCompletionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpikeTest.*;
/** Pure trusted-authority doubles, exact positive camera-only retention & negative audio proof. */
public final class VerifiedAudioCompletionSpikeTest {
 static int checks;interface Call{void run()throws Exception;}static void ok(boolean b){if(!b)throw new AssertionError();checks++;}static void no(Call c)throws Exception{try{c.run();throw new AssertionError("must reject");}catch(Exception e){checks++;}}
 static Closed close(String id,long frames)throws Exception{return afterValidatedClose(id,id+".m4a",SHA,123,frames,44100,1,true,true,true);}
 static Seal seal()throws Exception{return atNormalFinish(INSTALL,MEETING,Arrays.asList(close(A,44100),close(B,88200)),true,true,true,true);}
 static JSONObject retained(String id,boolean legacy)throws Exception{JSONObject r=new JSONObject().put("id",id).put("retention",legacy?"unverified legacy camera source; no cleanup proof":"unverified camera source; no cleanup proof");if(legacy)r.put("legacy_output",true);return r;}
 static JSONObject photographed(Seal s)throws Exception{return fixture().put("recovery_required",true).put("delivery","local (recovery)").put("camera_original_upload_opt_in",false).put("retained_camera_sources",new JSONArray().put(retained(PHOTO,false))).put("audio_completion_v1",s.receipt());}
 static Selection read(JSONObject m,Seal s,List<String> inventory)throws Exception{return bind(permit(),p->new Snapshot(INSTALL,MEETING,1,m.toString().getBytes(StandardCharsets.UTF_8),inventory,s));}
 public static void main(String[]args)throws Exception{
  Seal seal=seal();JSONObject m=photographed(seal);Selection selected=read(m,seal,names());ok(selected.verifiedClosedAudioSet&&selected.cameraSourceRetained&&!selected.shareable&&!selected.wholeMeetingComplete&&selected.audioSeal.equals(seal.digest)&&selected.ordered.size()==2&&selected.cameraNotice.contains("remain private"));ok(selected.key.equals(read(m,seal,names()).key));
  List<String> withStage=new ArrayList<>(names());withStage.add(PHOTO+".camera.tmp");
  Selection save=read(m,seal,withStage);ok(save.verifiedClosedAudioSet&&save.cameraSourceRetained&&!save.shareable&&save.ordered.size()==2&&save.key.equals(selected.key));
  JSONObject canceled=photographed(seal);JSONArray cancelItems=canceled.getJSONArray("items");cancelItems.remove(2);
  List<String> canceledFiles=new ArrayList<>(withStage);canceledFiles.remove(PHOTO+".jpg");
  Selection cancel=read(canceled,seal,canceledFiles);ok(cancel.verifiedClosedAudioSet&&cancel.cameraSourceRetained&&cancel.ordered.size()==2&&!cancel.shareable);
  List<String> unknownStage=new ArrayList<>(withStage);unknownStage.add(OTHER+".camera.tmp");no(()->read(m,seal,unknownStage));
  List<String> unexpectedPhoto=new ArrayList<>(canceledFiles);unexpectedPhoto.add(PHOTO+".jpg");no(()->read(canceled,seal,unexpectedPhoto));
  Audio first=selected.ordered.get(0),second=selected.ordered.get(1);ok(first.expectedDecodedFrames==44100L&&first.expectedRate==44100&&first.expectedChannels==1&&second.expectedDecodedFrames==88200L);
  first.verifySealedDecode(A,A+".m4a",SHA,123,44100,44100,1);checks++;
  no(()->first.verifySealedDecode(B,A+".m4a",SHA,123,44100,44100,1));no(()->first.verifySealedDecode(A,B+".m4a",SHA,123,44100,44100,1));no(()->first.verifySealedDecode(A,A+".m4a","bad",123,44100,44100,1));no(()->first.verifySealedDecode(A,A+".m4a",SHA,124,44100,44100,1));no(()->first.verifySealedDecode(A,A+".m4a",SHA,123,44099,44100,1));no(()->first.verifySealedDecode(A,A+".m4a",SHA,123,44100,16000,1));no(()->first.verifySealedDecode(A,A+".m4a",SHA,123,44100,44100,2));
  Audio plain=read(fixture(),null,names()).ordered.get(0);ok(plain.expectedDecodedFrames==null&&plain.expectedRate==null&&plain.expectedChannels==null);no(()->plain.verifySealedDecode(A,A+".m4a",SHA,123,44100,44100,1));
  no(()->read(m,null,names()));JSONObject missing=photographed(seal);missing.remove("audio_completion_v1");no(()->read(missing,seal,names()));no(()->read(missing,null,names()));
  for(String key:Arrays.asList("audio_seal_sha256","meeting_id","installation_id","domain")){JSONObject bad=photographed(seal);bad.getJSONObject("audio_completion_v1").put(key,"wrong");no(()->read(bad,seal,names()));}
  for(String key:Arrays.asList("decoded_frames","size_bytes","sample_rate","channels")){JSONObject bad=photographed(seal);bad.getJSONObject("audio_completion_v1").getJSONArray("ordered_audio").getJSONObject(0).put(key,99);no(()->read(bad,seal,names()));}
  JSONObject bool=photographed(seal);bool.getJSONObject("audio_completion_v1").getJSONArray("ordered_audio").getJSONObject(0).put("channels",true);no(()->read(bool,seal,names()));
  JSONObject changed=photographed(seal);changed.getJSONArray("items").getJSONObject(0).put("sha256",String.join("",Collections.nCopies(64,"b")));no(()->read(changed,seal,names()));
  Seal other=atNormalFinish(INSTALL,MEETING,Arrays.asList(close(B,88200),close(A,44100)),true,true,true,true);no(()->read(photographed(other),other,names()));
  for(String field:Arrays.asList("open_segment","open_photo")){JSONObject bad=photographed(seal).put(field,new JSONObject());no(()->read(bad,seal,names()));}
  for(String status:Arrays.asList("local (interrupted)","pending","local")){JSONObject bad=photographed(seal).put("delivery",status);no(()->read(bad,seal,names()));}
  JSONObject ambiguous=photographed(seal);ambiguous.put("retained_camera_sources",new JSONArray());no(()->read(ambiguous,seal,names()));
  JSONObject opted=photographed(seal).put("camera_original_upload_opt_in",true);no(()->read(opted,seal,names()));
  JSONObject endpoints=photographed(seal).put("endpoint","https://example.invalid");no(()->read(endpoints,seal,names()));
  JSONObject rawLeak=photographed(seal);rawLeak.getJSONArray("retained_camera_sources").getJSONObject(0).put("path","camera-secret");no(()->read(rawLeak,seal,names()));
  List<String> withRaw=new ArrayList<>(names());withRaw.add("raw-stage.jpg");no(()->read(m,seal,withRaw));
  List<String> withUncommittedAudio=new ArrayList<>(names());withUncommittedAudio.add(OTHER+".m4a");no(()->read(m,seal,withUncommittedAudio));
  JSONObject legacy=photographed(seal);legacy.getJSONArray("retained_camera_sources").put(retained(OTHER,true));List<String> legacyFiles=new ArrayList<>(names());legacyFiles.add(OTHER+".jpg");Selection ls=read(legacy,seal,legacyFiles);ok(ls.ordered.size()==2&&ls.cameraSourceRetained&&!ls.shareable);
  JSONObject collision=photographed(seal).put("retained_camera_sources",new JSONArray().put(retained(PHOTO,true)));no(()->read(collision,seal,names()));
  for(String id:Arrays.asList(A,BREAK,NOTE)){JSONObject wrong=photographed(seal).put("retained_camera_sources",new JSONArray().put(retained(id,false)));no(()->read(wrong,seal,names()));}
  Seal wrongInstall=atNormalFinish(OTHER,MEETING,Arrays.asList(close(A,44100),close(B,88200)),true,true,true,true);no(()->read(photographed(wrongInstall),wrongInstall,names()));
  no(()->afterValidatedClose(A,A+".m4a",SHA,123,44100,44100,1,false,true,true));no(()->afterValidatedClose(A,A+".m4a",SHA,123,44100,44100,1,true,false,true));no(()->afterValidatedClose(A,A+".m4a",SHA,123,44100,44100,1,true,true,false));
  for(boolean[] b:new boolean[][]{{false,true,true,true},{true,false,true,true},{true,true,false,true},{true,true,true,false}})no(()->atNormalFinish(INSTALL,MEETING,Arrays.asList(close(A,44100)),b[0],b[1],b[2],b[3]));
  no(()->atNormalFinish(INSTALL,MEETING,Arrays.asList(close(A,44100),close(A,44100)),true,true,true,true));
  Seal longSeal=atNormalFinish(INSTALL,MEETING,Arrays.asList(close(A,44100L*600),close(B,44100L*301)),true,true,true,true);no(()->read(photographed(longSeal),longSeal,names()));
  JSONObject clean=fixture().put("audio_completion_v1",seal.receipt());Selection cleanSelected=read(clean,seal,names());ok(cleanSelected.verifiedClosedAudioSet&&!cleanSelected.cameraSourceRetained&&!cleanSelected.shareable);no(()->requireSameAtCommit(selected,permit(),p->new Snapshot(INSTALL,MEETING,1,clean.toString().getBytes(StandardCharsets.UTF_8),names(),seal)));
  System.out.println("UNBOUND_AUDIO_COMPLETION_CAMERA_SPLIT checks="+checks);
 }
}
