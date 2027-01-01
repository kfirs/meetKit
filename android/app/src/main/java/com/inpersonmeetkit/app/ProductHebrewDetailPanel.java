package com.inpersonmeetkit.app;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.view.View;
import android.widget.*;
import java.util.concurrent.*;
import java.util.function.BooleanSupplier;

/** Selected local transcript controls, shared by a future qualified binding.
 * Default null means visible honest unavailable state, no execution. */
final class ProductHebrewDetailPanel extends LinearLayout {
    private static final int AMBER=0xffffa24e,INK=0xfff8f1ea,MUTED=0xffd7cedf;
    private static final Executor WORK=new ThreadPoolExecutor(0,1,20,TimeUnit.SECONDS,new SynchronousQueue<>(),
        r->{Thread t=new Thread(r,"selected-hebrew-detail");t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy());
    /** Optional independently qualified product-to-agent host; default absent. */
    private final MeetingAgentSelectedSession.Binding agentBinding;
    private final Executor agentWorker=new ThreadPoolExecutor(0,1,20,TimeUnit.SECONDS,new ArrayBlockingQueue<>(4),
        r->{Thread t=new Thread(r,"selected-agent-review");t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy());
    private ProductHebrewDetailSession.ShareRead activeRead;
    private MeetingAgentSelectedSession activeAgent;
    private MeetingAgentSelectedReviewPanel agentPanel;
    private boolean agentOpening,agentClosing;
    /** Unknown worker cleanup survives Activity recreation; never cleared by unrelated success. */
    private static final AgentReviewResourceFence AGENT_RESOURCES=new AgentReviewResourceFence();
    private AgentReviewResourceFence.Token agentReservation;
    private static boolean cleanupHeld(){return AGENT_RESOURCES.held();}
    private ProductHebrewDetailSession.State lastState;
    private final Activity owner;private final ProductHebrewDetailSession session;private final boolean bindingAvailable;
    private final TextView status,body,range,shareStatus;private final Button start,reopen,cancel,check,prev,next,share;
    private ProductHebrewDetailSession.Scope scope;private BooleanSupplier foreground=()->false;
    private ProductHebrewDetailSession.Display display;private int page;
    ProductHebrewDetailPanel(Activity owner,ProductHebrewDetailSession.Binding binding){this(owner,binding,null);}
    ProductHebrewDetailPanel(Activity owner,ProductHebrewDetailSession.Binding binding,MeetingAgentSelectedSession.Binding agentBinding){
        super(owner);this.owner=owner;this.agentBinding=agentBinding;bindingAvailable=binding!=null;setOrientation(VERTICAL);
        label(R.string.he_detail_intro);status=label(R.string.he_detail_unavailable);status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        start=button(R.string.he_detail_start);start.setBackgroundTintList(ColorStateList.valueOf(AMBER));start.setTextColor(0xff211622);
        reopen=button(R.string.he_detail_reopen);cancel=button(R.string.he_detail_cancel);check=button(R.string.he_detail_check);
        range=label(0);body=label(0);body.setTextColor(INK);body.setTextIsSelectable(false);
        prev=button(R.string.he_detail_prev);next=button(R.string.he_detail_next);
        share=button(R.string.he_detail_share_section);shareStatus=label(R.string.he_detail_share_held);
        session=new ProductHebrewDetailSession(binding,WORK,owner::runOnUiThread,this::render);
        start.setOnClickListener(v->{if(current()&&!agentBusy())session.action(false);else if(!current())detach();});
        reopen.setOnClickListener(v->{if(current()&&!agentBusy())session.action(true);else if(!current())detach();});
        cancel.setOnClickListener(v->session.cancel());check.setOnClickListener(v->{if(current()&&!agentBusy())session.check();else if(!current())detach();});
        prev.setOnClickListener(v->move(-1));next.setOnClickListener(v->move(1));
        share.setOnClickListener(v->chooseShare());
        render(new ProductHebrewDetailSession.State(ProductHebrewDetailSession.Phase.UNAVAILABLE,null));
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private TextView label(int res){TextView t=new TextView(owner);if(res!=0)t.setText(res);t.setTextSize(14);t.setTextColor(MUTED);t.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);t.setPaddingRelative(0,dp(4),0,dp(4));t.setSaveEnabled(false);addView(t,new LayoutParams(-1,-2));return t;}
    private Button button(int res){Button b=new Button(owner);b.setText(res);b.setTextSize(14);b.setAllCaps(false);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));b.setSaveEnabled(false);addView(b,new LayoutParams(-1,-2));return b;}
    private void toggle(Button b,boolean yes){b.setEnabled(yes);b.setVisibility(yes?VISIBLE:GONE);}
    private boolean current(){return scope!=null&&!owner.isDestroyed()&&!owner.isFinishing()&&foreground.getAsBoolean();}
    void attach(String meeting,long generation,boolean recovery,BooleanSupplier exactVisible){
        if(scope!=null&&scope.meeting.equals(meeting)&&scope.generation==generation&&current())return;
        detach();foreground=exactVisible;
        if(!foreground.getAsBoolean()||owner.isDestroyed()||owner.isFinishing())return;
        scope=new ProductHebrewDetailSession.Scope(meeting,generation,recovery);session.attach(scope);
    }
    void detach(){scope=null;foreground=()->false;retireAgent();session.detach();}
    boolean retireForMedia(){detach();return !session.draining()&&!agentOpening&&!agentClosing&&!AGENT_RESOURCES.outstanding();}
    private int message(ProductHebrewDetailSession.Phase p){
        switch(p){
            case CHECKING:return R.string.he_detail_checking;
            case SETUP_REQUIRED:return R.string.he_detail_setup;
            case RECOVERY:return R.string.he_detail_recovery;
            case TOO_LONG:return R.string.he_detail_long;
            case NO_VERIFIED_AUDIO:return R.string.he_detail_no_audio;
            case READY:return R.string.he_detail_ready;
            case PROCESSING:return R.string.he_detail_processing;
            case REOPENING:return R.string.he_detail_reopening;
            case STOPPING:return R.string.he_detail_stopping;
            case REOPEN_ONLY:return R.string.he_detail_uncertain;
            case EMPTY:return R.string.he_detail_empty;
            case SAVED:return R.string.he_detail_saved;
            case HELD:return R.string.he_detail_held;
            default:return bindingAvailable?R.string.he_detail_held:R.string.he_detail_unavailable;
        }
    }
    private boolean agentBusy(){return agentOpening||agentClosing||activeAgent!=null||AGENT_RESOURCES.outstanding();}
    private void render(ProductHebrewDetailSession.State state){
        lastState=state;
        if(activeRead!=null&&!activeRead.current())retireAgent();
        boolean live=current(),local=live&&!agentBusy();
        status.setText(message(live?state.phase:ProductHebrewDetailSession.Phase.UNAVAILABLE));
        toggle(start,local&&state.canStart());toggle(reopen,local&&state.canReopen());
        toggle(cancel,local&&state.canCancel());toggle(check,local&&state.canCheck());
        if(agentOpening)status.setText("Checking exact saved transcript and verified recipient…");
        else if(cleanupHeld())status.setText("Agent review cleanup unconfirmed. Local media is held.");
        else if(agentClosing||(AGENT_RESOURCES.outstanding()&&activeAgent==null))status.setText("Agent review cleanup pending.");
        else if(activeAgent!=null)status.setText("Selected transcript agent review");
        display=local?state.display:null;page=0;renderSection();
    }
    private void move(int delta){if(!current()){detach();return;}if(display==null||agentBusy())return;session.retireShare();session.withCurrentDisplay(()->{page=Math.max(0,Math.min(display.sections.size()-1,page+delta));renderSection();});}
    private void chooseShare(){
        if(!current()||display==null||agentBusy()||!session.agentAvailable(agentBinding))return;
        final AgentReviewResourceFence.Token token=AGENT_RESOURCES.reserve();
        if(token==null)return;agentReservation=token;agentOpening=true;
        ProductHebrewDetailSession.ShareRead read;
        try{read=session.beginShare(page,agentBinding);}catch(RuntimeException|LinkageError held){
            // No worker submitted, no source lease acquired.
            AGENT_RESOURCES.verifiedDrain(token);agentReservation=null;agentOpening=false;retireAgent();render(lastState);return;
        }
        if(read==null){AGENT_RESOURCES.verifiedDrain(token);agentReservation=null;agentOpening=false;retireAgent();render(lastState);return;}
        activeRead=read;
        try{agentWorker.execute(()->{
            ProductHebrewDetailSession.OpenResult result=read.openForPresentation();
            if(result.phase==ProductHebrewDetailSession.OpenPhase.CLEANUP_HELD)AGENT_RESOURCES.unknown(token);
            else if(result.phase==ProductHebrewDetailSession.OpenPhase.DENIED_NO_RESOURCE)AGENT_RESOURCES.verifiedDrain(token);
            try{owner.runOnUiThread(()->finishAgentOpen(read,result,token));}
            catch(RuntimeException rejected){if(result.session!=null){try{result.session.session.retire();result.session.close();AGENT_RESOURCES.verifiedDrain(token);}catch(Exception|LinkageError held){AGENT_RESOURCES.unknown(token);}}}
        });}catch(RuntimeException rejected){AGENT_RESOURCES.verifiedDrain(token);agentReservation=null;agentOpening=false;retireAgent();render(lastState);}
    }
    private void finishAgentOpen(ProductHebrewDetailSession.ShareRead read,ProductHebrewDetailSession.OpenResult result,AgentReviewResourceFence.Token token){
        agentOpening=false;MeetingAgentSelectedSession answer=result.session;
        if(result.phase==ProductHebrewDetailSession.OpenPhase.CLEANUP_HELD)AGENT_RESOURCES.unknown(token);
        if(answer==null||activeRead!=read||agentReservation!=token||!read.current()||!current()){
            if(agentReservation==token)agentReservation=null;
            if(answer!=null)disposeAgent(answer,token);
            if(activeRead==read)retireAgent();render(lastState);return;
        }
        try{
            activeAgent=answer;agentPanel=new MeetingAgentSelectedReviewPanel(owner,agentWorker,answer,()->{
                if(activeAgent==answer){retireAgent();render(lastState);}
            });
            addView(agentPanel,new LayoutParams(-1,-2));render(lastState);
        }catch(RuntimeException unavailable){retireAgent();render(lastState);}
    }
    private void retireAgent(){
        activeRead=null;session.retireShare();
        MeetingAgentSelectedReviewPanel panel=agentPanel;agentPanel=null;
        MeetingAgentSelectedSession old=activeAgent;activeAgent=null;
        AgentReviewResourceFence.Token token=agentReservation;if(old!=null)agentReservation=null;
        try{if(panel!=null){try{panel.retire();}finally{removeView(panel);}}}finally{if(old!=null)disposeAgent(old,token);}
    }
    private void disposeAgent(MeetingAgentSelectedSession old,AgentReviewResourceFence.Token token){
        if(!old.session.reserveDisposal())return;
        try{old.session.retire();}catch(RuntimeException held){/* still drain exact owned worker resources */}agentClosing=true;
        try{agentWorker.execute(()->{
            boolean closed=false;try{old.close();closed=true;}catch(Exception|LinkageError held){}
            if(closed)AGENT_RESOURCES.verifiedDrain(token);else AGENT_RESOURCES.unknown(token);owner.runOnUiThread(()->{agentClosing=false;render(lastState);});
        });}catch(RuntimeException rejected){agentClosing=false;AGENT_RESOURCES.unknown(token);}
    }
    private void renderSection(){
        boolean showing=display!=null&&current();range.setVisibility(showing?VISIBLE:GONE);body.setVisibility(showing?VISIBLE:GONE);
        toggle(prev,showing&&page>0);toggle(next,showing&&page+1<display.sections.size());
        boolean allowed=showing&&!agentBusy()&&session.agentAvailable(agentBinding)&&!display.sections.get(page).trim().isEmpty()&&display.sections.get(page).getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=SelectedTranscriptProjection.MAX_UTF8;
        toggle(share,allowed);shareStatus.setVisibility(showing?VISIBLE:GONE);
        shareStatus.setText(!allowed?R.string.he_detail_share_held:display.wholeShareHeld?R.string.he_detail_share_full_held:R.string.he_detail_share_scope);
        if(!showing){range.setText("");body.setText("");return;}
        range.setText(getResources().getString(R.string.he_detail_section,page+1,display.sections.size()));
        String text=display.sections.get(page);if(text.trim().isEmpty())body.setText(R.string.he_detail_no_words);else body.setText(text);
    }
}
