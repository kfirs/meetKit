package com.inpersonmeetkit.app;

import android.app.*;
import android.view.View;
import android.os.Looper;
import android.widget.*;
import org.json.*;
import java.util.concurrent.Executor;
import java.util.function.BooleanSupplier;

/** Actual Android view binding, not registered until a trusted host supplies
 * fresh verified account/recipient, exact transcript authority and mandatory
 * synchronous main-thread invalidation of every owner/selection transition. */
final class AgentInsightPanel extends LinearLayout {
    private final Activity activity;private final AgentTranscriptHandoff.Selection selection;
    private final AgentTranscriptHandoff.Connection connection;private final AgentTranscriptHandoff.Authority authority,publicationAuthority;
    private final AgentTranscriptHandoff.Transport transport;private final AgentTranscriptHandoff.DurableStore store;
    private final Executor worker;private final BooleanSupplier current;
    private final AgentTranscriptHandoff.PublicationGate gate;private final Runnable onRetired;
    private final AgentTranscriptHandoff.PublicationFence publication=new AgentTranscriptHandoff.PublicationFence();
    private AgentTranscriptHandoff.Registration registration;
    private final java.util.concurrent.atomic.AtomicBoolean retirementNotified=new java.util.concurrent.atomic.AtomicBoolean();
    private final Button send,check;private final TextView status,insights;private boolean running;
    private JSONObject receipt;private AlertDialog previewDialog;
    AgentInsightPanel(Activity activity,AgentTranscriptHandoff.Selection selection,AgentTranscriptHandoff.Connection connection,
                      AgentTranscriptHandoff.Authority authority,AgentTranscriptHandoff.Transport transport,
                      AgentTranscriptHandoff.DurableStore store,Executor worker,BooleanSupplier current,
                      AgentTranscriptHandoff.PublicationGate gate){
        this(activity,selection,connection,authority,transport,store,worker,current,gate,authority,()->{});
    }
    AgentInsightPanel(Activity activity,AgentTranscriptHandoff.Selection selection,AgentTranscriptHandoff.Connection connection,
                      AgentTranscriptHandoff.Authority authority,AgentTranscriptHandoff.Transport transport,
                      AgentTranscriptHandoff.DurableStore store,Executor worker,BooleanSupplier current,
                      AgentTranscriptHandoff.PublicationGate gate,AgentTranscriptHandoff.Authority fastPublicationAuthority,Runnable retired){
        super(activity);this.activity=activity;this.selection=selection;this.connection=connection;this.authority=authority;this.publicationAuthority=java.util.Objects.requireNonNull(fastPublicationAuthority);this.onRetired=java.util.Objects.requireNonNull(retired);
        this.transport=transport;this.store=store;this.worker=worker;this.current=current;this.gate=gate;setOrientation(VERTICAL);
        status=new TextView(activity);status.setText("Checking selected transcript and agent connection…");addView(status);
        send=new Button(activity);send.setText("Send transcript to agent");send.setAllCaps(false);addView(send);send.setEnabled(false);
        check=new Button(activity);check.setText("Check agent insights");check.setAllCaps(false);addView(check);check.setEnabled(false);
        insights=new TextView(activity);insights.setTextIsSelectable(true);addView(insights);
        send.setOnClickListener(v->confirm());check.setOnClickListener(v->publish(()->work(false,null)));
    }
    /** Reusable view for the already worker-verified product/legacy selected
     * session. Attaching performs only the existing local receipt read; send
     * still requires a separate exact recipient+text confirmation. The caller
     * owns lifecycle retirement and serialized closeWorker draining. */
    static AgentInsightPanel forSelectedSession(Activity activity,SelectedAgentDetailSession scope,
            Executor worker,BooleanSupplier current,Runnable retired){
        java.util.Objects.requireNonNull(scope);
        return new AgentInsightPanel(activity,scope.selected,scope.recipient,scope.workerAuthority,scope.transport,scope.store,
            worker,current,scope.gate,scope.publicationAuthority,()->{try{scope.retire();}finally{retired.run();}});
    }
    @Override protected void onAttachedToWindow(){super.onAttachedToWindow();if(!publication.valid())return;
        try{if(gate==null)throw new IllegalStateException();registration=gate.observeInvalidation(this::retire);if(registration==null)throw new IllegalStateException();if(!publication.valid()){registration.close();registration=null;return;}}
        catch(Exception unavailable){retire();return;}
        // Initial load requires attachment, active lifecycle and exact owner/selection.
        publish(()->work(true,null));
    }
    @Override protected void onDetachedFromWindow(){retire();super.onDetachedFromWindow();}
    @Override protected void onWindowVisibilityChanged(int visibility){super.onWindowVisibilityChanged(visibility);if(status!=null&&visibility!=View.VISIBLE&&isAttachedToWindow())retire();}
    private boolean visibleSelection(){return isAttachedToWindow()&&getWindowVisibility()==View.VISIBLE&&!activity.isFinishing()&&!activity.isDestroyed()&&current.getAsBoolean();}
    /** A stale panel is permanently retired; host must create a new panel for
     * subsequent authorization. Registration callback MUST be synchronous UI. */
    void retire(){
        if(Looper.myLooper()!=Looper.getMainLooper()){publication.invalidate(()->{});activity.runOnUiThread(this::retire);return;}
        publication.invalidate(()->{receipt=null;running=false;send.setEnabled(false);check.setEnabled(false);insights.setText("");status.setText("Agent review unavailable");if(previewDialog!=null){previewDialog.dismiss();previewDialog=null;}});
        if(registration!=null){AgentTranscriptHandoff.Registration r=registration;registration=null;try{r.close();}catch(RuntimeException ignored){/* retired; never display stale data */}}
        if(retirementNotified.compareAndSet(false,true))onRetired.run();
    }
    private void publish(Runnable action){
        if(!visibleSelection()||!publication.publish(selection,connection,publicationAuthority,gate,()->{if(!visibleSelection())throw new IllegalStateException();action.run();}))retire();
    }
    private void confirm(){if(running||receipt!=null)return;publish(()->{
        ScrollView preview=new ScrollView(activity);TextView body=new TextView(activity);int pad=(int)(20*getResources().getDisplayMetrics().density);body.setPadding(pad,pad,pad,pad);body.setText("Recipient: "+connection.label+"\nVerified account: "+connection.principal+"\n\nOnly the selected transcript will be shared. No original audio, photos or notes. The transcript and AI insights may be inaccurate.\n\n"+selection.text);preview.addView(body);
        previewDialog=new AlertDialog.Builder(activity).setTitle("Share this transcript only").setView(preview).setNegativeButton("Cancel",(d,w)->{}).setPositiveButton("Share transcript",(d,w)->publish(()->{
            if(receipt==null&&!running)work(false,Boolean.TRUE);
        })).create();previewDialog.setOnDismissListener(d->previewDialog=null);previewDialog.show();
    });}
    private void work(boolean load,Boolean authorized){if(running)return;running=true;send.setEnabled(false);check.setEnabled(false);insights.setText("");
        try{worker.execute(()->{JSONObject r=null,value=null;String message;boolean maySend=false;
            try{if(!publication.valid()||!authority.current(selection,connection))throw new java.io.IOException();
                r=store.readReceipt(selection,connection,authority);boolean pending=store.pending(selection,connection,authority);
                if(Boolean.TRUE.equals(authorized)){if(r!=null||pending||!publication.valid())throw new java.io.IOException();r=AgentTranscriptHandoff.send(selection,connection,AgentTranscriptHandoff.Consent.explicit(selection,connection,true),authority,transport,store);}
                if(r!=null){value=load?store.read(selection,connection,r,authority):authorized==null?AgentTranscriptHandoff.pull(selection,connection,r,authority,transport,store):null;}
                pending=store.pending(selection,connection,authority);maySend=r==null&&!pending;message=value!=null?"Agent-returned insights · review required":r!=null?"Request accepted · check for agent insights":pending?"Request status unknown · sharing blocked until reconciled":"Ready to share selected transcript only";
            }catch(Exception unavailable){r=null;value=null;maySend=false;message="Agent handoff unavailable or request status unknown. Local meeting retained.";}
            try{if(!publication.valid()||!authority.current(selection,connection)){r=null;value=null;maySend=false;message="Agent review unavailable";}}catch(Exception held){r=null;value=null;maySend=false;message="Agent review unavailable";}
            JSONObject nextReceipt=r,nextValue=value;String nextMessage=message;boolean offer=maySend;
            activity.runOnUiThread(()->publish(()->{running=false;receipt=nextReceipt;status.setText(nextMessage);send.setEnabled(offer);check.setEnabled(receipt!=null);insights.setText("");if(nextValue!=null){StringBuilder text=new StringBuilder(nextValue.optString("summary"));JSONArray rows=nextValue.optJSONArray("entries");if(rows!=null)for(int i=0;i<rows.length();i++){JSONObject row=rows.optJSONObject(i);if(row!=null)text.append("\n\n").append(row.optString("kind")).append(": ").append(row.optString("text"));}insights.setText(text);}}));
        });}catch(RuntimeException rejected){retire();}
    }
}
