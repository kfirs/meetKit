package com.inpersonmeetkit.app;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.json.*;

/** Private V1 closed-audio receipt. Only the trusted capture worker supplies
 * actual close observations. Never build authority from a persisted JSON field. */
final class LegacyAudioCompletionWriter {
    static final String DOMAIN="meetmekit.legacy.verified-audio-completion.v1",FIELD="audio_completion_v1";
    static final int MAX_SEGMENTS=16;static final long MAX_BYTES=128L*1024*1024,MAX_FRAMES_16K=900L*16000;
    interface Verification {boolean current(List<Closed> exact,boolean hashBytes)throws Exception;}
    interface FinishGuard {String installation()throws Exception;boolean released();boolean current(List<Closed> exact,boolean hashBytes)throws Exception;}
    static final class Closed {
        final String meeting,id,name,sha,identity;final long bytes,frames;final int rate,channels;
        Closed(String meeting,String id,String sha,long bytes,long frames,int rate,int channels,String identity)throws Exception{
            need(validId(meeting)&&validId(id)&&sha!=null&&sha.matches("[0-9a-f]{64}")&&bytes>0&&bytes<=64L*1024*1024&&rate==44100&&channels==1&&frames>0&&frames<=3601L*rate&&identity!=null&&!identity.isEmpty(),"close_scope");
            this.meeting=meeting;this.id=id;name=id+".m4a";this.sha=sha;this.bytes=bytes;this.frames=frames;this.rate=rate;this.channels=channels;this.identity=identity;
        }
        boolean matches(JSONObject item)throws Exception{
            return "audio".equals(item.get("kind"))&&id.equals(item.get("id"))&&name.equals(item.get("filename"))&&sha.equals(item.get("sha256"))&&"audio/mp4".equals(item.get("mime"))&&bytes==integer(item,"size_bytes");
        }
        JSONObject row()throws Exception{return new JSONObject().put("id",id).put("filename",name).put("sha256",sha).put("size_bytes",bytes).put("decoded_frames",frames).put("sample_rate",rate).put("channels",channels);}
    }
    static final class Session {
        final String installation,meeting;
        private final List<Closed> closed=new ArrayList<>();private boolean unavailable,prepared;
        private long bytes,frames;
        Session(String installation,String meeting)throws Exception{
            need(validId(installation)&&validId(meeting),"seal_scope");this.installation=installation;this.meeting=meeting;
        }
        void invalidate(){unavailable=true;closed.clear();}
        boolean available(){return !unavailable&&!prepared;}
        /** Called only after ordinary atomic segment commit succeeds. A failed
         * optional proof cannot undo that commit or erase local media. */
        void committed(Closed proof,JSONObject item){
            if(!available())return;
            try{
                need(proof!=null&&meeting.equals(proof.meeting)&&proof.matches(item)&&closed.size()<MAX_SEGMENTS&&closed.stream().noneMatch(x->x.id.equals(proof.id)),"close_mismatch");
                bytes=Math.addExact(bytes,proof.bytes);frames=Math.addExact(frames,(proof.frames*16000L+proof.rate-1)/proof.rate);
                need(bytes<=MAX_BYTES&&frames<=MAX_FRAMES_16K,"seal_limit");closed.add(proof);
            }catch(Exception denied){invalidate();}
        }
        /** Full bounded hash verification happens on the capture worker after
         * hardware release, not under the MeetingStore monitor. */
        Prepared prepare(JSONObject j,String active,String currentInstallation,boolean stopped,Verification verifier){
            if(!available())return null;prepared=true;
            try{
                need(stopped&&meeting.equals(active)&&installation.equals(currentInstallation)&&!closed.isEmpty(),"seal_authority");
                validateItems(j,meeting,closed);List<Closed> exact=Collections.unmodifiableList(new ArrayList<>(closed));
                need(verifier.current(exact,true),"seal_source_changed");
                return new Prepared(installation,meeting,exact,hash(j.toString()),receipt(installation,meeting,exact));
            }catch(Exception denied){invalidate();return null;}
        }
    }
    static final class Prepared {
        private final String installation,meeting,manifestDigest;private final List<Closed> ordered;private final JSONObject receipt;private boolean used;private JSONObject issued;
        private Prepared(String installation,String meeting,List<Closed> ordered,String manifestDigest,JSONObject receipt){this.installation=installation;this.meeting=meeting;this.ordered=ordered;this.manifestDigest=manifestDigest;this.receipt=receipt;}
        /** Called once within the final MeetingStore atomic write transaction.
         * Cheap identity/inventory recheck fences stale preparation; future ASR
         * must also revalidate current same-FD exact bytes before use. */
        synchronized JSONObject receiptIfCurrent(JSONObject j,String active,FinishGuard guard){
            if(used)return null;used=true;
            try{
                need(guard!=null&&guard.released()&&meeting.equals(active)&&installation.equals(guard.installation())&&manifestDigest.equals(hash(j.toString())),"seal_authority");
                validateItems(j,meeting,ordered);need(guard.current(ordered,false)&&guard.released(),"seal_source_changed");
                issued=new JSONObject(receipt.toString());return issued;
            }catch(Exception denied){return null;}
        }
    }
    static final class ProductFinishEvidence {
        final String installation,meeting;final List<Closed> ordered;
        private ProductFinishEvidence(Prepared p){installation=p.installation;meeting=p.meeting;ordered=p.ordered;}
    }
    static ProductFinishEvidence productEvidence(Prepared p,JSONObject sealed,JSONObject exactReceipt)throws Exception{
        if(p==null)return null;
        synchronized(p){
            need(p.used&&p.issued!=null&&p.issued==exactReceipt&&sealed.optJSONObject(FIELD)==exactReceipt&&p.receipt.toString().equals(exactReceipt.toString()),"product_original_writer");
            verifyProductFinished(sealed,p.installation,p.meeting,p.ordered);p.issued=null;
            return new ProductFinishEvidence(p);
        }
    }
    static void verifyProductFinished(JSONObject j,String installation,String meeting,List<Closed> ordered)throws Exception{
        need("finished".equals(j.get("state"))&&Boolean.TRUE.equals(j.get("consent"))&&Boolean.FALSE.equals(j.get("automatic_upload"))&&"local".equals(j.get("delivery"))&&(!j.has("recovery_required")||Boolean.FALSE.equals(j.get("recovery_required")))&&!j.has("open_segment")&&!j.has("open_photo")&&!ordered.isEmpty()&&ordered.size()<=MAX_SEGMENTS,"product_finished");
        need(receipt(installation,meeting,ordered).toString().equals(j.getJSONObject(FIELD).toString()),"product_receipt");
        JSONObject before=new JSONObject(j.toString());before.put("state","finishing");before.remove(FIELD);validateItems(before,meeting,ordered);
    }
    private static void validateItems(JSONObject j,String meeting,List<Closed> ordered)throws Exception{
        need(meeting.equals(j.get("meeting_id"))&&Boolean.TRUE.equals(j.get("consent"))&&"finishing".equals(j.get("state"))&&!j.has("open_segment")&&!j.has("open_photo")&&!j.has(FIELD),"seal_manifest");
        JSONArray items=j.getJSONArray("items");need(items.length()<=2048,"seal_inventory_bound");Set<String> ids=new HashSet<>();int n=0;
        for(int i=0;i<items.length();i++){
            JSONObject item=items.getJSONObject(i);Object id=item.get("id");need(id instanceof String&&validId((String)id)&&ids.add((String)id),"seal_items");
            if("audio".equals(item.get("kind"))){need(n<ordered.size()&&ordered.get(n).matches(item),"seal_audio_mismatch");n++;}
        }
        need(n==ordered.size(),"seal_audio_missing");
    }
    private static JSONObject receipt(String installation,String meeting,List<Closed> ordered)throws Exception{
        // Exact existing V6 receipt namespace and field order/digest. No path or
        // local filesystem identity is exported, and this is not a signature.
        StringBuilder text=new StringBuilder(DOMAIN).append('\n').append(installation).append('\n').append(meeting).append('\n');JSONArray rows=new JSONArray();
        for(Closed c:ordered){rows.put(c.row());text.append(c.id).append('\n').append(c.name).append('\n').append(c.sha).append('\n').append(c.bytes).append('\n').append(c.frames).append('\n').append(c.rate).append('\n').append(c.channels).append('\n');}
        return new JSONObject().put("schema_version",1).put("domain",DOMAIN).put("installation_id",installation).put("meeting_id",meeting).put("ordered_audio",rows).put("audio_seal_sha256",hash(text.toString()));
    }
    static boolean validId(String id){return FoundationPolicy.validId(id)&&!"00000000-0000-0000-0000-000000000000".equals(id);}
    static String hash(String input)throws Exception{return hex(MessageDigest.getInstance("SHA-256").digest(input.getBytes(StandardCharsets.UTF_8)));}
    static String hex(byte[] hash){StringBuilder out=new StringBuilder();for(byte b:hash)out.append(String.format(Locale.ROOT,"%02x",b&255));return out.toString();}
    static long integer(JSONObject o,String key)throws Exception{Object v=o.get(key);need(v instanceof Integer||v instanceof Long,"seal_integer");return ((Number)v).longValue();}
    static void need(boolean yes,String code)throws IOException{if(!yes)throw new IOException(code);}
}
