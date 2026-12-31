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
    interface ShareLauncher {void begin(ProductHebrewShareSource.Choice explicitSection)throws Exception;}
    private final ShareLauncher shareLauncher;
    private final Activity owner;private final ProductHebrewDetailSession session;private final boolean bindingAvailable;
    private final TextView status,body,range,shareStatus;private final Button start,reopen,cancel,check,prev,next,share;
    private ProductHebrewDetailSession.Scope scope;private BooleanSupplier foreground=()->false;
    private ProductHebrewDetailSession.Display display;private int page;
    ProductHebrewDetailPanel(Activity owner,ProductHebrewDetailSession.Binding binding){this(owner,binding,null);}
    ProductHebrewDetailPanel(Activity owner,ProductHebrewDetailSession.Binding binding,ShareLauncher shareLauncher){
        super(owner);this.owner=owner;this.shareLauncher=shareLauncher;bindingAvailable=binding!=null;setOrientation(VERTICAL);
        label(R.string.he_detail_intro);status=label(R.string.he_detail_unavailable);status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        start=button(R.string.he_detail_start);start.setBackgroundTintList(ColorStateList.valueOf(AMBER));start.setTextColor(0xff211622);
        reopen=button(R.string.he_detail_reopen);cancel=button(R.string.he_detail_cancel);check=button(R.string.he_detail_check);
        range=label(0);body=label(0);body.setTextColor(INK);body.setTextIsSelectable(false);
        prev=button(R.string.he_detail_prev);next=button(R.string.he_detail_next);
        share=button(R.string.he_detail_share_section);shareStatus=label(R.string.he_detail_share_held);
        session=new ProductHebrewDetailSession(binding,WORK,owner::runOnUiThread,this::render);
        start.setOnClickListener(v->{if(current())session.action(false);else detach();});
        reopen.setOnClickListener(v->{if(current())session.action(true);else detach();});
        cancel.setOnClickListener(v->session.cancel());check.setOnClickListener(v->{if(current())session.check();else detach();});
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
    void detach(){scope=null;foreground=()->false;session.detach();}
    boolean retireForMedia(){detach();return !session.draining();}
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
    private void render(ProductHebrewDetailSession.State state){
        boolean live=current();
        status.setText(message(live?state.phase:ProductHebrewDetailSession.Phase.UNAVAILABLE));
        toggle(start,live&&state.canStart());toggle(reopen,live&&state.canReopen());
        toggle(cancel,live&&state.canCancel());toggle(check,live&&state.canCheck());
        display=live?state.display:null;page=0;renderSection();
    }
    private void move(int delta){if(!current()){detach();return;}if(display==null)return;session.retireShare();session.withCurrentDisplay(()->{page=Math.max(0,Math.min(display.sections.size()-1,page+delta));renderSection();});}
    private void chooseShare(){
        if(!current()||display==null||shareLauncher==null)return;
        ProductHebrewShareSource.Choice selected=session.chooseShare(page);
        if(selected==null){shareStatus.setVisibility(VISIBLE);return;}
        try{shareLauncher.begin(selected);}catch(Exception|LinkageError held){session.retireShare();shareStatus.setVisibility(VISIBLE);}
    }
    private void renderSection(){
        boolean showing=display!=null&&current();range.setVisibility(showing?VISIBLE:GONE);body.setVisibility(showing?VISIBLE:GONE);
        toggle(prev,showing&&page>0);toggle(next,showing&&page+1<display.sections.size());
        boolean allowed=showing&&shareLauncher!=null&&!display.sections.get(page).trim().isEmpty()&&display.sections.get(page).getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=SelectedTranscriptProjection.MAX_UTF8;
        toggle(share,allowed);shareStatus.setVisibility(showing?VISIBLE:GONE);
        shareStatus.setText(!allowed?R.string.he_detail_share_held:display.wholeShareHeld?R.string.he_detail_share_full_held:R.string.he_detail_share_scope);
        if(!showing){range.setText("");body.setText("");return;}
        range.setText(getResources().getString(R.string.he_detail_section,page+1,display.sections.size()));
        String text=display.sections.get(page);if(text.trim().isEmpty())body.setText(R.string.he_detail_no_words);else body.setText(text);
    }
}
