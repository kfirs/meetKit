package com.inpersonmeetkit.app;

import org.json.*;
import java.time.*;
import java.time.format.DateTimeFormatter;
import java.util.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/**
 * Local-only prospective capture adapter for canonical journal schema 1.
 * Store must replace the entire snapshot atomically under the production
 * MeetingStore writer lock; do not instantiate alongside a live writer.
 * This class never starts capture, authenticates an agent or sends data.
 */
final class NativeTimeline {
    static final int MAX_EVENTS=10000;
    interface Store { JSONObject read() throws Exception; void replace(JSONObject snapshot) throws Exception; }
    interface Clock { long elapsedMs(); Instant utc(); String epoch(); }
    private final Store store; private final Clock clock;
    private final String tenant,meeting,source;
    private JSONObject snapshot; private boolean poisoned;
    private String consent,epoch,status="CREATED",selection;
    private long watermark;
    private String segment,segmentMedia,photo,photoMedia;
    private long segmentStart,photoStart;
    private int closedSegments,evidence;
    private final Set<String> used=new HashSet<>(),epochs=new HashSet<>(),interrupted=new LinkedHashSet<>();
    private static final Set<String> REASONS=new HashSet<>(Arrays.asList("process_restart","permission_lost","storage_full","recorder_failure","unknown"));

