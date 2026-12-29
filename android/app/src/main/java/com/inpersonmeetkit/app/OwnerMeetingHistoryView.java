package com.inpersonmeetkit.app;

import android.content.Context;
import android.os.Build;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import java.text.DateFormat;
import java.util.*;
import java.util.concurrent.*;
import static com.inpersonmeetkit.app.OwnerMeetingHistory.*;

/**
 * Native private history surface, not registered or routed anywhere.
 * The approved owner context must supply the read model and dispose/invalidate this view on scope change.
 * This view cannot record, play bytes, write insights, send, publish, or invoke an agent.
 */
final class OwnerMeetingHistoryView extends LinearLayout {
    private static final int BG=0xff17141d, INK=0xfff5f0f7, MUTED=0xffd1c5d5, AMBER=0xffffcb86, LILAC=0xffd7bcff;
    private final OwnerMeetingHistory model;
    private final LinearLayout body;
    private final ScrollView scroll;
    private final ThreadPoolExecutor worker=new ThreadPoolExecutor(1,1,0L,TimeUnit.MILLISECONDS,new ArrayBlockingQueue<>(1));
    private long navigation; private Future<?> pending; private boolean closed;
    private Cursor listCursor;

    OwnerMeetingHistoryView(Context context,OwnerMeetingHistory model){
        super(context);this.model=Objects.requireNonNull(model);
        setOrientation(VERTICAL);setBackgroundColor(BG);setLayoutDirection(View.LAYOUT_DIRECTION_LOCALE);
        scroll=new ScrollView(context);scroll.setFillViewport(true);
        body=new LinearLayout(context);body.setOrientation(VERTICAL);body.setPadding(dp(16),dp(16),dp(16),dp(24));
        scroll.addView(body,new ScrollView.LayoutParams(LayoutParams.MATCH_PARENT,LayoutParams.WRAP_CONTENT));
        addView(scroll,new LayoutParams(LayoutParams.MATCH_PARENT,LayoutParams.MATCH_PARENT));
    }
    void open(){list(null);}
    /** Host must call on sign-out, owner/room change or invalidation from authoritative source. */
    void invalidateOwnerScope(){dispose();}
    private void dispose(){
        if(closed)return;closed=true;navigation++;
        if(pending!=null)pending.cancel(true);worker.shutdownNow();body.removeAllViews();
    }
    @Override protected void onDetachedFromWindow(){dispose();super.onDetachedFromWindow();}
    private int dp(int v){return Math.round(v*getResources().getDisplayMetrics().density);}
    private TextView words(String text,int sp,int color){
        TextView label=new TextView(getContext());label.setText(text);label.setTextSize(sp);label.setTextColor(color);
        label.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);label.setPadding(dp(2),dp(5),dp(2),dp(5));
        body.addView(label,new LayoutParams(LayoutParams.MATCH_PARENT,LayoutParams.WRAP_CONTENT));return label;
    }
    private TextView heading(String text){
        TextView v=words(text,23,INK);if(Build.VERSION.SDK_INT>=28)v.setAccessibilityHeading(true);
        v.setFocusable(true);v.setFocusableInTouchMode(true);v.requestFocus();scroll.post(()->scroll.scrollTo(0,0));return v;
    }
    private TextView copyText(String text){TextView v=words(text,17,INK);v.setTextIsSelectable(true);return v;}
    private void button(String text,Runnable click){
        Button b=new Button(getContext());b.setAllCaps(false);b.setText(text);b.setTextSize(16);b.setMinHeight(dp(48));
        b.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);b.setContentDescription(text);
        b.setOnClickListener(v->click.run());LayoutParams p=new LayoutParams(LayoutParams.MATCH_PARENT,LayoutParams.WRAP_CONTENT);p.topMargin=dp(5);body.addView(b,p);
    }
    private void reset(String title){body.removeAllViews();heading(title);}
    private interface Read<T>{T run()throws Exception;}
    private interface Render<T>{void apply(T result);}
    private <T> void load(String title,Read<T> read,Render<T> render){
        if(closed)return;long ticket=++navigation;
        if(pending!=null)pending.cancel(true);worker.purge();worker.getQueue().clear();
        reset(title);words("Loading private history…",16,MUTED);
        if(Build.VERSION.SDK_INT>=19)body.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        button("Cancel and return to meetings",()->list(null));
        pending=worker.submit(()->{
            try{
                T result=read.run();post(()->{if(!closed&&ticket==navigation){body.removeAllViews();render.apply(result);}});
            }catch(Exception ignored){
                post(()->{if(!closed&&ticket==navigation){reset("Meeting unavailable");
                    words("The record may have changed, been removed, or become unavailable. No saved detail is shown.",16,MUTED);
                    button("Reload meetings",()->list(null));}});
            }
        });
    }
    private void list(Cursor after){
        listCursor=after;
        load("Meetings",()->model.list(after),page->{
            heading("Meetings");words("Private, saved meeting records",16,MUTED);
            if(page.meetings().isEmpty())words("No meetings on this page.",17,MUTED);
            for(Summary row:page.meetings()){
                words(row.title(),19,AMBER);
                words(DateFormat.getDateTimeInstance(DateFormat.MEDIUM,DateFormat.SHORT).format(new Date(row.createdMs()))+" · "+duration(row.durationMs()),15,MUTED);
                words(capture(row.capture())+" · "+transcript(row.transcript())+" · "+agentStatus(row),15,MUTED);
                button("Open "+row.title(),()->detail(row.key(),Section.ORIGINAL,null));
            }
            if(after!=null)button("First page",()->list(null));
            if(page.next()!=null)button("Next meetings",()->list(page.next()));
        });
    }
    private void detail(Key exact,Section section,DetailCursor offset){
        load("Meeting details",()->model.detail(exact,section,offset),d->{
            Summary row=d.summary();heading(row.title());
            words(capture(row.capture())+" · "+duration(row.durationMs()),16,AMBER);
            words(row.audio()+" audio item(s) · "+row.photos()+" photo(s)",15,MUTED);
            button("Back to meetings",()->list(listCursor));
            button("Original capture",()->detail(row.key(),Section.ORIGINAL,null));
            button("Transcript",()->detail(row.key(),Section.TRANSCRIPT,null));
            button("Agent insights",()->detail(row.key(),Section.INSIGHTS,null));
            words(sectionTitle(section),20,LILAC);
            if(section==Section.ORIGINAL)words("Original evidence references and owner notes. Media stays private; playback is not connected here.",15,MUTED);
            if(section==Section.TRANSCRIPT)words(transcript(row.transcript())+" · "+transcriptSource(row.transcriptSource())+". Derived text is not original evidence and may contain errors.",15,MUTED);
            if(section==Section.INSIGHTS){
                words(agentStatus(row)+". Returned agent text is not verified fact. "+(row.ownerReviewed()?"Owner review recorded for this exact result.":"Review before relying on any statement or action."),15,MUTED);
            }
            if(d.lines().isEmpty())words("No content in this section yet.",17,MUTED);
            for(Line line:d.lines()){
                String anchor=line.startMs()<0?"Time unavailable":duration(line.startMs())+" – "+duration(line.endMs());
                words(label(line.kind())+" · "+anchor+(line.uncertain()?" · Uncertain":""),15,line.uncertain()?AMBER:MUTED);
                copyText(line.body());
                if(!line.evidence().isEmpty())words("Evidence references: "+line.evidence(),14,MUTED);
                if(line.kind()==Kind.ACTION_DRAFT)words("Draft only. Nothing has been sent or executed.",14,AMBER);
            }
            if(offset!=null)button("First "+sectionTitle(section).toLowerCase(Locale.ROOT)+" page",()->detail(row.key(),section,null));
            if(d.next()!=null)button("More "+sectionTitle(section).toLowerCase(Locale.ROOT),()->detail(row.key(),section,d.next()));
        });
    }
    private static String duration(long ms){long s=ms/1000;return String.format(Locale.ROOT,"%02d:%02d:%02d",s/3600,(s%3600)/60,s%60);}
    private static String sectionTitle(Section s){switch(s){case ORIGINAL:return "Original evidence";case TRANSCRIPT:return "Derived transcript";default:return "Agent insights";}}
    private static String capture(Capture c){switch(c){case SEALED:return "Capture sealed";case RECOVERY_REQUIRED:return "Recovery needed";default:return "Unsealed local capture";}}
    private static String transcript(Transcript t){switch(t){case READY:return "Transcript available";case PARTIAL:return "Partial transcript";case FAILED:return "Transcript failed";default:return "No transcript";}}
    private static String transcriptSource(TranscriptSource source){switch(source){case ON_DEVICE:return "On-device derived text";case AGENT:return "Agent-derived text";default:return "No transcript source";}}
    private static String label(Kind k){switch(k){case ACTION_DRAFT:return "Action draft";case AUDIO_REFERENCE:return "Audio reference";case PHOTO_REFERENCE:return "Photo reference";case TRANSCRIPT:return "Derived transcript";case NOTE:return "Owner note";case DECISION:return "Agent-reported decision";case QUESTION:return "Agent question";default:return "Agent observation";}}
}
