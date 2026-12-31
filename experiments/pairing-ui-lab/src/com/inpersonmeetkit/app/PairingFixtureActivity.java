package com.inpersonmeetkit.app;

import android.app.Activity;
import android.os.Bundle;
import android.widget.*;
import java.util.concurrent.*;

/** Explicit permissionless test-overlay entrypoint. Never in the product manifest. */
public final class PairingFixtureActivity extends Activity {
    // One process-wide bounded local worker: a rotated Activity cannot reopen
    // fixture state until its old Activity's queued/in-flight operation drains.
    private static final Executor WORKER=new ThreadPoolExecutor(1,1,0L,TimeUnit.MILLISECONDS,
        new ArrayBlockingQueue<Runnable>(4),new ThreadPoolExecutor.AbortPolicy());
    private final FixtureActorGate actorGate=new FixtureActorGate();
    private PairingFixtureBinding fixture;private PairingSettingsPanel panel;private boolean resumed,dead;
    private LinearLayout body;private Button accept,result;private TextView actorStatus;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        ScrollView scroll=new ScrollView(this);body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);
        int pad=(int)(16*getResources().getDisplayMetrics().density);body.setPadding(pad,pad,pad,pad);scroll.addView(body);setContentView(scroll);
        if(android.os.Build.VERSION.SDK_INT>=35){scroll.setOnApplyWindowInsetsListener((v,insets)->{android.graphics.Insets x=insets.getInsets(android.view.WindowInsets.Type.systemBars()|android.view.WindowInsets.Type.displayCutout());v.setPadding(x.left,x.top,x.right,x.bottom);return insets;});scroll.requestApplyInsets();}
        TextView title=new TextView(this);title.setText("Synthetic pairing UI lab — no live agent or meeting");title.setTextSize(20);body.addView(title);
        actorStatus=new TextView(this);actorStatus.setText("Checking isolated fixture identity…");body.addView(actorStatus);
        // All package metadata and private directory admission/init off UI.
        // Only immutable fixture reference is returned; no actor or enrollment action.
        final android.content.Context app=getApplicationContext();
        try{WORKER.execute(()->{
            PairingFixtureBinding candidate;
            try{PairingFixtureDb.admit(app);candidate=new PairingFixtureBinding(new PairingFixtureDb(app));}
            catch(Exception denied){candidate=null;}
            final PairingFixtureBinding value=candidate;
            runOnUiThread(()->{
                if(dead||isDestroyed())return;
                fixture=value;
                if(fixture==null){actorStatus.setText("Fixture identity unavailable. Reopen lab to check again.");return;}
                if(resumed)installPanel();
            });
        });}catch(RejectedExecutionException held){actorStatus.setText("Fixture worker busy. Reopen lab to check again.");}
    }
    private void installPanel(){
        if(dead||!resumed||fixture==null||panel!=null)return;
        panel=new PairingSettingsPanel(this,fixture,WORKER,this::refreshActorButtons);body.addView(panel,1);
        actorStatus.setText("Scripted fixture actor: explicit separate actions only.");
        accept=new Button(this);accept.setText("Fixture actor: accept connection");body.addView(accept);accept.setOnClickListener(v->actor(true));
        result=new Button(this);result.setText("Fixture actor: return scripted result");body.addView(result);result.setOnClickListener(v->actor(false));
        for(Button b:new Button[]{accept,result}){b.setSaveEnabled(false);b.setAllCaps(false);b.setMinHeight((int)(48*getResources().getDisplayMetrics().density+.5f));}
        panel.attach();refreshActorButtons();
    }
    private void refreshActorButtons(){
        if(accept==null||result==null||dead)return;
        boolean allowed=actorGate.ready()&&fixture!=null&&fixture.current();
        accept.setEnabled(allowed);result.setEnabled(allowed);
    }
    @Override public void onResume(){super.onResume();resumed=true;actorGate.resume();if(panel!=null)panel.attach();else if(fixture!=null)installPanel();refreshActorButtons();}
    @Override public void onPause(){resumed=false;actorGate.pause();refreshActorButtons();if(panel!=null)panel.detach();super.onPause();}
    @Override protected void onDestroy(){dead=true;actorGate.destroy();if(panel!=null)panel.detach();super.onDestroy();}
    private void actor(boolean accepting){
        if(dead||fixture==null||!fixture.current())return;
        FixtureActorGate.Ticket ticket=actorGate.begin();if(ticket==null)return;
        final PairingFixtureBinding target=fixture;refreshActorButtons();
        try{WORKER.execute(()->{boolean ok=false;try{
            if(!actorGate.current(ticket)||!target.current())throw new java.io.IOException();
            java.util.function.BooleanSupplier admitted=()->actorGate.current(ticket)&&target.current();
            if(accepting)target.acceptAsFixtureAgent(admitted);else target.returnScriptedResult(admitted);ok=true;
        }catch(Exception failed){}
        boolean admitted=ok;runOnUiThread(()->completeActor(ticket,accepting,admitted));
        });}catch(RejectedExecutionException unavailable){completeActor(ticket,accepting,false);}
    }
    private void completeActor(FixtureActorGate.Ticket ticket,boolean accepting,boolean admitted){
        FixtureActorGate.Completion completion=actorGate.complete(ticket); // drain even if stale
        if(completion==FixtureActorGate.Completion.UNKNOWN||dead||isDestroyed())return;
        if(completion==FixtureActorGate.Completion.CURRENT)
            actorStatus.setText(admitted?(accepting?"Scripted fixture actor accepted; Check connection next.":"Scripted fixture actor returned result; Check selected review result next."):"Scripted fixture actor action held.");
        else actorStatus.setText("Prior actor action settled while away. Check current connection or result; no action retried.");
        refreshActorButtons();
    }
}
