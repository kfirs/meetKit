package com.inpersonmeetkit.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.os.Build;
import android.view.WindowInsets;
import android.widget.*;
import java.io.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptAdmissionSpike.*;
import static com.inpersonmeetkit.app.V7SyntheticFixture.*;

/** Separate permissionless synthetic fixture journey. No product recorder, D1
 * writer, actual meeting/provider, user file selector, microphone or network. */
public final class SyntheticJourneyActivity extends Activity {
    private static final ExecutorService WORK=Executors.newSingleThreadExecutor();
    private static final AtomicBoolean BUSY=new AtomicBoolean();
    private static final Object MONITOR=new Object();
    private static final LegacyTranscriptAdmissionSpike ADMISSION=new LegacyTranscriptAdmissionSpike();
    private static final Scenario CHOSEN=FixtureJourneySelection.FIXTURE;
    private volatile boolean foreground;private volatile long epoch;
    private final android.os.Handler ui=new android.os.Handler(android.os.Looper.getMainLooper());private final Runnable checkIdle=()->{if(foreground&&!isDestroyed())refresh();};
    private volatile Session active;private boolean packVerified;
    private FixtureJourneySelection displayed;
    private TextView status,transcript,insights;private Button journal,install,transcribe,reopen,cancel,scripted,scriptedCheck,manual,manualCheck;
    private AlertDialog dialog;
    private static final class Session {
        final long epoch; final boolean asr;final AtomicInteger terminal=new AtomicInteger(); // 0=open, 1=claimed publication, 2=canceled
        final AtomicBoolean hide=new AtomicBoolean();
        volatile String phase="GENERAL";
        Session(long epoch,boolean asr){this.epoch=epoch;this.asr=asr;}
        void cancel(){hide.set(true);terminal.compareAndSet(0,2);}
        void claim()throws Exception{need(terminal.compareAndSet(0,1),"fixture_publication_canceled");}
    }
    private boolean valid(Session s){return foreground&&active==s&&epoch==s.epoch&&s.terminal.get()!=2;}
    private interface Job {Outcome run(Session s)throws Exception;}
    private static final class Outcome {final String message;final FixtureJourneySelection selection;final String insight;final boolean modelVerified;
        Outcome(String m,FixtureJourneySelection s,String i,boolean p){message=m;selection=s;insight=i;modelVerified=p;}}
    @Override public void onCreate(Bundle b){super.onCreate(b);LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(20,12,20,12);ScrollView scroll=new ScrollView(this);scroll.addView(root,new ScrollView.LayoutParams(-1,-2));if(Build.VERSION.SDK_INT>=30)scroll.setOnApplyWindowInsetsListener((v,ins)->{android.graphics.Insets i=ins.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());v.setPadding(i.left,i.top,i.right,i.bottom);return ins;});
        TextView header=new TextView(this);header.setTextSize(19);header.setText("SYNTHETIC PRODUCT WORKFLOW — NOT A RECORDING\nKnown generated 16 kHz Hebrew AAC only. Real MeetingStore journal/Finish, fixed synthetic AAC, no microphone, camera, network, or normal-Finish witness.");root.addView(header);
        status=new TextView(this);status.setText("No operation. Explicit install or reopen required.");status.setContentDescription("Synthetic journey status");status.setAccessibilityLiveRegion(TextView.ACCESSIBILITY_LIVE_REGION_POLITE);root.addView(status);
        journal=button(root,"Create and finish synthetic meeting journal",()->begin("Writing synthetic journal…",false,s->{need(valid(s),"fixture_operation_stale");FixtureProductJournal.createAndFinish(this);return new Outcome("SYNTHETIC_JOURNAL_FINISHED_NO_PRODUCT_WITNESS",null,"",false);}));
        install=button(root,"Install verified offline fixture model",()->begin("Verifying model…",false,this::install));
        transcribe=button(root,"Transcribe fixed synthetic AAC",()->begin("Actual Hebrew inference…",true,s->load(s,false)));
        cancel=button(root,"Cancel synthetic transcription",()->{Session s=active;if(s!=null&&s.asr){s.cancel();status.setText("Cancel requested; wait for cleanup. If commit won, explicitly reopen.");refresh();}});
        reopen=button(root,"Reopen exact synthetic transcript",()->begin("Verifying saved result…",false,s->load(s,true)));
        transcript=new TextView(this);transcript.setContentDescription("Actual synthetic model transcript");transcript.setTextIsSelectable(true);root.addView(transcript);
        scripted=button(root,"Share with scripted test fixture",()->confirm(FixtureJourneyTransport.Mode.SCRIPTED));
        scriptedCheck=button(root,"Check scripted fixture result",()->review(FixtureJourneyTransport.Mode.SCRIPTED,false));
        manual=button(root,"Stage synthetic text for manual reviewer",()->confirm(FixtureJourneyTransport.Mode.MANUAL));
        manualCheck=button(root,"Check authenticated manual test return",()->review(FixtureJourneyTransport.Mode.MANUAL,false));
        insights=new TextView(this);insights.setContentDescription("Synthetic returned result");insights.setTextIsSelectable(true);root.addView(insights);setContentView(scroll);refresh();
    }
    private Button button(LinearLayout root,String text,Runnable r){Button b=new Button(this);b.setAllCaps(false);b.setText(text);b.setContentDescription(text);int h=(int)Math.ceil(48*getResources().getDisplayMetrics().density);b.setMinimumHeight(h);b.setOnClickListener(v->r.run());root.addView(b,new LinearLayout.LayoutParams(-1,-2));return b;}
    @Override protected void onResume(){super.onResume();foreground=true;refresh();}
    private void revoke(){foreground=false;epoch++;Session s=active;if(s!=null)s.cancel();displayed=null;if(dialog!=null){dialog.dismiss();dialog=null;}if(transcript!=null){transcript.setText("");insights.setText("");status.setText("Explicit reopen required after leaving this lab.");}refresh();}
    @Override protected void onPause(){revoke();super.onPause();}
    @Override protected void onDestroy(){revoke();super.onDestroy();}
    private void refresh(){if(install==null||isDestroyed())return;boolean idle=foreground&&!BUSY.get()&&!ADMISSION.restartRequired();journal.setEnabled(idle);install.setEnabled(idle);transcribe.setEnabled(idle&&packVerified);reopen.setEnabled(idle);cancel.setEnabled(foreground&&active!=null&&active.asr&&!active.hide.get());boolean ready=idle&&displayed!=null;scripted.setEnabled(ready);scriptedCheck.setEnabled(ready);manual.setEnabled(ready);manualCheck.setEnabled(ready);ui.removeCallbacks(checkIdle);if(foreground&&BUSY.get())ui.postDelayed(checkIdle,250);}
    private File root()throws Exception{return getNoBackupFilesDir().getCanonicalFile();}
    private void begin(String message,boolean asr,Job job){if(!foreground||isDestroyed()||ADMISSION.restartRequired()||!BUSY.compareAndSet(false,true))return;Session s=new Session(epoch,asr);active=s;status.setText(message);insights.setText("");displayed=null;transcript.setText("");refresh();
        WORK.execute(()->{Outcome value;try{value=job.run(s);}catch(Exception|LinkageError unavailable){value=new Outcome(ADMISSION.restartRequired()?"RESTART_REQUIRED — synthetic lab only":"HELD — no new verified lab result ["+s.phase+(unavailable instanceof AndroidFixtureDirectorySync.Held?"/"+((AndroidFixtureDirectorySync.Held)unavailable).stage.name():unavailable instanceof AndroidFixtureExclusiveWrite.Held?"/"+((AndroidFixtureExclusiveWrite.Held)unavailable).stage.name():"")+"]",null,"",false);}Outcome outcome=value;runOnUiThread(()->{BUSY.set(false);if(active!=s)return;active=null;if(!foreground||isDestroyed()||epoch!=s.epoch||s.hide.get()){if(foreground&&!isDestroyed()){displayed=null;transcript.setText("");insights.setText("");status.setText(s.terminal.get()==1?"Publication won before cancellation; explicitly reopen.":"Canceled or left lab; explicitly reopen.");refresh();}return;}
            if(outcome.modelVerified)packVerified=true;status.setText(outcome.message);if(outcome.selection!=null){displayed=outcome.selection;transcript.setText("ACTUAL MODEL TEXT · synthetic only · review required\n"+displayed.wire.text+"\nSynthetic source frames: "+CHOSEN.parts[0].frames+"\nSynthetic fixture provenance: "+displayed.provenance+"\nSynthetic selection seal: "+displayed.wire.seal+"\nSynthetic version: "+displayed.wire.version);}insights.setText(outcome.insight);refresh();});});}
    private Outcome install(Session s)throws Exception{LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(root(),OWNER);JSONObject r=pack.importPack("he",true,name->getAssets().open("models/"+name),tenant->OWNER.equals(tenant)&&valid(s),()->!valid(s));need(valid(s)&&"verified".equals(r.getString("state")),"fixture_pack");return new Outcome("MODEL_PACK_VERIFIED",null,"",true);}
    private Result actual(Session s,boolean readOnly)throws Exception{
        need(valid(s),"fixture_operation_stale");FixtureProductJournal before=FixtureProductJournal.current(this);File root=root();Prepared data=V7SyntheticFixture.prepare(root,CHOSEN,name->getAssets().open(name));
        // V7 fixed compiled synthetic test witness only. It is not supplied by
        // a recorder or production writer, and its result is never shared as a D1 seal.
        VerifiedAudioCompletionSpike.Seal fixed=CHOSEN.syntheticWitness();
        LegacyTranscriptStoreAdapterSpike a=new LegacyTranscriptStoreAdapterSpike(MONITOR,data.inputRoot,data.resultsRoot,p->valid(s)&&p.installation.equals(OWNER)&&p.meeting.equals(CHOSEN.meeting)?fixed:null,p->valid(s));
        JobToken job=null;boolean entered=false;
        try{boolean model=readOnly?"verified".equals(LocalHebrewModelPack.Pack.pinned(root,OWNER).verifyInstalled(t->OWNER.equals(t)&&valid(s),()->!valid(s)).getString("state")):packVerified;
            Permit p=a.select(OWNER,CHOSEN.meeting,true,valid(s),model);TrustedAuthority auth=a.authority(p);Selection exact=a.selection(p);Source source=a.source(p,exact);LegacyTranscriptSidecarSpike side=a.sidecar(p);
            if(readOnly){Result result=LegacyTranscriptWorkerSpike.reopen(exact,p,auth,source,side);need(before.same(FixtureProductJournal.current(this)),"fixture_journal_changed");return result;}
            need(data.absent(),"existing_fixture_result_explicit_reopen_required");
            job=ADMISSION.begin(exact,p,auth,true);LegacyAndroidAacDecoderSpike decoder=new LegacyAndroidAacDecoderSpike();LegacyPinnedRuntimeSpike nativeRuntime=new LegacyPinnedRuntimeSpike(LocalHebrewModelPack.Pack.pinned(root,OWNER));
            entered=true;Result result=LegacyTranscriptWorkerSpike.run(job,p,ADMISSION,auth,source,decoder,nativeRuntime,side,()->{need(valid(s)&&before.same(FixtureProductJournal.current(this)),"fixture_publication_stale");s.claim();});need(before.same(FixtureProductJournal.current(this)),"fixture_journal_changed");return result;
        }finally{if(job!=null&&!entered){ADMISSION.cancel(job);ADMISSION.retireUnstarted(job);}a.invalidate();}
    }
    private Outcome load(Session s,boolean readOnly)throws Exception{Result r=actual(s,readOnly);if(r==null)return new Outcome("NO_READY_SYNTHETIC_TRANSCRIPT",null,"",false);if(r.ordered.size()==1&&r.ordered.get(0).text.trim().isEmpty())return new Outcome("ACTUAL MODEL RETURNED NO SPEECH — no handoff",null,"",false);FixtureJourneySelection selected=new FixtureJourneySelection(r,FixtureProductJournal.current(this));return new Outcome(readOnly?"SYNTHETIC_TRANSCRIPT_REOPENED":"SYNTHETIC_TRANSCRIPT_READY",selected,"",true);}
    private void confirm(FixtureJourneyTransport.Mode mode){if(!foreground||BUSY.get()||displayed==null)return;FixtureJourneySelection e=displayed;long observed=epoch;String recipient=mode==FixtureJourneyTransport.Mode.SCRIPTED?"Scripted local fixture (not an AI or connected agent)":"Manual synthetic reviewer (authenticated test-file return only; not a connected agent)";
        dialog=new AlertDialog.Builder(this).setTitle("Share synthetic transcript only?").setMessage(recipient+"\n\nOnly this recognized fixed synthetic AAC text, no audio/photos/notes: \n"+e.wire.text).setNegativeButton("Cancel",null).setPositiveButton("Share synthetic text",(d,w)->{if(foreground&&epoch==observed&&displayed==e)review(mode,true);}).create();dialog.show();}
    private void review(FixtureJourneyTransport.Mode mode,boolean share){if(displayed==null||BUSY.get())return;FixtureJourneySelection expected=displayed;
        begin(share?"Binding explicit selected synthetic request…":"Checking selected synthetic result…",false,s->{s.phase="SELECTION_RECHECK";FixtureJourneySelection current=new FixtureJourneySelection(actual(s,true),FixtureProductJournal.current(this));need(expected.same(current),"fixture_selection_changed");
            s.phase="TRANSPORT_SETUP";FixtureJourneyTransport route=new FixtureJourneyTransport(current,mode,root(),AndroidFixtureDirectorySync::sync,AndroidFixtureExclusiveWrite::write);AgentTranscriptHandoff.Selection selection=current.wire;AgentTranscriptHandoff.Connection c=route.connection;
            AgentTranscriptHandoff.Authority authority=(selected,verified)->valid(s)&&selected==selection&&verified==c&&current.same(new FixtureJourneySelection(actual(s,true),FixtureProductJournal.current(this)));
            s.phase="STORE_INIT";try(AgentTranscriptHandoff.DurableStore store=new AndroidFixtureSqliteStore(root(),stage->s.phase=stage.name())){store.initialize();s.phase="RECEIPT_READ";JSONObject receipt=store.readReceipt(selection,c,authority);
            if(share){s.phase="PENDING_CHECK";need(receipt==null&&!store.pending(selection,c,authority),"fixture_already_prepared");s.phase="DURABLE_REQUEST";receipt=AgentTranscriptHandoff.send(selection,c,AgentTranscriptHandoff.Consent.explicit(selection,c,true),authority,route,store);return new Outcome(mode==FixtureJourneyTransport.Mode.SCRIPTED?"SCRIPTED_FIXTURE_REQUEST_ACCEPTED — no AI":"MANUAL_SYNTHETIC_REQUEST_STAGED — no external delivery",current,"",false);}
            if(receipt==null)return new Outcome(store.pending(selection,c,authority)?"FIXTURE_REQUEST_HELD":"NO_FIXTURE_REQUEST",current,"",false);
            s.phase="RESULT_READ";JSONObject value=store.read(selection,c,receipt,authority);boolean cold=value!=null;if(value==null){s.phase="DURABLE_RESULT";value=AgentTranscriptHandoff.pull(selection,c,receipt,authority,route,store);}if(value==null)return new Outcome("MANUAL_SYNTHETIC_RETURN_PENDING",current,"",false);
            need(authority.current(selection,c),"fixture_selection_changed");StringBuilder lines=new StringBuilder(mode==FixtureJourneyTransport.Mode.SCRIPTED?"SCRIPTED FIXTURE — NOT AN AI SUMMARY\n":"MANUAL SYNTHETIC REVIEW — AUTHENTICATED TEST FILE ONLY\n").append(value.getString("summary"));JSONArray entries=value.getJSONArray("entries");for(int i=0;i<entries.length();i++){JSONObject row=entries.getJSONObject(i);lines.append("\n\n").append(row.getString("kind")).append(": ").append(row.getString("text"));}
            return new Outcome(cold?"FIXTURE_RESULT_COLD_READ_VERIFIED":"FIXTURE_RESULT_STORED_VERIFIED",current,lines.toString(),false);}
        });}
}
