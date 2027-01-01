package com.inpersonmeetkit.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.view.View;
import android.widget.*;
import java.util.EnumMap;
import java.util.concurrent.Executor;

/** Same Settings/selected review presentation for normal disabled app and
 * isolated synthetic fixture. No route or recipient is constructed here. */
final class PairingSettingsPanel extends LinearLayout {
    private final Activity owner;private final TextView recipient,status,reviewStatus,result;
    private final Button send,pull;private final EnumMap<PairingSettingsController.Action,Button> actions=new EnumMap<>(PairingSettingsController.Action.class);
    private final PairingPanelSession session;private final Runnable onPresentationChanged;private AlertDialog dialog;
    PairingSettingsPanel(Activity owner,PairingPanelSession.Binding binding,Executor worker){this(owner,binding,worker,()->{});}
    PairingSettingsPanel(Activity owner,PairingPanelSession.Binding binding,Executor worker,Runnable onPresentationChanged){
        this(owner,binding,worker,onPresentationChanged,true);}
    PairingSettingsPanel(Activity owner,PairingPanelSession.Binding binding,Executor worker,Runnable onPresentationChanged,boolean selectedReviewEnabled){
        super(owner);this.owner=owner;this.onPresentationChanged=java.util.Objects.requireNonNull(onPresentationChanged);setOrientation(VERTICAL);setPadding(dp(4),dp(4),dp(4),dp(8));
        recipient=label("");status=label(PairingPanelSession.UNAVAILABLE);status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        act(PairingSettingsController.Action.BEGIN,"Create connection");act(PairingSettingsController.Action.CHECK,"Check connection");
        act(PairingSettingsController.Action.RETRY_BEGIN,"Retry connection request");act(PairingSettingsController.Action.CONFIRM,"Confirm selected agent");
        act(PairingSettingsController.Action.DISCONNECT,"Cancel or disconnect");
        reviewStatus=label("");send=button("Review selected transcript for sharing");pull=button("Check selected review result");result=label("");
        session=new PairingPanelSession(binding,worker,owner::runOnUiThread,this::render,selectedReviewEnabled);
        send.setOnClickListener(v->showConsent());pull.setOnClickListener(v->session.pull());
        for(java.util.Map.Entry<PairingSettingsController.Action,Button> row:actions.entrySet())row.getValue().setOnClickListener(v->session.act(row.getKey()));
        hideActions();
    }
    private int dp(int n){return (int)(getResources().getDisplayMetrics().density*n+.5f);}
    private TextView label(String s){TextView v=new TextView(owner);v.setText(s);v.setTextSize(14);v.setTextColor(0xffd7cedf);v.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);v.setPadding(0,dp(4),0,dp(4));addView(v,new LayoutParams(-1,-2));return v;}
    private Button button(String s){Button b=new Button(owner);b.setText(s);b.setAllCaps(false);b.setTextSize(14);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));b.setSaveEnabled(false);b.setVisibility(GONE);addView(b,new LayoutParams(-1,-2));return b;}
    private void act(PairingSettingsController.Action a,String title){actions.put(a,button(title));}
    private void hideActions(){for(Button b:actions.values()){b.setEnabled(false);b.setVisibility(GONE);}send.setEnabled(false);send.setVisibility(GONE);pull.setEnabled(false);pull.setVisibility(GONE);}
    private void render(PairingPanelSession.State s){
        if(!s.canShare())dismissConsent();
        hideActions();recipient.setText(s.label.isEmpty()?"":"Selected verified recipient: "+s.label);recipient.setVisibility(s.label.isEmpty()?GONE:VISIBLE);
        status.setText(s.status);reviewStatus.setText("");result.setText("");
        for(java.util.Map.Entry<PairingSettingsController.Action,Button> row:actions.entrySet())if(s.allows(row.getKey())){row.getValue().setEnabled(true);row.getValue().setVisibility(VISIBLE);}
        if(s.review.phase==PairingPanelSession.ReviewPhase.AVAILABLE)reviewStatus.setText("Only the exact selected transcript may be offered. No original audio, photos or notes.");
        else if(s.review.phase==PairingPanelSession.ReviewPhase.PENDING)reviewStatus.setText("Request outcome uncertain. No automatic resend.");
        else if(s.review.phase==PairingPanelSession.ReviewPhase.RECEIPT)reviewStatus.setText("Selected request accepted. Check for review result.");
        else if(s.review.phase==PairingPanelSession.ReviewPhase.RESULT){reviewStatus.setText("Selected review result saved. Review only.");result.setText(s.review.summary);}
        else if(s.review.phase==PairingPanelSession.ReviewPhase.HOLD)reviewStatus.setText("Selected review unavailable. No sharing granted.");
        if(s.canShare()){send.setVisibility(VISIBLE);send.setEnabled(true);}if(s.canPull()){pull.setVisibility(VISIBLE);pull.setEnabled(true);}
        onPresentationChanged.run();
    }
    private void showConsent(){
        dismissConsent();PairingPanelSession.Proposal p=session.preview();if(p==null||owner.isFinishing()||owner.isDestroyed())return;
        String message="Recipient: "+p.recipient.label+"\nScope: selected transcript only\nLanguage: "+p.selection.language+"\n\n"+p.selection.text+"\n\nNo original audio, photos or notes. Results are review-only.";
        dialog=new AlertDialog.Builder(owner).setTitle("Confirm selected transcript sharing").setMessage(message)
            .setNegativeButton("Cancel",(d,w)->session.cancel(p))
            .setPositiveButton("Share exact selected transcript",(d,w)->session.accept(p))
            .setOnCancelListener(d->session.cancel(p)).create();
        dialog.show();for(int which:new int[]{AlertDialog.BUTTON_POSITIVE,AlertDialog.BUTTON_NEGATIVE}){Button b=dialog.getButton(which);if(b!=null){b.setAllCaps(false);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));}}
    }
    private void dismissConsent(){if(dialog!=null){AlertDialog old=dialog;dialog=null;if(old.isShowing())old.dismiss();}}
    void attach(){session.attach();}
    void detach(){dismissConsent();session.detach();}
    void refresh(){session.refresh();}
}
