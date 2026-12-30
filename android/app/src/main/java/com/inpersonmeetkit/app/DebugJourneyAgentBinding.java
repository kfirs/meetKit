package com.inpersonmeetkit.app;

import android.app.Activity;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.os.Looper;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.Executor;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Disposable test-only bridge. Android package AND debuggable gate, model-backed
 * exact saved transcript selection, private synthetic pairing file, loopback
 * transport only. This does not provide production owner/provider identity. */
final class DebugJourneyAgentBinding {
    static final String PACKAGE="com.inpersonmeetkit.app.journeytest";
    private static final String PAIRING="journeytest-pairing-v1.json";
    private static final int PAIR_MAX=4096;
    static boolean enabled(Context c){return PACKAGE.equals(c.getPackageName())&&(c.getApplicationInfo().flags&ApplicationInfo.FLAG_DEBUGGABLE)!=0&&LegacyTranscriptProductCoordinator.available(c);}
    private static void need(boolean b)throws IOException{if(!b)throw new IOException("synthetic_journey_unavailable");}
    private static String sha(String text)throws Exception{return LegacyTranscriptSelectionSpike.hash(text.getBytes(StandardCharsets.UTF_8));}
    private static Path root(Context c)throws Exception{need(enabled(c));Path p=c.getNoBackupFilesDir().getCanonicalFile().toPath();need(Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS));return p;}
    private static byte[] bounded(Path p,int max)throws Exception{need(!Files.isSymbolicLink(p)&&Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS));try(InputStream in=Files.newInputStream(p)){return DebugJourneyAgentBinding.read(in,max);}}
    private static byte[] read(InputStream in,int max)throws IOException{ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[4096];int n;while((n=in.read(buf))!=-1){if(n>max-out.size())throw new IOException("response_bound");out.write(buf,0,n);}return out.toByteArray();}
    private static String string(JSONObject o,String k)throws Exception{Object v=o.get(k);need(v instanceof String);return (String)v;}
    private static byte[] canonical(JSONObject o)throws Exception{return AgentTranscriptHandoff.canonicalBytes(o);}
    static JSONObject metadata(SelectedTranscriptProjection p)throws Exception{return new JSONObject().put("schema","meetmekit.synthetic-journey-selection.v2").put("installation_id",p.installation).put("meeting_id",p.meeting).put("seal_digest",p.seal).put("transcript_version_digest",p.version).put("language",p.language).put("synthetic_text_sha256",sha(p.text)).put("selected_segment_ids",new JSONArray(p.segmentIds)).put("review_required",true);}
    /** Metadata only: sent nowhere. Test runner reads it through adb run-as to
     * allowlist the exact fixture and provision its separate ephemeral roles.
     * Never writes transcript text, audio, result or token into this receipt. */
    static void stage(Context c,SelectedTranscriptProjection p)throws Exception{
        Path base=root(c),target=base.resolve("journeytest-selection-"+p.version+".json");byte[] data=canonical(metadata(p));
        need(p.installation.equals(LegacyAudioSealPlatform.installation(c)));
        if(Files.exists(target,LinkOption.NOFOLLOW_LINKS)){need(Arrays.equals(data,bounded(target,PAIR_MAX)));AndroidSelectedTranscriptDirectorySync.sync(base);return;}
        // Private metadata only. Exclusive write may leave a partial file;
        // a later exact reread refuses mismatch, never replaces or resends it.
        AndroidSelectedTranscriptExclusiveWrite.write(target,data);AndroidSelectedTranscriptDirectorySync.sync(base);need(Arrays.equals(data,bounded(target,PAIR_MAX)));
    }
    static final class Pairing {
        final AgentTranscriptHandoff.Connection account;final int port;private final String token;private final byte[] bytes;
        private Pairing(byte[] raw,SelectedTranscriptProjection projected)throws Exception{
            bytes=raw.clone();JSONObject p=AgentTranscriptHandoff.parseCanonical(raw,PAIR_MAX);need(p.length()==12&&"meetmekit.synthetic-journey-pairing.v2".equals(string(p,"schema"))&&projected.installation.equals(string(p,"installation_id")));
            need(projected.meeting.equals(string(p,"meeting_id"))&&projected.seal.equals(string(p,"seal_digest"))&&projected.version.equals(string(p,"transcript_version_digest"))&&sha(projected.text).equals(string(p,"synthetic_text_sha256")));
            need(projected.language.equals(string(p,"language"))&&"isolated-active-qa-agent".equals(string(p,"agent_principal")));
            account=new AgentTranscriptHandoff.Connection(string(p,"owner_id"),string(p,"agent_config_id"),string(p,"agent_principal"),"Synthetic fixture agent");
            Object rawPort=p.get("port");need(rawPort instanceof Integer);port=(Integer)rawPort;need(port>=1024&&port<=65535);token=string(p,"owner_token");need(token.matches("[A-Za-z0-9_-]{43,128}"));
        }
        boolean same(Context c)throws Exception{return MessageDigest.isEqual(bytes,bounded(root(c).resolve(PAIRING),PAIR_MAX));}
        static Pairing read(Context c,SelectedTranscriptProjection p)throws Exception{need(p.installation.equals(LegacyAudioSealPlatform.installation(c)));return new Pairing(bounded(root(c).resolve(PAIRING),PAIR_MAX),p);}
        interface DispatchCheck {void require()throws Exception;}
        AgentTranscriptHandoff.Transport transport(Context c,DispatchCheck guard){return new AgentTranscriptHandoff.Transport(){
            public byte[] prepare(JSONObject body)throws Exception{return post(c,"/prepare",body,4096,guard);}
            public byte[] result(JSONObject receipt)throws Exception{byte[] raw=post(c,"/result",receipt,AgentTranscriptHandoff.MAX_RESULT,guard);JSONObject obj=AgentTranscriptHandoff.parseCanonical(raw,AgentTranscriptHandoff.MAX_RESULT);return obj.length()==1&&obj.opt("pending")==Boolean.TRUE?null:raw;}
        };}
        private byte[] post(Context c,String route,JSONObject payload,int max,DispatchCheck guard)throws Exception{
            guard.require();need(same(c)&&("/prepare".equals(route)||"/result".equals(route)));byte[] body=canonical(payload);need(body.length<=128*1024);
            HttpURLConnection h=(HttpURLConnection)new URL("http://127.0.0.1:"+port+route).openConnection(Proxy.NO_PROXY);
            h.setInstanceFollowRedirects(false);h.setConnectTimeout(3000);h.setReadTimeout(5000);h.setRequestMethod("POST");h.setRequestProperty("Authorization","Bearer "+token);h.setRequestProperty("Content-Type","application/json");h.setDoOutput(true);h.setFixedLengthStreamingMode(body.length);
            try{guard.require();try(OutputStream out=h.getOutputStream()){guard.require();out.write(body);}need(h.getResponseCode()==200);guard.require();try(InputStream in=h.getInputStream()){return DebugJourneyAgentBinding.read(in,max);}}finally{h.disconnect();}
        }
    }
    static final class Session {
        private final Context context;private final LegacyTranscriptProductCoordinator.HeldRead held;private final SelectedTranscriptProjection projection;private final Pairing pair;private final Executor worker;
        private final AtomicBoolean live=new AtomicBoolean(true);private final AgentTranscriptHandoff.DurableStore store;private final SelectedTranscriptDispatchFence dispatch=new SelectedTranscriptDispatchFence();private final AgentTranscriptHandoff.Selection selection;
        private boolean inPublication;private volatile boolean justVerified;private Runnable invalidation;private AgentInsightPanel panel;
        private Session(Context c,LegacyTranscriptProductCoordinator.HeldRead h,SelectedTranscriptProjection p,Pairing pair,Executor worker)throws Exception{
            context=c;held=h;projection=p;this.pair=pair;this.worker=worker;selection=new AgentTranscriptHandoff.Selection(p.meeting,p.seal,p.version,p.language,p.text);need(p.installation.equals(LegacyAudioSealPlatform.installation(c)));
            store=new AndroidSelectedTranscriptSqliteStore(c,p.installation,selection,pair.account,stage->{});boolean initialized=false;try{store.initialize();initialized=true;}finally{if(!initialized)store.close();}justVerified=true;
        }
        /** Must open on single worker and only upon explicit current selected UI click. */
        static Session open(Context c,SelectedTranscriptProjection expected,LegacyTranscriptProductCoordinator.Request request,Executor worker)throws Exception{
            need(enabled(c)&&Looper.myLooper()!=Looper.getMainLooper());LegacyTranscriptProductCoordinator.HeldRead h=LegacyTranscriptProductCoordinator.openSelectedRead(c,expected.meeting,expected.sourceKey,expected.segmentIds,request);boolean ok=false;
            try{need(expected.same(h.selected())&&h.current(expected));Pairing pair=Pairing.read(c,expected);Session s=new Session(c,h,expected,pair,worker);ok=true;return s;}finally{if(!ok)h.close();}
        }
        private boolean exact(AgentTranscriptHandoff.Selection s,AgentTranscriptHandoff.Connection connection){return s==selection&&connection==pair.account&&live.get();}
        private boolean current(AgentTranscriptHandoff.Selection s,AgentTranscriptHandoff.Connection connection)throws Exception{
            if(!exact(s,connection)||!pair.same(context))return false;
            if(Looper.myLooper()==Looper.getMainLooper())return inPublication&&justVerified&&live.get();
            boolean checked=held.current(projection)&&live.get()&&projection.installation.equals(LegacyAudioSealPlatform.installation(context))&&pair.same(context);justVerified=checked;return checked;
        }
        private void dispatchCurrent()throws Exception{need(dispatch.active()&&Looper.myLooper()!=Looper.getMainLooper()&&current(selection,pair.account));}
        private AgentTranscriptHandoff.Transport guardedTransport(){AgentTranscriptHandoff.Transport target=pair.transport(context,this::dispatchCurrent);return new AgentTranscriptHandoff.Transport(){
            public byte[] prepare(JSONObject body)throws Exception{need(current(selection,pair.account)&&dispatch.begin());try{dispatchCurrent();byte[] accepted=target.prepare(body);dispatchCurrent();return accepted;}finally{dispatch.finish();}}
            public byte[] result(JSONObject receipt)throws Exception{need(current(selection,pair.account)&&dispatch.begin());try{dispatchCurrent();byte[] accepted=target.result(receipt);dispatchCurrent();return accepted;}finally{dispatch.finish();}}
        };}
        /** Host attaches only while focused on exact meeting/version. Gate pins
         * D2 writer admission, app selection, fixture credential and lifecycle. */
        AgentInsightPanel attach(Activity a,BooleanSupplier foreground){
            AgentTranscriptHandoff.PublicationGate gate=new AgentTranscriptHandoff.PublicationGate(){
                public boolean withCurrent(AgentTranscriptHandoff.Selection s,AgentTranscriptHandoff.Connection c,Runnable publish)throws Exception{
                    if(!exact(s,c)||!foreground.getAsBoolean()||!pair.same(context)||!justVerified)return false;
                    return held.withPinnedPublication(projection,()->{if(!live.get()||!foreground.getAsBoolean())throw new IllegalStateException();inPublication=true;try{publish.run();}finally{inPublication=false;}});
                }
                public AgentTranscriptHandoff.Registration observeInvalidation(Runnable clear){if(!live.get()||invalidation!=null)throw new IllegalStateException();invalidation=clear;return ()->{if(invalidation==clear)invalidation=null;close();};}
            };
            panel=new AgentInsightPanel(a,selection,pair.account,this::current,guardedTransport(),store,worker,foreground,gate);return panel;
        }
        /** Main-thread retirement before selection/lifecycle change. Cancel
         * admission immediately; then close after queued processing completes. */
        void close(){dispatch.revoke();if(live.getAndSet(false)){held.cancel();Runnable clear=invalidation;invalidation=null;if(clear!=null)clear.run();worker.execute(()->{try{store.close();}catch(Exception ignored){}finally{try{held.close();}catch(Exception ignored){/* existing gate retains uncertainty */}}});}}
    }
}
