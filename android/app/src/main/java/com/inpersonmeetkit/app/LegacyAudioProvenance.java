package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import org.json.*;

/** Private writer-owned normal-Finish witness. Not a sharing grant or a signature.
 * Never reconstruct from the manifest alone. Missing/ambiguous witness holds.
 * Only the trusted normal Finish transaction publishes this witness. */
final class LegacyAudioProvenance {
    private static final String FOLDER="legacy-audio-proof-v1";
    private static final int MAX=1024*1024, WITNESS_MAX=16384;
    private static void need(boolean v,String e)throws IOException{if(!v)throw new IOException(e);}
    private static boolean id(String v){return LegacyAudioCompletionWriter.validId(v);}
    private static File safeChild(File parent,String name)throws IOException{
        need(parent.isDirectory()&&CanonicalPhotoStaging.safe(parent),"proof_scope");
        File f=new File(parent,name);need(f.getParentFile().equals(parent)&&CanonicalPhotoStaging.safe(f),"proof_scope");return f;
    }
    private static File witnessPath(Context c,String meeting,boolean create)throws Exception{
        need(id(meeting),"proof_scope");File root=c.getNoBackupFilesDir().getCanonicalFile();
        File dir=safeChild(root,FOLDER);
        if(create&&!dir.exists())need(dir.mkdir(),"proof_scope");
        need(dir.isDirectory(),"proof_missing");return safeChild(dir,meeting+".json");
    }
    private static byte[] read(File f,int max)throws IOException{
        need(CanonicalPhotoStaging.safe(f)&&Files.isRegularFile(f.toPath(),LinkOption.NOFOLLOW_LINKS),"proof_scope");
        try(FileInputStream in=new FileInputStream(f)){long n=in.getChannel().size();need(n>0&&n<=max,"proof_bound");byte[] b=new byte[(int)n];new DataInputStream(in).readFully(b);need(in.read()==-1&&in.getChannel().size()==n,"proof_changed");return b;}
    }
    static byte[] rawForProduct(Context c,String meeting)throws Exception{return raw(c,meeting);}
    private static byte[] raw(Context c,String meeting)throws Exception{
        File root=LegacyCameraAdmission.trustedMeetingRoot(c.getFilesDir());File dir=safeChild(root,meeting);File manifest=safeChild(dir,"meeting.json");
        need(!CaptureOwnership.anyFile(new File(dir,"meeting.json.bak"))&&!new File(dir,"meeting.json.new").exists(),"proof_manifest_pending");
        return read(manifest,MAX);
    }
    private static JSONObject expected(String installation,String meeting,byte[] raw,JSONObject sealed)throws Exception{
        JSONObject receipt=sealed.getJSONObject(LegacyAudioCompletionWriter.FIELD);
        need(id(installation)&&id(meeting)&&meeting.equals(sealed.getString("meeting_id"))&&"finished".equals(sealed.getString("state"))&&Boolean.TRUE.equals(sealed.get("consent"))&&!sealed.getBoolean("automatic_upload")&&!sealed.has("open_segment")&&!sealed.has("open_photo"),"proof_terminal");
        need("local".equals(sealed.getString("delivery"))||"local (recovery)".equals(sealed.getString("delivery")),"proof_local");
        need(installation.equals(receipt.getString("installation_id"))&&meeting.equals(receipt.getString("meeting_id")),"proof_scope");
        String digest=receipt.getString("audio_seal_sha256");need(digest.matches("[0-9a-f]{64}"),"proof_digest");
        return new JSONObject().put("schema",1).put("installation",installation).put("meeting",meeting).put("manifest_sha256",LegacyTranscriptSelectionSpike.hash(raw)).put("audio_seal_sha256",digest);
    }
    static void publishFromNormalFinish(Context c,JSONObject sealed,JSONObject trustedReceipt)throws Exception{
        need(Thread.holdsLock(MeetingStore.class)&&trustedReceipt!=null&&trustedReceipt==sealed.optJSONObject(LegacyAudioCompletionWriter.FIELD),"proof_writer_required");
        String install=LegacyAudioSealPlatform.installation(c),mid=sealed.getString("meeting_id");byte[] bytes=raw(c,mid);
        need(Arrays.equals(bytes,sealed.toString().getBytes(StandardCharsets.UTF_8)),"proof_readback");
        File f=witnessPath(c,mid,true);byte[] encoded=expected(install,mid,bytes,sealed).toString().getBytes(StandardCharsets.UTF_8);
        // No overwrite or recovery of ambiguous records; interrupted Finish never calls this.
        need(!f.exists(),"proof_already_present");File tmp=File.createTempFile("pending-",".tmp",f.getParentFile());
        try{try(FileOutputStream out=new FileOutputStream(tmp)){out.write(encoded);out.getFD().sync();}
            need(!f.exists()&&CanonicalPhotoStaging.safe(f),"proof_already_present");
            Files.move(tmp.toPath(),f.toPath(),StandardCopyOption.ATOMIC_MOVE);
            need(Arrays.equals(encoded,read(f,WITNESS_MAX)),"proof_readback");
        }finally{Files.deleteIfExists(tmp.toPath());}
    }
    static VerifiedAudioCompletionSpike.Seal readCurrent(Context c,LegacyTranscriptSelectionSpike.Permit p)throws Exception{
        need(Thread.holdsLock(MeetingStore.class)&&p!=null&&p.installation.equals(LegacyAudioSealPlatform.installation(c)),"proof_owner");
        byte[] bytes=raw(c,p.meeting);JSONObject sealed=new JSONObject(new String(bytes,StandardCharsets.UTF_8));
        byte[] expected=expected(p.installation,p.meeting,bytes,sealed).toString().getBytes(StandardCharsets.UTF_8);
        need(MessageDigest.isEqual(expected,read(witnessPath(c,p.meeting,false),WITNESS_MAX)),"proof_changed");
        JSONObject receipt=sealed.getJSONObject(LegacyAudioCompletionWriter.FIELD);JSONArray rows=receipt.getJSONArray("ordered_audio");
        need(rows.length()>0&&rows.length()<=LegacyAudioCompletionWriter.MAX_SEGMENTS,"proof_row_scope");
        List<VerifiedAudioCompletionSpike.Closed> close=new ArrayList<>();
        for(int i=0;i<rows.length();i++){JSONObject x=rows.getJSONObject(i);
            close.add(VerifiedAudioCompletionSpike.afterValidatedClose(x.getString("id"),x.getString("filename"),x.getString("sha256"),LegacyAudioCompletionWriter.integer(x,"size_bytes"),LegacyAudioCompletionWriter.integer(x,"decoded_frames"),Math.toIntExact(LegacyAudioCompletionWriter.integer(x,"sample_rate")),Math.toIntExact(LegacyAudioCompletionWriter.integer(x,"channels")),true,true,true));}
        // These positive close observations are authorized by the matching
        // independent private writer provenance, not solely manifest JSON.
        VerifiedAudioCompletionSpike.Seal proof=VerifiedAudioCompletionSpike.atNormalFinish(p.installation,p.meeting,close,true,true,true,true);
        need(proof.digest.equals(receipt.getString("audio_seal_sha256")),"proof_digest");return proof;
    }
}
