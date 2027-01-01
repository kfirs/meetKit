package com.inpersonmeetkit.app;

import android.app.Activity;
import android.os.Looper;
import android.view.View;
import android.widget.*;
import java.util.concurrent.Executor;

/** Selected-meeting native panel. No default binding and no
 * transport logic; the actual #46 controller owns every visible action. */
final class MeetingAgentSelectedReviewPanel extends LinearLayout {
    private final Activity owner;private final Runnable onRetired;
    private final Executor serial;
    private final MeetingAgentSelectedSession lab;
    private final TextView status,destination,preview,result;
    private final Button offer,cancel,confirm,check,withdraw;
    private AgentTranscriptHandoff.Registration registration;
    private boolean retired,attached;
    MeetingAgentSelectedReviewPanel(Activity owner,Executor serial,MeetingAgentSelectedSession prepared,Runnable onRetired){
        super(owner);this.owner=owner;this.serial=java.util.Objects.requireNonNull(serial);this.lab=prepared;this.onRetired=java.util.Objects.requireNonNull(onRetired);
        setOrientation(VERTICAL);
        status=text();destination=text();preview=text();result=text();
        offer=button("Preview selected transcript");cancel=button("Cancel preview");
        confirm=button("Share exact transcript with recipient");check=button("Check returned insights");
        withdraw=button("Close agent review");
        offer.setOnClickListener(v->{if(live()){lab.controller.preview();render();}});
        cancel.setOnClickListener(v->{if(live()){lab.controller.cancelPreview();render();}});
        confirm.setOnClickListener(v->{if(live())perform(lab.controller.confirm(true));});
        check.setOnClickListener(v->{if(live())perform(lab.controller.check());});
        withdraw.setOnClickListener(v->retire());
        render();
    }
    private TextView text(){TextView t=new TextView(owner);t.setTextColor(0xfff8f1ea);t.setSaveEnabled(false);t.setTextIsSelectable(false);addView(t);return t;}
    private Button button(String label){Button b=new Button(owner);b.setAllCaps(false);b.setText(label);b.setSaveEnabled(false);int h=Math.round(48*getResources().getDisplayMetrics().density);b.setMinHeight(h);b.setMinimumHeight(h);addView(b);return b;}
    private boolean live(){return attached&&!retired&&lab!=null&&!owner.isFinishing()&&!owner.isDestroyed()&&getWindowVisibility()==View.VISIBLE;}
    private static void visible(Button b,boolean yes){b.setEnabled(yes);b.setVisibility(yes?VISIBLE:GONE);}
    private String statusFor(MeetingAgentReviewController.Phase phase){
        switch(phase){
            case READY:return "Ready to preview selected transcript only.";
            case PREVIEW:return "Review exact recipient and transcript. Nothing sent yet.";
            case SENDING:return "Submitting selected transcript…";
            case PENDING:return "Request accepted. Check for returned insights.";
            case RESULT:return "Agent-returned insights · review required";
            case CHECKING:return "Checking exact requested insights…";
            case UNKNOWN:return "Request outcome unknown. Do not resend automatically.";
            case LOADING:return "Checking saved agent review…";
            default:return "Verified agent review unavailable; no sharing granted.";
        }
    }
    private void render(){
        status.setText("Verified agent review unavailable. Closing this view does not revoke a prior request.");
        destination.setText("");preview.setText("");result.setText("");
        visible(offer,false);visible(confirm,false);visible(cancel,false);visible(check,false);visible(withdraw,false);
        if(!live())return;
        MeetingAgentReviewController.View state=lab.controller.view();
        if(state.phase==MeetingAgentReviewController.Phase.RETIRED){retire();return;}
        status.setText(statusFor(state.phase));
        destination.setText(state.destination.isEmpty()?"":state.destination+" · "+state.verifiedPrincipal);
        preview.setText(state.canConfirm()?"Only this transcript section will be shared. No original audio, photos or notes. Results are review only.\n\n"+state.preview:"");result.setText(state.result);
        visible(offer,state.canPreview());visible(confirm,state.canConfirm());visible(cancel,state.canConfirm());
        visible(check,state.canCheck());visible(withdraw,true);
    }
    private void perform(MeetingAgentReviewController.Ticket t){
        if(t==null){render();return;}
        render();
        if(!live())return;
        try{serial.execute(()->{
            MeetingAgentReviewController.Completion done=lab.controller.execute(t);
            owner.runOnUiThread(()->{if(!live())return;lab.controller.complete(done);render();});
        });}catch(RuntimeException rejected){retire();}
    }
    @Override protected void onAttachedToWindow(){
        super.onAttachedToWindow();if(retired||lab==null)return;attached=true;
        try{
            // The authority retires synchronously even if a UI clear must be posted.
            AgentTranscriptHandoff.Registration r=lab.session.gate.observeInvalidation(()->{
                try{lab.session.retire();}finally{owner.runOnUiThread(this::retire);}
            });
            if(r==null)throw new IllegalStateException();
            if(retired){r.close();return;}registration=r;
            if(!live()){retire();return;}perform(lab.controller.load());
        }catch(Exception held){retire();}
    }
    @Override protected void onDetachedFromWindow(){retire();super.onDetachedFromWindow();}
    @Override protected void onWindowVisibilityChanged(int v){super.onWindowVisibilityChanged(v);if(attached&&v!=View.VISIBLE)retire();}
    /** Main-thread retirement; caller also invokes on pause/selection change. */
    void retire(){
        if(Looper.myLooper()!=Looper.getMainLooper()){
            try{if(lab!=null)lab.session.retire();}finally{owner.runOnUiThread(this::retire);}return;
        }
        if(retired)return;retired=true;attached=false;
        try{if(lab!=null)lab.retire();}finally{
            try{render();}finally{try{if(registration!=null){registration.close();registration=null;}}finally{onRetired.run();}}
        }
    }
}
