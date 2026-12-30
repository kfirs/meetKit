package com.inpersonmeetkit.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.*;
import android.view.View;
import android.widget.*;
import org.json.*;
import static com.inpersonmeetkit.app.CaptureLabSession.*;

/** User-driven synthetic-only qualification UI; no automatic capture on launch. */
public final class CaptureLabActivity extends Activity {
    private Handler ui;private TextView status,detail,inspection,diagnostic,lastReceipt,provisioning;private Button grant,start,pause,resume,finish,inspect,reconcile,preflight;
    private CheckBox consent;private volatile Gesture gesture;private volatile boolean visible;
    private final Runnable refresh=new Runnable(){public void run(){if(visible){render();ui.postDelayed(this,250);}}};
    @Override public void onCreate(Bundle state){
        super.onCreate(state);ui=new Handler(getMainLooper());int pad=dp(18);
        ScrollView scroller=new ScrollView(this);LinearLayout col=new LinearLayout(this);col.setOrientation(LinearLayout.VERTICAL);col.setPadding(pad,pad,pad,pad);scroller.addView(col);setContentView(scroller);
        TextView title=text("Capture Diagnostic · audio only",26);col.addView(title);col.addView(text("Independent test app. No network, no agent, no photos. Use only silence or your own consented synthetic phrases, never a real meeting.",16));
        status=text("NOT RECORDING",25);detail=text("",16);col.addView(status);col.addView(detail);
        diagnostic=text("Diagnostic observations for this synthetic test appear below. No audio, paths, IDs or detailed exceptions.",15);
        preflight=button(col,"1. Run storage self-test (no microphone)",v->runPreflight());provisioning=text("Storage self-test required before capture.",16);col.addView(provisioning);
        consent=new CheckBox(this);consent.setText("I explicitly agree to this local synthetic test. Everyone present consents.");consent.setMinHeight(dp(56));col.addView(consent);consent.setOnCheckedChangeListener((b,checked)->render());
        grant=button(col,"Grant microphone & notification permissions",v->askPermissions());
        start=button(col,"Start recording",v->launch(false));pause=button(col,"Pause / release microphone",v->control(CaptureLabService.PAUSE));
        resume=button(col,"Resume with fresh consent",v->launch(true));finish=button(col,"Finish / release microphone",v->control(CaptureLabService.FINISH));
        col.addView(text("Safe diagnostic details",20));col.addView(diagnostic);
        button(col,"Read last stopped diagnostic",v->readReceipt());lastReceipt=text("Previous stopped diagnostic not loaded.",15);col.addView(lastReceipt);
        col.addView(text("Recovery (no microphone)",20));
        inspect=button(col,"Inspect retained owner / journal",v->inspect(false));
        reconcile=button(col,"Mark cold interrupted capture for review",v->inspect(true));
        inspection=text("No inspection yet. Retained media stays in this test app’s private storage. Reconciliation does not publish or delete files.",16);col.addView(inspection);
        render();
    }
    private int dp(int n){return (int)(getResources().getDisplayMetrics().density*n+.5f);}
    private TextView text(String s,int sp){TextView t=new TextView(this);t.setText(s);t.setTextSize(sp);t.setPadding(0,dp(7),0,dp(7));t.setTextColor(0xff152831);return t;}
    private Button button(LinearLayout col,String label,View.OnClickListener action){Button b=new Button(this);b.setText(label);b.setAllCaps(false);b.setMinimumHeight(dp(56));b.setOnClickListener(action);col.addView(b,new LinearLayout.LayoutParams(-1,-2));return b;}
    private void askPermissions(){
        java.util.ArrayList<String> ask=new java.util.ArrayList<>();
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED)ask.add(Manifest.permission.RECORD_AUDIO);
        if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)ask.add(Manifest.permission.POST_NOTIFICATIONS);
        if(!ask.isEmpty())requestPermissions(ask.toArray(new String[0]),9);
        else if(!permissions(this))detail.setText("Enable notifications for Capture Lab in Android settings before recording.");
        // No start action in a permission callback.
    }
    @Override public void onRequestPermissionsResult(int request,String[] names,int[] result){super.onRequestPermissionsResult(request,names,result);render();}
    @Override public void onResume(){super.onResume();visible=true;ui.removeCallbacks(refresh);refresh.run();}
    @Override public void onPause(){visible=false;Gesture g=gesture;if(g!=null)g.cancel();ui.removeCallbacks(refresh);super.onPause();}
    private void launch(boolean continuing){
        if(!visible||inspectionBusy||!consent.isChecked()||!permissions(this)||!provisioningPassed)return;
        Gesture g=new Gesture();Run r;
        if(continuing){
            r=current;if(r==null||r.terminal||r.stopping||!"PAUSED".equals(r.state))return;
            r.gesture=g;
        }else{
            r=newRun(g);if(r==null){detail.setText("Previous session still running or physical release not confirmed.");return;}
        }
        gesture=g;consent.setChecked(false);
        Intent i=new Intent(this,CaptureLabService.class).setAction(continuing?CaptureLabService.RESUME:CaptureLabService.START).putExtra("token",r.token);
        try{if(continuing)startService(i);else startForegroundService(i);}
        catch(RuntimeException e){g.cancel();if(!continuing){r.terminal=true;r.state="NOT STARTED";r.detail="Android rejected the foreground service start.";}else r.detail="Android rejected resume; microphone remains paused.";}
        render();
    }
    private void control(String action){
        Run r=current;if(!visible||r==null||r.terminal)return;
        r.cancelGesture();
        // A stop while service dispatch is pending invalidates the start
        // gesture before Android can open any device.
        try{startService(new Intent(this,CaptureLabService.class).setAction(action).putExtra("token",r.token));}
        catch(RuntimeException e){r.detail="Unable to deliver stop; use persistent Android notification or stop the app.";}
        render();
    }
    private void render(){
        Run r=current;boolean inFlight=r!=null&&(!r.terminal||r.serviceStarted);
        String phase=r==null?"NOT RECORDING":r.state;
        status.setText(phase);detail.setText(r==null?idleMessage:r.detail+"\n"+r.diagnostics.brief());
        if(r!=null)diagnostic.setText(r.diagnostics.display()+(r.terminal?(r.diagnosticSaved?"\nLast stopped diagnostic saved locally.":"\nLast stopped diagnostic not confirmed saved."):""));
        grant.setEnabled(!inFlight);start.setEnabled(provisioningPassed&&consent.isChecked()&&!inFlight&&!inspectionBusy&&permissions(this));preflight.setEnabled(!inFlight&&!inspectionBusy);resume.setEnabled(consent.isChecked()&&r!=null&&!r.terminal&&!r.stopping&&"PAUSED".equals(phase)&&permissions(this));
        pause.setEnabled(r!=null&&!r.terminal&&!"PAUSED".equals(phase));finish.setEnabled(r!=null&&!r.terminal);
        inspect.setEnabled(!inFlight&&!inspectionBusy);reconcile.setEnabled(!inFlight&&!inspectionBusy);
    }
    private void runPreflight(){
        if(!visible||!beginInspection())return;
        provisioningPassed=false;provisioning.setText("Testing local storage…");render();
        new Thread(()->{
            String result=CaptureLabProvisioningSelfTest.run(this);
            endInspection();ui.post(()->{provisioning.setText(result);render();});
        },"capture-lab-no-mic-preflight").start();
    }
    private void readReceipt(){
        if(!visible)return;
        new Thread(()->{String result=CaptureLabDiagnosticReceipt.read(this);ui.post(()->lastReceipt.setText(result));},"capture-lab-read-diagnostic").start();
    }
    private void inspect(boolean mark){
        if(!visible||!beginInspection())return;
        inspection.setText(mark?"Reconciling stopped local owner…":"Inspecting local owner…");render();
        new Thread(()->{
            String report;
            try{
                if(!CaptureOwnership.provisionedOrRequired(this))report="No owner or canonical store has been provisioned.";
                else {
                    CaptureOwnership.Owner owner=CaptureOwnership.current(this);
                    if(owner.mode==CaptureOwnership.Mode.NONE)report="No unsealed owner. This alone does not establish a successful seal. Read the last stopped diagnostic for its separate observed journal state.";
                    else if(owner.mode!=CaptureOwnership.Mode.CANONICAL)report="Unexpected owner mode; held for manual review.";
                    else {
                        CanonicalMeetingStore s=store(this);
                        if(mark){
                            // Reconciliation never constructs or opens a hardware object.
                            CanonicalCaptureLifecycle.Recorder stopped=new CanonicalCaptureLifecycle.Recorder(){
                                public void start(java.io.File f){throw new AssertionError("recovery_cannot_record");}
                                public boolean stopAndRelease(){return false;}
                                public void emergencyRelease(){}
                                public boolean microphoneActive(){return false;}
                            };
                            CanonicalCaptureLifecycle lane=new CanonicalCaptureLifecycle(s,CLOCK,stopped,t->{throw new AssertionError("camera_disabled");},(f,k)->{throw new AssertionError("no_validation_in_recovery");},Thread.currentThread());
                            try{lane.reconcileCold(owner.meeting);}finally{
                                if(!"SEALED".equals(s.readView(owner.meeting).getString("status")))lane.detachStoppedForRecovery(owner.meeting);
                            }
                        }
                        JSONObject v=s.readView(owner.meeting);report="Retained local owner · "+v.getString("status")+"\n"+CaptureLabService.summary(v)+"\nRaw remains private; no automatic resume, discard or seal.";
                    }
                }
            }catch(Exception e){report="Local owner/journal requires review. No raw files removed; no recording opened.";}
            final String value=report;endInspection();ui.post(()->{inspection.setText(value);render();});
        },"capture-lab-inspect").start();
    }
}
