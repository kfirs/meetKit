package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.*;
import java.nio.file.*;
import java.util.*;

/** Narrow transcript-only owner journey. The host must furnish a trusted current
 * account/recipient/selection gate and an authenticated private transport. No
 * runtime implementation is selected by this component, and display names are
 * never credentials. No original media is accepted by this boundary. */
final class AgentTranscriptHandoff {
    static final int MAX_TRANSCRIPT=64*1024, MAX_RESULT=64*1024;
    interface Authority {
        // Must be held under an idle capture/owner/selection lease throughout all actions.
        boolean current(Selection selected, Connection verified)throws Exception;
    }
    /** Host must atomically pin exact current UI selection, owner/device/account,
     * recipient authorization and lifecycle for publication, and synchronously
     * invalidate the attached panel on any transition. No default gate exists. */
    interface PublicationGate {
        // Invoke only synchronously on caller's UI thread, at most once, under
        // the pinned lease. If rejected, return false or throw WITHOUT invoking.
        boolean withCurrent(Selection selected,Connection verified,Runnable publication)throws Exception;
        Registration observeInvalidation(Runnable clear)throws Exception;
    }
    interface Registration {void close();}
    static final class PublicationFence {
        private boolean invalidated;
        synchronized boolean publish(Selection s,Connection c,Authority authority,PublicationGate gate,Runnable action){
            if(invalidated||gate==null||action==null)return false;
            final boolean[] used={false},open={true};final Thread caller=Thread.currentThread();
            try{
                boolean admitted=gate.withCurrent(s,c,()->{
                    if(Thread.currentThread()!=caller||!open[0]||invalidated||used[0])return;
                    try{check(s,c,authority);}catch(Exception noLongerCurrent){return;}
                    if(invalidated)return;action.run();used[0]=true;
                });
                return admitted&&used[0]&&!invalidated;
            }catch(Exception unavailable){return false;}finally{open[0]=false;}
        }
        synchronized void invalidate(Runnable clear){invalidated=true;clear.run();}
        synchronized boolean valid(){return !invalidated;}
    }
    interface Transport {
        // Host implementation must authenticate owner AND recipient, recheck
        // scope/revocation and provide private selected data plane, not a public URL.
        // Raw canonical UTF-8 response is mandatory: never preparse/normalize remote JSON.
        byte[] prepare(JSONObject approvedEnvelope)throws Exception;
        byte[] result(JSONObject receipt)throws Exception;
    }
    static final class Connection {
        final String owner,config,principal,label;
        Connection(String owner,String config,String principal,String label)throws Exception {
            this.owner=id(owner);this.config=id(config);this.principal=str(principal,256);this.label=str(label,120);
        }
    }
    static final class Selection {
        final String meeting,seal,version,language,text;
        Selection(String meeting,String seal,String version,String language,String text)throws Exception{
            this.meeting=id(meeting);this.seal=hex(seal);this.version=hex(version);
            if(!"he".equals(language)&&!"en".equals(language))throw deny();this.language=language;
            this.text=str(text,MAX_TRANSCRIPT);
        }
        JSONObject reference()throws Exception{return new JSONObject().put("meeting_id",meeting).put("seal_digest",seal).put("transcript_version_digest",version).put("language",language);}
    }
    static final class Consent {
        private final String envelopeDigest;
        private boolean consumed;
        private Consent(String digest){envelopeDigest=digest;}
        static Consent explicit(Selection s,Connection c,boolean accepted)throws Exception{
            if(!accepted)throw deny();return new Consent(NativeTimeline.digest(envelope(s,c)));
        }
        synchronized void consume(JSONObject body)throws Exception{
            if(consumed||!envelopeDigest.equals(NativeTimeline.digest(body)))throw deny();consumed=true;
        }
    }
    static JSONObject envelope(Selection s,Connection c)throws Exception {
        return s.reference().put("schema","meetmekit.selected-transcript-handoff.v1").put("scope","transcript_only")
                .put("owner_id",c.owner).put("agent_config_id",c.config).put("agent_principal",c.principal)
                .put("transcript",s.text).put("review_required",true);
    }
    static JSONObject send(Selection s,Connection c,Consent consent,Authority authority,Transport transport,DurableStore store)throws Exception {
        if(store!=null)store.note(Stage.REQUEST_ENVELOPE);JSONObject body=envelope(s,c);if(store!=null)store.note(Stage.REQUEST_AUTHORITY);check(s,c,authority);if(consent==null||transport==null)throw deny();if(store!=null)store.note(Stage.REQUEST_CONSENT);consent.consume(body);if(store==null)throw deny();store.reserve(s,c,body,authority);
        store.note(Stage.TRANSPORT_AUTHORITY);check(s,c,authority);store.note(Stage.TRANSPORT_PREPARE);byte[] prepared=transport.prepare(copy(body));store.note(Stage.TRANSPORT_RECEIPT_PARSE);JSONObject receipt=parseCanonical(prepared,4096);store.note(Stage.RECEIPT_AUTHORITY);check(s,c,authority);
        store.note(Stage.RECEIPT_VALIDATE);validateReceipt(receipt,s,c);store.saveReceipt(s,c,receipt,authority);return copy(receipt);
    }
    // Caller retains the immutable receipt and performs an explicit status check;
    // never reoffers content after a lost response without renewed consent.
    static JSONObject pull(Selection s,Connection c,JSONObject receipt,Authority authority,Transport transport,DurableStore store)throws Exception {
        check(s,c,authority);if(transport==null||store==null)throw deny();
        JSONObject durable=store.requireReceipt(s,c,receipt,authority);
        byte[] response=transport.result(copy(durable));JSONObject result=response==null?null:parseCanonical(response,MAX_RESULT);check(s,c,authority);store.requireReceipt(s,c,durable,authority);if(result==null)return null;
        validateResult(result,durable,s,c);store.put(s,c,durable,result,authority);return copy(result);
    }
    static void check(Selection s,Connection c,Authority a)throws Exception {if(s==null||c==null||a==null||!a.current(s,c))throw deny();}
    static void validateReceipt(JSONObject r,Selection s,Connection c)throws Exception {
        exact(r,"request_id","envelope_digest","owner_id","agent_config_id","agent_principal","meeting_id","seal_digest","transcript_version_digest");
        id(string(r,"request_id"));identity(r,s,c);
        if(!NativeTimeline.digest(envelope(s,c)).equals(string(r,"envelope_digest")))throw deny();
    }
    private static void identity(JSONObject r,Selection s,Connection c)throws Exception {
        if(!c.owner.equals(string(r,"owner_id"))||!c.config.equals(string(r,"agent_config_id"))||!c.principal.equals(string(r,"agent_principal"))||!s.meeting.equals(string(r,"meeting_id"))||!s.seal.equals(string(r,"seal_digest"))||!s.version.equals(string(r,"transcript_version_digest")))throw deny();
    }
    static void validateResult(JSONObject r,JSONObject receipt,Selection s,Connection c)throws Exception {
        exact(r,"request_id","owner_id","agent_config_id","agent_principal","meeting_id","seal_digest","transcript_version_digest","result_id","result_revision","result_digest","summary","entries","review_required");
        identity(r,s,c);if(!string(receipt,"request_id").equals(string(r,"request_id"))||r.get("review_required")!=Boolean.TRUE)throw deny();id(string(r,"result_id"));if(!(r.get("result_revision") instanceof Integer)||r.getInt("result_revision")!=1)throw deny();str(string(r,"summary"),4000);
        JSONArray items=r.getJSONArray("entries");if(items.length()>32)throw deny();
        for(int i=0;i<items.length();i++){
            JSONObject item=items.getJSONObject(i);exact(item,"kind","text","transcript_version_digest");
            if(!Arrays.asList("decision","observation","question","action_draft").contains(string(item,"kind"))||!s.version.equals(string(item,"transcript_version_digest")))throw deny();str(string(item,"text"),2000);
        }
        JSONObject payload=copy(r);String digest=string(payload,"result_digest");payload.remove("result_digest");
        if(!NativeTimeline.digest(payload).equals(hex(digest))||NativeTimeline.canonical(r).getBytes(StandardCharsets.UTF_8).length>MAX_RESULT)throw deny();
    }
    interface DirectorySync {void sync(Path directory)throws Exception;}
    interface NoClobberLink {void publish(Path destination,Path syncedTemp)throws Exception;}
    enum Stage {SQL_INIT,SQL_SCHEMA,SQL_DURABILITY,SQL_READ,SQL_TRANSACTION,SQL_INSERT,SQL_COMMIT,REQUEST_ENVELOPE,REQUEST_AUTHORITY,REQUEST_CONSENT,RESERVE_AUTHORITY,RESERVE_ABSENCE,RESERVE_ENVELOPE_DIGEST,PUBLISH_CANONICAL,TEMP_CREATE,TEMP_WRITE_FSYNC,PREPUBLISH_AUTHORITY,PREPUBLISH_FINAL_CHECK,PREPUBLISH_PATH,NO_CLOBBER_LINK,PUBLISH_DIRECTORY_SYNC,TEMP_CLEANUP,TRANSPORT_AUTHORITY,TRANSPORT_PREPARE,TRANSPORT_RECEIPT_PARSE,RECEIPT_AUTHORITY,RECEIPT_VALIDATE,RECEIPT_SAVE,RESULT_SAVE}
    interface StageObserver {void stage(Stage stage);}
    interface DurableStore extends AutoCloseable {
        public void initialize() throws Exception;
        public void note(Stage stage);
        public boolean pending(Selection s,Connection c,Authority a)throws Exception;
        public void reserve(Selection s,Connection c,JSONObject body,Authority a)throws Exception;
        public void saveReceipt(Selection s,Connection c,JSONObject receipt,Authority a)throws Exception;
        public JSONObject readReceipt(Selection s,Connection c,Authority a)throws Exception;
        public JSONObject requireReceipt(Selection s,Connection c,JSONObject receipt,Authority a)throws Exception;
        public JSONObject read(Selection s,Connection c,JSONObject receipt,Authority a)throws Exception;
        public void put(Selection s,Connection c,JSONObject receipt,JSONObject result,Authority a)throws Exception;
        @Override default void close()throws Exception{}
    }
    /** Legacy portable file implementation retained for host regression only. Android journey host selects SQLite explicitly. */
    static final class Store implements DurableStore {
        private final Path root;
        private final DirectorySync directorySync;
        private final NoClobberLink noClobberLink;
        private final StageObserver stages;
        Store(File privateExistingDir)throws Exception {this(privateExistingDir,AgentTranscriptHandoff::syncDirectoryPortable);}
        Store(File privateExistingDir,DirectorySync directorySync)throws Exception {this(privateExistingDir,directorySync,Files::createLink,stage->{});}
        Store(File privateExistingDir,DirectorySync directorySync,NoClobberLink noClobberLink,StageObserver stages)throws Exception {this.directorySync=Objects.requireNonNull(directorySync);this.noClobberLink=Objects.requireNonNull(noClobberLink);this.stages=Objects.requireNonNull(stages);root=privateExistingDir.toPath().resolve("selected-agent-insights-v1");safe(privateExistingDir.toPath());if(!Files.isDirectory(privateExistingDir.toPath(),LinkOption.NOFOLLOW_LINKS))throw deny();}
        public void note(Stage stage){stages.stage(stage);}
        // Explicit setup only (no startup creation). Result is independent of original audio and transcript.
        public void initialize()throws Exception{if(!Files.exists(root,LinkOption.NOFOLLOW_LINKS))Files.createDirectory(root);safe(root);syncDirectory(root);syncDirectory(root.getParent());}
        private Path resultFile(Selection s,Connection c,JSONObject receipt)throws Exception{
            safe(root);if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS))throw deny();syncDirectory(root);
            Path p=root.resolve(NativeTimeline.digest(new JSONObject().put("owner",c.owner).put("config",c.config).put("principal",c.principal).put("request",string(receipt,"request_id")).put("meeting",s.meeting).put("seal",s.seal).put("version",s.version))+".json");safe(p);return p;
        }
        private Path receiptFile(Selection s,Connection c)throws Exception {
            safe(root);if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS))throw deny();syncDirectory(root);
            Path p=root.resolve(NativeTimeline.digest(s.reference().put("owner",c.owner).put("config",c.config).put("principal",c.principal))+".receipt.json");safe(p);return p;
        }
        private Path intentFile(Selection s,Connection c)throws Exception {
            return root.resolve(receiptFile(s,c).getFileName().toString()+".intent");
        }
        public synchronized boolean pending(Selection s,Connection c,Authority a)throws Exception {
            check(s,c,a);Path p=intentFile(s,c);safe(p);return Files.exists(p,LinkOption.NOFOLLOW_LINKS)&&readReceipt(s,c,a)==null;
        }
        public synchronized void reserve(Selection s,Connection c,JSONObject body,Authority a)throws Exception{
            note(Stage.RESERVE_AUTHORITY);check(s,c,a);note(Stage.RESERVE_ABSENCE);Path p=intentFile(s,c);safe(p);if(Files.exists(p,LinkOption.NOFOLLOW_LINKS)||readReceipt(s,c,a)!=null)throw deny();
            note(Stage.RESERVE_ENVELOPE_DIGEST);publish(p,new JSONObject().put("envelope_digest",NativeTimeline.digest(body)),s,c,a);
        }
        private void verifyIntent(Selection s,Connection c,JSONObject receipt)throws Exception {
            Path intent=intentFile(s,c);safe(intent);if(!Files.isRegularFile(intent,LinkOption.NOFOLLOW_LINKS)||Files.size(intent)>256)throw deny();
            JSONObject body=parseCanonical(Files.readAllBytes(intent),256);exact(body,"envelope_digest");
            if(!string(body,"envelope_digest").equals(string(receipt,"envelope_digest")))throw deny();
        }
        public synchronized void saveReceipt(Selection s,Connection c,JSONObject receipt,Authority a)throws Exception {
            note(Stage.RECEIPT_SAVE);check(s,c,a);validateReceipt(receipt,s,c);verifyIntent(s,c,receipt);Path p=receiptFile(s,c);JSONObject old=readReceipt(s,c,a);
            if(old!=null){if(!NativeTimeline.canonical(old).equals(NativeTimeline.canonical(receipt)))throw deny();return;}
            publish(p,receipt,s,c,a);
        }
        public synchronized JSONObject readReceipt(Selection s,Connection c,Authority a)throws Exception {
            check(s,c,a);Path p=receiptFile(s,c);if(!Files.exists(p,LinkOption.NOFOLLOW_LINKS))return null;
            if(!Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS)||Files.size(p)>4096)throw deny();
            JSONObject receipt=parseCanonical(Files.readAllBytes(p),4096);validateReceipt(receipt,s,c);verifyIntent(s,c,receipt);check(s,c,a);return receipt;
        }
        public synchronized JSONObject requireReceipt(Selection s,Connection c,JSONObject supplied,Authority a)throws Exception {
            check(s,c,a);validateReceipt(supplied,s,c);JSONObject durable=readReceipt(s,c,a);
            if(durable==null||!NativeTimeline.canonical(durable).equals(NativeTimeline.canonical(supplied)))throw deny();
            check(s,c,a);return durable;
        }
        public synchronized JSONObject read(Selection s,Connection c,JSONObject receipt,Authority a)throws Exception {
            JSONObject durable=requireReceipt(s,c,receipt,a);Path p=resultFile(s,c,durable);if(!Files.exists(p,LinkOption.NOFOLLOW_LINKS))return null;
            if(!Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS)||Files.size(p)>MAX_RESULT)throw deny();JSONObject r=parseCanonical(Files.readAllBytes(p),MAX_RESULT);validateResult(r,durable,s,c);requireReceipt(s,c,durable,a);return r;
        }
        public synchronized void put(Selection s,Connection c,JSONObject receipt,JSONObject result,Authority a)throws Exception{
            note(Stage.RESULT_SAVE);JSONObject durable=requireReceipt(s,c,receipt,a);validateResult(result,durable,s,c);JSONObject old=read(s,c,durable,a);if(old!=null){if(!NativeTimeline.canonical(old).equals(NativeTimeline.canonical(result)))throw deny();return;}
            requireReceipt(s,c,durable,a);publish(resultFile(s,c,durable),result,s,c,a,()->requireReceipt(s,c,durable,a));
        }
        private interface FinalCheck {void run()throws Exception;}
        private void publish(Path dest,JSONObject value,Selection s,Connection c,Authority a)throws Exception{publish(dest,value,s,c,a,()->{});}
        private void publish(Path dest,JSONObject value,Selection s,Connection c,Authority a,FinalCheck finalCheck)throws Exception{
            note(Stage.PUBLISH_CANONICAL);Path tmp=root.resolve(UUID.randomUUID()+".pending");byte[] bytes=NativeTimeline.canonical(value).getBytes(StandardCharsets.UTF_8);
            note(Stage.TEMP_CREATE);Files.createFile(tmp);boolean published=false;
            try{note(Stage.TEMP_WRITE_FSYNC);try(FileOutputStream out=new FileOutputStream(tmp.toFile())){out.write(bytes);out.getFD().sync();}
                note(Stage.PREPUBLISH_AUTHORITY);check(s,c,a);note(Stage.PREPUBLISH_FINAL_CHECK);finalCheck.run();note(Stage.PREPUBLISH_PATH);safe(dest);
                // A hard link publishes only a completely synced new record; a competing writer cannot overwrite it.
                note(Stage.NO_CLOBBER_LINK);noClobberLink.publish(dest,tmp);note(Stage.PUBLISH_DIRECTORY_SYNC);syncDirectory(root);published=true;
            }finally{if(published)note(Stage.TEMP_CLEANUP);Files.deleteIfExists(tmp);syncDirectory(root);}
        }
        private void syncDirectory(Path p)throws Exception {safe(p);directorySync.sync(p);}
    }
    private static void syncDirectoryPortable(Path p)throws Exception {
        safe(p);try(FileChannel channel=FileChannel.open(p,StandardOpenOption.READ)){channel.force(true);}
    }
    // Canonical representation is required end-to-end. Rejects duplicate keys,
    // noncanonical encodings, malformed UTF-8 and JSON coercions before trust.
    static JSONObject parseCanonical(byte[] bytes,int max)throws Exception {
        if(bytes==null||bytes.length==0||bytes.length>max)throw deny();
        String raw=StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();
        try{JSONObject value=new JSONObject(raw);if(!NativeTimeline.canonical(value).equals(raw))throw deny();return value;}catch(JSONException invalid){throw deny();}
    }
    static byte[] canonicalBytes(JSONObject o)throws Exception{return NativeTimeline.canonical(o).getBytes(StandardCharsets.UTF_8);}
    private static String string(JSONObject o,String key)throws Exception{Object value=o.get(key);if(!(value instanceof String))throw deny();return (String)value;}
    private static void safe(Path p)throws Exception {Path a=p.toAbsolutePath();for(Path x=a;x!=null;x=x.getParent())if(Files.isSymbolicLink(x))throw deny();}
    private static JSONObject copy(JSONObject o)throws Exception{return new JSONObject(NativeTimeline.canonical(o));}
    private static void exact(JSONObject o,String...keys)throws Exception{if(o==null||o.length()!=keys.length)throw deny();for(String k:keys)if(!o.has(k))throw deny();}
    private static String id(String s)throws Exception{try{if(s.equals(UUID.fromString(s).toString())&&!s.equals("00000000-0000-0000-0000-000000000000"))return s;}catch(Exception e){}throw deny();}
    private static String hex(String s)throws Exception{if(s!=null&&s.matches("[0-9a-f]{64}"))return s;throw deny();}
    private static String str(String s,int max)throws Exception{if(s==null||s.trim().isEmpty())throw deny();try{if(StandardCharsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).encode(java.nio.CharBuffer.wrap(s)).remaining()>max)throw deny();}catch(CharacterCodingException invalid){throw deny();}return s;}
    static IOException deny(){return new IOException("Agent handoff unavailable or selected version changed");}
}
