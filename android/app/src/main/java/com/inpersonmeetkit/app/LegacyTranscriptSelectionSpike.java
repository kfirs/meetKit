package com.inpersonmeetkit.app;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.*;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.*;
import org.json.*;

/** Unbound product-shaped reference. No actual owner/store/auth adapter, media reads,
 * native inference, app registration, permissions, export or agent delivery. */
final class LegacyTranscriptSelectionSpike {
  static final int MAX_MANIFEST=1024*1024,MAX_ITEMS=512,MAX_AUDIO=16,MAX_DIRECTORY=514;
  static final long MAX_AUDIO_BYTES=128L*1024*1024,MAX_FRAMES=16000L*900;
  static final String DOMAIN="meetmekit.legacy.local-transcript.v2", MODEL="zipformer2-66m-streaming-he@6c07526ebfdfc71d12ed4ce6aaebe32774a2613a",RUNTIME="sherpa-2.0.4",DECODER="android-aac-normalized-pts-v2";
  private static final String UUID="[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
  static void need(boolean ok,String why)throws IOException{if(!ok)throw new IOException(why);}
  static boolean id(String x){return x!=null&&x.matches(UUID)&&!x.equals("00000000-0000-0000-0000-000000000000");}
  static String hash(byte[] b)throws Exception{MessageDigest d=MessageDigest.getInstance("SHA-256");StringBuilder s=new StringBuilder();for(byte x:d.digest(b))s.append(String.format(Locale.ROOT,"%02x",x&255));return s.toString();}
  static String rawString(JSONObject j,String key)throws Exception{Object x=j.get(key);need(x instanceof String,"invalid_manifest_type");return (String)x;}
  static boolean rawBool(JSONObject j,String key,boolean optional)throws Exception{if(optional&&!j.has(key))return false;Object x=j.get(key);need(x instanceof Boolean,"invalid_manifest_type");return (Boolean)x;}
  static long positiveSize(JSONObject j,String key)throws Exception{Object x=j.get(key);need(x instanceof Integer||x instanceof Long,"invalid_manifest_type");long n=((Number)x).longValue();need(n>0,"invalid_audio_size");return n;}
  static String sha(JSONObject j,String key)throws Exception{String s=rawString(j,key);need(s.matches("[0-9a-f]{64}"),"invalid_audio_sha");return s;}
  static void timestamp(JSONObject j,String key)throws Exception{Instant.parse(rawString(j,key));}

