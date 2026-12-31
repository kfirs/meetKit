package com.inpersonmeetkit.app;

import android.app.Activity;
import android.content.Context;
import android.os.Bundle;
import android.view.View;
import android.widget.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.IOException;
import java.util.concurrent.*;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;
import static com.inpersonmeetkit.app.MeetingAgentReviewController.Phase;

/** Permissionless TEST OVERLAY ONLY. All content and identity are fixed
 * synthetic sample data. No permission requests, network, agent provider,
 * real transcript, arbitrary launch input, media or production factory. */
public final class AgentReviewFixtureActivity extends Activity {
    private static final ExecutorService WORK=Executors.newSingleThreadExecutor(r->{Thread t=new Thread(r,"synthetic-agent-review");t.setDaemon(true);return t;});
    static final String TRANSCRIPT="Synthetic meeting: verify the backup before release.";
    static final String SUMMARY="Sample returned insights: Verify the backup before release.";
    private static final String OWNER="00000000-0000-4000-8000-000000000001";
    private static final String MEETING="00000000-0000-4000-8000-000000000002";
    private static final String CONFIG="00000000-0000-4000-8000-000000000003";
    private static final String ENROLLMENT="00000000-0000-4000-8000-000000000004";
    private static final String REQUEST="00000000-0000-4000-8000-000000000005";
    private static final String RESULT="00000000-0000-4000-8000-000000000006";
    private static String sha(char c){char[] a=new char[64];java.util.Arrays.fill(a,c);return new String(a);}
    private TextView state,destination,preview,insights;
    private Button open,cancel,confirm,check,revoke;
    private volatile boolean resumed;
    private volatile long epoch;
    private MeetingAgentReviewController controller;
    private LocalHost host;
    private boolean revokeInFlight;

