package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.json.JSONObject;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Local-only original writer proof. Decoding persisted metadata is never a
 * publication authority. No import, retrofit, external dispatch or ASR call. */
final class ProductLocalAudioWitness {
    static final int MAX=32768,MAX_MANIFEST=1024*1024;
    interface Store {
        boolean currentOriginal(CaptureAdmission original)throws Exception;
        void publish(ProductLocalAudioWitness witness)throws Exception;
        ProductLocalAudioWitness readOriginal(String meeting)throws Exception;
    }
    final CaptureAdmission original;
    final String manifestSha,audioSealSha,witnessSha;
    final List<LegacyAudioCompletionWriter.Closed> ordered;
    final boolean writerProduced;
    private final byte[] canonical;
    private static void need(boolean yes)throws IOException{if(!yes)throw new IOException("product_witness");}
    private static String digest(byte[] raw)throws Exception{return LegacyAudioCompletionWriter.hex(MessageDigest.getInstance("SHA-256").digest(raw));}
    private ProductLocalAudioWitness(CaptureAdmission original,String manifest,String seal,List<LegacyAudioCompletionWriter.Closed> rows,boolean produced)throws Exception{
        this.original=Objects.requireNonNull(original);manifestSha=sha(manifest);audioSealSha=sha(seal);
        need(rows.size()>0&&rows.size()<=LegacyAudioCompletionWriter.MAX_SEGMENTS&&rows.get(0).id.equals(original.beginNonce));
        Set<String> ids=new HashSet<>();long bytes=0,frames=0;
        for(LegacyAudioCompletionWriter.Closed c:rows){
            need(c.meeting.equals(original.meeting)&&ids.add(c.id)&&c.identity.length()<=256);
            String[] fields=c.identity.split(":",-1);need(fields.length==7);
            long[] n=new long[7];for(int i=0;i<7;i++){need(fields[i].matches("[0-9]{1,20}"));n[i]=Long.parseUnsignedLong(fields[i]);}
            need(n[2]==c.bytes&&n[4]>=0&&n[4]<1000000000L&&n[6]>=0&&n[6]<1000000000L);
            bytes=Math.addExact(bytes,c.bytes);frames=Math.addExact(frames,(c.frames*16000L+c.rate-1)/c.rate);
        }
        need(bytes<=LegacyAudioCompletionWriter.MAX_BYTES&&frames<=LegacyAudioCompletionWriter.MAX_FRAMES_16K);
        ordered=Collections.unmodifiableList(new ArrayList<>(rows));writerProduced=produced;canonical=encode();witnessSha=digest(canonical);
    }
    static ProductLocalAudioWitness fromWriter(CaptureAdmission a,LegacyAudioCompletionWriter.ProductFinishEvidence e,JSONObject sealed,byte[] raw)throws Exception{
        need(a!=null&&e!=null&&e.installation.equals(a.installation)&&e.meeting.equals(a.meeting)&&raw!=null&&raw.length<=MAX_MANIFEST&&Arrays.equals(raw,sealed.toString().getBytes(StandardCharsets.UTF_8)));
        LegacyAudioCompletionWriter.verifyProductFinished(sealed,e.installation,e.meeting,e.ordered);
        return new ProductLocalAudioWitness(a,digest(raw),sealed.getJSONObject(LegacyAudioCompletionWriter.FIELD).getString("audio_seal_sha256"),e.ordered,true);
    }
    void verifyManifest(byte[] raw)throws Exception{
        need(raw!=null&&raw.length<=MAX_MANIFEST&&manifestSha.equals(digest(raw)));
        JSONObject j=new JSONObject(new String(raw,StandardCharsets.UTF_8));
        LegacyAudioCompletionWriter.verifyProductFinished(j,original.installation,original.meeting,ordered);
        need(audioSealSha.equals(j.getJSONObject(LegacyAudioCompletionWriter.FIELD).getString("audio_seal_sha256")));
    }
    private byte[] encode()throws Exception{
        ByteArrayOutputStream b=new ByteArrayOutputStream();try(DataOutputStream o=new DataOutputStream(b)){
            o.writeInt(0x4d4d5057);o.writeInt(1);o.writeUTF(original.owner);o.writeUTF(original.installation);o.writeUTF(original.packageName);o.writeUTF(original.artifactSha);o.writeUTF(original.signerSha);o.writeLong(original.authorityEpoch);o.writeLong(original.activationRevision);o.writeUTF(original.meeting);o.writeUTF(original.beginNonce);o.writeUTF(manifestSha);o.writeUTF(audioSealSha);o.writeInt(ordered.size());
            for(LegacyAudioCompletionWriter.Closed c:ordered){o.writeUTF(c.id);o.writeUTF(c.sha);o.writeLong(c.bytes);o.writeLong(c.frames);o.writeInt(c.rate);o.writeInt(c.channels);o.writeUTF(c.identity);}
        }byte[] result=b.toByteArray();need(result.length<=MAX);return result;
    }
    byte[] bytes(){return canonical.clone();}
    static ProductLocalAudioWitness decode(byte[] raw)throws Exception{
        need(raw!=null&&raw.length>0&&raw.length<=MAX);
        try(DataInputStream i=new DataInputStream(new ByteArrayInputStream(raw))){
            need(i.readInt()==0x4d4d5057&&i.readInt()==1);
            Identity id=new Identity(i.readUTF(),i.readUTF(),CHANNEL,i.readUTF(),i.readUTF(),i.readUTF(),i.readLong());long revision=i.readLong();
            CaptureAdmission a=decodeOriginalAdmission(id,i.readUTF(),i.readUTF(),revision);String manifest=i.readUTF(),seal=i.readUTF();int count=i.readInt();
            need(count>0&&count<=LegacyAudioCompletionWriter.MAX_SEGMENTS);List<LegacyAudioCompletionWriter.Closed> rows=new ArrayList<>();
            for(int n=0;n<count;n++)rows.add(new LegacyAudioCompletionWriter.Closed(a.meeting,i.readUTF(),i.readUTF(),i.readLong(),i.readLong(),i.readInt(),i.readInt(),i.readUTF()));
            ProductLocalAudioWitness result=new ProductLocalAudioWitness(a,manifest,seal,rows,false);
            need(i.read()==-1&&Arrays.equals(raw,result.canonical));return result;
        }
    }
    Witness witness()throws IOException{return new Witness(original,manifestSha,audioSealSha,witnessSha);}
}
