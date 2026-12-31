package com.inpersonmeetkit.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.widget.*;
import android.view.View;
import java.util.concurrent.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Settings-only explicit setup presentation. Normal MainActivity supplies
 * null factory: no setup, database, model checks, download or permission. */
final class ProductHebrewSetupPanel extends LinearLayout {
    interface Factory {
        /** UI-only trusted fresh consent capture; no I/O. A future qualified
         * binding must tie this launch to exact local action/owner/epoch. */
        Launch authorizeLocalTap()throws Exception;
        default boolean disconnectAvailable(){return false;}
        default void disconnectConfirmed()throws Exception{}
    }
    interface Launch {
        Gesture gesture();
        AndroidProductHebrewSetupHost openOnWorker()throws Exception;
        default AndroidProductHebrewSetupHost openOnWorker(SealedAacPcm.Cancellation stop)throws Exception{return openOnWorker();}
        default void completed(ProductHebrewSetup.Result result)throws Exception{}
        default boolean resultCurrent(){return true;}
    }
    private static final ExecutorService WORK=new ThreadPoolExecutor(0,1,30,TimeUnit.SECONDS,new SynchronousQueue<>(),r->{Thread t=new Thread(r,"offline-hebrew-setup");t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy());
    private final Activity owner;
    private final Factory factory;
    private final TextView status;
    private final Button enable,cancel,disconnect;
    private boolean attached;
    private AlertDialog dialog;
    private ProductHebrewSetup.Attempt operation;
    ProductHebrewSetupPanel(Activity owner,Factory factory){
        super(owner);this.owner=owner;this.factory=factory;setOrientation(VERTICAL);
        TextView title=label("Offline Hebrew transcription");title.setTextSize(18);
        label("Hebrew only · about 69 MiB private model copy · no upload or download.");
        status=label("");enable=button("Verify offline Hebrew setup");cancel=button("Cancel setup");disconnect=button("Disable offline Hebrew");disconnect.setOnClickListener(v->confirmDisconnect());
        enable.setOnClickListener(v->confirm());cancel.setOnClickListener(v->cancel());
        renderIdle();
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private TextView label(String text){TextView v=new TextView(owner);v.setText(text);v.setTextSize(14);v.setTextColor(0xffd7cedf);v.setPadding(0,dp(4),0,dp(4));v.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);addView(v,new LayoutParams(-1,-2));return v;}
    private Button button(String title){Button b=new Button(owner);b.setText(title);b.setAllCaps(false);b.setTextSize(14);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));b.setSaveEnabled(false);addView(b,new LayoutParams(-1,-2));return b;}
    private void renderIdle(){
        status.setText(factory==null?"Unavailable in this build. Ordinary recording settings are unchanged.":"Explicit setup only. Runtime availability is checked separately.");
        enable.setEnabled(attached&&factory!=null&&operation==null);cancel.setVisibility(GONE);disconnect.setVisibility(factory!=null&&factory.disconnectAvailable()?VISIBLE:GONE);disconnect.setEnabled(attached&&operation==null);
    }
    void attach(){attached=true;if(operation==null)renderIdle();}
    void detach(){attached=false;if(dialog!=null){dialog.dismiss();dialog=null;}if(operation!=null)operation.cancel();enable.setEnabled(false);cancel.setEnabled(false);}
    private void confirmDisconnect(){
        if(!attached||factory==null||operation!=null||!factory.disconnectAvailable())return;
        dialog=new AlertDialog.Builder(owner).setTitle("Disable offline Hebrew?")
            .setMessage("Retire this device's local processing permission. Existing recordings stay intact. Any unfinished setup or transcription is held.")
            .setNegativeButton("Cancel",null).setPositiveButton("Disable",(d,w)->{
                dialog=null;if(!attached)return;try{factory.disconnectConfirmed();status.setText("Local processing retired. Durable retirement may need verification.");enable.setEnabled(false);disconnect.setEnabled(false);}
                catch(Exception unavailable){status.setText("Retirement outcome uncertain. Local processing remains held.");}
            }).create();dialog.show();
    }
    private void confirm(){
        if(!attached||factory==null||operation!=null||owner.isFinishing()||owner.isDestroyed())return;
        dialog=new AlertDialog.Builder(owner).setTitle("Verify offline Hebrew setup")
            .setMessage("Verify the installed app, Hebrew model and license files, then store a private setup receipt. First setup creates a local device owner identity, not an online account. No existing meetings are changed. This does not start recording, transcribe, or share anything.")
            .setNegativeButton("Cancel",null).setPositiveButton("Verify and save",(d,w)->{dialog=null;begin();}).create();
        dialog.show();
    }
    private void begin(){
        if(!attached||factory==null||operation!=null)return;
        final Launch launch;try{launch=factory.authorizeLocalTap();if(launch==null||launch.gesture()==null)throw new IllegalStateException();}
        catch(Exception unavailable){status.setText("Setup unavailable. Nothing enabled.");return;}
        ProductHebrewSetup.Attempt attempt=new ProductHebrewSetup.Attempt();operation=attempt;enable.setEnabled(false);cancel.setVisibility(VISIBLE);cancel.setEnabled(true);status.setText("Verifying installed files. Please wait.");
        try{WORK.execute(()->{
            ProductHebrewSetup.Result r=ProductHebrewSetup.Result.HELD;
            if(!attempt.canceled())try(AndroidProductHebrewSetupHost h=launch.openOnWorker(attempt)){
                r=ProductHebrewSetup.run(h,launch.gesture(),attempt);
            }catch(Exception|LinkageError unavailable){/* no automatic retry */}
            else r=ProductHebrewSetup.Result.CANCELED;
            try{launch.completed(r);}catch(Exception|LinkageError held){r=ProductHebrewSetup.Result.HELD;}
            ProductHebrewSetup.Result result=r;
            owner.runOnUiThread(()->finish(attempt,result==ProductHebrewSetup.Result.VERIFIED_SETUP_RECEIPT&&!launch.resultCurrent()?ProductHebrewSetup.Result.HELD:result));
        });}catch(RejectedExecutionException busy){finish(attempt,ProductHebrewSetup.Result.HELD);}
    }
    private void cancel(){
        if(operation==null)return;status.setText(operation.cancel()?"Cancellation requested. No automatic retry.":"Saving the setup receipt. Cancellation is no longer available.");cancel.setEnabled(false);
    }
    private void finish(ProductHebrewSetup.Attempt attempt,ProductHebrewSetup.Result result){
        if(operation!=attempt)return;operation=null;cancel.setVisibility(GONE);
        if(!attached||owner.isDestroyed()||owner.isFinishing())return;
        enable.setEnabled(factory!=null);disconnect.setVisibility(factory!=null&&factory.disconnectAvailable()?VISIBLE:GONE);disconnect.setEnabled(factory!=null&&factory.disconnectAvailable());
        status.setText(result==ProductHebrewSetup.Result.VERIFIED_SETUP_RECEIPT?"Setup receipt saved. Local transcription requires separate runtime availability.":result==ProductHebrewSetup.Result.CANCELED?"Setup canceled. Recording unchanged.":"Setup unavailable or receipt outcome uncertain. No automatic retry.");
    }
}
