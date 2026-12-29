package com.inpersonmeetkit.app;

import android.animation.ValueAnimator;
import android.app.*;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.*;
import android.os.*;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.util.*;
import static com.inpersonmeetkit.app.LivingMeetingDemoState.*;

/** Native, memory-only fictional presentation route; intentionally has no capture/transport calls. */
public final class LivingMeetingDemoActivity extends Activity {
    private static final int BG=0xff100f17,PANEL=0xff211c2b,PANEL2=0xff2a2232,INK=0xfffff0e7,MUTED=0xffc0afc7,AMBER=0xffffb36e,LILAC=0xffd5aef5,BORDER=0xff65506e,GREEN=0xffb0e5bc;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private LivingMeetingDemoState state;
    private LinearLayout shell,page;
    private ScrollView scroll;
    private TextView timer,clockLine,previewClock;
    private Button previewButton;
    private SeekBar seek;
    private LivingMeetingDemoGraphics.WaveRing wave;
    private boolean resumed,reduceMotion;
    
    private static final class Retained {final LivingMeetingDemoState state;final boolean motion;Retained(LivingMeetingDemoState state,boolean motion){this.state=state;this.motion=motion;}}
    @Override public void onCreate(Bundle saved){super.onCreate(saved);
        Object prior=getLastNonConfigurationInstance();if(prior instanceof Retained){state=((Retained)prior).state;reduceMotion=((Retained)prior).motion;}else state=new LivingMeetingDemoState();
        getWindow().setStatusBarColor(BG);getWindow().setNavigationBarColor(BG);
        if(Build.VERSION.SDK_INT>=30)getWindow().setDecorFitsSystemWindows(false);else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE|View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN|View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        shell=new LinearLayout(this);shell.setOrientation(LinearLayout.VERTICAL);shell.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,new int[]{0xff281d33,BG,BG}));
        shell.setOnApplyWindowInsetsListener((v,insets)->{
            int l,t,r,b;if(Build.VERSION.SDK_INT>=30){android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());l=bars.left;t=bars.top;r=bars.right;b=bars.bottom;}
            else{l=insets.getSystemWindowInsetLeft();t=insets.getSystemWindowInsetTop();r=insets.getSystemWindowInsetRight();b=insets.getSystemWindowInsetBottom();}
            v.setPadding(l, t, r, b);return insets;
        });
        setContentView(shell);shell.requestApplyInsets();render(null,true);
    }
    @Override public Object onRetainNonConfigurationInstance(){return new Retained(state,reduceMotion);}
    @Override protected void onResume(){super.onResume();resumed=true;configureWave();handler.post(tick);}
    @Override protected void onPause(){resumed=false;handler.removeCallbacks(tick);state.stopPreview();configureWave();super.onPause();}
    @Override public void onBackPressed(){switch(state.screen()){
        case HOME:finish();break;case AGENTS:go(Screen.SETTINGS);break;case ACTION:go(Screen.REPLAY);break;default:go(Screen.HOME);
    }}
    private long now(){return SystemClock.elapsedRealtime();}
    private int dp(float v){return Math.round(v*getResources().getDisplayMetrics().density);}
    private boolean compact(){android.content.res.Configuration c=getResources().getConfiguration();return c.screenWidthDp<365||c.screenHeightDp<540||c.fontScale>=1.30f;}
    private boolean motion(){return resumed&&!reduceMotion&&ValueAnimator.areAnimatorsEnabled();}
    private void configureWave(){if(wave!=null)wave.configure(motion()&&state.phase()==Phase.RECORDING,state.phase()==Phase.PAUSED);}
    private final Runnable tick=new Runnable(){public void run(){if(!resumed)return;boolean changed=state.advance(now());state.tickPreview(now());if(changed&&(state.screen()==Screen.REPLAY||state.screen()==Screen.HOME||state.screen()==Screen.ACTION)){View focused=getCurrentFocus();Object tag=focused==null?null:focused.getTag();render(tag instanceof String?(String)tag:null,false);if(state.screen()==Screen.REPLAY)page.announceForAccessibility(sampleProgressAnnouncement());}else updateClock();handler.postDelayed(this,250);}};
    private String sampleProgressAnnouncement(){
        switch(state.handoff()){
            case REQUESTED:return "Fictional report ready. Simulating selected agent request.";
            case ACCEPTED:return "Fictional agent receipt.";
            case REVIEWING:return "Sample agent reviewing fictional evidence.";
            case INSIGHTS_READY:return "Sample agent insights ready.";
            default:return state.report()==Report.READY?"Fictional report ready. Nothing sent.":"Preparing fictional report.";
        }
    }
    private void updateClock(){
        Clock c=state.clock(now());if(timer!=null)setIfChanged(timer,format(c.active));
        if(clockLine!=null)setIfChanged(clockLine,"Active "+format(c.active)+"  ·  Breaks "+format(c.breaks)+(state.phase()==Phase.PAUSED?"  ·  Current break "+format(c.liveBreak):""));
        Clip clip=state.selectedClip();if(clip!=null&&previewClock!=null){setIfChanged(previewClock,format(state.previewPosition())+"  ·  Silent position only");if(seek!=null)seek.setProgress((int)Math.min(Integer.MAX_VALUE,state.previewPosition()-clip.start));if(previewButton!=null)setIfChanged(previewButton,state.previewPlaying()?"Ⅱ Pause preview":"▶ Preview");}
    }
    private void setIfChanged(TextView v,String value){if(!value.contentEquals(v.getText()))v.setText(value);}
    private GradientDrawable shape(int a,int b,int stroke,int radius){GradientDrawable d=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{a,b});d.setCornerRadius(dp(radius));if(stroke!=0)d.setStroke(dp(1),stroke);return d;}
    private LinearLayout column(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);return l;}
    private void add(LinearLayout p,View v,int margin){LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(margin);p.addView(v,lp);}
    private TextView text(String value,float sp,int color,boolean bold){TextView t=new TextView(this);t.setText(value);t.setTextSize(sp);t.setTextColor(color);if(bold)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);t.setLineSpacing(dp(3),1f);t.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);return t;}
    private TextView eyebrow(String value){TextView t=text(value.toUpperCase(Locale.ROOT),12,LILAC,true);t.setLetterSpacing(.08f);return t;}
    private TextView heading(String value,boolean editorial){TextView t=text(value,editorial?31:26,INK,!editorial);if(editorial)t.setTypeface(Typeface.create("serif",Typeface.NORMAL));t.setLineSpacing(0,1.04f);t.setTag("heading");t.setFocusableInTouchMode(true);if(Build.VERSION.SDK_INT>=28)t.setAccessibilityHeading(true);return t;}
    private void section(String eyebrow,String title,boolean editorial){add(page,eyebrow(eyebrow),7);add(page,heading(title,editorial),12);}
    private void paragraph(LinearLayout p,String value){add(p,text(value,16,MUTED,false),10);}
    private LinearLayout card(LinearLayout parent){LinearLayout content=column();content.setPadding(dp(16),dp(15),dp(16),dp(15));content.setBackground(shape(PANEL2,0xff181520,BORDER,20));add(parent,content,12);return content;}
    private LinearLayout notice(LinearLayout parent,String value,boolean positive){LinearLayout c=column();c.setPadding(dp(12),dp(10),dp(12),dp(10));c.setBackground(shape(positive?0xff202f27:0xff3b2937,positive?0xff18251c:0xff241c2b,positive?0xff42654b:BORDER,13));add(c,text(value,14,positive?GREEN:INK,false),0);add(parent,c,10);return c;}
    private Button button(String title,String tag,boolean primary,boolean enabled,Runnable action){
        Button b=new Button(this);b.setText(title);b.setTag(tag);b.setAllCaps(false);b.setTextSize(15);b.setTypeface(Typeface.DEFAULT,Typeface.BOLD);b.setTextColor(primary?0xff25160f:INK);b.setMinHeight(dp(52));b.setMinimumHeight(dp(52));b.setMinWidth(dp(48));b.setMinimumWidth(dp(48));b.setPadding(dp(10),dp(8),dp(10),dp(8));b.setBackgroundTintList(null);
        StateListDrawable bg=new StateListDrawable();bg.addState(new int[]{android.R.attr.state_focused},shape(primary?0xffffcfa5:0xff513b62,primary?0xffffbc82:0xff2b2135,LILAC,15));bg.addState(new int[]{android.R.attr.state_pressed},shape(primary?0xffffd39e:0xff47354f,primary?0xffffb36e:0xff33263c,LILAC,15));bg.addState(new int[]{},shape(primary?0xffffc685:0xff392b44,primary?0xffff954f:PANEL,primary?0xffffc98c:BORDER,15));
        b.setBackground(bg);b.setEnabled(enabled);b.setAlpha(enabled?1f:.45f);b.setOnClickListener(v->action.run());return b;
    }
    private void buttonTo(LinearLayout p,String title,String tag,boolean primary,boolean enabled,Runnable action){add(p,button(title,tag,primary,enabled,action),9);}
    private void row(LinearLayout parent,Button... buttons){
        if(compact()){for(Button b:buttons)add(parent,b,8);return;}
        LinearLayout r=new LinearLayout(this);r.setOrientation(LinearLayout.HORIZONTAL);for(int i=0;i<buttons.length;i++){LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1f);if(i>0)lp.leftMargin=dp(7);r.addView(buttons[i],lp);}add(parent,r,10);
    }
    private void render(String focus,boolean newPage){
        final int oldScroll=scroll==null?0:scroll.getScrollY();if(wave!=null)wave.configure(false,false);wave=null;timer=null;clockLine=null;seek=null;previewClock=null;previewButton=null;
        shell.removeAllViews();
        scroll=new ScrollView(this);scroll.setFillViewport(true);scroll.setClipToPadding(false);shell.addView(scroll,new LinearLayout.LayoutParams(-1,0,1f));
        page=column();page.setPadding(dp(17),dp(10),dp(17),dp(18));FrameLayout.LayoutParams rootParams=new FrameLayout.LayoutParams(-1,-2);scroll.addView(page,rootParams);
        mast();
        switch(state.screen()){
            case HOME:home();break;case SETTINGS:settings();break;case AGENTS:agents();break;case CONSENT:consent();break;
            case CAPTURE:capture();break;case REPLAY:replay();break;case ACTION:action();break;
        }
        add(page,text("FICTIONAL DEMO · no recording, upload, external action, or agent connection.",12,MUTED,true),0);
        updateClock();configureWave();
        final View requested=focus==null?null:shell.findViewWithTag(focus);
        scroll.post(()->{scroll.scrollTo(0,newPage?0:oldScroll);if(requested!=null&&requested.isEnabled())requested.requestFocus();});
    }
    private void mast(){
        LinearLayout top=column();TextView brand=text("◉ MeetKit",24,AMBER,true);brand.setLetterSpacing(-.05f);add(top,brand,2);add(top,text("LIVING MEETING · DEMO ONLY",12,LILAC,true),6);
        paragraph(top,"No microphone, camera or real agent is used.");
        if(state.screen()!=Screen.HOME)buttonTo(top,"Home","home",false,true,()->go(Screen.HOME));if(state.screen()==Screen.HOME)buttonTo(top,"Settings","settings",false,true,()->go(Screen.SETTINGS));
        add(page,top,4);
        if(state.live()||state.phase()==Phase.SEALED){
            row(page,button("01 Capture","stage-capture",state.screen()==Screen.CAPTURE,state.live(),()->go(Screen.CAPTURE)),
                button("02 Replay","stage-replay",state.screen()==Screen.REPLAY,state.phase()==Phase.SEALED,()->go(Screen.REPLAY)),
                button("03 Agent","stage-agent",state.screen()==Screen.ACTION,state.handoff()==Handoff.INSIGHTS_READY,()->go(Screen.ACTION)));
        }
    }
    private void go(Screen s){if(state.navigate(s))render("heading",true);}
    private void home(){
        section("Your meeting, in motion","The conversation\ncomes alive.",true);
        FrameLayout orb=new FrameLayout(this);LivingMeetingDemoGraphics.WaveRing visual=new LivingMeetingDemoGraphics.WaveRing(this);visual.configure(false,false);orb.addView(visual,new FrameLayout.LayoutParams(-1,-1));
        TextView slogan=text("Make it\nmatter.",28,AMBER,true);slogan.setTypeface(Typeface.create("serif",Typeface.BOLD));slogan.setGravity(Gravity.CENTER);FrameLayout.LayoutParams center=new FrameLayout.LayoutParams(-1,-1);orb.addView(slogan,center);
        LinearLayout.LayoutParams op=new LinearLayout.LayoutParams(dp(compact()?210:246),dp(compact()?210:246));op.gravity=Gravity.CENTER_HORIZONTAL;op.bottomMargin=dp(12);page.addView(orb,op);
        paragraph(page,"Capture fictional moments, replay evidence, and see how a selected sample agent returns useful work. All actions stay in this demo.");
        if(state.live())buttonTo(page,"Continue simulated meeting","continue",true,true,()->go(Screen.CAPTURE));
        else if(state.phase()==Phase.SEALED){buttonTo(page,"Open sample report","open-report",true,true,()->go(Screen.REPLAY));buttonTo(page,"Reset demo meeting","reset",false,true,()->{state=state.resetMeeting();render("heading",true);});}
        else {buttonTo(page,"Try a sample meeting","start-owner",true,true,()->{state.openConsent();render("heading",true);});buttonTo(page,"Open sample agent request","start-agent",false,true,this::agentRequest);}
        LinearLayout c=card(page);add(c,eyebrow("One meeting · three experiences"),8);add(c,text("Capture moments",17,INK,true),7);add(c,text("Replay the evidence",17,INK,true),7);add(c,text("Review insights returned by your selected agent",17,INK,true),0);
    }
    private void settings(){
        section("Demo account settings","Settings",true);
        LinearLayout c=card(page);add(c,eyebrow("Connections"),6);add(c,text("Agents",22,INK,true),6);paragraph(c,"Configure sample connections once, choose a default, and select existing agents for meetings. No real credentials or connections are created.");
        buttonTo(c,"Agents","agents",true,true,()->go(Screen.AGENTS));
        LinearLayout motionCard=card(page);CheckBox motion=new CheckBox(this);motion.setText("Reduce motion");motion.setTextSize(16);motion.setTextColor(INK);motion.setMinHeight(dp(48));motion.setChecked(reduceMotion);motion.setOnCheckedChangeListener((b,checked)->{reduceMotion=checked;configureWave();});add(motionCard,motion,0);paragraph(motionCard,"System disabled-animation preferences are also respected.");
    }
    private void agents(){
        section("Settings / Agents","Choose your default agent",true);
        paragraph(page,"These are fictional configured connections in this demo. Settings is separate from meeting choices.");
        for(Agent a:Agent.values())if(a!=Agent.LOCAL){
            LinearLayout c=card(page);boolean configured=state.configuredAgents().contains(a);add(c,text(a.label,20,INK,true),5);
            paragraph(c,configured?(a==state.defaultAgent()?"Configured (fictional) · DEFAULT":"Configured (fictional)"):"Not configured in this demo.");
            if(!configured)buttonTo(c,"Add "+a.label,"add-"+a.name(),false,true,()->{state.configureAgent(a);render("heading",false);});
            else if(a!=state.defaultAgent())buttonTo(c,"Set as default","default-"+a.name(),true,true,()->{state.chooseDefaultAgent(a);render("heading",false);});
            else notice(c,"Default for future owner-started meetings.",true);
        }
        buttonTo(page,"Back to Settings","settings-back",false,true,()->go(Screen.SETTINGS));
    }
    private List<Agent> configured(boolean includeLocal){ArrayList<Agent> a=new ArrayList<>();if(includeLocal)a.add(Agent.LOCAL);a.addAll(state.configuredAgents());return a;}
    private void chooseConfigured(String title,Agent preset,boolean local,java.util.function.Consumer<Agent> result){
        List<Agent> list=configured(local);String[] labels=new String[list.size()];for(int i=0;i<list.size();i++)labels[i]=list.get(i).label+(list.get(i)==state.defaultAgent()?" · default":"");final int[] choice={Math.max(0,list.indexOf(preset))};
        new AlertDialog.Builder(this).setTitle(title).setSingleChoiceItems(labels,choice[0],(d,w)->choice[0]=w).setNegativeButton("Cancel",null).setPositiveButton("Select",(d,w)->result.accept(list.get(choice[0]))).show();
    }
    private void agentRequest(){chooseConfigured("Verified sample initiating agent",state.defaultAgent(),false,selected->{state.openAgentRequest(selected);render("heading",true);});}
    private EditText input(String hint,String value,int max,boolean multi){
        EditText e=new EditText(this);e.setTextColor(INK);e.setHintTextColor(MUTED);e.setTextSize(16);e.setHint(hint);e.setContentDescription(hint);e.setText(value);e.setMinHeight(dp(52));e.setPadding(dp(12),dp(8),dp(12),dp(8));e.setBackground(shape(0xff1c1723,0xff1a1620,BORDER,12));e.setFilters(new InputFilter[]{new InputFilter.LengthFilter(max)});e.setSingleLine(!multi);if(multi)e.setMinLines(3);return e;
    }
    private void consent(){
        section("Before the sample begins",state.origin()==Origin.AGENT_REQUESTED?"Review agent request":"Start a meeting",true);
        if(state.origin()==Origin.AGENT_REQUESTED)notice(page,"Fictional verified request from "+state.initiatingAgent().label+". Nothing starts until you confirm. Any optional return goes to this initiating agent.",true);
        else paragraph(page,"Owner-started sample. The production app would request participant consent before using the microphone; this demo does not request permissions.");
        LinearLayout c=card(page);add(c,text("Sample meeting title",15,INK,true),4);EditText e=input("Sample meeting title",state.title(),120,false);add(c,e,12);
        e.addTextChangedListener(new TextWatcher(){public void beforeTextChanged(CharSequence s,int st,int n,int a){}public void onTextChanged(CharSequence s,int st,int before,int count){state.setTitle(s.toString());}public void afterTextChanged(Editable s){}});
        add(c,eyebrow("Agent for the optional handoff"),6);add(c,text(state.agent().label,20,INK,true),6);paragraph(c,state.origin()==Origin.AGENT_REQUESTED?"Fixed to the initiating configured agent. No silent transfer.":"Selected from Settings → Agents. No configuration during this meeting.");
        if(state.origin()==Origin.OWNER)buttonTo(c,"Choose existing agent","choose-agent",false,true,()->chooseConfigured("Select an existing sample agent",state.agent(),true,selected->{state.chooseAgent(selected);render("heading",false);}));
        CheckBox auto=new CheckBox(this);auto.setText("Automatically hand off the fictional report when ready");auto.setTextSize(16);auto.setTextColor(INK);auto.setMinHeight(dp(52));auto.setChecked(state.autoHandoff());auto.setEnabled(state.agent()!=Agent.LOCAL);auto.setOnCheckedChangeListener((b,checked)->state.setAutoHandoff(checked));add(c,auto,8);
        paragraph(c,"Off by default. If selected, the scope is fictional summary and selected evidence references only. No files are sent.");
        CheckBox confirm=new CheckBox(this);confirm.setText("I understand this is fictional and no recording will begin.");confirm.setTextSize(16);confirm.setTextColor(INK);confirm.setMinHeight(dp(52));confirm.setChecked(state.consent());add(page,confirm,10);
        Button start=button("Start demo meeting","start-demo",true,state.consent(),()->{if(state.start(now()))render("heading",true);});add(page,start,10);
        confirm.setOnCheckedChangeListener((b,checked)->{state.setConsent(checked);start.setEnabled(checked);start.setAlpha(checked?1f:.45f);});
    }
    private void capture(){
        boolean paused=state.phase()==Phase.PAUSED;add(page,text(paused?"Ⅱ PAUSED SAMPLE · NO MIC":"● SIMULATED RECORDING",14,paused?AMBER:0xffffa395,true),7);
        add(page,heading(state.title(),false),8);paragraph(page,state.origin()==Origin.AGENT_REQUESTED?"Requested by "+state.initiatingAgent().label:state.autoHandoff()?("Automatic sample transfer opted in · "+state.agent().label):"Local-only sample until you choose to send");
        ring();clockLine=text("",14,MUTED,true);clockLine.setGravity(Gravity.CENTER);add(page,clockLine,9);
        if(paused)notice(page,"Active time frozen. No microphone; new fictional moments belong to this sample break.",true);else paragraph(page,"Illustrative waveform, not a microphone signal.");
        LinearLayout dock=compact()?page:column();if(!compact()){dock.setPadding(dp(16),dp(10),dp(16),dp(8));dock.setBackground(shape(PANEL2,PANEL,BORDER,18));shell.addView(dock,new LinearLayout.LayoutParams(-1,-2));}
        row(dock,button("▧ Sample photo","photo",false,true,()->addMoment(Kind.PHOTO,"Added sample whiteboard","photo")),button("▤ Note","note",false,true,this::note),button("✦ Mark","mark",false,true,()->addMoment(Kind.HIGHLIGHT,"Sample highlight","mark")));
        row(dock,button(paused?"▶ Resume":"Ⅱ Pause","pause",false,true,()->{if(paused)state.resume(now());else state.pause(now());render("pause",false);page.announceForAccessibility(paused?"Sample resumed; no microphone.":"Sample paused. Active time frozen.");}),button("■ Finish demo","finish",true,true,()->{if(state.finish(now()))render("heading",true);}));
        LinearLayout moments=card(page);add(moments,eyebrow("Moments · "+state.moments().size()+" samples"),8);List<Moment> latest=state.moments();for(int i=latest.size()-1;i>=0;i--)momentButton(moments,latest.get(i),false);
    }
    private void ring(){
        int width=Math.min(316,getResources().getConfiguration().screenWidthDp-40);if(compact())width=Math.min(208,width);
        FrameLayout wrap=new FrameLayout(this);wave=new LivingMeetingDemoGraphics.WaveRing(this);wrap.addView(wave,new FrameLayout.LayoutParams(-1,-1));
        LinearLayout.LayoutParams r=new LinearLayout.LayoutParams(dp(width),dp(width));r.gravity=Gravity.CENTER_HORIZONTAL;r.bottomMargin=dp(4);page.addView(wrap,r);
        timer=text("",compact()?42:38,INK,true);timer.setTypeface(Typeface.create("serif",Typeface.NORMAL));timer.setGravity(Gravity.CENTER);timer.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_NONE);
        TextView caption=text("Sample active time",12,MUTED,false);caption.setGravity(Gravity.CENTER);
        if(compact()){add(page,timer,0);add(page,caption,6);}else{
            LinearLayout center=column();center.setGravity(Gravity.CENTER);add(center,timer,0);add(center,caption,0);FrameLayout.LayoutParams pos=new FrameLayout.LayoutParams(dp(184),-2,Gravity.CENTER);wrap.addView(center,pos);
            List<Moment> items=state.moments();int[] grav={Gravity.TOP|Gravity.LEFT,Gravity.TOP|Gravity.RIGHT,Gravity.BOTTOM|Gravity.LEFT,Gravity.BOTTOM|Gravity.RIGHT};
            for(int n=0;n<Math.min(4,items.size());n++){Moment m=items.get(Math.max(0,items.size()-4)+n);Button badge=button(m.kindText()+"\n"+format(m.activeMs),"orbit-"+m.id,false,true,()->peek(m));badge.setTextSize(11);badge.setMinHeight(dp(54));badge.setPadding(dp(4),dp(4),dp(4),dp(4));badge.setFocusable(false);badge.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);FrameLayout.LayoutParams bp=new FrameLayout.LayoutParams(dp(70),-2,grav[n]);bp.setMargins(dp(1),dp(8),dp(1),dp(8));wrap.addView(badge,bp);}
        }
    }
    private void addMoment(Kind kind,String label,String focus){if(state.add(kind,label,now())!=null)render(focus,false);else toast("Sample moment limit reached.");}
    private void note(){
        EditText field=input("Fictional note only","",240,true);LinearLayout c=column();c.setPadding(dp(20),dp(12),dp(20),dp(12));add(c,field,0);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Sample note").setMessage("Use fictional text only. Stored in demo memory.").setView(c).setNegativeButton("Cancel",null).setPositiveButton("Save sample note",null).create();
        dialog.setOnShowListener(d->dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{Moment m=state.add(Kind.NOTE,field.getText().toString(),now());if(m==null){field.setError("Enter a short fictional note");return;}dialog.dismiss();render("note",false);}));dialog.show();
    }
    private void momentButton(LinearLayout parent,Moment m,boolean replay){Button b=button(format(m.activeMs)+"  ·  "+m.kindText()+"\n"+m.label+" · "+m.timingText(),"moment-"+m.id,false,true,()->{if(replay){if(state.select(m.id))render("heading",true);}else peek(m);});b.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);if(replay&&state.selected()!=null&&m.id.equals(state.selected().id))b.setSelected(true);add(parent,b,7);}
    private void peek(Moment m){new AlertDialog.Builder(this).setTitle(m.label).setMessage(m.kindText()+" · "+format(m.activeMs)+" active time\n"+m.timingText()+(m.quote==null?"\nNo verified linked audio.":"\n“"+m.quote+"” · fictional quote")).setPositiveButton("Close",null).show();}
    private void replay(){
        section("Sample sealed · fictional report","Replay the moment.",true);handoffCard();
        if(state.report()!=Report.READY){paragraph(page,"Preparing a fictional sample report. No real transcription or analysis is running.");return;}
        Clock c=state.clock(now());clockLine=text("Active "+format(c.active)+" · Breaks "+format(c.breaks),14,MUTED,true);add(page,clockLine,10);
        Moment item=state.selected();if(item!=null){LinearLayout card=card(page);add(card,eyebrow(item.kindText()+" · "+format(item.activeMs)),7);add(card,text(item.label,22,INK,true),9);
            if(item.kind==Kind.PHOTO){LivingMeetingDemoGraphics.Whiteboard whiteboard=new LivingMeetingDemoGraphics.Whiteboard(this);int height=Math.round(Math.max(190,getResources().getConfiguration().screenWidthDp-70)*.50f);card.addView(whiteboard,new LinearLayout.LayoutParams(-1,dp(height)));paragraph(card,"Fictional whiteboard: sign-up → onboarding → activation. No camera capture.");}
            if(item.quote!=null){TextView quote=text("“"+item.quote+"”",21,LILAC,false);quote.setTypeface(Typeface.create("serif",Typeface.NORMAL));quote.setPadding(dp(11),dp(8),dp(11),dp(8));quote.setBackground(shape(0xff302237,0xff251d2f,BORDER,12));add(card,quote,10);}else paragraph(card,item.timing==Timing.BREAK?"During sample break. No linked audio.":"No verified linked audio or transcript. Timing is illustrative.");
            Clip clip=state.selectedClip();if(clip!=null){
                paragraph(card,"Illustrative clip "+format(clip.start)+"–"+format(clip.end)+" · silent preview");
                seek=new SeekBar(this);seek.setMax((int)(clip.end-clip.start));seek.setMinHeight(dp(48));seek.setProgressTintList(ColorStateList.valueOf(AMBER));seek.setThumbTintList(ColorStateList.valueOf(AMBER));seek.setContentDescription("Silent sample clip seek position");add(card,seek,3);
                previewClock=text("",14,MUTED,true);add(card,previewClock,8);
                seek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onStartTrackingTouch(SeekBar s){}public void onStopTrackingTouch(SeekBar s){}public void onProgressChanged(SeekBar s,int progress,boolean fromUser){if(fromUser){state.seek(clip.start+progress,now());updateClock();}}});
                previewButton=button("▶ Preview","preview",true,true,()->{state.togglePreview(now());updateClock();});
                row(card,button("−15s","back15",false,true,()->{state.seek(state.previewPosition()-15000,now());updateClock();}),previewButton,button("+15s","next15",false,true,()->{state.seek(state.previewPosition()+15000,now());updateClock();}));
            }
        }
        LinearLayout timeline=card(page);add(timeline,eyebrow("Evidence timeline"),7);paragraph(timeline,"Sample break · "+format(c.breaks));for(Moment m:state.moments())momentButton(timeline,m,true);
        if(state.handoff()==Handoff.INSIGHTS_READY)buttonTo(page,"See sample agent insights","insights",true,true,()->go(Screen.ACTION));
    }
    private void handoffCard(){
        LinearLayout box=card(page);box.setTag("handoff");add(box,eyebrow("The agent handoff"),6);
        add(box,text("1 · Local sample sealed ✓",16,GREEN,true),5);
        add(box,text(state.report()==Report.READY?"2 · Fictional report ready ✓":"2 · Preparing fictional report…",16,state.report()==Report.READY?GREEN:AMBER,true),7);
        switch(state.handoff()){
            case IDLE:
                paragraph(box,"3 · No agent request. Nothing is sent.");
                if(state.report()==Report.READY)buttonTo(box,state.origin()==Origin.AGENT_REQUESTED?"Send back to agent":"Send to agent","send-agent",true,true,this::manualSend);
                break;
            case REQUESTED:add(box,text("3 · Simulating request to "+state.handoffAgent().label,16,AMBER,true),8);break;
            case ACCEPTED:add(box,text("3 · Fictional receipt from "+state.handoffAgent().label+" ✓",16,GREEN,true),8);break;
            case REVIEWING:add(box,text("3 · Fictional receipt ✓ · Sample agent reviewing evidence…",16,LILAC,true),8);break;
            case INSIGHTS_READY:
                add(box,text("3 · Sample agent insights ready ✓",17,GREEN,true),8);paragraph(box,state.handoffAgent().label+" · evidence-backed fictional response. No actual agent received anything.");buttonTo(box,"Review sample insights","review-insights",true,true,()->go(Screen.ACTION));break;
        }
        notice(box,"DEMO scope: fictional summary + selected evidence references. No media files, external connection or real notification.",false);
    }
    private void manualSend(){
        if(state.origin()==Origin.AGENT_REQUESTED){confirmSend(state.initiatingAgent());return;}
        Agent desired=state.agent()==Agent.LOCAL?state.defaultAgent():state.agent();chooseConfigured("Choose a configured agent",desired,false,this::confirmSend);
    }
    private void confirmSend(Agent target){
        new AlertDialog.Builder(this).setTitle(state.origin()==Origin.AGENT_REQUESTED?"Send back to agent":"Send to agent")
            .setMessage("Fictional recipient: "+target.label+"\nScope: sample summary and selected evidence references. No recording, photo file, actual connection, or notification. This only advances the demonstration.")
            .setNegativeButton("Cancel",null).setPositiveButton("Confirm sample handoff",(d,w)->{if(state.send(target,true,now()))render("handoff",false);}).show();
    }
    private void action(){
        section("Returned by "+state.handoffAgent().label,"The meeting is over.\nThe work begins.",true);
        paragraph(page,"Fictional insights returned after the simulated handoff. Evidence below links to seeded sample moments. Nothing has been created or sent.");
        LinearLayout summary=card(page);add(summary,eyebrow("Sample agent insights"),6);add(summary,text("Decision · validate onboarding first",21,INK,true),8);paragraph(summary,"The sample whiteboard and the fictional decision both support reviewing onboarding before adding features.");
        row(page,button("▧ Whiteboard · 19:02","source-photo",false,true,()->{state.select("photo-1");render("heading",true);}),button("✓ Decision · 21:32","source-decision",false,true,()->{state.select("note-2");render("heading",true);}));
        LivingMeetingDemoGraphics.Bridge bridge=new LivingMeetingDemoGraphics.Bridge(this);page.addView(bridge,new LinearLayout.LayoutParams(-1,dp(42)));
        LinearLayout draft=card(page);add(draft,eyebrow("Fictional draft · not created"),7);TextView h=text(state.draftTitle(),28,INK,false);h.setTypeface(Typeface.create("serif",Typeface.NORMAL));add(draft,h,9);
        paragraph(draft,state.draftText());notice(draft,"Needs owner  ·  No deadline specified",false);
        if(state.draftStatus()==DraftStatus.DISMISSED_LOCAL)notice(page,"Sample draft dismissed locally. Nothing sent.",true);else{
            if(state.draftStatus()==DraftStatus.REVIEWED_LOCAL)notice(page,"Reviewed sample draft kept only in memory. Nothing sent.",true);
            buttonTo(page,state.draftStatus()==DraftStatus.REVIEWED_LOCAL?"Edit sample draft":"Review draft","review-draft",true,true,this::reviewDraft);
            buttonTo(page,"Dismiss sample draft","dismiss-draft",false,true,()->{state.dismissDraft();render("heading",false);});
        }
        buttonTo(page,"Return to sample replay","back-replay",false,true,()->go(Screen.REPLAY));
    }
    private void reviewDraft(){
        LinearLayout c=column();c.setPadding(dp(18),dp(10),dp(18),dp(8));EditText title=input("Fictional draft title",state.draftTitle(),120,false),body=input("Fictional draft text",state.draftText(),1000,true);add(c,title,10);add(c,body,8);ScrollView sc=new ScrollView(this);sc.addView(c);
        AlertDialog d=new AlertDialog.Builder(this).setTitle("Review sample draft").setMessage("Edit fictional text. Keep local only, no external action.").setView(sc).setNegativeButton("Cancel",null).setPositiveButton("Keep sample draft",null).create();
        d.setOnShowListener(v->d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(w->{if(!state.keepDraft(title.getText().toString(),body.getText().toString())){title.setError("Both fields are required");return;}d.dismiss();render("review-draft",false);}));d.show();
    }
    private void toast(String value){Toast.makeText(this,value,Toast.LENGTH_SHORT).show();}
}
