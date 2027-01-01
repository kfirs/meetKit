package com.inpersonmeetkit.app;

import android.app.Activity;
import android.annotation.SuppressLint;
import android.text.BidiFormatter;
import android.graphics.Rect;
import android.view.ViewParent;
import android.view.ViewTreeObserver;
import java.text.NumberFormat;
import android.text.InputFilter;
import android.view.View;
import android.widget.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.BooleanSupplier;

/** Standalone native selected-detail panel. Normal construction has no trusted binding;
 * Listen is deliberately disabled in all variants until a separate verified clip player exists.
 * Caller must detach on selection/visibility loss, pause and destruction. */
// Programmatic only: a real Activity and optional verified Binding are required for
// lifecycle fencing. XML/tool inflation with arbitrary Context must not create authority.
@SuppressLint("ViewConstructor")
final class SpeakerReviewPanel extends LinearLayout {
    private static final int MUTED=0xffd7cedf,INK=0xfff8f1ea;
    private static final SpeakerReviewWorker WORK=new SpeakerReviewWorker(new ThreadPoolExecutor(1,1,0,TimeUnit.SECONDS,new ArrayBlockingQueue<>(1),
        r->{Thread t=new Thread(r,"speaker-review");t.setDaemon(true);return t;},new ThreadPoolExecutor.AbortPolicy()));
    private final Activity owner;private final SpeakerReviewSelection.Binding binding;private final boolean production;
    private final TextView intro,status,editorLabel,nameUnavailable;private final LinearLayout rows,editorEvidence;
    private final Button open,previous,next,save,clear,listen,backToSpeakers;
    private final EditText name;
    private SpeakerReviewSelection selection;private BooleanSupplier visible=()->false;
    private List<SpeakerReviewPresenter.Row> page=Collections.emptyList();private Set<SpeakerAliasModel.Key> editable=Collections.emptySet();private SpeakerReviewPresenter.Row chosen;
    private int offset;private boolean busy,opened;
    private String lastEditorViewport;
    private final ViewTreeObserver.OnGlobalLayoutListener editorLayout=this::revealFocusedEditor;
    SpeakerReviewPanel(Activity a){this(a,null);}
    /** Existing standalone test-fixture constructor; volatile aliases only unless typed ProductionBinding. */
    SpeakerReviewPanel(Activity a,SpeakerReviewSelection.Binding b){this(a,b,b instanceof SpeakerReviewSelection.ProductionBinding);}
    /** Future normal selected-detail caller must use this explicit production seam.
     * No normal registration, default authority, provisioning or store opening. */
    static SpeakerReviewPanel production(Activity a,SpeakerReviewSelection.Binding b){return new SpeakerReviewPanel(a,b,true);}
    private SpeakerReviewPanel(Activity a,SpeakerReviewSelection.Binding b,boolean production){
        super(a);owner=a;binding=b;this.production=production;setOrientation(VERTICAL);setSaveEnabled(false);
        label(this,str(R.string.speaker_review_heading));
        intro=label(this,str(production?R.string.speaker_review_production_intro:R.string.speaker_review_intro));
        status=label(this,str(R.string.speaker_review_unavailable));
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        open=button(this,str(R.string.speaker_review_open),()->performOpen());
        rows=new LinearLayout(a);rows.setOrientation(VERTICAL);rows.setSaveEnabled(false);addView(rows,new LayoutParams(-1,-2));
        previous=button(this,str(R.string.speaker_review_previous),()->move(-SpeakerReviewPresenter.PAGE));
        next=button(this,str(R.string.speaker_review_next),()->move(SpeakerReviewPresenter.PAGE));
        editorLabel=label(this,"");nameUnavailable=label(this,str(R.string.speaker_review_names_unavailable));name=new EditText(a);name.setTextColor(INK);name.setHint(str(R.string.speaker_review_optional_name));name.setContentDescription(str(R.string.speaker_review_name_description));name.setMinHeight(dp(48));name.setFilters(new InputFilter[]{new InputFilter.LengthFilter(80)});name.setSingleLine(false);name.setSaveEnabled(false);name.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);name.setImeOptions(android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);addView(name,new LayoutParams(-1,-2));
        name.setOnFocusChangeListener((v,focused)->{
            lastEditorViewport=null;
            if(focused)name.post(this::revealFocusedEditor);
        });
        save=button(this,str(R.string.speaker_review_save_name),()->assign(false));clear=button(this,str(R.string.speaker_review_remove_name),()->assign(true));
        editorEvidence=new LinearLayout(a);editorEvidence.setOrientation(VERTICAL);editorEvidence.setSaveEnabled(false);addView(editorEvidence,new LayoutParams(-1,-2));
        listen=button(this,str(R.string.speaker_review_listen_unavailable),()->{});listen.setEnabled(false);
        backToSpeakers=button(this,str(R.string.speaker_review_back),this::leaveEditor);
        render();
    }
    @Override protected void onAttachedToWindow(){
        super.onAttachedToWindow();
        getViewTreeObserver().addOnGlobalLayoutListener(editorLayout);
    }
    @Override protected void onDetachedFromWindow(){
        ViewTreeObserver observer=getViewTreeObserver();
        if(observer.isAlive())observer.removeOnGlobalLayoutListener(editorLayout);
        lastEditorViewport=null;
        super.onDetachedFromWindow();
    }
    /** Request normal parent scrolling only for the actual focused, current editor.
     * Deduplicate resize/layout callbacks by viewport geometry, not text or scroll position.
     * No focus acquisition, IME invocation or selection/retry occurs here. */
    private void revealFocusedEditor(){
        if(!current()||busy||chosen==null||!name.isShown()||!name.hasFocus()||!name.isEnabled())return;
        Rect window=new Rect();name.getWindowVisibleDisplayFrame(window);
        View viewport=getRootView();
        for(ViewParent parent=getParent();parent!=null;parent=parent.getParent()){
            if(parent instanceof ScrollView){viewport=(View)parent;break;}
        }
        String geometry=window.flattenToString()+":"+viewport.getWidth()+":"+viewport.getHeight()+":"
            +viewport.getPaddingLeft()+":"+viewport.getPaddingTop()+":"+viewport.getPaddingRight()+":"+viewport.getPaddingBottom();
        if(geometry.equals(lastEditorViewport))return;
        if(name.getWidth()<=0||name.getHeight()<=0||window.isEmpty())return;
        lastEditorViewport=geometry;
        scrollEditor();
    }
    private void scrollEditor(){
        name.requestRectangleOnScreen(new Rect(0,0,name.getWidth(),name.getHeight()),true);
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private TextView label(LinearLayout target,String s){TextView t=new TextView(owner);t.setText(s);t.setTextColor(MUTED);t.setTextSize(14);t.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);t.setPaddingRelative(0,dp(4),0,dp(4));t.setSaveEnabled(false);target.addView(t,new LayoutParams(-1,-2));return t;}
    private Button button(LinearLayout target,String s,Runnable action){Button b=new Button(owner);b.setText(s);b.setAllCaps(false);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));b.setSaveEnabled(false);b.setOnClickListener(v->action.run());target.addView(b,new LayoutParams(-1,-2));return b;}
    private boolean current(){return selection!=null&&!owner.isDestroyed()&&!owner.isFinishing()&&visible.getAsBoolean()&&isShown();}
    void attach(SpeakerReviewSelection.Scope scope,BooleanSupplier exactVisible){
        detach();visible=Objects.requireNonNull(exactVisible);
        if(binding!=null&&scope!=null&&!WORK.cleanupHeld()&&visible.getAsBoolean()&&!owner.isDestroyed()&&!owner.isFinishing()){
            selection=production?SpeakerReviewSelection.production(scope,binding):new SpeakerReviewSelection(scope,binding);status.setText(str(R.string.speaker_review_ready));
        }
        render();
    }
    void detach(){
        SpeakerReviewSelection old=selection;selection=null;visible=()->false;busy=false;opened=false;offset=0;page=Collections.emptyList();editable=Collections.emptySet();chosen=null;resetEditor();
        if(old!=null){old.retire();WORK.retire(old,()->owner.runOnUiThread(this::showCleanupHeld));}
        status.setText(str(WORK.cleanupHeld()?R.string.speaker_review_cleanup_held:R.string.speaker_review_unavailable));render();
    }
    private interface Work {SpeakerReviewSelection.Page run(SpeakerReviewSelection s)throws Exception;}
    private void submit(Work work,int proposedOffset){
        if(!current()||busy||!selection.available())return;
        final SpeakerReviewSelection exact=selection;busy=true;render();status.setText(str(R.string.speaker_review_checking));
        final SpeakerReviewSelection.Page[] result={null};
        if(!WORK.submit(exact,()->result[0]=work.run(exact),failed->{
            final SpeakerReviewSelection.Page out=result[0];
            owner.runOnUiThread(()->{
                if(selection!=exact){if(WORK.cleanupHeld())showCleanupHeld();return;}
                if(failed||!current()||!exact.available()||out==null){detach();return;}
                busy=false;opened=true;page=out.rows;editable=out.editable;offset=proposedOffset;chosen=null;resetEditor();
                status.setText(owner.getString(R.string.speaker_review_status_summary,str(page.isEmpty()?R.string.speaker_review_no_more:R.string.speaker_review_estimated_local),out.unknownWords,out.overlapWords));render();
            });
        }))detach();
    }
    private void showCleanupHeld(){if(!owner.isDestroyed()&&!owner.isFinishing()){if(selection!=null)detach();status.setText(str(R.string.speaker_review_cleanup_held));}}
    private void performOpen(){if(!opened&&chosen==null)submit(s->s.open(true),0);}
    private void move(int delta){if(!current()||busy||chosen!=null)return;int to=offset+delta;if(to>=0)submit(s->s.page(to),to);}
    private void resetEditor(){lastEditorViewport=null;name.clearFocus();name.setText("");}
    private void choose(SpeakerReviewPresenter.Row row){
        if(!current()||busy||chosen!=null||!page.contains(row))return;
        final SpeakerReviewSelection exact=selection;
        chosen=row;resetEditor();render();
        // The explicit choice can leave the old list scroll offset below the
        // compact subview. Reveal its field once, without giving it focus.
        name.post(()->{
            if(selection==exact&&current()&&!busy&&chosen==row&&editable.contains(row.key)&&name.isShown()&&name.getWidth()>0&&name.getHeight()>0)scrollEditor();
        });
    }
    private void leaveEditor(){
        if(!current()||busy||chosen==null)return;
        chosen=null;resetEditor();render();
    }
    private void assign(boolean remove){
        if(!current()||busy||chosen==null||!page.contains(chosen)||!editable.contains(chosen.key))return;
        final SpeakerAliasModel.Key k=chosen.key;final String text=remove?null:name.getText().toString();
        if(!remove&&text.trim().isEmpty())return;
        final int existing=offset;submit(s->s.assign(k,text,true,existing),existing);
    }
    private String str(int id){return owner.getString(id);}
    private Locale locale(){return getResources().getConfiguration().getLocales().get(0);}
    private String wrap(String value){return BidiFormatter.getInstance(locale()).unicodeWrap(value);}
    private String anonymous(SpeakerReviewPresenter.Row r){return owner.getString(R.string.speaker_review_anonymous,r.sectionNumber,r.speakerNumber);}
    private String display(SpeakerReviewPresenter.Row r){String a=anonymous(r);return r.localAlias==null?a:owner.getString(R.string.speaker_review_named,wrap(a),wrap(r.localAlias));}
    private String seconds(long frame){
        NumberFormat n=NumberFormat.getNumberInstance(locale());n.setGroupingUsed(false);n.setMinimumFractionDigits(1);n.setMaximumFractionDigits(1);
        return owner.getString(R.string.speaker_review_seconds,n.format(frame/(double)SpeakerTimestampAdapter.RATE));
    }
    /** Same exact section-scoped sample evidence in list and selected editor.
     * Metadata and excerpt only, not a clip player or a new identity decision. */
    private void sampleEvidence(LinearLayout target,SpeakerReviewPresenter.Row row){
        if(row.canListen){
            label(target,owner.getString(R.string.speaker_review_sample,wrap(seconds(row.startFrame)),wrap(seconds(row.endFrame))));
            label(target,row.sampleText.isEmpty()?str(R.string.speaker_review_no_words):row.sampleText);
        }else label(target,str(R.string.speaker_review_no_sample));
    }
    private void render(){
        boolean live=current(),show=live&&chosen!=null,canEdit=show&&editable.contains(chosen.key);rows.removeAllViews();editorEvidence.removeAllViews();
        if(live&&!show)for(SpeakerReviewPresenter.Row r:page){
            Button b=button(rows,display(r),()->choose(r));b.setEnabled(!busy);
            sampleEvidence(rows,r);
        }
        // The chosen-speaker editor is a compact subview, not below an entire
        // scroll page. Keep summary/uncertainty visible; return via explicit Back.
        intro.setVisibility(show?GONE:VISIBLE);
        rows.setVisibility(show?GONE:VISIBLE);
        open.setVisibility(show?GONE:VISIBLE);
        previous.setVisibility(show?GONE:VISIBLE);next.setVisibility(show?GONE:VISIBLE);
        open.setEnabled(live&&!show&&selection.available()&&!busy&&!opened);
        previous.setEnabled(live&&!show&&!busy&&offset>0);next.setEnabled(live&&!show&&!busy&&page.size()==SpeakerReviewPresenter.PAGE);
        editorLabel.setText(show?owner.getString(R.string.speaker_review_name_for,wrap(anonymous(chosen))):"");
        editorLabel.setVisibility(show?VISIBLE:GONE);name.setVisibility(show?VISIBLE:GONE);name.setEnabled(canEdit&&!busy);nameUnavailable.setVisibility(show&&!canEdit?VISIBLE:GONE);
        save.setVisibility(show?VISIBLE:GONE);save.setEnabled(canEdit&&!busy);clear.setVisibility(show?VISIBLE:GONE);clear.setEnabled(canEdit&&!busy);
        editorEvidence.setVisibility(show?VISIBLE:GONE);
        if(show)sampleEvidence(editorEvidence,chosen);
        listen.setVisibility(show?VISIBLE:GONE);listen.setEnabled(false);listen.setContentDescription(str(R.string.speaker_review_listen_description));
        backToSpeakers.setVisibility(show?VISIBLE:GONE);backToSpeakers.setEnabled(show&&!busy);
    }
}