    NativeTimeline(Store store,Clock clock,String tenant,String meeting,String source)throws Exception{
        this.store=store;this.clock=clock;this.tenant=uuid(tenant);this.meeting=uuid(meeting);this.source=uuid(source);
        JSONObject old=store.read();snapshot=old==null?new JSONObject().put("events",new JSONArray()).put("receipts",new JSONArray()):copy(old);
        rebuild();
    }
    private static Set<String> keys(JSONObject o){Set<String> result=new HashSet<>();Iterator<String> it=o.keys();while(it.hasNext())result.add(it.next());return result;}
    private static JSONObject copy(JSONObject p)throws Exception{return new JSONObject(p.toString());}
    private static JSONObject obj(Object...pairs)throws Exception{
        JSONObject o=new JSONObject();for(int i=0;i<pairs.length;i+=2)o.put((String)pairs[i],pairs[i+1]);return o;
    }
    private static String uuid(String id){if(id==null||!UUID.fromString(id).toString().equals(id)||id.equals("00000000-0000-0000-0000-000000000000"))throw new IllegalArgumentException("invalid_uuid");return id;}
    private static String newId(){return UUID.randomUUID().toString();}
    private static void require(boolean ok,String reason){if(!ok)throw new IllegalStateException(reason);}
    // Python str.strip() uses Unicode whitespace (including U+0085 and
    // U+001C..U+001F). Java String.trim() also removes unrelated C0 controls
    // and misses NBSP; use the exact backend classification.
    private static boolean backendWhitespace(int cp){
        return (cp>=0x09&&cp<=0x0d)||(cp>=0x1c&&cp<=0x20)||cp==0x85||cp==0xa0||cp==0x1680||
             (cp>=0x2000&&cp<=0x200a)||cp==0x2028||cp==0x2029||cp==0x202f||cp==0x205f||cp==0x3000;
    }
    private static String text(String s,int limit){
        require(s!=null&&s.codePointCount(0,s.length())<=limit,"invalid_text");boolean nonWhitespace=false;
        for(int i=0;i<s.length();){
            int cp=s.codePointAt(i);require(cp<0xd800||cp>0xdfff,"invalid_text");
            if(!backendWhitespace(cp))nonWhitespace=true;i+=Character.charCount(cp);
        }
        require(nonWhitespace,"invalid_text");return s;
    }
    private JSONArray events()throws Exception{return snapshot.getJSONArray("events");}
    private JSONArray receipts()throws Exception{return snapshot.getJSONArray("receipts");}
    synchronized int revision()throws Exception{require(!poisoned,"store_outcome_unknown");return events().length();}
    synchronized JSONArray pendingEvents()throws Exception{
        require(!poisoned,"store_outcome_unknown");JSONArray out=new JSONArray();for(int i=receipts().length();i<events().length();i++)out.put(copy(events().getJSONObject(i)));return out;
    }
    synchronized JSONArray localEvents()throws Exception{require(!poisoned,"store_outcome_unknown");return new JSONArray(events().toString());}
    synchronized String status(){require(!poisoned,"store_outcome_unknown");return status;}
    static String utc(Instant now){
        LocalDateTime t=LocalDateTime.ofInstant(now,ZoneOffset.UTC).withNano(now.getNano()/1000*1000);
        String base=t.format(DateTimeFormatter.ofPattern("uuuu-MM-dd'T'HH:mm:ss",Locale.ROOT));
        return base+(t.getNano()==0?"":String.format(Locale.ROOT,".%06d",t.getNano()/1000))+"+00:00";
    }
    private void state(String... allowed){require(Arrays.asList(allowed).contains(status),"invalid_transition");}
    private void addIds(String...ids){for(String id:ids)require(used.add(uuid(id)),"duplicate_item");}
    private void rebuild()throws Exception{
        consent=null;epoch=null;status="CREATED";selection=null;watermark=0;segment=null;segmentMedia=null;photo=null;photoMedia=null;segmentStart=0;photoStart=0;closedSegments=0;evidence=0;used.clear();epochs.clear();interrupted.clear();
        Set<String> eventIds=new HashSet<>();
        for(int i=0;i<events().length();i++){
            JSONObject e=events().getJSONObject(i);
            require(e.getInt("schema_version")==1&&e.getInt("sequence")==i+1&&e.getInt("expected_revision")==i&&tenant.equals(e.getString("tenant_id"))&&meeting.equals(e.getString("meeting_id"))&&source.equals(e.getString("capture_source_id"))&&eventIds.add(uuid(e.getString("event_id"))),"invalid_history");
            apply(e,i);
        }
        require(receipts().length()<=events().length(),"invalid_receipt_history");
        for(int i=0;i<receipts().length();i++)verifyReceipt(receipts().getJSONObject(i),events().getJSONObject(i));
    }
    private void apply(JSONObject e,int prior)throws Exception{
        String type=e.getString("type"), clockEpoch=uuid(e.getString("clock_epoch"));
        long lo=e.getLong("monotonic_start_ms"),hi=e.getLong("monotonic_end_ms");JSONObject p=e.getJSONObject("payload");
        require(lo>=0&&hi>=lo&&hi<=9007199254740991L&&(lo==hi||type.equals("photo_saved")),"invalid_timing");
        if(type.equals("meeting_created")){require(prior==0&&e.isNull("consent_ref"),"invalid_creation");epoch=clockEpoch;epochs.add(epoch);}
        else{
            require(prior>0,"missing_creation");
            if(type.equals("consent_confirmed"))require(p.getString("consent_id").equals(e.getString("consent_ref")),"consent_mismatch");
            else require(consent!=null&&consent.equals(e.optString("consent_ref")),"consent_required");
            if(!clockEpoch.equals(epoch)){require(type.equals("interrupted")&&epochs.add(clockEpoch),"clock_epoch_conflict");epoch=clockEpoch;watermark=0;}
            require(hi>=watermark,"clock_order_conflict");
        }
        switch(type){
            case "meeting_created":text(p.getString("title"),240);break;
            case "consent_confirmed":state("CREATED");require(p.getBoolean("participant_consent_confirmed"),"explicit_confirmation_required");consent=uuid(p.getString("consent_id"));status="CAPTURE_READY";break;
            case "sharing_selected":state("CAPTURE_READY","OPEN_MEDIA","PAUSED");require(selection==null,"sharing_already_fixed");selection=p.getString("mode");break;
            case "segment_opened":state("CAPTURE_READY");require(segment==null,"open_media");segment=p.getString("segment_id");segmentMedia=p.getString("media_id");addIds(segment,segmentMedia);segmentStart=lo;status="OPEN_MEDIA";break;
            case "segment_closed":state("OPEN_MEDIA");JSONObject a=p.getJSONObject("media");require(p.getString("segment_id").equals(segment)&&a.getString("media_id").equals(segmentMedia),"media_identity_conflict");validateMedia(a,true);require(hi-segmentStart>=a.getLong("duration_ms"),"invalid_media_duration");segment=null;segmentMedia=null;closedSegments++;evidence++;status="CAPTURE_READY";break;
            case "capture_paused":state("CAPTURE_READY");require(segment==null&&closedSegments>0&&p.getBoolean("microphone_released"),"no_closed_capture");status="PAUSED";break;
            case "capture_resumed":state("PAUSED","RECOVERY_READY");require(photo==null&&p.getBoolean("foreground_confirmed"),"foreground_confirmation_required");status="CAPTURE_READY";break;
            case "photo_requested":state("CAPTURE_READY","OPEN_MEDIA","PAUSED");require(photo==null,"photo_pending");photo=p.getString("photo_id");photoMedia=p.getString("media_id");photoStart=lo;addIds(photo,photoMedia);break;
            case "photo_saved":case "photo_canceled":
                state("CAPTURE_READY","OPEN_MEDIA","PAUSED");require(p.getString("photo_id").equals(photo)&&lo>=photoStart,"media_identity_conflict");
                if(type.equals("photo_saved")){JSONObject m=p.getJSONObject("media");validateMedia(m,false);require(m.getString("media_id").equals(photoMedia),"media_identity_conflict");evidence++;}
                photo=null;photoMedia=null;break;
            case "note_added":case "bookmark_added":state("CAPTURE_READY","OPEN_MEDIA","PAUSED");addIds(p.getString("item_id"));if(type.equals("note_added"))text(p.getString("text"),4000);else if(p.has("label"))text(p.getString("label"),240);evidence++;break;
            case "interrupted":state("CAPTURE_READY","OPEN_MEDIA","PAUSED","INTERRUPTED","RECOVERY_READY");require(REASONS.contains(p.getString("reason")),"invalid_reason");if(segmentMedia!=null)interrupted.add(segmentMedia);if(photoMedia!=null)interrupted.add(photoMedia);segment=null;segmentMedia=null;photo=null;photoMedia=null;status="INTERRUPTED";break;
            case "recovery_accepted":state("INTERRUPTED");JSONArray ids=p.getJSONArray("discarded_media_ids");Set<String> list=new HashSet<>();for(int n=0;n<ids.length();n++)require(list.add(uuid(ids.getString(n))),"duplicate_reference");require(list.equals(interrupted)&&p.getBoolean("acknowledge_incomplete"),"unresolved_interruption");interrupted.clear();status="RECOVERY_READY";break;
            case "capture_sealed":state("CAPTURE_READY","PAUSED","RECOVERY_READY");require(segment==null&&photo==null&&interrupted.isEmpty()&&evidence>0&&p.getBoolean("capture_stopped"),"unresolved_capture");status="SEALED";break;
            default:throw new IllegalStateException("unknown_event");
        }
        watermark=hi;
    }
    private synchronized JSONObject append(String type,JSONObject payload,long lo,long hi,String consentRef)throws Exception{
        int n=revision();require(n<MAX_EVENTS,"event_limit");
        JSONObject event=obj("schema_version",1,"tenant_id",tenant,"meeting_id",meeting,"event_id",newId(),"sequence",n+1,"expected_revision",n,"type",type,"capture_source_id",source,"clock_epoch",uuid(clock.epoch()),"monotonic_start_ms",lo,"monotonic_end_ms",hi,"display_utc",utc(clock.utc()),"consent_ref",consentRef==null?JSONObject.NULL:consentRef,"payload",payload,"evidence_refs",new JSONArray());
        JSONObject next=copy(snapshot);next.getJSONArray("events").put(event);
        try{apply(event,n);store.replace(copy(next));snapshot=next;}
        catch(Exception failure){reloadAfterFailure();throw failure;}
        return copy(event);
    }
    private void reloadAfterFailure()throws Exception{
        // replace() can fail before or after committing bytes. Never continue
        // from a stale cursor; if readback also fails require reopening.
        try{JSONObject current=store.read();snapshot=current==null?new JSONObject().put("events",new JSONArray()).put("receipts",new JSONArray()):copy(current);rebuild();}
        catch(Exception e){poisoned=true;throw e;}
    }
    private JSONObject point(String type,JSONObject payload,String ref)throws Exception{long now=clock.elapsedMs();return append(type,payload,now,now,ref);}
    synchronized JSONObject create(String title)throws Exception{return point("meeting_created",obj("title",text(title,240)),null);}
    synchronized JSONObject consent(boolean confirmed)throws Exception{require(confirmed,"explicit_confirmation_required");String id=newId();return point("consent_confirmed",obj("consent_id",id,"participant_consent_confirmed",true),id);}
    synchronized JSONObject selectLocal()throws Exception{return point("sharing_selected",obj("mode","local_only"),consent);}
    // Destination must originate in authenticated owner-configured settings and explicit choice.
    synchronized JSONObject selectAgent(String destination,List<String> scopes,boolean confirmed)throws Exception{
        require(confirmed,"explicit_confirmation_required");TreeSet<String> sorted=new TreeSet<>(scopes);require(!sorted.isEmpty()&&sorted.size()==scopes.size()&&Arrays.asList("report","transcript","selected_photo","selected_clip").containsAll(sorted),"invalid_scope");
        return point("sharing_selected",obj("mode","selected_agent","destination_id",uuid(destination),"scopes",new JSONArray(sorted)),consent);
    }
    // Journal before file allocation/recorder opening; a failed start must interrupt, never close.
    synchronized JSONObject openSegment(String segment,String media)throws Exception{return point("segment_opened",obj("segment_id",uuid(segment),"media_id",uuid(media)),consent);}
    synchronized JSONObject closeSegment(String segment,JSONObject validatedMedia,long releaseElapsed,boolean released)throws Exception{
        require(released,"microphone_not_released");validateMedia(validatedMedia,true);
        return append("segment_closed",obj("segment_id",uuid(segment),"media",copy(validatedMedia)),releaseElapsed,releaseElapsed,consent);
    }
    synchronized JSONObject pause(long releasedElapsed,boolean released)throws Exception{
        require(released,"microphone_not_released");return append("capture_paused",obj("microphone_released",true),releasedElapsed,releasedElapsed,consent);
    }
    synchronized JSONObject resume(boolean foregroundConfirmed)throws Exception{require(foregroundConfirmed,"foreground_confirmation_required");return point("capture_resumed",obj("foreground_confirmed",true),consent);}
    synchronized JSONObject openPhoto(String photo,String media)throws Exception{return openPhotoAt(photo,media,clock.elapsedMs());}
    synchronized JSONObject openPhotoAt(String photo,String media,long observed)throws Exception{return append("photo_requested",obj("photo_id",uuid(photo),"media_id",uuid(media)),observed,observed,consent);}
    synchronized JSONObject savePhoto(String photo,JSONObject validatedMedia,long requestedElapsed,long callbackElapsed)throws Exception{
        validateMedia(validatedMedia,false);return append("photo_saved",obj("photo_id",uuid(photo),"media",copy(validatedMedia)),requestedElapsed,callbackElapsed,consent);
    }
    synchronized JSONObject cancelPhoto(String photo,boolean knownEmpty)throws Exception{
        return cancelPhotoAt(photo,knownEmpty,clock.elapsedMs());
    }
    synchronized JSONObject cancelPhotoAt(String photo,boolean knownEmpty,long observed)throws Exception{
        require(knownEmpty,"uncertain_photo_requires_interruption");return append("photo_canceled",obj("photo_id",uuid(photo)),observed,observed,consent);
    }
    synchronized JSONObject note(String item,String content)throws Exception{return noteAt(item,content,clock.elapsedMs());}
    synchronized JSONObject noteAt(String item,String content,long observed)throws Exception{return append("note_added",obj("item_id",uuid(item),"text",text(content,4000)),observed,observed,consent);}
    synchronized JSONObject bookmark(String item,String label)throws Exception{return bookmarkAt(item,label,clock.elapsedMs());}
    synchronized JSONObject bookmarkAt(String item,String label,long observed)throws Exception{return append("bookmark_added",obj("item_id",uuid(item),"label",text(label,240)),observed,observed,consent);}
    // Must run after actual release or upon cold restart where no service owns mic.
    synchronized JSONObject interrupt(String reason,boolean noMic)throws Exception{require(noMic,"microphone_not_released");return point("interrupted",obj("reason",reason),consent);}
    synchronized JSONObject recover(Collection<String> discarded,boolean ownerConfirmed)throws Exception{require(ownerConfirmed,"explicit_confirmation_required");return point("recovery_accepted",obj("discarded_media_ids",new JSONArray(discarded),"acknowledge_incomplete",true),consent);}
    synchronized JSONObject seal(boolean stopped)throws Exception{require(stopped,"microphone_not_released");return point("capture_sealed",obj("capture_stopped",true),consent);}
    private static void validateMedia(JSONObject m,boolean audio)throws Exception{
        Set<String> keys=new HashSet<>(Arrays.asList("media_id","mime","size_bytes","sha256","validated"));if(audio)keys.add("duration_ms");
        require(keys(m).equals(keys),"invalid_descriptor");uuid(m.getString("media_id"));
        require(m.get("size_bytes") instanceof Integer||m.get("size_bytes") instanceof Long,"invalid_descriptor");long bytes=m.getLong("size_bytes");require(bytes>0&&bytes<=1073741824L&&m.getString("sha256").matches("[a-f0-9]{64}")&&Boolean.TRUE.equals(m.get("validated")),"invalid_descriptor");
        require(audio?Arrays.asList("audio/mp4","audio/x-m4a","audio/aac","audio/mp4a-latm","audio/mpeg","audio/webm","audio/wav").contains(m.getString("mime")):Arrays.asList("image/jpeg","image/png","image/webp").contains(m.getString("mime")),"invalid_media_type");
        if(audio){require(m.get("duration_ms") instanceof Integer||m.get("duration_ms") instanceof Long,"invalid_descriptor");long d=m.getLong("duration_ms");require(d>0&&d<=86400000,"invalid_media_duration");}
    }
    private static void verifyReceipt(JSONObject receipt,JSONObject event)throws Exception{
        require(keys(receipt).equals(new HashSet<>(Arrays.asList("meeting_id","event_id","revision","event_digest")))&&receipt.getString("meeting_id").equals(event.getString("meeting_id"))&&receipt.getString("event_id").equals(event.getString("event_id"))&&receipt.getInt("revision")==event.getInt("sequence")&&receipt.getString("event_digest").equals(digest(event)),"receipt_mismatch");
    }
    synchronized void acknowledge(JSONObject receipt)throws Exception{
        require(!poisoned,"store_outcome_unknown");int r=receipt.getInt("revision"),cursor=receipts().length();
        require(r>0&&r<=events().length()&&r<=cursor+1,"receipt_out_of_order");
        verifyReceipt(receipt,events().getJSONObject(r-1));if(r<=cursor)return;
        JSONObject next=copy(snapshot);next.getJSONArray("receipts").put(copy(receipt));try{store.replace(copy(next));snapshot=next;}catch(Exception failure){reloadAfterFailure();throw failure;}
    }
    // Python json.dumps(... sort_keys=True, ensure_ascii=False, separators=(',',':')) parity.
    private static String quote(String s){StringBuilder b=new StringBuilder("\"");for(int i=0;i<s.length();i++){char c=s.charAt(i);switch(c){case '"':b.append("\\\"");break;case '\\':b.append("\\\\");break;case '\b':b.append("\\b");break;case '\f':b.append("\\f");break;case '\n':b.append("\\n");break;case '\r':b.append("\\r");break;case '\t':b.append("\\t");break;default:if(c<32)b.append(String.format(Locale.ROOT,"\\u%04x",(int)c));else b.append(c);}}return b.append('"').toString();}
    static String canonical(Object value)throws Exception{
        if(value==null||value==JSONObject.NULL)return "null";if(value instanceof String)return quote((String)value);
        if(value instanceof Boolean||value instanceof Integer||value instanceof Long)return value.toString();
        StringJoiner j;if(value instanceof JSONObject){JSONObject o=(JSONObject)value;j=new StringJoiner(",","{","}");for(String k:new TreeSet<>(keys(o)))j.add(quote(k)+":"+canonical(o.get(k)));return j.toString();}
        if(value instanceof JSONArray){JSONArray a=(JSONArray)value;j=new StringJoiner(",","[","]");for(int i=0;i<a.length();i++)j.add(canonical(a.get(i)));return j.toString();}
        throw new IllegalArgumentException("unsupported_json");
    }
    static String digest(JSONObject event)throws Exception{byte[] bytes=MessageDigest.getInstance("SHA-256").digest(canonical(event).getBytes(StandardCharsets.UTF_8));StringBuilder b=new StringBuilder();for(byte v:bytes)b.append(String.format(Locale.ROOT,"%02x",v&255));return b.toString();}
}