    @Override public void onCreate(Bundle ignored){
        super.onCreate(ignored);
        // Refuse accidental insertion into ordinary product package or an
        // intent-based synthetic/real scope substitution.
        if(!AgentReviewFixtureStore.PACKAGE.equals(getPackageName())||getIntent().getData()!=null||getIntent().getExtras()!=null){finish();return;}
        ScrollView scroll=new ScrollView(this);LinearLayout body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);
        int p=(int)(16*getResources().getDisplayMetrics().density);body.setPadding(p,p,p,p);scroll.addView(body);setContentView(scroll);
        addText(body,"MEETMEKIT • SYNTHETIC AGENT REVIEW LAB",20);
        addText(body,"No microphone, camera, Internet or real agent. Deterministic synthetic sample only.",14);
        addText(body,"Selected meeting · fixed synthetic section",18);
        state=addText(body,"Checking private synthetic result…",16);
        destination=addText(body,"",16);preview=addText(body,"",16);insights=addText(body,"",16);
        open=button(body,"Preview selected transcript",v->{if(controller!=null){controller.preview();render();}});
        cancel=button(body,"Cancel preview",v->{if(controller!=null){controller.cancelPreview();render();}});
        confirm=button(body,"Confirm share transcript",v->{if(controller!=null)submit(controller.confirm(true));});
        check=button(body,"Check sample returned insights",v->{if(controller!=null)submit(controller.check());});
        revoke=button(body,"Revoke synthetic recipient",v->revokeFixture());
        clear("Checking private synthetic result…");
    }
    private TextView addText(LinearLayout body,String value,int size){
        TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setPadding(0,8,0,8);t.setSaveEnabled(false);body.addView(t);return t;
    }
    private Button button(LinearLayout body,String label,View.OnClickListener click){
        Button b=new Button(this);b.setText(label);b.setAllCaps(false);b.setSaveEnabled(false);b.setOnClickListener(click);body.addView(b);return b;
    }
    private void clear(String label){
        if(state==null)return;state.setText(label);destination.setText("");preview.setText("");insights.setText("");
        for(Button b:new Button[]{open,cancel,confirm,check,revoke})b.setEnabled(false);
    }
    @Override protected void onResume(){super.onResume();if(state==null)return;resumed=true;if(!revokeInFlight)openFresh();}
    @Override protected void onPause(){resumed=false;epoch++;retireOnly();clear("Synthetic review closed");super.onPause();}
    private void retireOnly(){
        MeetingAgentReviewController old=controller;LocalHost previous=host;controller=null;host=null;
        if(old!=null)old.retire();if(previous!=null){previous.retire();WORK.execute(previous::close);}
    }
    private boolean visible(long expected){return resumed&&epoch==expected&&!isFinishing()&&!isDestroyed();}
    private void openFresh(){
        retireOnly();long expected=++epoch;Context application=getApplicationContext();clear("Checking private synthetic result…");
        WORK.execute(()->{
            if(!resumed||epoch!=expected)return;
            LocalHost next=null;MeetingAgentReviewController nextController=null;
            try{next=new LocalHost(application,()->resumed&&epoch==expected);next.store.initialize();
                if(!next.store.revoked())nextController=next.controller();
            }catch(Exception held){if(next!=null)next.close();next=null;}
            LocalHost loaded=next;MeetingAgentReviewController candidate=nextController;
            runOnUiThread(()->{
                if(!visible(expected)){if(candidate!=null)candidate.retire();if(loaded!=null)WORK.execute(loaded::close);return;}
                if(candidate==null){clear(loaded==null?"Synthetic review held":"Synthetic recipient revoked · no result visible");if(loaded!=null)WORK.execute(loaded::close);return;}
                host=loaded;controller=candidate;submit(candidate.load());
            });
        });
    }
    private void submit(MeetingAgentReviewController.Ticket ticket){
        if(ticket==null||controller==null)return;
        long expected=epoch;MeetingAgentReviewController exact=controller;render();
        WORK.execute(()->{
            MeetingAgentReviewController.Completion done=exact.execute(ticket);
            runOnUiThread(()->{if(visible(expected)&&controller==exact){exact.complete(done);render();}});
        });
    }
    private void render(){
        if(controller==null)return;
        MeetingAgentReviewController.View v=controller.view();
        state.setText("Synthetic review · "+v.phase.name());
        destination.setText(v.destination.isEmpty()?"":"Recipient: "+v.destination+"\nVerified synthetic account: "+v.verifiedPrincipal);
        preview.setText(v.preview.isEmpty()?"":"Only this synthetic selected transcript. No original media.\n\n"+v.preview);
        insights.setText(v.result.isEmpty()?"":"Sample agent insights · review required\n\n"+v.result);
        open.setEnabled(v.canPreview());cancel.setEnabled(v.canConfirm());confirm.setEnabled(v.canConfirm());check.setEnabled(v.canCheck());
        revoke.setEnabled(v.phase!=Phase.RETIRED&&v.phase!=Phase.LOADING&&v.phase!=Phase.SENDING&&v.phase!=Phase.CHECKING&&!revokeInFlight);
    }
    private void revokeFixture(){
        if(controller==null||host==null||revokeInFlight)return;
        revokeInFlight=true;LocalHost previous=host;controller.retire();controller=null;host=null;++epoch;clear("Revoking synthetic recipient…");
        WORK.execute(()->{
            boolean committed=false;
            try{previous.store.revokeFixture();committed=true;}catch(Exception held){}finally{previous.close();}
            boolean saved=committed;
            runOnUiThread(()->{revokeInFlight=false;if(resumed&&!isFinishing()&&!isDestroyed())clear(saved?"Synthetic recipient revoked · no result visible":"Synthetic revoke held · do not reopen");});
        });
    }

    private static final class LocalHost implements MeetingAgentReviewController.Host {
        final Selection s;final Connection c;final AgentReviewFixtureStore store;
        final java.util.function.BooleanSupplier visible;volatile boolean retired;
        MeetingAgentRecipientRoute.Preview route;
        LocalHost(Context app,java.util.function.BooleanSupplier visible)throws Exception{
            this.visible=visible;s=new Selection(MEETING,sha('a'),sha('b'),"en",TRANSCRIPT);
            c=new Connection(OWNER,CONFIG,"fixture:sample-reviewer","Sample reviewer (synthetic only)");
            store=new AgentReviewFixtureStore(app,s,c);
            authority=(selected,connection)->selected==s&&connection==c&&current();
        }
        MeetingAgentReviewController controller()throws Exception{
            MeetingAgentRecipientRoute.Selection selected=new MeetingAgentRecipientRoute.Selection(c.owner,s.meeting,s.seal,s.version);
            MeetingAgentRecipientRoute.Recipient recipient=new MeetingAgentRecipientRoute.Recipient(c.owner,c.config,c.principal,ENROLLMENT,1);
            route=MeetingAgentRecipientRoute.preview(selected,MeetingAgentRecipientRoute.Origin.ORDINARY,recipient,null,(a,b,i)->current());
            return new MeetingAgentReviewController(route,c.label,s.text,this);
        }
        @Override public boolean fast(){return !retired&&visible.getAsBoolean();}
        @Override public boolean current()throws Exception{return fast()&&!store.revoked()&&fast();}
        @Override public boolean publish(Runnable action){if(!fast())return false;action.run();return fast();}
        private final Authority authority;
        private final Transport transport=new Transport(){
            public byte[] prepare(JSONObject approved)throws Exception{
                if(!current()||!java.util.Arrays.equals(canonicalBytes(approved),canonicalBytes(envelope(s,c))))throw deny();
                JSONObject receipt=identity().put("request_id",REQUEST).put("envelope_digest",NativeTimeline.digest(approved));
                validateReceipt(receipt,s,c);return canonicalBytes(receipt);
            }
            public byte[] result(JSONObject receipt)throws Exception{
                if(!current())throw deny();validateReceipt(receipt,s,c);
                if(!REQUEST.equals(receipt.getString("request_id")))throw deny();
                JSONObject result=identity().put("request_id",REQUEST).put("result_id",RESULT).put("result_revision",1)
                    .put("summary",SUMMARY).put("entries",new JSONArray().put(new JSONObject().put("kind","action_draft").put("text","Verify backup status.").put("transcript_version_digest",s.version))).put("review_required",true);
                result.put("result_digest",NativeTimeline.digest(result));validateResult(result,receipt,s,c);return canonicalBytes(result);
            }
        };
        private JSONObject identity()throws Exception{return new JSONObject().put("owner_id",c.owner).put("agent_config_id",c.config).put("agent_principal",c.principal)
            .put("meeting_id",s.meeting).put("seal_digest",s.seal).put("transcript_version_digest",s.version);}
        private MeetingAgentReviewController.Outcome display(JSONObject result)throws Exception{
            if(result==null)return MeetingAgentReviewController.Outcome.pending();
            return MeetingAgentReviewController.Outcome.result(result.getString("summary")+"\n\naction_draft: "+result.getJSONArray("entries").getJSONObject(0).getString("text"));
        }
        public MeetingAgentReviewController.Outcome load()throws Exception{
            JSONObject receipt=store.readReceipt(s,c,authority);
            return receipt==null?(store.pending(s,c,authority)?MeetingAgentReviewController.Outcome.unknown():MeetingAgentReviewController.Outcome.ready()):display(store.read(s,c,receipt,authority));
        }
        public MeetingAgentReviewController.Outcome send(MeetingAgentReviewController.Confirmation proof)throws Exception{
            if(proof==null||!proof.consume(route))throw deny();
            AgentTranscriptHandoff.send(s,c,Consent.explicit(s,c,true),authority,transport,store);
            return MeetingAgentReviewController.Outcome.pending();
        }
        public MeetingAgentReviewController.Outcome check()throws Exception{
            JSONObject receipt=store.readReceipt(s,c,authority);if(receipt==null)throw deny();
            return display(AgentTranscriptHandoff.pull(s,c,receipt,authority,transport,store));
        }
        public void retire(){retired=true;if(route!=null)route.retire();}
        void close(){store.close();}
    }
}
