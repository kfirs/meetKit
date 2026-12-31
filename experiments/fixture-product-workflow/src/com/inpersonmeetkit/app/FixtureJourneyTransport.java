package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.need;

/** In-process deterministic fixture or private manual test exchange. No network,
 * production credentials, originals, general file chooser or real provider. */
final class FixtureJourneyTransport implements Transport {
    enum Mode { SCRIPTED, MANUAL }
    static final String OWNER="f1800000-0000-4000-8000-000000000001", SCRIPT_CONFIG="f1800000-0000-4000-8000-000000000101", MANUAL_CONFIG="f1800000-0000-4000-8000-000000000102";
    static final String MANUAL_SCHEMA="meetmekit.synthetic-manual-return.v1";
    final Selection selected;final Connection connection;final Mode mode;final File exchange;final DirectorySync directorySync;final ExclusiveWrite exclusiveWrite;
    interface ExclusiveWrite {void write(Path file,byte[] data)throws Exception;}
    static final String READY_SCHEMA="meetmekit.synthetic-manual-staged.v1";
    FixtureJourneyTransport(FixtureJourneySelection verified,Mode mode,File exactPrivateRoot)throws Exception{this(verified,mode,exactPrivateRoot,p->{try(java.nio.channels.FileChannel ch=java.nio.channels.FileChannel.open(p,StandardOpenOption.READ)){ch.force(true);}});}
    FixtureJourneyTransport(FixtureJourneySelection verified,Mode mode,File exactPrivateRoot,DirectorySync directorySync)throws Exception{this(verified,mode,exactPrivateRoot,directorySync,(file,bytes)->{try(java.nio.channels.FileChannel ch=java.nio.channels.FileChannel.open(file,StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)){java.nio.ByteBuffer b=java.nio.ByteBuffer.wrap(bytes);while(b.hasRemaining())if(ch.write(b)<=0)throw deny();ch.force(true);}});}
    FixtureJourneyTransport(FixtureJourneySelection verified,Mode mode,File exactPrivateRoot,DirectorySync directorySync,ExclusiveWrite exclusiveWrite)throws Exception{
        this.directorySync=Objects.requireNonNull(directorySync);this.exclusiveWrite=Objects.requireNonNull(exclusiveWrite);
        need(verified!=null,"fixture_only_scope");Selection s=verified.wire;need(verified.journal.meeting.equals(s.meeting)&&"he".equals(s.language),"fixture_only_scope");
        this.selected=s;this.mode=Objects.requireNonNull(mode);connection=new Connection(OWNER,mode==Mode.SCRIPTED?SCRIPT_CONFIG:MANUAL_CONFIG,mode==Mode.SCRIPTED?"synthetic-scripted-fixture":"synthetic-manual-reviewer",mode==Mode.SCRIPTED?"Scripted fixture (not AI)":"Manual synthetic reviewer (not a connected agent)");
        exchange=mode==Mode.MANUAL?new File(exactPrivateRoot,"manual-fixture-exchange-v1"):null;
        need(exactPrivateRoot.isAbsolute()&&exactPrivateRoot.isDirectory()&&exactPrivateRoot.getCanonicalFile().equals(exactPrivateRoot)&&!Files.isSymbolicLink(exactPrivateRoot.toPath()),"fixture_root");
    }
    static JSONObject identity(JSONObject e)throws Exception{JSONObject x=new JSONObject();for(String k:new String[]{"owner_id","agent_config_id","agent_principal","meeting_id","seal_digest","transcript_version_digest"})x.put(k,e.getString(k));return x;}
    JSONObject expectedReceipt()throws Exception{JSONObject e=envelope(selected,connection);return identity(e).put("request_id",UUID.nameUUIDFromBytes(("meetmekit.synthetic-fixture-request.v1\n"+mode+"\n"+selected.version).getBytes(StandardCharsets.UTF_8)).toString()).put("envelope_digest",NativeTimeline.digest(e));}
    private void exact(JSONObject expected,JSONObject actual)throws Exception{need(actual!=null&&Arrays.equals(canonicalBytes(expected),canonicalBytes(actual)),"fixture_exchange_scope");}
    @Override public byte[] prepare(JSONObject offered)throws Exception{
        JSONObject e=envelope(selected,connection);exact(e,offered);JSONObject receipt=expectedReceipt();validateReceipt(receipt,selected,connection);
        if(mode==Mode.MANUAL){
            // Fresh, exact private fixture exchange only. No global account or
            // reusable product tokens. On partial error the handoff core intent
            // remains blocked (never retry/share automatically).
            need(exchange.getCanonicalFile().equals(exchange)&&!Files.exists(exchange.toPath(),LinkOption.NOFOLLOW_LINKS)&&exchange.mkdir(),"fixture_exchange_exists");directorySync.sync(exactParent(exchange));directorySync.sync(exchange.toPath());
            byte[] token=new byte[32];new SecureRandom().nextBytes(token);
            try{write("review-test-key.bin",token,32);write("request.json",canonicalBytes(e),131072);write("receipt.json",canonicalBytes(receipt),4096);write("ready.json",canonicalBytes(ready(e,receipt,token)),4096);}finally{Arrays.fill(token,(byte)0);}
        }
        return canonicalBytes(receipt);
    }
    @Override public byte[] result(JSONObject requested)throws Exception{
        JSONObject receipt=expectedReceipt();exact(receipt,requested);validateReceipt(receipt,selected,connection);
        JSONObject value;
        if(mode==Mode.SCRIPTED){
            value=identity(receipt).put("request_id",receipt.getString("request_id")).put("result_id",UUID.nameUUIDFromBytes(("scripted-fixture-result\n"+selected.version).getBytes(StandardCharsets.UTF_8)).toString()).put("result_revision",1)
                .put("summary","SCRIPTED FIXTURE ONLY. Selected transcript passed through the local test transport. This is not an AI summary.")
                .put("entries",new JSONArray().put(new JSONObject().put("kind","observation").put("text","Fixture result: review the actual recognized transcript separately.").put("transcript_version_digest",selected.version)))
                .put("review_required",true);value.put("result_digest",NativeTimeline.digest(value));
        }else{
            JSONObject e=envelope(selected,connection);exact(e,parseCanonical(read("request.json",131072),131072));exact(receipt,parseCanonical(read("receipt.json",4096),4096));byte[] readyKey=read("review-test-key.bin",32);try{need(readyKey.length==32,"fixture_response_auth");exact(ready(e,receipt,readyKey),parseCanonical(read("ready.json",4096),4096));}finally{Arrays.fill(readyKey,(byte)0);}
            File incoming=leaf("response.json");if(!Files.exists(incoming.toPath(),LinkOption.NOFOLLOW_LINKS))return null;
            JSONObject wrapper=parseCanonical(read("response.json",131072),131072);need(wrapper.length()==3&&MANUAL_SCHEMA.equals(wrapper.optString("schema"))&&wrapper.has("result")&&wrapper.has("hmac_sha256"),"fixture_response_schema");
            value=wrapper.getJSONObject("result");String signed=wrapper.getString("hmac_sha256");need(signed.matches("[0-9a-f]{64}"),"fixture_response_auth");
            byte[] key=read("review-test-key.bin",32);try{need(key.length==32&&MessageDigest.isEqual(signed.getBytes(StandardCharsets.US_ASCII),tag(key,value).getBytes(StandardCharsets.US_ASCII)),"fixture_response_auth");}finally{Arrays.fill(key,(byte)0);}
        }
        validateResult(value,receipt,selected,connection);return canonicalBytes(value);
    }
    static JSONObject ready(JSONObject e,JSONObject receipt,byte[] key)throws Exception{return new JSONObject().put("schema",READY_SCHEMA).put("request_digest",NativeTimeline.digest(e)).put("receipt_digest",NativeTimeline.digest(receipt)).put("key_digest",LegacyTranscriptWorkerSpike.hex(MessageDigest.getInstance("SHA-256").digest(key)));}
    static String tag(byte[] key,JSONObject value)throws Exception{Mac h=Mac.getInstance("HmacSHA256");h.init(new SecretKeySpec(key,"HmacSHA256"));h.update((MANUAL_SCHEMA+"\n").getBytes(StandardCharsets.UTF_8));return LegacyTranscriptWorkerSpike.hex(h.doFinal(canonicalBytes(value)));}
    private File leaf(String name)throws Exception{
        need(exchange!=null&&exchange.isDirectory()&&exchange.getCanonicalFile().equals(exchange)&&!Files.isSymbolicLink(exchange.toPath())&&Arrays.asList("review-test-key.bin","request.json","receipt.json","ready.json","response.json").contains(name),"fixture_exchange_path");
        File f=new File(exchange,name);need(f.getCanonicalFile().equals(f)&&!Files.isSymbolicLink(f.toPath()),"fixture_exchange_path");return f;
    }
    private void write(String name,byte[] data,int cap)throws Exception{
        need(data.length>0&&data.length<=cap,"fixture_exchange_bound");File f=leaf(name);need(!Files.exists(f.toPath(),LinkOption.NOFOLLOW_LINKS),"fixture_exchange_exists");exclusiveWrite.write(f.toPath(),data);directorySync.sync(exchange.toPath());
    }
    private static Path exactParent(File f)throws Exception{File p=f.getParentFile();need(p!=null&&p.getCanonicalFile().equals(p)&&p.isDirectory()&&!Files.isSymbolicLink(p.toPath()),"fixture_exchange_parent");return p.toPath();}
    private byte[] read(String name,int cap)throws Exception{
        File f=leaf(name);need(Files.isRegularFile(f.toPath(),LinkOption.NOFOLLOW_LINKS)&&f.length()>0&&f.length()<=cap,"fixture_exchange_bound");try(FileInputStream in=new FileInputStream(f)){long n=in.getChannel().size();need(n>0&&n<=cap,"fixture_exchange_bound");byte[] b=new byte[(int)n];new DataInputStream(in).readFully(b);need(in.read()==-1,"fixture_exchange_bound");return b;}
    }
}
