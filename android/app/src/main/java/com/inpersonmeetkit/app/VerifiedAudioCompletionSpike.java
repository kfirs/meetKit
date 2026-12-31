package com.inpersonmeetkit.app;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
/** Product-shaped unbound receipt reference. Only a future actual recorder
 * finalization adapter may mint these proofs from same-descriptor AAC checks
 * and physical release. A digest is not a signature or external grant. */
final class VerifiedAudioCompletionSpike {
 static final String DOMAIN="meetmekit.legacy.verified-audio-completion.v1";
 static final class Closed {
  final String id,name,sha;final long bytes,decodedFrames;final int rate,channels;
  private Closed(String id,String name,String sha,long bytes,long frames,int rate,int channels){this.id=id;this.name=name;this.sha=sha;this.bytes=bytes;decodedFrames=frames;this.rate=rate;this.channels=channels;}
 }
 /** Only trusted recorder Close can supply evidence; booleans are synthetic
  * inputs in this reference, never proof merely because caller sets them. */
 static Closed afterValidatedClose(String id,String name,String sha,long bytes,long decodedFrames,int rate,int channels,boolean recorderDrained,boolean micReleased,boolean sameDescriptorHashedAndValidated)throws Exception{
  need(recorderDrained&&micReleased&&sameDescriptorHashedAndValidated,"audio_close_unverified");
  need(LegacyTranscriptSelectionSpike.id(id)&&name!=null&&name.equals(id+".m4a")&&sha!=null&&sha.matches("[0-9a-f]{64}")&&bytes>0&&bytes<=64L*1024*1024,"audio_close_identity");
  need(rate>=8000&&rate<=48000&&channels==1&&decodedFrames>0&&decodedFrames<=3601L*rate,"audio_close_pcm");
  return new Closed(id,name,sha,bytes,decodedFrames,rate,channels);
 }
 static final class Seal {
  final String installation,meeting,digest;final List<Closed> ordered;
  private Seal(String installation,String meeting,List<Closed> closed)throws Exception{
   this.installation=installation;this.meeting=meeting;ordered=Collections.unmodifiableList(new ArrayList<>(closed));Set<String> ids=new HashSet<>();StringBuilder b=new StringBuilder(DOMAIN).append('\n').append(installation).append('\n').append(meeting).append('\n');
   for(Closed c:ordered){need(c!=null&&ids.add(c.id),"audio_close_duplicate");b.append(c.id).append('\n').append(c.name).append('\n').append(c.sha).append('\n').append(c.bytes).append('\n').append(c.decodedFrames).append('\n').append(c.rate).append('\n').append(c.channels).append('\n');}
   digest=hash(b.toString().getBytes(StandardCharsets.UTF_8));
  }
  JSONObject receipt()throws Exception{
   JSONArray rows=new JSONArray();for(Closed c:ordered)rows.put(new JSONObject().put("id",c.id).put("filename",c.name).put("sha256",c.sha).put("size_bytes",c.bytes).put("decoded_frames",c.decodedFrames).put("sample_rate",c.rate).put("channels",c.channels));
   return new JSONObject().put("schema_version",1).put("domain",DOMAIN).put("installation_id",installation).put("meeting_id",meeting).put("ordered_audio",rows).put("audio_seal_sha256",digest);
  }
  void verify(String selectedInstallation,String selectedMeeting,List<Audio> actual,JSONObject persisted)throws Exception{
   need(installation.equals(selectedInstallation)&&meeting.equals(selectedMeeting)&&actual.size()==ordered.size()&&persisted!=null&&persisted.length()==6&&intValue(persisted,"schema_version")==1&&DOMAIN.equals(rawString(persisted,"domain"))&&installation.equals(rawString(persisted,"installation_id"))&&meeting.equals(rawString(persisted,"meeting_id"))&&digest.equals(rawString(persisted,"audio_seal_sha256")),"audio_seal_mismatch");
   JSONArray rows=persisted.getJSONArray("ordered_audio");need(rows.length()==ordered.size(),"audio_seal_mismatch");
   long resampledFrames=0;
   for(int i=0;i<ordered.size();i++){
    Closed c=ordered.get(i);Audio a=actual.get(i);JSONObject row=rows.getJSONObject(i);
    need(c.id.equals(a.id)&&c.name.equals(a.name)&&c.sha.equals(a.digest)&&c.bytes==a.bytes&&row.length()==7&&c.id.equals(rawString(row,"id"))&&c.name.equals(rawString(row,"filename"))&&c.sha.equals(rawString(row,"sha256"))&&c.bytes==intValue(row,"size_bytes")&&c.decodedFrames==intValue(row,"decoded_frames")&&c.rate==intValue(row,"sample_rate")&&c.channels==intValue(row,"channels"),"audio_seal_mismatch");
    resampledFrames=Math.addExact(resampledFrames,c.decodedFrames*16000L/c.rate);need(resampledFrames<=MAX_FRAMES,"selected_audio_duration_limit");
   }
  }
 }
 private static long intValue(JSONObject o,String key)throws Exception{Object x=o.get(key);need(x instanceof Integer||x instanceof Long,"audio_seal_mismatch");return ((Number)x).longValue();}
 /** Normal actual Finish transaction only. No interrupted/manual salvage
  * path or generic recovery guess. The existing raw manifest isn't rewritten
  * automatically. A missing proof must not block retaining the recording. */
 static Seal atNormalFinish(String installation,String meeting,List<Closed> exactAllCommittedAudio,boolean normalFinish,boolean actualHardwareReleased,boolean noOpenAudio,boolean noOpenPhoto)throws Exception{
  need(normalFinish&&actualHardwareReleased&&noOpenAudio&&noOpenPhoto,"audio_completion_unverified");
  need(id(installation)&&id(meeting)&&exactAllCommittedAudio!=null&&!exactAllCommittedAudio.isEmpty()&&exactAllCommittedAudio.size()<=512,"audio_completion_scope");
  return new Seal(installation,meeting,exactAllCommittedAudio);
 }
}
