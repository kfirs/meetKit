package com.inpersonmeetkit.app;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.need;

/**
 * Permissionless test-package bridge to the real MeetingStore transaction.
 * This is NOT CaptureService, a recorder, or normal-Finish audio provenance.
 * The real fixture bytes and actual manifest are bound to a separate test
 * identity. No product seal/provenance is ever fabricated or published.
 */
final class FixtureProductJournal {
    static final String PACKAGE="com.inpersonmeetkit.fixtureproductjourneylab";
    static final String TITLE="Synthetic product workflow — not a recording";
    static final String DOMAIN="meetmekit.synthetic-product-journal.v1";
    final String meeting,segment,manifestDigest,binding;
    private FixtureProductJournal(String m,String s,String h,String b){meeting=m;segment=s;manifestDigest=h;binding=b;}

    private static void scope(Context c)throws Exception{
        need(PACKAGE.equals(c.getPackageName())&&(c.getApplicationInfo().flags&ApplicationInfo.FLAG_DEBUGGABLE)!=0,"fixture_package");
        need(!new File(c.getNoBackupFilesDir(),"legacy-audio-proof-v1").exists(),"unexpected_product_provenance");
    }
    private static byte[] bounded(File f,int max)throws Exception{
        need(f.isFile()&&!Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f)&&f.length()>0&&f.length()<=max,"fixture_file");
        try(FileInputStream in=new FileInputStream(f)){
            byte[] bytes=new byte[(int)f.length()];new DataInputStream(in).readFully(bytes);
            need(in.read()==-1&&f.length()==bytes.length,"fixture_file_changed");return bytes;
        }
    }
    static FixtureProductJournal createAndFinish(Context c)throws Exception{
        synchronized(MeetingStore.class){
            scope(c);CaptureOwnership.provision(c,true);need(MeetingStore.active(c).isEmpty(),"fixture_owner_busy");
            File root=MeetingStore.root(c).getCanonicalFile();
            File[] existing=root.listFiles();need(existing!=null&&existing.length==0,"fixture_existing_or_partial");
            JSONObject m=MeetingStore.create(c,TITLE,"","",false);
            String meeting=m.getString("meeting_id"),segment=MeetingStore.id(),when=MeetingStore.now();
            need(meeting.equals(MeetingStore.active(c)),"fixture_owner_changed");
            MeetingStore.openSegment(c,meeting,segment,when);
            File audio=MeetingStore.asset(c,meeting,segment+".m4a").getCanonicalFile();
            V7SyntheticFixture.Part expected=FixtureJourneySelection.FIXTURE.parts[0];
            need(!audio.exists()&&audio.createNewFile(),"fixture_no_overwrite");
            // Exactly one checked-in generated AAC. No MediaRecorder or microphone.
            try(InputStream in=c.getAssets().open("aac/"+expected.asset);FileOutputStream out=new FileOutputStream(audio)){
                byte[] buf=new byte[8192];long n=0;
                for(int k;(k=in.read(buf))!=-1;){need(k>0&&k<=expected.bytes-n,"fixture_size");out.write(buf,0,k);n+=k;}
                need(n==expected.bytes,"fixture_size");out.getFD().sync();
            }
            V7SyntheticFixture.exactFile(audio,expected.bytes,expected.sha);
            MeetingStore.state(c,meeting,"recording");
            MeetingStore.closeSegment(c,meeting,MeetingStore.media(segment,"audio",audio,when));
            need(MeetingStore.beginFinishing(c,meeting),"fixture_finish_gate");
            // Deliberately the NO-PROOF overload: never call production witness writer.
            MeetingStore.finish(c,meeting);
            return current(c);
        }
    }
    static FixtureProductJournal current(Context c)throws Exception{
        synchronized(MeetingStore.class){
            scope(c);need(CaptureOwnership.provisionedOrRequired(c)&&MeetingStore.active(c).isEmpty(),"fixture_not_finished");
            File root=MeetingStore.root(c).getCanonicalFile();File[] dirs=root.listFiles();
            need(dirs!=null&&dirs.length==1&&dirs[0].isDirectory()&&!Files.isSymbolicLink(dirs[0].toPath()),"fixture_inventory");
            String meeting=dirs[0].getName();need(MeetingStore.validId(meeting),"fixture_id");
            JSONObject m=MeetingStore.load(c,meeting);
            need(TITLE.equals(m.getString("title"))&&"finished".equals(m.getString("state"))&&"local".equals(m.getString("delivery"))&&m.getBoolean("consent")&&!m.getBoolean("automatic_upload")&&m.getString("endpoint").isEmpty()&&m.getString("token_key").isEmpty(),"fixture_finished_scope");
            need(!m.has("audio_completion_v1")&&!m.has("open_segment")&&!m.has("open_photo")&&!m.optBoolean("recovery_required"),"fixture_no_product_witness");
            JSONArray items=m.getJSONArray("items");need(items.length()==1,"fixture_audio_count");JSONObject item=items.getJSONObject(0);
            String segment=item.getString("id");need(MeetingStore.validId(segment)&&"audio".equals(item.getString("kind"))&&("audio/mp4").equals(item.getString("mime"))&&(segment+".m4a").equals(item.getString("filename")),"fixture_media_scope");
            V7SyntheticFixture.Part fixed=FixtureJourneySelection.FIXTURE.parts[0];
            need(fixed.sha.equals(item.getString("sha256"))&&fixed.bytes==item.getLong("size_bytes"),"fixture_media_hash");
            File d=dirs[0].getCanonicalFile();String[] names=d.list();need(names!=null&&new HashSet<>(Arrays.asList(names)).equals(new HashSet<>(Arrays.asList("meeting.json",segment+".m4a"))),"fixture_inventory");
            V7SyntheticFixture.exactFile(new File(d,segment+".m4a"),fixed.bytes,fixed.sha);
            byte[] raw=bounded(new File(d,"meeting.json"),1024*1024);
            need(Arrays.equals(raw,m.toString().getBytes(StandardCharsets.UTF_8)),"fixture_manifest_changed");
            String digest=LegacyTranscriptSelectionSpike.hash(raw);
            String binding=LegacyTranscriptSelectionSpike.hash((DOMAIN+"\n"+meeting+"\n"+segment+"\n"+digest+"\n"+fixed.sha+"\n").getBytes(StandardCharsets.UTF_8));
            return new FixtureProductJournal(meeting,segment,digest,binding);
        }
    }
    boolean same(FixtureProductJournal other){return other!=null&&meeting.equals(other.meeting)&&segment.equals(other.segment)&&manifestDigest.equals(other.manifestDigest)&&binding.equals(other.binding);}
}
