package com.inpersonmeetkit.app;

import android.app.Activity;
import android.text.InputFilter;
import android.view.View;
import android.widget.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.BooleanSupplier;

/** Standalone native selected-detail panel. Normal construction has no trusted binding;
 * Listen is deliberately disabled in all variants until a separate verified clip player exists.
 * Caller must detach on selection/visibility loss, pause and destruction. */
final class SpeakerReviewPanel extends LinearLayout {
    private static final int MUTED=0xffd7cedf,INK=0xfff8f1ea;
    private static final Executor WORK=new ThreadPoolExecutor(0,1,20,TimeUnit.SECONDS,new SynchronousQueue<>(),
        r->{Thread t=new Thread(r,"speaker-review");t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy());
    private final Activity owner;private final SpeakerReviewSelection.Binding binding;
    private final TextView status,editorLabel;private final LinearLayout rows;
    private final Button open,previous,next,save,clear,listen;
    private final EditText name;
    private SpeakerReviewSelection selection;private BooleanSupplier visible=()->false;
    private List<SpeakerReviewPresenter.Row> page=Collections.emptyList();private SpeakerReviewPresenter.Row chosen;
    private int offset;private boolean busy,opened;
    SpeakerReviewPanel(Activity a){this(a,null);}
    SpeakerReviewPanel(Activity a,SpeakerReviewSelection.Binding b){
        super(a);owner=a;binding=b;setOrientation(VERTICAL);setSaveEnabled(false);
        label(this,"Review speakers");
        label(this,"Estimated speakers are separate for each recording section. Names are optional and stay in this review.");
        status=label(this,"Speaker review unavailable: no verified local speaker timeline.");
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        open=button(this,"Review saved speakers",()->performOpen());
        rows=new LinearLayout(a);rows.setOrientation(VERTICAL);rows.setSaveEnabled(false);addView(rows,new LayoutParams(-1,-2));
        previous=button(this,"Previous speakers",()->move(-SpeakerReviewPresenter.PAGE));
        next=button(this,"Next speakers",()->move(SpeakerReviewPresenter.PAGE));
        editorLabel=label(this,"");name=new EditText(a);name.setTextColor(INK);name.setHint("Optional speaker name");name.setContentDescription("Optional local speaker name");name.setMinHeight(dp(48));name.setFilters(new InputFilter[]{new InputFilter.LengthFilter(80)});name.setSingleLine(false);name.setSaveEnabled(false);name.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);name.setImeOptions(android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);addView(name,new LayoutParams(-1,-2));
        save=button(this,"Save local name",()->assign(false));clear=button(this,"Remove local name",()->assign(true));
        listen=button(this,"Listen to sample (unavailable)",()->{});listen.setEnabled(false);
        render();
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private TextView label(LinearLayout target,String s){TextView t=new TextView(owner);t.setText(s);t.setTextColor(MUTED);t.setTextSize(14);t.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);t.setPaddingRelative(0,dp(4),0,dp(4));t.setSaveEnabled(false);target.addView(t,new LayoutParams(-1,-2));return t;}
    private Button button(LinearLayout target,String s,Runnable action){Button b=new Button(owner);b.setText(s);b.setAllCaps(false);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));b.setSaveEnabled(false);b.setOnClickListener(v->action.run());target.addView(b,new LayoutParams(-1,-2));return b;}
    private boolean current(){return selection!=null&&!owner.isDestroyed()&&!owner.isFinishing()&&visible.getAsBoolean()&&isShown();}
    void attach(SpeakerReviewSelection.Scope scope,BooleanSupplier exactVisible){
        detach();visible=Objects.requireNonNull(exactVisible);
        if(binding!=null&&scope!=null&&visible.getAsBoolean()&&!owner.isDestroyed()&&!owner.isFinishing()){
            selection=new SpeakerReviewSelection(scope,binding);status.setText("Open the verified saved speaker review.");
        }
        render();
    }
    void detach(){
        SpeakerReviewSelection old=selection;selection=null;visible=()->false;busy=false;opened=false;offset=0;page=Collections.emptyList();chosen=null;name.setText("");
        if(old!=null){old.retire();try{WORK.execute(old::close);}catch(RejectedExecutionException ignored){/* active worker retires in finally; no transport or durable state */}}
        status.setText("Speaker review unavailable: no verified local speaker timeline.");render();
    }
    private interface Work {SpeakerReviewSelection.Page run(SpeakerReviewSelection s)throws Exception;}
    private void submit(Work work,int proposedOffset){
        if(!current()||busy||!selection.available())return;
        final SpeakerReviewSelection exact=selection;busy=true;render();status.setText("Checking saved speaker review…");
        try{
            WORK.execute(()->{
                SpeakerReviewSelection.Page result=null;
                try{result=work.run(exact);}catch(Exception unavailable){exact.close();}
                finally{if(!exact.available())exact.close();}
                final SpeakerReviewSelection.Page out=result;
                owner.runOnUiThread(()->{
                    if(selection!=exact){exact.close();return;}
                    if(!current()||!exact.available()||out==null){detach();return;}
                    busy=false;opened=true;page=out.rows;offset=proposedOffset;chosen=null;name.setText("");
                    status.setText((page.isEmpty()?"No more estimated speakers.":"Estimated speakers · local review only")+"\nUnknown word supports: "+out.unknownWords+" · overlap: "+out.overlapWords+". Unknowns are never assigned a name.");render();
                });
            });
        }catch(RejectedExecutionException unavailable){detach();}
    }
    private void performOpen(){if(!opened)submit(s->s.open(true),0);}
    private void move(int delta){if(!current()||busy)return;int to=offset+delta;if(to>=0)submit(s->s.page(to),to);}
    private void choose(SpeakerReviewPresenter.Row row){if(!current()||busy||!page.contains(row))return;chosen=row;name.setText("");render();}
    private void assign(boolean remove){
        if(!current()||busy||chosen==null||!page.contains(chosen))return;
        final SpeakerAliasModel.Key k=chosen.key;final String text=remove?null:name.getText().toString();
        if(!remove&&text.trim().isEmpty())return;
        final int existing=offset;submit(s->s.assign(k,text,true,existing),existing);
    }
    private static String seconds(long frame){return String.format(Locale.ROOT,"%.1f s",frame/(double)SpeakerTimestampAdapter.RATE);}
    private void render(){
        boolean live=current(),show=live&&chosen!=null;rows.removeAllViews();
        if(live)for(SpeakerReviewPresenter.Row r:page){
            Button b=button(rows,r.displayLabel,()->choose(r));b.setEnabled(!busy);
            if(r.canListen){label(rows,"Estimated sample · "+seconds(r.startFrame)+"–"+seconds(r.endFrame)+" in this section");
                label(rows,r.sampleText.isEmpty()?"No matching timed words available.":r.sampleText);}
            else label(rows,"No reliable exclusive sample available.");
        }
        open.setEnabled(live&&selection.available()&&!busy&&!opened);
        previous.setEnabled(live&&!busy&&offset>0);next.setEnabled(live&&!busy&&page.size()==SpeakerReviewPresenter.PAGE);
        editorLabel.setText(show?"Optional name for "+chosen.anonymousLabel:"");
        editorLabel.setVisibility(show?VISIBLE:GONE);name.setVisibility(show?VISIBLE:GONE);name.setEnabled(show&&!busy);
        save.setVisibility(show?VISIBLE:GONE);save.setEnabled(show&&!busy);clear.setVisibility(show?VISIBLE:GONE);clear.setEnabled(show&&!busy);
        listen.setVisibility(show?VISIBLE:GONE);listen.setEnabled(false);listen.setContentDescription("Listen unavailable: no verified clip player");
    }
}