  /** Mint only from existing trusted UI/store lease. These fields are test input
   * in this spike, not an Android permission or install identity implementation. */
  static final class Permit {
    final String installation,meeting,language;final long generation;
    final boolean explicit,foreground,idle,verifiedModel;
    Permit(String install,String meeting,String language,long generation,boolean explicit,boolean foreground,boolean idle,boolean verifiedModel){this.installation=install;this.meeting=meeting;this.language=language;this.generation=generation;this.explicit=explicit;this.foreground=foreground;this.idle=idle;this.verifiedModel=verifiedModel;}
  }
  static final class Snapshot {
    final String installation,meeting;final long generation;private final byte[] manifest;final Set<String> names;final VerifiedAudioCompletionSpike.Seal audioProof;
    Snapshot(String install,String meeting,long generation,byte[] manifest,Collection<String> names)throws IOException{this(install,meeting,generation,manifest,names,null);}
    Snapshot(String install,String meeting,long generation,byte[] manifest,Collection<String> names,VerifiedAudioCompletionSpike.Seal verifiedByCurrentAuthority)throws IOException{
      need(manifest!=null&&manifest.length>0&&manifest.length<=MAX_MANIFEST&&names!=null&&names.size()<=MAX_DIRECTORY,"selected_snapshot_bound");
      this.installation=install;this.meeting=meeting;this.generation=generation;this.manifest=manifest.clone();Set<String> n=new HashSet<>(names);need(n.size()==names.size(),"duplicate_private_path");this.names=Collections.unmodifiableSet(n);audioProof=verifiedByCurrentAuthority;
    }
    byte[] rawManifest(){return manifest.clone();}
  }
  interface CurrentAuthority {Snapshot current(Permit expected)throws Exception;}
  static final class Audio {
    final String id,name,digest;final long bytes;final Long expectedDecodedFrames;final Integer expectedRate,expectedChannels;
    Audio(String i,String n,String d,long b){this(i,n,d,b,null,null,null);}
    private Audio(String i,String n,String d,long b,Long frames,Integer rate,Integer channels){id=i;name=n;digest=d;bytes=b;expectedDecodedFrames=frames;expectedRate=rate;expectedChannels=channels;}
    Audio withVerifiedClose(VerifiedAudioCompletionSpike.Closed close)throws Exception{
      need(close!=null&&id.equals(close.id)&&name.equals(close.name)&&digest.equals(close.sha)&&bytes==close.bytes,"audio_seal_mismatch");
      return new Audio(id,name,digest,bytes,close.decodedFrames,close.rate,close.channels);
    }
    /** Actual decoder must compare source-domain frames (before resampling),
     * rate and channels plus same-descriptor bytes/hash. No synthetic tolerance.
     * Clean legacy without a typed close has no such sealed evidence. */
    void verifySealedDecode(String actualId,String actualName,String actualHash,long actualBytes,long sourceFrames,int rate,int channels)throws Exception{
      need(expectedDecodedFrames!=null&&expectedRate!=null&&expectedChannels!=null,"audio_close_proof_missing");
      need(id.equals(actualId)&&name.equals(actualName)&&digest.equals(actualHash)&&bytes==actualBytes&&expectedDecodedFrames==sourceFrames&&expectedRate==rate&&expectedChannels==channels,"sealed_audio_decode_mismatch");
    }
  }
  static final class Selection {
    final String installation,meeting,sourceDigest,key;final long generation;final List<Audio> ordered;final boolean legacy=true,wholeMeetingComplete=false,shareable=false,verifiedClosedAudioSet;final boolean cameraSourceRetained;final String cameraNotice,audioSeal;
    Selection(Permit p,String source,List<Audio> audio,VerifiedAudioCompletionSpike.Seal proof,boolean cameraRetained)throws Exception{installation=p.installation;meeting=p.meeting;generation=p.generation;sourceDigest=source;ordered=Collections.unmodifiableList(new ArrayList<>(audio));
      audioSeal=proof==null?"":proof.digest;verifiedClosedAudioSet=proof!=null;cameraSourceRetained=cameraRetained;cameraNotice=cameraRetained?"Transcribing verified saved audio only. Unverified camera sources remain private and are excluded.":"Saved audio only; no automatic sharing.";
      StringBuilder s=new StringBuilder(DOMAIN).append('\n').append(installation).append('\n').append(meeting).append('\n').append(source).append('\n').append(audioSeal).append("\nhe\n").append(MODEL).append('\n').append(RUNTIME).append('\n').append(DECODER).append("\n16000\n");
      for(Audio a:ordered)s.append(a.id).append('\n').append(a.digest).append('\n').append(a.bytes).append('\n');key=hash(s.toString().getBytes(StandardCharsets.UTF_8));}
  }
  static Selection bind(Permit p,CurrentAuthority authority)throws Exception{
    need(p!=null&&authority!=null&&id(p.installation)&&id(p.meeting)&&p.generation>0&&p.explicit&&p.foreground&&p.idle&&p.verifiedModel&&"he".equals(p.language),"explicit_idle_local_hebrew_required");
    Snapshot snap=authority.current(p);need(snap!=null&&p.installation.equals(snap.installation)&&p.meeting.equals(snap.meeting)&&p.generation==snap.generation,"owner_selection_stale");
    byte[] stable=snap.rawManifest();String raw=StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(stable)).toString();
    new StrictJson(raw).check();
    JSONTokener tok=new JSONTokener(raw);Object parsed=tok.nextValue();need(parsed instanceof JSONObject&&tok.nextClean()==0,"manifest_json_scope");JSONObject j=(JSONObject)parsed;
    need(p.meeting.equals(rawString(j,"meeting_id"))&&"finished".equals(rawString(j,"state"))&&rawBool(j,"consent",false)&&!rawBool(j,"automatic_upload",false)&&rawString(j,"endpoint").isEmpty()&&rawString(j,"token_key").isEmpty(),"finished_local_consent_required");
    need(!j.has("open_segment")&&!j.has("open_photo")&&!rawBool(j,"manifest_accepted",true),"recovery_or_transfer_unavailable");
    boolean recovery=rawBool(j,"recovery_required",true);String delivery=rawString(j,"delivery");
    JSONArray retained=j.has("retained_camera_sources")?j.getJSONArray("retained_camera_sources"):new JSONArray();need(retained.length()<=64,"camera_retention_bound");
    Set<String> retainedIds=new HashSet<>(),opaqueRetainedNames=new HashSet<>();
    for(int k=0;k<retained.length();k++){
      JSONObject r=retained.getJSONObject(k);String ident=rawString(r,"id");need(id(ident)&&retainedIds.add(ident),"camera_retention_scope");
      boolean legacy=rawBool(r,"legacy_output",true);need(r.length()==(legacy?3:2)&&(!r.has("legacy_output")||legacy),"camera_retention_scope");need(rawString(r,"retention").equals(legacy?"unverified legacy camera source; no cleanup proof":"unverified camera source; no cleanup proof"),"camera_retention_scope");
      opaqueRetainedNames.add(ident+(legacy?".jpg":".camera.tmp"));
    }
    boolean cameraRetained=!retainedIds.isEmpty();
    if(cameraRetained){
      need(recovery&&"local (recovery)".equals(delivery)&&snap.audioProof!=null&&j.has("audio_completion_v1"),"camera_recovery_requires_verified_audio_completion");
      // Previous upload preference cannot authorize audio transcription sharing.
      need(j.has("camera_original_upload_opt_in")&& !rawBool(j,"camera_original_upload_opt_in",false),"camera_previous_transfer_not_qualified");
    }else need(!recovery&&"local".equals(delivery),"recovery_or_transfer_unavailable");
    need((snap.audioProof==null)==!j.has("audio_completion_v1"),"audio_seal_authority_missing");
    need(!j.has("acknowledged_items")||(j.get("acknowledged_items") instanceof JSONArray&&j.getJSONArray("acknowledged_items").length()==0),"recovery_or_transfer_unavailable");
    timestamp(j,"started_at");timestamp(j,"ended_at");
    JSONArray items=j.getJSONArray("items");need(items.length()>0&&items.length()<=MAX_ITEMS,"selected_item_bound");
    List<Audio> audio=new ArrayList<>();Set<String> seen=new HashSet<>(),expectedNames=new HashSet<>();expectedNames.add("meeting.json");long bytes=0;
    for(int k=0;k<items.length();k++){
      JSONObject item=items.getJSONObject(k);String kind=rawString(item,"kind"),ident=rawString(item,"id");need(id(ident)&&seen.add(ident),"duplicate_or_invalid_item");timestamp(item,"captured_at");need(!retainedIds.contains(ident)||kind.equals("photo"),"camera_retention_item_collision");
      if(kind.equals("audio")||kind.equals("photo")){
        String name=rawString(item,"filename");need(name.equals(ident+(kind.equals("audio")?".m4a":".jpg"))&&expectedNames.add(name),"unsafe_or_duplicate_media");
        need(rawString(item,"mime").equals(kind.equals("audio")?"audio/mp4":"image/jpeg"),"unexpected_media_type");
        long n=positiveSize(item,"size_bytes");String h=sha(item,"sha256");
        if(kind.equals("audio")){bytes=Math.addExact(bytes,n);need(audio.size()<MAX_AUDIO&&bytes<=MAX_AUDIO_BYTES,"selected_audio_bound");audio.add(new Audio(ident,name,h,n));}
        // Photos are inventory-bound only; no image bytes accessed or inferred.
      }else{
        need((kind.equals("note")||kind.equals("highlight")||kind.equals("break"))&&!item.has("filename"),"unknown_or_uncommitted_item");
        String text=rawString(item,"text");need(text.length()<=4000,"selected_text_bound");
        if(kind.equals("break"))need(text.equals("Pause")||text.equals("Resume"),"unknown_break");
      }
    }
    // Exact known retained stage names are opaque inventory only. A modern
    // .camera.tmp may coexist with the distinct stable .jpg; a legacy .jpg
    // cannot collide with committed media. Never open retained sources.
    for(String n:opaqueRetainedNames){need(!expectedNames.contains(n),"uncertain_camera_committed_collision");if(snap.names.contains(n))expectedNames.add(n);}
    need(!audio.isEmpty()&&expectedNames.equals(snap.names),"missing_or_uncommitted_private_media");
    if(snap.audioProof!=null){
      snap.audioProof.verify(p.installation,p.meeting,audio,j.getJSONObject("audio_completion_v1"));
      List<Audio> verified=new ArrayList<>();for(int i=0;i<audio.size();i++)verified.add(audio.get(i).withVerifiedClose(snap.audioProof.ordered.get(i)));audio=verified;
    }
    return new Selection(p,hash(stable),audio,snap.audioProof,cameraRetained);
  }
  /** Android org.json accepts some non-JSON syntax; reject unknown/duplicate
   * lexical forms before parsing app-private raw bytes. No arbitrary recursion. */
  private static final class StrictJson {
    final String s;int p,tokens;StrictJson(String s){this.s=s;}
    void check()throws IOException{value(0);ws();need(p==s.length(),"manifest_json_scope");}
    void ws(){while(p<s.length()&&(s.charAt(p)==' '||s.charAt(p)=='\r'||s.charAt(p)=='\n'||s.charAt(p)=='\t'))p++;}
    boolean eat(char c){ws();if(p<s.length()&&s.charAt(p)==c){p++;return true;}return false;}
    void must(char c)throws IOException{need(eat(c),"manifest_json_scope");}
    void value(int depth)throws IOException{
      ws();need(depth<=32&&++tokens<=16384&&p<s.length(),"manifest_json_scope");char c=s.charAt(p);
      if(c=='{'){p++;Set<String> keys=new HashSet<>();if(eat('}'))return;do{ws();String name=string();need(keys.add(name),"duplicate_manifest_key");must(':');value(depth+1);}while(eat(','));must('}');return;}
      if(c=='['){p++;if(eat(']'))return;do{value(depth+1);}while(eat(','));must(']');return;}
      if(c=='"'){string();return;}
      if(c=='t'){literal("true");return;}if(c=='f'){literal("false");return;}if(c=='n'){literal("null");return;}
      number();
    }
    String string()throws IOException{
      need(p<s.length()&&s.charAt(p++)=='"',"manifest_json_scope");StringBuilder b=new StringBuilder();
      while(p<s.length()){
        char c=s.charAt(p++);if(c=='"'){String result=b.toString();for(int i=0;i<result.length();i++){char ch=result.charAt(i);if(Character.isHighSurrogate(ch)){need(i+1<result.length()&&Character.isLowSurrogate(result.charAt(++i)),"manifest_json_scope");}else need(!Character.isLowSurrogate(ch),"manifest_json_scope");}return result;}
        need(c>=32,"manifest_json_scope");if(c!='\\'){b.append(c);continue;}
        need(p<s.length(),"manifest_json_scope");char e=s.charAt(p++);
        if(e=='u'){need(p+4<=s.length(),"manifest_json_scope");int code=0;for(int i=0;i<4;i++){char h=s.charAt(p++);int n=h>='0'&&h<='9'?h-'0':h>='a'&&h<='f'?h-'a'+10:h>='A'&&h<='F'?h-'A'+10:-1;need(n>=0,"manifest_json_scope");code=code*16+n;}b.append((char)code);}
        else if(e=='"'||e=='\\'||e=='/')b.append(e);else if(e=='b')b.append('\b');else if(e=='f')b.append('\f');else if(e=='n')b.append('\n');else if(e=='r')b.append('\r');else if(e=='t')b.append('\t');else throw new IOException("manifest_json_scope");
      }throw new IOException("manifest_json_scope");
    }
    void literal(String expected)throws IOException{need(s.startsWith(expected,p),"manifest_json_scope");p+=expected.length();}
    boolean digit(){return p<s.length()&&s.charAt(p)>='0'&&s.charAt(p)<='9';}
    void number()throws IOException{
      int start=p;if(p<s.length()&&s.charAt(p)=='-')p++;need(digit(),"manifest_json_scope");if(s.charAt(p)=='0')p++;else while(digit())p++;
      if(p<s.length()&&s.charAt(p)=='.'){p++;need(digit(),"manifest_json_scope");while(digit())p++;}
      if(p<s.length()&&(s.charAt(p)=='e'||s.charAt(p)=='E')){p++;if(p<s.length()&&(s.charAt(p)=='+'||s.charAt(p)=='-'))p++;need(digit(),"manifest_json_scope");while(digit())p++;}
      need(p-start<=64,"manifest_json_scope");
    }
  }
  /** Caller MUST hold the same production authority/processing fence across
   * this rebind and atomic sidecar commit. This check alone is not a CAS. */
  static void requireSameAtCommit(Selection expected,Permit current,CurrentAuthority authority)throws Exception{
    Selection seen=bind(current,authority);need(expected!=null&&expected.generation==seen.generation&&expected.installation.equals(seen.installation)&&expected.meeting.equals(seen.meeting)&&expected.key.equals(seen.key),"source_or_selection_changed");
  }
}
