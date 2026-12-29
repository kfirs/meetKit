package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;

final class LocalTranscriptLabTest {
    static int checks;
    interface Work{void run()throws Exception;}
    static void check(boolean ok){checks++;if(!ok)throw new AssertionError("check "+checks);}
    static void denied(String code,Work work)throws Exception{
        try{work.run();throw new AssertionError("accepted invalid input: "+code);}
        catch(IOException|IllegalArgumentException|JSONException ex){if(code!=null&&!code.equals(ex.getMessage()))throw new AssertionError("expected "+code+" got "+ex.getMessage());checks++;}
    }
    static String u(long n){return String.format(Locale.ROOT,"00000000-0000-0000-0000-%012d",n);}
    static final byte[] DUMMY=new byte[24];
    static {DUMMY[3]=24;DUMMY[4]='f';DUMMY[5]='t';DUMMY[6]='y';DUMMY[7]='p';}
    static JSONObject seg(long n,int ms,long active,long wall,String sha,int size)throws Exception{
        return new JSONObject().put("segment_id",u(n)).put("media_id",u(n+1)).put("epoch",u(90))
                .put("mime","audio/mp4").put("validated",true).put("size_bytes",size).put("sha256",sha)
                .put("duration_ms",ms).put("active_start_ms",active).put("start_ms",wall).put("end_ms",wall+ms);
    }
    static JSONObject manifest(long meeting,JSONObject...segments)throws Exception{
        JSONObject m=new JSONObject().put("schema_version",2).put("capture_status","SEALED_LOCAL")
                .put("tenant_id",u(1)).put("meeting_id",u(meeting)).put("capture_source_id",u(3)).put("sealed_revision",10)
                .put("sharing",new JSONObject().put("mode","local_only"));
        JSONArray arr=new JSONArray();long total=0;
        for(JSONObject s:segments){arr.put(s);total+=s.getInt("duration_ms");}
        return m.put("active_duration_ms",total).put("segments",arr);
    }
    static JSONObject manifest(long meeting)throws Exception{
        String sha=hash(DUMMY);return manifest(meeting,seg(10,1000,0,10000,sha,DUMMY.length),
                seg(20,2000,1000,20000,sha,DUMMY.length),seg(30,2000,3000,40000,sha,DUMMY.length));
    }
    static List<Choice> chosen()throws Exception{return Arrays.asList(new Choice(u(10),u(11)),new Choice(u(30),u(31)));}
    static Selection bind(JSONObject m,List<Choice> items,String lang,boolean enabled,boolean opt)throws Exception{
        return bindHostFixture(m,u(1),m.getString("meeting_id"),u(3),10,NativeTimeline.digest(m),items,lang,enabled,opt,Collections.singleton(hash(DUMMY)));
    }
    static Selection fixture(long m)throws Exception{return bind(manifest(m),chosen(),"he",true,true);}
    static SegmentDecoder decoder(){
        return (dir,s,stop,sink)->SealedAacPcm.runVerified(dir,s,stop,sink,(in,seg,cancel,out)->{
            SealedAacPcm.Converter cv=new SealedAacPcm.Converter(seg,16000,1,out,cancel);
            long all=seg.durationMs*16,offset=0;
            while(offset<all){int frames=(int)Math.min(8000,all-offset);ByteBuffer buf=ByteBuffer.allocate(frames*2).order(ByteOrder.LITTLE_ENDIAN);
                for(int i=0;i<frames;i++)buf.putShort((short)123);buf.flip();
                cv.accept(buf,buf.remaining(),1000+offset*1000000L/16000);offset+=frames;}
            return cv.finish();
        });
    }
    static class Fake implements Engine {
        long frames;int chunks,finishes,closes;boolean canceledOrFailed;final AtomicBoolean cancelOnAccept;final Runnable onFinish;
        Fake(){this(null,null);}
        Fake(AtomicBoolean cancel,Runnable finish){cancelOnAccept=cancel;onFinish=finish;}
        public void accept(long offset,float[] mono)throws Exception{
            check(offset==frames&&mono.length<=SealedAacPcm.CHUNK_FRAMES);frames+=mono.length;chunks++;
            if(cancelOnAccept!=null)cancelOnAccept.set(true);
        }
        public RawResult finish()throws Exception{
            finishes++;if(onFinish!=null)onFinish.run();
            return new RawResult("דנה תבדוק את המסמך",new String[]{"דנה"," תבדוק"," את"," המסמך"},
                    new float[]{0.5f,1.0f,0.7f,3.1f});
        }
        public void close(){closes++;}
    }
    static JSONObject run(Selection s,LocalTranscriptVersions.Store st,File media,Authority a,AtomicBoolean stop,
                          Fake fake,boolean retry)throws Exception{
        return process(s,st,media,a,stop::get,flag->fake,decoder(),retry);
    }
    static JSONObject state(LocalTranscriptVersions.Store store,Selection s)throws Exception{
        try(LocalTranscriptVersions.Lease lease=store.acquire(s,false)){return lease.load();}
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("transcript-lab-host-");
        try{
            File media=root.resolve("media").toFile();check(media.mkdir());
            Files.write(new File(media,u(11)+".m4a").toPath(),DUMMY);
            Files.write(new File(media,u(31)+".m4a").toPath(),DUMMY);
            Selection s=fixture(2);
            check(s.frames==48000&&s.selected.size()==2&&s.selected.get(1).streamStart==16000&&
                    s.selected.get(1).segment.activeStartMs==3000);
            check(!s.realLabFixture);
            Selection nativeSilence=bindLab(manifest(7,seg(40,1000,0,10000,SYNTHETIC_SILENCE_SHA,(int)SYNTHETIC_SILENCE_BYTES)),
                    u(1),u(7),u(3),10,NativeTimeline.digest(manifest(7,seg(40,1000,0,10000,SYNTHETIC_SILENCE_SHA,(int)SYNTHETIC_SILENCE_BYTES))),
                    Collections.singletonList(new Choice(u(40),u(41))),"he",true,true);
            check(nativeSilence.realLabFixture);
            denied("synthetic_fixture_required",()->bindLab(manifest(2),u(1),u(2),u(3),10,NativeTimeline.digest(manifest(2)),chosen(),"he",true,true));
            denied("explicit_lab_opt_in_required",()->bind(manifest(2),chosen(),"he",false,true));
            denied("explicit_lab_opt_in_required",()->bind(manifest(2),chosen(),"he",true,false));
            denied("language_unqualified",()->bind(manifest(2),chosen(),"en",true,true));
            denied("language_unqualified",()->bind(manifest(2),chosen(),"mixed",true,true));
            denied("selection_order",()->bind(manifest(2),Arrays.asList(new Choice(u(30),u(31)),new Choice(u(10),u(11))),"he",true,true));
            denied("duplicate_lab_media",()->bind(manifest(2),Arrays.asList(new Choice(u(10),u(11)),new Choice(u(10),u(11))),"he",true,true));
            denied("local_only_capture_required",()->bind(manifest(2).put("sharing",new JSONObject().put("mode","selected_agent")),chosen(),"he",true,true));
            denied("sealed_digest_mismatch",()->bindHostFixture(manifest(2),u(1),u(2),u(3),10,hash(DUMMY),chosen(),"he",true,true,Collections.singleton(hash(DUMMY))));
            denied("seal_scope_mismatch",()->bindHostFixture(manifest(2),u(99),u(2),u(3),10,NativeTimeline.digest(manifest(2)),chosen(),"he",true,true,Collections.singleton(hash(DUMMY))));
            denied("model_asset_size_mismatch",()->verifyPinnedAssets(n->new ByteArrayInputStream(new byte[]{1}),()->false));

            LocalTranscriptVersions.Store store=new LocalTranscriptVersions.Store(root.toFile());
            denied("transcript_store_not_initialized",()->store.acquire(s,true));
            store.initialize();store.initialize();
            AtomicBoolean stop=new AtomicBoolean(false);Fake fake=new Fake();
            JSONObject ready=run(s,store,media,x->true,stop,fake,false);
            JSONObject p=ready.getJSONObject("payload");
            check("READY".equals(ready.getString("state"))&&"local_lab_only".equals(p.getString("scope"))&&p.getBoolean("review_required"));
            check(fake.frames==48000&&fake.finishes==1&&fake.closes==1&&fake.chunks>1);
            check(NativeTimeline.digest(p).equals(ready.getString("payload_digest")));
            check(p.getString("text").equals("דנה תבדוק את המסמך"));
            JSONArray ts=p.getJSONArray("tokens");check(ts.length()==4&&p.getInt("unknown_token_starts")==2);
            check(ts.getJSONObject(0).getLong("selected_pcm_start_sample")==8000&&ts.getJSONObject(0).getLong("active_start_ms")==500);
            check(ts.getJSONObject(1).getLong("selected_pcm_start_sample")==16000&&ts.getJSONObject(1).getString("media_id").equals(u(31))&&ts.getJSONObject(1).getLong("active_start_ms")==3000);
            check("nonmonotonic".equals(ts.getJSONObject(2).getString("timing"))&&ts.getJSONObject(2).isNull("selected_pcm_start_sample"));
            check("outside_selected_capture".equals(ts.getJSONObject(3).getString("timing"))&&ts.getJSONObject(3).isNull("selected_pcm_start_sample"));
            for(int i=0;i<ts.length();i++)check(ts.getJSONObject(i).isNull("end_sample")&&ts.getJSONObject(i).isNull("epoch_start_ms"));
            check(!store.inspect(s,x->true,stop::get,false).has("payload"));
            check(NativeTimeline.canonical(store.inspect(s,x->true,stop::get,true)).equals(NativeTimeline.canonical(ready)));
            Fake duplicate=new Fake();JSONObject again=run(s,store,media,x->true,stop,duplicate,true);
            check(NativeTimeline.canonical(again).equals(NativeTimeline.canonical(ready))&&duplicate.frames==0&&duplicate.closes==0);
            denied("local_authority_unavailable",()->store.inspect(s,x->false,stop::get,true));

            JSONObject wrong=copy(p);wrong.getJSONArray("tokens").getJSONObject(1).put("active_start_ms",1000);
            denied("invalid_transcript_number",()->validatePayload(s,p.getString("transcript_version_id"),wrong));
            JSONObject noTimes=transcript(s,u(808),new RawResult("שלום",new String[]{"ש","לום"},null));
            check("unavailable".equals(noTimes.getString("token_timing"))&&noTimes.getInt("unknown_token_starts")==2);
            JSONObject mismatch=transcript(s,u(809),new RawResult("שלום",new String[]{"ש","לום"},new float[]{0.2f}));
            check("count_mismatch".equals(mismatch.getString("token_timing"))&&mismatch.getInt("unknown_token_starts")==2);
            JSONObject empty=transcript(nativeSilence,u(810),new RawResult("",new String[0],null));
            check("no_speech".equals(empty.getString("content_state")));
            denied("unexpected_synthetic_silence_text",()->transcript(nativeSilence,u(811),new RawResult("false speech",new String[]{"false"},new float[]{0.2f})));

            Selection canceled=fixture(4);AtomicBoolean cancel=new AtomicBoolean(false);Fake cancelEngine=new Fake(cancel,null);
            denied("transcript_cancelled",()->run(canceled,store,media,x->true,cancel,cancelEngine,false));
            JSONObject cancelled=state(store,canceled);check("CANCELLED".equals(cancelled.getString("state"))&&!cancelled.has("payload")&&cancelEngine.closes==1&&cancelEngine.finishes==0);
            cancel.set(false);
            denied("explicit_recovery_retry_required",()->run(canceled,store,media,x->true,cancel,new Fake(),false));
            JSONObject retried=run(canceled,store,media,x->true,cancel,new Fake(),true);
            check(retried.getInt("attempt")==2&&!retried.getString("version_id").equals(cancelled.getString("version_id")));

            Selection interrupted=fixture(5);
            try(LocalTranscriptVersions.Lease lease=store.acquire(interrupted,true)){
                JSONObject running=lease.start(null);check("RUNNING".equals(running.getString("state")));
                denied("lab_run_busy",()->store.acquire(interrupted,true));
            }
            check("RUNNING".equals(state(store,interrupted).getString("state")));
            denied("explicit_recovery_retry_required",()->run(interrupted,store,media,x->true,stop,new Fake(),false));
            check("RUNNING".equals(state(store,interrupted).getString("state")));
            JSONObject recovered=store.recoverAbandoned(interrupted,x->true,stop::get);
            check("INTERRUPTED".equals(recovered.getString("state"))&&!recovered.has("payload"));
            denied("explicit_recovery_retry_required",()->run(interrupted,store,media,x->true,stop,new Fake(),false));
            check(run(interrupted,store,media,x->true,stop,new Fake(),true).getInt("attempt")==2);

            Selection revoked=fixture(6);AtomicBoolean current=new AtomicBoolean(true);
            denied("local_authority_unavailable",()->run(revoked,store,media,x->current.get(),stop,new Fake(null,()->current.set(false)),false));
            JSONObject revokedState=state(store,revoked);check("FAILED".equals(revokedState.getString("state"))&&!revokedState.has("payload")&&"authorization_lost".equals(revokedState.getString("reason")));
            denied("local_authority_unavailable",()->store.inspect(revoked,x->false,stop::get,true));

            Selection mid=fixture(12);AtomicBoolean midCurrent=new AtomicBoolean(true);Fake midEngine=new Fake(){
                @Override public void accept(long offset,float[] mono)throws Exception{
                    super.accept(offset,mono);midCurrent.set(false);
                }
            };
            denied("local_authority_unavailable",()->run(mid,store,media,x->midCurrent.get(),stop,midEngine,false));
            check(midEngine.chunks==1&&midEngine.closes==1&&midEngine.finishes==0&&!state(store,mid).has("payload"));

            Selection changed=fixture(8);Fake engine=new Fake();
            SegmentDecoder tamper=(dir,seg,flag,sink)->SealedAacPcm.runVerified(dir,seg,flag,sink,(in,ss,cc,oo)->{
                SealedAacPcm.Converter cv=new SealedAacPcm.Converter(ss,16000,1,oo,cc);
                ByteBuffer pcm=ByteBuffer.allocate((int)(ss.durationMs*16*2)).order(ByteOrder.LITTLE_ENDIAN);
                cv.accept(pcm,pcm.remaining(),0);SealedAacPcm.Receipt r=cv.finish();
                Files.write(new File(dir,ss.fileName()).toPath(),new byte[DUMMY.length]);return r;
            });
            denied("transcript_processing_failed",()->process(changed,store,media,x->true,stop::get,flag->engine,tamper,false));
            check("FAILED".equals(state(store,changed).getString("state"))&&!state(store,changed).has("payload")&&engine.closes==1);
            Files.write(new File(media,u(11)+".m4a").toPath(),DUMMY);

            Selection boundary=fixture(9);
            try(LocalTranscriptVersions.Lease l=store.acquire(boundary,true)){
                JSONObject running=l.start(null);
                JSONObject payload=transcript(boundary,running.getString("version_id"),new RawResult("שלום",new String[]{"שלום"},new float[]{0.2f}));
                denied("local_authority_unavailable",()->l.commit(running,payload,()->{throw new AuthorizationLost();}));
                check("RUNNING".equals(l.load().getString("state"))&&!l.load().has("payload"));
                l.failUnlessReady(running,"FAILED","authorization_lost");
                check("FAILED".equals(l.load().getString("state")));
            }
            // Immutable earlier exact result survives later meetings and failures.
            check(NativeTimeline.canonical(store.inspect(s,x->true,stop::get,true)).equals(NativeTimeline.canonical(ready)));
            System.out.println("LocalTranscriptLab: "+checks+" checks; synthetic host decoder/fake tokens, no microphone or actual Sherpa inference.");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){
            paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(IOException ignored){}});
        }}
    }
}

