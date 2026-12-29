package com.inpersonmeetkit.app;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Rect;
import android.graphics.BitmapFactory;
import android.graphics.drawable.GradientDrawable;
import android.view.View;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.text.InputType;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import java.util.function.BooleanSupplier;

public class MainActivity extends Activity {
    private static final ExecutorService IO=Executors.newSingleThreadExecutor();
    private static final ExecutorService PLAYBACK=Executors.newSingleThreadExecutor();
    private static final ExecutorService RECONCILE=Executors.newSingleThreadExecutor();
    private static final AtomicBoolean operation=new AtomicBoolean();
    private final Handler handler=new Handler(Looper.getMainLooper());
    private LinearLayout layout,root,capturePanel,meetingsPanel,agentsPanel,historyRows;private TextView status,recent;
    private final HistoryFocusEpoch historyFocus=new HistoryFocusEpoch();
    private ScrollView scroll;private Button captureNav,meetingsNav,agentsNav;private int tab=0;private String historySignature="";
    private static final int BG=0xff0f0e15, SURFACE=0xff252230, INK=0xfff8f1ea, MUTED=0xffd7cedf, AMBER=0xffffa24e;
    private EditText title,endpoint,token,note;private CheckBox consent,share;private Button start,pause,photo,mark,saveNote,finish,saveConfig,retry,history,review,resolvePhoto;
    private String pendingMeeting,pendingPhoto,exportMeeting;
    private LegacyStartGesture startGesture;private LegacyStartGesture.Tap pendingStartTap;private boolean captureForeground;
    private boolean visible,refreshing;private String activeId="",activeState="",activePhotoId="";private long lastCommand=0;
    private LinearLayout meetingList,selectedPanel,selectedRows;private TextView selectedHeading,selectedStatus,selectedRange;
    private Button selectedPrev,selectedNext,selectedRefresh,selectedExport;
    private String selectedMeeting="";private long selectionGeneration=0;private final SelectedMediaFence selectedMediaFence=new SelectedMediaFence();
    private String pendingSelectedRefresh="";private AlertDialog selectedMediaDialog;private LegacySelectedMeeting selectedDetail;private int selectedPage=0;
    private int historyPage=0;private List<JSONObject> meetings=Collections.emptyList();private boolean historyTruncated;
    private long historyRequest=0,historyLoaded=-1;private Button previousPage,nextPage;
    private TextView uploadDestination;private String verifiedOrigin="",verifiedKey="",consentedOrigin="",consentedKey="";
    private boolean uploadVerified;
    private ProductPreferences savedPreferences=ProductPreferences.empty(),draftPreferences=ProductPreferences.empty();
    private TextView preferenceSummary,preferenceHelp;private EditText agentName;private Button addAgent,removeAgent,savePreferences;
    private Spinner agentChoice,languageChoice;private boolean bindingPreferences;
    private static final AtomicBoolean playbackActive=new AtomicBoolean();
    private static final AtomicInteger playbackGeneration=new AtomicInteger();private static MediaPlayer player; // playback worker only

    @Override public void onCreate(Bundle b){super.onCreate(b);
        if(b!=null){pendingMeeting=b.getString("pendingMeeting");pendingPhoto=b.getString("pendingPhoto");exportMeeting=b.getString("exportMeeting");}
        scroll=new ScrollView(this);scroll.setFillViewport(true);
        root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(dp(16),dp(20),dp(16),dp(24));root.setBackgroundColor(BG);root.setLayoutDirection(View.LAYOUT_DIRECTION_LOCALE);scroll.addView(root);
        LinearLayout shell=new LinearLayout(this);shell.setOrientation(LinearLayout.VERTICAL);shell.setBackgroundColor(BG);shell.setLayoutDirection(View.LAYOUT_DIRECTION_LOCALE);
        layout=shell;pause=button("Pause microphone",this::toggle);pause.setVisibility(View.GONE);
        shell.addView(scroll,new LinearLayout.LayoutParams(-1,0,1f));setContentView(shell);
        layout=root;TextView header=heading("MeetMeKit");header.setTextSize(26);label("Your private meeting record");
        status=label("Checking local capture…");status.setTextSize(18);status.setPadding(dp(12),dp(16),dp(12),dp(16));status.setBackground(card(SURFACE,0xff64566d));status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        captureNav=button("Capture",()->showTab(0,true));meetingsNav=button("Meetings",()->showTab(1,true));agentsNav=button("Settings · Agents",()->showTab(2,true));
        capturePanel=panel();layout=capturePanel;heading("Living meeting");label("Start only with everyone's consent. The microphone state above is based on the recorder, not an animation.");
        label(Build.VERSION.SDK_INT<29?"Verified recording requires Android 10 or later. Existing local records remain accessible.":"Continuous segments are limited to 60 minutes or 64 MB. Pause and resume for longer meetings. An interrupted segment stays local for review.");
        preferenceSummary=label("");title=field("Meeting title (optional)",false);title.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(240)});consent=new CheckBox(this);consent.setText("Everyone agrees to recording and photos");styleCheck(consent);layout.addView(consent);
        uploadDestination=label("No verified private server. This meeting stays local.");
        uploadDestination.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        share=new CheckBox(this);share.setText("Allow automatic upload for this meeting");styleCheck(share);share.setSaveEnabled(false);layout.addView(share);
        share.setOnCheckedChangeListener((v,checked)->{
            consentedOrigin=checked&&uploadVerified?verifiedOrigin:"";consentedKey=checked&&uploadVerified?verifiedKey:"";
            if(checked&&!uploadVerified)share.setChecked(false);
        });
        start=button("Start meeting",this::startMeeting);start.setBackgroundTintList(android.content.res.ColorStateList.valueOf(AMBER));start.setTextColor(BG);
        photo=button("Take photo",this::camera);mark=button("Mark important moment",()->add("highlight","Important moment"));
        note=field("Quick note",false);note.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});saveNote=button("Save note",()->{String value=note.getText().toString().trim();if(!value.isEmpty())add("note",value);});
        finish=button("Finish meeting",this::finishMeeting);review=button("Review interrupted local media",()->reviewMeeting(activeId,true));
        resolvePhoto=button("Resolve pending photo locally",this::resolvePendingPhoto);
        meetingsPanel=panel();meetingList=new LinearLayout(this);meetingList.setOrientation(LinearLayout.VERTICAL);meetingsPanel.addView(meetingList);layout=meetingList;heading("Previous meetings");recent=label("Open this tab to load your local meeting records.");historyRows=new LinearLayout(this);historyRows.setOrientation(LinearLayout.VERTICAL);layout.addView(historyRows);
        previousPage=button("Previous page",()->changeHistoryPage(-1));nextPage=button("Next page",()->changeHistoryPage(1));
        previousPage.setEnabled(false);nextPage.setEnabled(false);
        history=button("Refresh local meetings",this::requestHistory);
        label("Saved local meetings only. Connected owner history and agent insights are not available yet. No sample records are shown here.");
        selectedPanel=new LinearLayout(this);selectedPanel.setOrientation(LinearLayout.VERTICAL);meetingsPanel.addView(selectedPanel);selectedPanel.setVisibility(View.GONE);layout=selectedPanel;
        button("Back to previous meetings",this::closeSelectedMeeting);
        selectedHeading=heading("Selected meeting");selectedStatus=label("");selectedStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        selectedRefresh=button("Refresh selected meeting",()->loadSelectedMeeting(selectedMeeting,false));
        heading("Original evidence");label("Saved labels are from local metadata; media bytes are not verified by this screen.");selectedRange=label("");selectedRange.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);selectedRows=new LinearLayout(this);selectedRows.setOrientation(LinearLayout.VERTICAL);selectedPanel.addView(selectedRows);
        selectedPrev=button("Previous evidence page",()->changeEvidencePage(-1));selectedNext=button("Next evidence page",()->changeEvidencePage(1));
        selectedExport=button("Export local ZIP",()->{if(selectedDetail!=null&&currentSelection(selectedDetail.id,selectionGeneration)&&!operation.get())export(selectedMeeting);});
        heading("Transcript");label("Unavailable — no verified transcript for this legacy record.");
        heading("Agent review");label("No verified returned insights, actions or agent conversation for this legacy record.");
        Button send=button("Send to agent",()->{});send.setEnabled(false);
        agentsPanel=panel();layout=agentsPanel;heading("Agents");label("No verified agent connection is available here yet. A private upload server is separate from agent delivery. Opening Settings sends nothing to an agent.");
        heading("Review destination preference");
        label("These are local display names only, not connected accounts. Leave No default selected for local-only meetings. Choosing a name does not authorize sharing.");
        agentName=field("Add agent display name",false);agentName.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(ProductPreferences.MAX_NAME)});
        addAgent=button("Add named agent",this::addAgentPreference);
        label("Preferred agent");agentChoice=new Spinner(this);agentChoice.setContentDescription("Preferred agent");agentChoice.setMinimumHeight(dp(48));layout.addView(agentChoice,new LinearLayout.LayoutParams(-1,-2));
        removeAgent=button("Remove selected name",this::removeAgentPreference);
        heading("Preferred transcript language");languageChoice=new Spinner(this);languageChoice.setContentDescription("Preferred transcript language");languageChoice.setMinimumHeight(dp(48));layout.addView(languageChoice,new LinearLayout.LayoutParams(-1,-2));
        preferenceHelp=label("");savePreferences=button("Save agent and language preferences",this::saveProductPreferences);
        label("No offline processing can start yet. Saving preferences does not download models, start transcription or send any meeting.");
        savedPreferences=ProductPreferences.decode(getSharedPreferences("product-display-preferences",0).getString("v1",""));draftPreferences=savedPreferences;
        bindProductPreferences();
        AdapterView.OnItemSelectedListener preferenceListener=new AdapterView.OnItemSelectedListener(){
            public void onItemSelected(AdapterView<?> parent,View view,int position,long id){if(!bindingPreferences)updatePreferenceHelp();}
            public void onNothingSelected(AdapterView<?> parent){}
        };agentChoice.setOnItemSelectedListener(preferenceListener);languageChoice.setOnItemSelectedListener(preferenceListener);
        heading("Private server (existing upload path)");
        endpoint=field("HTTPS server origin (optional)",false);token=field("Writer token (never displayed or sent except to this server)",true);token.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});
        endpoint.setText(getSharedPreferences("upload-config",0).getString("origin",""));
        android.text.TextWatcher edits=new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence s,int a,int c,int f){}
            public void onTextChanged(CharSequence s,int st,int before,int count){invalidateUploadConsent();}
            public void afterTextChanged(android.text.Editable e){}
        };endpoint.addTextChangedListener(edits);token.addTextChangedListener(edits);
        saveConfig=button("Save private server setup",this::saveConfig);retry=button("Retry approved deliveries",this::retryDeliveries);
        layout=root;showTab(0,false);
        controls(false,false,"",false);
    }
    @Override protected void onStart(){super.onStart();visible=true;verifiedOrigin="";verifiedKey="";invalidateUploadConsent();handler.post(tick);RECONCILE.execute(()->UploadJob.reconcile(getApplicationContext()));}
    @Override protected void onResume(){super.onResume();captureForeground=true;}
    @Override protected void onPause(){captureForeground=false;if(pendingStartTap!=null)pendingStartTap.revoke();if(startGesture!=null)startGesture.revoke();super.onPause();}
    @Override protected void onStop(){super.onStop();visible=false;historyFocus.advance();if(pendingStartTap!=null)pendingStartTap.revoke();if(startGesture!=null)startGesture.revoke();handler.removeCallbacks(tick);if(!selectedMeeting.isEmpty())closeSelectedMeeting();else stopPlayback();}
    @Override protected void onSaveInstanceState(Bundle b){super.onSaveInstanceState(b);b.putString("pendingMeeting",pendingMeeting);b.putString("pendingPhoto",pendingPhoto);b.putString("exportMeeting",exportMeeting);}
    private final Runnable tick=new Runnable(){public void run(){if(visible){refresh();handler.postDelayed(this,800);}}};
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private GradientDrawable card(int fill,int border){GradientDrawable d=new GradientDrawable();d.setColor(fill);d.setCornerRadius(dp(16));d.setStroke(dp(1),border);return d;}
    private LinearLayout panel(){LinearLayout p=new LinearLayout(this);p.setOrientation(LinearLayout.VERTICAL);p.setPadding(0,dp(12),0,0);root.addView(p,new LinearLayout.LayoutParams(-1,-2));return p;}
    private TextView label(String s){TextView v=new TextView(this);v.setText(s);v.setTextSize(16);v.setTextColor(INK);v.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);v.setPadding(0,dp(8),0,dp(8));layout.addView(v);return v;}
    private TextView heading(String s){TextView v=label(s);v.setTextSize(22);if(Build.VERSION.SDK_INT>=28)v.setAccessibilityHeading(true);return v;}
    private void styleCheck(CheckBox box){box.setTextColor(INK);box.setTextSize(16);box.setMinHeight(dp(48));box.setButtonTintList(android.content.res.ColorStateList.valueOf(AMBER));}
    private void showTab(int requested,boolean refreshNow){
        if(requested!=0&&LivingProductState.mustShowCapture(!activeId.isEmpty(),CaptureService.running,CaptureService.launchPending))requested=0;
        if((requested!=1||refreshNow)&&!selectedMeeting.isEmpty())closeSelectedMeeting();
        historyFocus.advance();tab=requested;capturePanel.setVisibility(tab==0?View.VISIBLE:View.GONE);meetingsPanel.setVisibility(tab==1?View.VISIBLE:View.GONE);agentsPanel.setVisibility(tab==2?View.VISIBLE:View.GONE);
        captureNav.setSelected(tab==0);meetingsNav.setSelected(tab==1);agentsNav.setSelected(tab==2);
        captureNav.setContentDescription("Capture"+(tab==0?", selected":""));meetingsNav.setContentDescription("Meetings"+(tab==1?", selected":""));agentsNav.setContentDescription("Settings, Agents"+(tab==2?", selected":""));
        if(tab==1&&refreshNow)requestHistory();
        long focusEpoch=historyFocus.snapshot();int shownTab=tab;
        scroll.post(()->{if(visible&&!isDestroyed()&&tab==shownTab&&historyFocus.current(focusEpoch))scroll.scrollTo(0,0);});
    }
    private static final String[] LANGUAGES={"manual","he","en","mixed"};
    private TextView stylePreferenceRow(TextView row,boolean dropdown){if(!dropdown)row.setTextColor(INK);row.setTextSize(16);row.setMinHeight(dp(48));row.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);return row;}
    private ArrayAdapter<String> preferenceAdapter(List<String> labels){
        ArrayAdapter<String> adapter=new ArrayAdapter<String>(this,android.R.layout.simple_spinner_item,labels){
            @Override public View getView(int position,View convert,android.view.ViewGroup parent){
                return stylePreferenceRow((TextView)super.getView(position,convert,parent),false);
            }
            @Override public View getDropDownView(int position,View convert,android.view.ViewGroup parent){return stylePreferenceRow((TextView)super.getDropDownView(position,convert,parent),true);}
        };adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);return adapter;
    }
    private void bindProductPreferences(){
        bindingPreferences=true;
        List<String> choices=new ArrayList<>();choices.add("No default (local only)");choices.addAll(draftPreferences.names);
        agentChoice.setAdapter(preferenceAdapter(choices));agentChoice.setSelection(draftPreferences.names.indexOf(draftPreferences.selected)+1);
        List<String> languages=new ArrayList<>();for(String lang:LANGUAGES)languages.add(ProductPreferences.languageLabel(lang));
        languageChoice.setAdapter(preferenceAdapter(languages));languageChoice.setSelection(Arrays.asList(LANGUAGES).indexOf(draftPreferences.language));
        bindingPreferences=false;updatePreferenceHelp();showSavedPreference();
    }
    private ProductPreferences currentPreferenceDraft(){
        int index=agentChoice.getSelectedItemPosition(),language=languageChoice.getSelectedItemPosition();
        if(index<0||index>draftPreferences.names.size()||language<0||language>=LANGUAGES.length)throw new IllegalStateException("Selection unavailable");
        return draftPreferences.choose(index==0?"":draftPreferences.names.get(index-1),LANGUAGES[language]);
    }
    private void updatePreferenceHelp(){
        try{ProductPreferences current=currentPreferenceDraft();preferenceHelp.setText(ProductPreferences.languageAvailability(current.language)+" No verified agent connection.");
            removeAgent.setEnabled(!current.selected.isEmpty()&&savePreferences.isEnabled()&&!operation.get()&&activeId.isEmpty());
        }catch(Exception ignored){removeAgent.setEnabled(false);}
    }
    private void showSavedPreference(){
        preferenceSummary.setText((savedPreferences.selected.isEmpty()?"Agent preference: No default (local only)":"Agent preference: "+savedPreferences.selected+" (not connected)")+"\nTranscript language preference: "+ProductPreferences.languageLabel(savedPreferences.language)+". No verified agent transfer or local transcription available.");
    }
    private void addAgentPreference(){
        try{draftPreferences=currentPreferenceDraft().add(agentName.getText().toString());agentName.setText("");bindProductPreferences();}
        catch(Exception invalid){toast("Use a unique display name (letters, numbers, spaces, hyphens or underscores; up to 48 characters and 8 names). Do not enter a URL or credential.");}
    }
    private void removeAgentPreference(){
        try{ProductPreferences current=currentPreferenceDraft();if(current.selected.isEmpty())return;draftPreferences=current.remove(current.selected);bindProductPreferences();}
        catch(Exception invalid){toast("Select a saved name to remove.");}
    }
    private void saveProductPreferences(){
        final ProductPreferences expected=savedPreferences;final ProductPreferences proposed;try{proposed=currentPreferenceDraft();}catch(Exception invalid){toast("Choose a valid preference.");return;}
        new AlertDialog.Builder(this).setTitle("Save local preferences?").setMessage("Preferred agent: "+(proposed.selected.isEmpty()?"No default":proposed.selected)+"\nTranscript language: "+ProductPreferences.languageLabel(proposed.language)+"\nThese choices do not connect an agent, change past meetings, grant access, download a model or send any data.").setNegativeButton("Cancel",null)
            .setPositiveButton("Save",(d,w)->perform(()->{
                SharedPreferences prefs=getSharedPreferences("product-display-preferences",0);if(!ProductPreferences.decode(prefs.getString("v1","")).encode().equals(expected.encode()))throw new IOException("Preferences changed; reopen Settings");
                if(!prefs.edit().putString("v1",proposed.encode()).commit())throw new IOException("Preferences not saved");
            },()->{savedPreferences=proposed;draftPreferences=proposed;bindProductPreferences();toast("Preferences saved on this device.");},"Could not save preferences.")).show();
    }
    private void requestHistory(){
        historyFocus.advance();historyRequest++;historyLoaded=-1;historyRows.removeAllViews();historySignature="";recent.setText("Loading local meeting list…");
        previousPage.setEnabled(false);nextPage.setEnabled(false);refresh();
    }
    private void changeHistoryPage(int delta){
        if(historyLoaded!=historyRequest)return;
        int page=LivingProductState.pageIndex(historyPage+delta,meetings.size());if(page==historyPage)return;
        historyFocus.advance();historyPage=page;renderHistory(meetings);
    }
    private void renderHistory(List<JSONObject> data){
        historyPage=LivingProductState.pageIndex(historyPage,data.size());int from=historyPage*LivingProductState.PAGE_SIZE,to=Math.min(data.size(),from+LivingProductState.PAGE_SIZE);
        String signature=historyRequest+":"+historyPage;
        if(signature.equals(historySignature)&&historyRows.getChildCount()>0)return;
        historySignature=signature;historyRows.removeAllViews();
        LinearLayout previous=layout;layout=historyRows;
        for(int i=from;i<to;i++){JSONObject m=data.get(i);String mid=m.optString("meeting_id");
            TextView name=label(m.optString("title","Meeting"));name.setTextSize(19);name.setTextColor(AMBER);label("Started: "+LegacySelectedMeeting.date(m.optString("started_at")));label(LivingProductState.delivery(m.optString("delivery"))+"\n"+ProductPreferences.agentEligibility(m.optString("delivery")));
            button("Open meeting",()->loadSelectedMeeting(mid,true)).setContentDescription("Open meeting: "+m.optString("title","Meeting"));
        }
        recent.setText(data.isEmpty()?"No finished meetings in the loaded local list.":"Showing "+(from+1)+"–"+to+" of "+data.size()+" loaded finished local meetings."+(historyTruncated?" Older records may not be included.":""));
        previousPage.setEnabled(historyPage>0);nextPage.setEnabled(to<data.size());layout=previous;
    }
    private void closeSelectedMeeting(){
        historyFocus.advance();selectedMediaFence.invalidate();stopSelectedMedia();pendingSelectedRefresh="";selectedMeeting="";selectedDetail=null;selectedPage=0;
        selectedRows.removeAllViews();selectedHeading.setText("Selected meeting");selectedStatus.setText("");selectedRange.setText("");selectedPanel.setVisibility(View.GONE);meetingList.setVisibility(View.VISIBLE);
        if(tab==1)revealHistoryTarget(recent,()->visible&&!isDestroyed()&&tab==1&&selectedMeeting.isEmpty());
    }
    @Override public void onBackPressed(){if(tab==1&&!selectedMeeting.isEmpty()){closeSelectedMeeting();return;}super.onBackPressed();}
    private void loadSelectedMeeting(String mid,boolean resetPage){
        if(!MeetingStore.validId(mid)||tab!=1||!activeId.isEmpty()||CaptureService.running||CaptureService.launchPending)return;
        historyFocus.advance();selectedMediaFence.invalidate();stopSelectedMedia();
        selectedMeeting=mid;selectedDetail=null;if(resetPage)selectedPage=0;long generation=selectedMediaFence.open(mid);selectionGeneration=generation;
        pendingSelectedRefresh="";
        meetingList.setVisibility(View.GONE);selectedPanel.setVisibility(View.VISIBLE);selectedRows.removeAllViews();
        selectedHeading.setText("Loading selected meeting…");selectedStatus.setText("");selectedRange.setText("");selectedPrev.setEnabled(false);selectedNext.setEnabled(false);selectedExport.setEnabled(false);
        revealHistoryTarget(selectedHeading,()->currentSelection(mid,generation));
        if(operation.get()){pendingSelectedRefresh=mid;return;}
        final LegacySelectedMeeting[] candidate={null};
        perform(()->{try{candidate[0]=new LegacySelectedMeeting(mid,MeetingStore.load(this,mid),MeetingStore.localMedia(this,mid));}catch(Exception unavailable){candidate[0]=null;}},()->{
            if(!currentSelection(mid,generation))return;
            selectedDetail=candidate[0];if(selectedDetail==null){selectedHeading.setText("Selected meeting unavailable");selectedStatus.setText("Local record could not be read. Use Refresh selected meeting or Back.");}else renderSelectedMeeting();revealHistoryTarget(selectedHeading,()->currentSelection(mid,generation));
        },"Unable to read selected meeting. Use Refresh selected meeting or Back.",()->currentSelection(mid,generation),()->{});
    }
    private boolean currentSelection(String mid,long generation){
        return visible&&!isDestroyed()&&tab==1&&mid.equals(selectedMeeting)&&selectedMediaFence.current(mid,generation)&&activeId.isEmpty()&&!CaptureService.running&&!CaptureService.launchPending;
    }
    private void revealHistoryTarget(TextView target,BooleanSupplier stillCurrent){
        final long focusEpoch=historyFocus.snapshot();
        target.post(()->{
            if(!historyFocus.current(focusEpoch)||!stillCurrent.getAsBoolean()||!target.isShown()||target.getWidth()<=0||target.getHeight()<=0)return;
            target.setFocusableInTouchMode(true);target.requestFocus();
            // requestRectangleOnScreen propagates through nested ancestors;
            // getTop() is merely relative to the immediate parent, not the scroll content.
            target.requestRectangleOnScreen(new Rect(0,0,target.getWidth(),target.getHeight()),false);
        });
    }
    private void changeEvidencePage(int delta){
        if(selectedDetail==null||operation.get())return;
        int page=LegacySelectedMeeting.page(selectedPage+delta,selectedDetail.rows.size());if(page==selectedPage)return;
        historyFocus.advance();selectedPage=page;String mid=selectedMeeting;long generation=selectionGeneration;renderEvidence();
        revealHistoryTarget(selectedRange,()->currentSelection(mid,generation)&&selectedDetail!=null&&selectedPage==page);
    }
    private void renderSelectedMeeting(){
        LegacySelectedMeeting m=selectedDetail;if(m==null)return;
        selectedHeading.setText(m.title);
        selectedStatus.setText("Finished local record\nStarted: "+m.started+"\nFinished: "+m.finished+"\n"+LivingProductState.delivery(m.delivery)+"\n"+m.transferExplanation()+"\n"+m.agentExplanation());
        selectedExport.setEnabled(true);renderEvidence();
    }
    private void renderEvidence(){
        LegacySelectedMeeting m=selectedDetail;if(m==null)return;
        selectedPage=LegacySelectedMeeting.page(selectedPage,m.rows.size());
        int from=selectedPage*LegacySelectedMeeting.PAGE,to=Math.min(m.rows.size(),from+LegacySelectedMeeting.PAGE);
        selectedRows.removeAllViews();LinearLayout before=layout;layout=selectedRows;
        for(int i=from;i<to;i++){
            LegacySelectedMeeting.Row r=m.rows.get(i);label(r.label+" · "+r.time+(r.text.isEmpty()?"":"\n"+r.text));
            if(r.playable()){String action="audio".equals(r.kind)?"Listen to local audio":"View local photo";
                button(action,()->openSelectedMedia(m.id,r)).setContentDescription(action+", "+r.label+", "+r.time);
            }
        }
        layout=before;selectedRange.setText(m.rows.isEmpty()?"No local evidence recorded.":"Evidence "+(from+1)+"–"+to+" of "+m.rows.size()+(m.truncated?" (additional entries omitted)":""));
        selectedPrev.setEnabled(selectedPage>0);selectedNext.setEnabled(to<m.rows.size());
    }
    private void openSelectedMedia(String mid,LegacySelectedMeeting.Row row){
        long generation=selectionGeneration;if(!currentSelection(mid,generation)||operation.get())return;
        final File[] found={null};
        perform(()->{LegacySelectedMeeting current=new LegacySelectedMeeting(mid,MeetingStore.load(this,mid),MeetingStore.localMedia(this,mid));
            for(LegacySelectedMeeting.Row r:current.rows)if(row.sameMedia(r)){found[0]=MeetingStore.asset(this,mid,r.filename);break;}
            if(found[0]==null)throw new IOException("Evidence changed");
        },()->{if(!currentSelection(mid,generation))return;
            if("audio".equals(row.kind))play(found[0],mid,generation);else viewPhoto(found[0],row.label,mid,generation);
        },"Evidence changed or became unavailable. Refresh selected meeting.",()->currentSelection(mid,generation),()->{});
    }
    private void invalidateUploadConsent(){
        uploadVerified=false;share.setChecked(false);consentedOrigin="";consentedKey="";share.setEnabled(false);
        uploadDestination.setText("Checking private server. This meeting stays local unless you opt in.");
    }
    private void refreshUploadConsent(String origin,String key,boolean credentialsValid,boolean ready){
        SharedPreferences config=getSharedPreferences("upload-config",0);
        boolean current=credentialsValid&&LivingProductState.uploadMatches(origin,key,config.getString("origin",""),config.getString("key",""),endpoint.getText().toString(),!token.getText().toString().isEmpty());
        if(!current||!origin.equals(verifiedOrigin)||!key.equals(verifiedKey)){share.setChecked(false);consentedOrigin="";consentedKey="";}
        verifiedOrigin=origin;verifiedKey=key;uploadVerified=current;
        String message=current?"Automatic upload destination: "+origin:"No matching verified private server. This meeting stays local; review Settings.";
        if(!message.contentEquals(uploadDestination.getText()))uploadDestination.setText(message);
        share.setEnabled(current&&ready&&activeId.isEmpty()&&!CaptureService.running&&!CaptureService.launchPending);
    }
    private EditText field(String hint,boolean secret){EditText v=new EditText(this);v.setHint(hint);v.setContentDescription(hint);v.setTextColor(INK);v.setHintTextColor(MUTED);v.setSingleLine(true);v.setInputType(secret?InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD:InputType.TYPE_CLASS_TEXT);v.setSaveEnabled(false);v.setMinimumHeight(dp(48));layout.addView(v);return v;}
    private Button button(String text,Runnable r){Button b=new Button(this);b.setText(text);b.setTextColor(INK);b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(SURFACE));b.setAllCaps(false);b.setTextSize(16);b.setMinHeight((int)(48*getResources().getDisplayMetrics().density));b.setOnClickListener(v->r.run());layout.addView(b);return b;}
    private void toast(String s){if(!isDestroyed())Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
    private void controls(boolean active,boolean live,String state,boolean ready){
        boolean mustCapture=LivingProductState.mustShowCapture(active,live,CaptureService.launchPending);
        boolean lockNavigation=mustCapture||operation.get();
        if(mustCapture&&tab!=0)showTab(0,false);meetingsNav.setEnabled(!lockNavigation);agentsNav.setEnabled(!lockNavigation);
        start.setEnabled(!active&&!live&&ready&&Build.VERSION.SDK_INT>=29);title.setEnabled(!active&&ready);consent.setEnabled(!active&&ready);share.setEnabled(!active&&ready&&uploadVerified);endpoint.setEnabled(!active&&ready);token.setEnabled(!active&&ready);saveConfig.setEnabled(!active&&ready);
        boolean microphoneActive=live&&MeetingStore.validId(CaptureService.microphoneMeeting);
        // Pause is a safety control, not a normal edit action: photo/UI operations
        // never gate stopping an actual microphone. Resume remains gated.
        pause.setVisibility(active||microphoneActive?View.VISIBLE:View.GONE);
        pause.setEnabled(microphoneActive||(active&&live&&ready&&state.equals("paused")&&pendingPhoto==null&&activePhotoId.isEmpty()));
        String pauseLabel=microphoneActive?"Pause microphone":state.equals("paused")?"Resume recording":"Pause microphone";
        if(!pauseLabel.contentEquals(pause.getText()))pause.setText(pauseLabel);
        boolean capture=active&&live&&ready&&state.equals("recording")&&pendingPhoto==null&&activePhotoId.isEmpty();photo.setEnabled(capture);mark.setEnabled(capture);saveNote.setEnabled(capture);note.setEnabled(capture);
        finish.setEnabled(active&&ready&&(state.equals("interrupted")||(pendingPhoto==null&&activePhotoId.isEmpty()&&(state.equals("recording")||state.equals("paused")))));
        finish.setText(state.equals("interrupted")?"Review & keep interrupted meeting locally":"Finish meeting");
        review.setEnabled(active&&ready&&!live&&state.equals("interrupted"));
        resolvePhoto.setEnabled(active&&ready&&live&&state.equals("paused")&&!microphoneActive&&!activePhotoId.isEmpty());
        history.setEnabled(ready&&!live);retry.setEnabled(ready);
        boolean editable=!active&&!live&&ready;
        addAgent.setEnabled(editable);agentName.setEnabled(editable);agentChoice.setEnabled(editable);languageChoice.setEnabled(editable);savePreferences.setEnabled(editable);
        removeAgent.setEnabled(editable&&agentChoice.getSelectedItemPosition()>0);
    }
    /** Never parse history or block on the metadata lock on the UI thread. At most one refresh outstanding. */
    private void refresh(){
        if(!visible||refreshing||operation.get())return;refreshing=true;
        final long request=historyRequest;final boolean readHistory=tab==1&&historyLoaded!=request;
        final String previousOrigin=verifiedOrigin,previousKey=verifiedKey;final boolean previousVerified=uploadVerified;
        IO.execute(()->{
            String id="",state="",photoId="",display="Ready",origin="",key="";List<JSONObject> latest=null;boolean ok=true,truncated=false,credentialValid=false;
            try{
                SharedPreferences config=getSharedPreferences("upload-config",0);origin=config.getString("origin","");key=config.getString("key","");
                if(!origin.isEmpty()&&!key.isEmpty()&&origin.equals(ServerOrigin.parse(origin))&&getSharedPreferences("secrets",0).contains(key)){
                    credentialValid=previousVerified&&origin.equals(previousOrigin)&&key.equals(previousKey)||!Secrets.get(this,key).isEmpty();
                }
            }catch(Exception ignored){}
            try{
                id=MeetingStore.active(this);if(!id.isEmpty()){
                    JSONObject m=MeetingStore.load(this,id);state=m.optString("state");
                    if("finished".equals(state)&&!CaptureService.running&&!CaptureService.launchPending){MeetingStore.clearFinishedActive(this,id);id="";state="";}
                    else{
                        if(FoundationPolicy.abandoned(state,CaptureService.running,CaptureService.launchPending)){
                            MeetingStore.interrupt(this,id);m=MeetingStore.load(this,id);state="interrupted";
                        }
                        JSONObject openPhoto=m.optJSONObject("open_photo");photoId=openPhoto==null?"":openPhoto.optString("id");
                        display=state.toUpperCase(Locale.ROOT)+" • "+m.optString("title")+" • "+m.getJSONArray("items").length()+" saved items"+(photoId.isEmpty()?"":"\nPhoto pending — pause microphone any time; return from camera or resolve locally after pausing.");
                    }
                }
                if(id.isEmpty()&&CaptureOwnership.provisionedOrRequired(this)&&CaptureOwnership.current(this).mode==CaptureOwnership.Mode.CANONICAL){ok=false;display="Another local capture requires review. New recording is blocked."; }
                if(readHistory){
                    List<JSONObject> loaded=MeetingStore.recent(this,LivingProductState.HISTORY_CAP+1);
                    truncated=loaded.size()>LivingProductState.HISTORY_CAP;latest=new ArrayList<>();
                    for(int i=0;i<Math.min(loaded.size(),LivingProductState.HISTORY_CAP);i++){JSONObject row=loaded.get(i);
                        if("finished".equals(row.optString("state"))&&MeetingStore.validId(row.optString("meeting_id")))latest.add(new JSONObject().put("meeting_id",row.optString("meeting_id")).put("title",row.optString("title","Meeting")).put("started_at",row.optString("started_at")).put("delivery",row.optString("delivery")));
                    }
                }
            }catch(Exception e){ok=false;display="Meeting data unavailable. Local files retained.";}
            final String rid=id,rs=state,rp=photoId,rd=display;final List<JSONObject> rl=latest;final boolean good=ok,cut=truncated,checked=credentialValid;final String savedOrigin=origin,savedKey=key;
            handler.post(()->{
                refreshing=false;if(isDestroyed()||!visible)return;
                activeId=rid;activeState=rs;activePhotoId=rp;
                if(pendingPhoto!=null&&(!pendingPhoto.equals(rp)||!rid.equals(pendingMeeting))){pendingPhoto=null;pendingMeeting=null;}
                String captureStatus=(CaptureService.inputUnconfirmed?"Microphone status unconfirmed · Pause available":LivingProductState.captureStatus(rs,MeetingStore.validId(CaptureService.microphoneMeeting),good))+"\n"+rd+(CaptureService.failure.isEmpty()?"":"\n"+CaptureService.failure)+CaptureDiagnostic.line(CaptureService.failureReason);
                // A metadata poll with identical text must not re-announce the live region.
                if(!captureStatus.contentEquals(status.getText()))status.setText(captureStatus);
                boolean ready=good&&!operation.get()&&!CaptureService.busy&&!CaptureService.launchPending&&SystemClock.elapsedRealtime()-lastCommand>300;
                controls(!rid.isEmpty(),CaptureService.running,rs,ready);
                refreshUploadConsent(savedOrigin,savedKey,checked,ready);
                if(readHistory&&request==historyRequest&&tab==1){
                    historyLoaded=request;
                    if(rl!=null&&good){meetings=rl;historyTruncated=cut;renderHistory(rl);}
                    else{meetings=Collections.emptyList();historyRows.removeAllViews();historySignature="";recent.setText("Meeting history unavailable. Local files retained.");previousPage.setEnabled(false);nextPage.setEnabled(false);}
                }
            });
        });
    }
    interface Work {void run()throws Exception;}
    private void perform(Work work,Runnable success,String error){perform(work,success,error,()->true,()->{});}
    private void perform(Work work,Runnable success,String error,java.util.function.BooleanSupplier stillCurrent,Runnable discard){
        if(!operation.compareAndSet(false,true)){discard.run();return;}controls(!activeId.isEmpty(),CaptureService.running,activeState,false);
        IO.execute(()->{boolean ok=true;try{work.run();}catch(Exception e){ok=false;}final boolean good=ok;handler.post(()->{
            operation.set(false);
            if(!isDestroyed()&&visible&&stillCurrent.getAsBoolean()){
                if(good&&success!=null)success.run();else if(!good){discard.run();toast(error);}
            }else discard.run();
            if(!isDestroyed()&&visible){
                if(!pendingSelectedRefresh.isEmpty()&&!operation.get()){
                    String mid=pendingSelectedRefresh;pendingSelectedRefresh="";
                    if(tab==1&&mid.equals(selectedMeeting))loadSelectedMeeting(mid,false);
                }
                refresh();
            }
        });});
    }
    private void startMeeting(){
        if(!captureForeground)return;
        if(Build.VERSION.SDK_INT<29){toast("Verified recording requires Android 10 or later.");return;}
        if(!consent.isChecked()){toast("Ask everyone for consent before starting.");return;}
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},1);return;}
        if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},2);return;}
        NotificationManager notifications=getSystemService(NotificationManager.class);NotificationChannel channel=notifications.getNotificationChannel("record");
        if(!notifications.areNotificationsEnabled()||(channel!=null&&channel.getImportance()==NotificationManager.IMPORTANCE_NONE)){toast("Enable visible recording notifications before starting.");return;}
        if(playbackActive.get()){toast("Stop local playback before starting a recording.");return;}
        if(operation.get()||CaptureService.running||CaptureService.launchPending||!activeId.isEmpty())return;
        String name=title.getText().toString().trim();final String meetingTitle=name.isEmpty()?"Meeting":name;
        final boolean auto=share.isChecked();final String enteredOrigin=endpoint.getText().toString();final boolean tokenEntered=!token.getText().toString().isEmpty();
        final String approvedOrigin=consentedOrigin,approvedKey=consentedKey;
        if(auto&&(!uploadVerified||!approvedOrigin.equals(verifiedOrigin)||!approvedKey.equals(verifiedKey))){invalidateUploadConsent();toast("Private server changed. Review and opt in again.");return;}
        final LegacyStartGesture.Tap originalTap=new LegacyStartGesture.Tap(SystemClock.elapsedRealtime());pendingStartTap=originalTap;
        final String[] id={""};CaptureService.launchPending=true;
        if(!operation.compareAndSet(false,true)){CaptureService.launchPending=false;return;}
        controls(false,false,"",false);
        IO.execute(()->{
            try{
                String origin="",key="";if(auto){SharedPreferences config=getSharedPreferences("upload-config",0);origin=config.getString("origin","");key=config.getString("key","");
                    if(!LivingProductState.uploadMatches(approvedOrigin,approvedKey,origin,key,enteredOrigin,tokenEntered))throw new IOException("Review and opt in again");Secrets.get(this,key);}
                id[0]=MeetingStore.create(this,meetingTitle,origin,key,auto).getString("meeting_id");
            }catch(Exception ignored){}
            handler.post(()->{
                operation.set(false);
                if(id[0].isEmpty()||!visible||!captureForeground||isDestroyed()||pendingStartTap!=originalTap||!originalTap.fresh(SystemClock.elapsedRealtime())){
                    originalTap.revoke();CaptureService.preDispatchFailure(id[0].isEmpty()?CaptureDiagnostic.Code.OWNER_OR_JOURNAL_UNAVAILABLE:CaptureDiagnostic.Code.GESTURE_EXPIRED_BEFORE_RECORD);
                    CaptureService.launchPending=false;if(!id[0].isEmpty())IO.execute(()->{try{MeetingStore.interrupt(this,id[0]);}catch(Exception ignored){}});
                    if(visible){if(auto)invalidateUploadConsent();toast("Could not start; check server setup, permissions and storage.");}refresh();return;
                }
                activeId=id[0];activeState="starting";token.setText("");consent.setChecked(false);share.setChecked(false);command("start",id[0],originalTap);
            });
        });
    }
    private void saveConfig(){
        try{
            String origin=UploadJob.endpoint(endpoint.getText().toString());String candidate=token.getText().toString().trim();SharedPreferences config=getSharedPreferences("upload-config",0);
            if(candidate.isEmpty()&&origin.equals(config.getString("origin",""))&&!config.getString("key","").isEmpty()){toast("Private server already saved.");return;}
            if(candidate.isEmpty()){toast("A writer token is required when setting or changing the server.");return;}
            new AlertDialog.Builder(this).setTitle("Save server for future meetings?").setMessage("Only meetings you independently select for automatic upload will be sent to "+origin+". Existing meeting destinations won't change.").setNegativeButton("Cancel",null).setPositiveButton("Save",(dialog,w)->perform(()->{String k=Secrets.put(this,candidate);if(!config.edit().putString("origin",origin).putString("key",k).commit())throw new IOException();},()->{invalidateUploadConsent();endpoint.setText(origin);token.setText("");toast("Private server saved. Opt in again for each meeting.");},"Could not save server.")).show();
        }catch(Exception e){toast("Enter a valid HTTPS server and writer token.");}
    }
    @Override public void onRequestPermissionsResult(int r,String[] p,int[] grant){super.onRequestPermissionsResult(r,p,grant);if(grant.length>0&&grant[0]==PackageManager.PERMISSION_GRANTED)toast("Permission granted. Tap Start meeting.");else toast("Microphone and visible recording notification required.");}
    private void command(String action){command(action,activeId);}
    private void command(String action,String id){command(action,id,null);}
    private void command(String action,String id,LegacyStartGesture.Tap originalTap){
        if(!MeetingStore.validId(id)||!visible)return;lastCommand=SystemClock.elapsedRealtime();controls(true,CaptureService.running,activeState,false);
        Intent i=new Intent(this,CaptureService.class).setAction(action).putExtra("meeting",id);
        if("pause".equals(action)||"finish".equals(action))i.putExtra("generation",CaptureService.commandGeneration);
        if("start".equals(action)||"resume".equals(action)){
            if(!captureForeground){CaptureService.launchPending=false;refresh();return;}
            if(startGesture!=null)startGesture.revoke();LegacyStartGesture.Tap tap="start".equals(action)?originalTap:new LegacyStartGesture.Tap(SystemClock.elapsedRealtime());startGesture=CaptureService.stageGesture(id,action,tap);
            if(startGesture==null){CaptureService.preDispatchFailure(CaptureDiagnostic.Code.FOREGROUND_GESTURE_UNAVAILABLE);CaptureService.launchPending=false;toast("Recording request expired or release unavailable. Review local state before retrying.");refresh();return;}
            i.putExtra("generation",startGesture.generation);
        }
        try{if(action.equals("start"))startForegroundService(i);else startService(i);}
        catch(Exception e){if(startGesture!=null)startGesture.revoke();if("start".equals(action)||"resume".equals(action))CaptureService.preDispatchFailure(CaptureDiagnostic.Code.FOREGROUND_START_REJECTED);CaptureService.launchPending=false;toast("Capture command failed; retained local files.");if(!CaptureService.running)IO.execute(()->{try{MeetingStore.interrupt(this,id);}catch(Exception ignored){}});}
        refresh();
    }
    private void toggle(){
        String actualMic=CaptureService.microphoneMeeting;if(MeetingStore.validId(actualMic)){command("pause",actualMic);return;}
        if(CaptureService.running&&!CaptureService.busy&&"paused".equals(activeState)&&activePhotoId.isEmpty()&&pendingPhoto==null)command("resume");
    }
    private void add(String kind,String text){String id=activeId;perform(()->{JSONObject m=MeetingStore.load(this,id);if(!"recording".equals(m.optString("state")))throw new IOException();MeetingStore.addText(this,id,kind,text);},()->{if(kind.equals("note")&&note.getText().toString().trim().equals(text))note.setText("");},"Could not save note.");}
    private void finishMeeting(){if(activeId.isEmpty())return;if(!CaptureService.running){reviewMeeting(activeId,true);return;}command("finish");}
    private void retryDeliveries(){perform(()->{for(JSONObject m:MeetingStore.list(this))if(m.optString("delivery").startsWith("blocked")&&m.optBoolean("automatic_upload")&&"finished".equals(m.optString("state"))&&!m.optBoolean("recovery_required")){String id=m.getString("meeting_id");UploadJob.retryBlocked(this,id);}UploadJob.reconcile(this);},()->toast("Retry scheduled when connected."),"Could not schedule retries.");}
    private void camera(){
        final String meeting=activeId,id=MeetingStore.id();perform(()->{
            MeetingStore.openPhoto(this,meeting,id);
            try{File f=MeetingStore.asset(this,meeting,id+".jpg");if(!f.createNewFile())throw new IOException();}
            catch(Exception e){MeetingStore.cancelPhoto(this,meeting,id,false);throw e;}
        },()->{
            try{pendingMeeting=meeting;pendingPhoto=id;activePhotoId=id;Uri uri=photoUri(meeting,id);
                Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT,uri);i.setClipData(ClipData.newRawUri("Meeting photo",uri));i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION|Intent.FLAG_GRANT_READ_URI_PERMISSION);startActivityForResult(i,10);
            }catch(Exception e){pendingMeeting=null;pendingPhoto=null;revokeUriPermission(photoUri(meeting,id),Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);IO.execute(()->{try{MeetingStore.cancelPhoto(this,meeting,id,false);}catch(Exception ignored){}});toast("Camera unavailable; audio continues.");}
        },"Camera unavailable; audio continues.");
    }
    private static Uri photoUri(String meeting,String photo){return Uri.parse("content://com.inpersonmeetkit.app.photos/"+meeting+"/"+photo);}
    private void resolvePendingPhoto(){
        final String meeting=activeId,id=activePhotoId;if(!MeetingStore.validId(meeting)||!MeetingStore.validId(id))return;
        if(FoundationPolicy.pauseAvailable(meeting,CaptureService.microphoneMeeting)||!"paused".equals(activeState)){toast("Pause microphone before resolving the pending photo.");return;}
        new AlertDialog.Builder(this).setTitle("Recover unfinished photo locally?")
            .setMessage("Close the camera first. If its result was lost, keep any raw bytes locally. This meeting will not be automatically uploaded. A late camera result cannot attach after recovery.")
            .setNegativeButton("Cancel",null).setPositiveButton("Keep local only",(d,w)->{
                revokeUriPermission(photoUri(meeting,id),Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                if(id.equals(pendingPhoto)){pendingPhoto=null;pendingMeeting=null;}
                perform(()->MeetingStore.resolvePhotoAfterPause(this,meeting,id),()->toast("Unverified photo retained locally. Automatic upload disabled."),"Photo changed; refresh the meeting.");
            }).show();
    }
    @Override protected void onActivityResult(int r,int result,Intent data){super.onActivityResult(r,result,data);if(r==10&&pendingPhoto!=null){
        final String mid=pendingMeeting,pid=pendingPhoto;pendingMeeting=null;pendingPhoto=null;
        Uri uri=photoUri(mid,pid);revokeUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        // A camera result is never dropped because an unrelated Activity operation is busy.
        // The durable journal, not this Activity instance, controls attachment and sealing.
        IO.execute(()->{
            boolean ok=true;try{
                if(!MeetingStore.photoOpen(this,mid,pid))throw new IOException("Stale result");
                File f=MeetingStore.asset(this,mid,pid+".jpg");
                if(result==RESULT_OK&&f.length()>0){
                    BitmapFactory.Options bounds=new BitmapFactory.Options();bounds.inJustDecodeBounds=true;BitmapFactory.decodeFile(f.getAbsolutePath(),bounds);
                    if(!"image/jpeg".equals(bounds.outMimeType)||bounds.outWidth<=0||bounds.outHeight<=0)throw new IOException("Invalid photo");
                    MeetingStore.closePhoto(this,mid,pid,MeetingStore.media(pid,"photo",f,MeetingStore.now()));
                }else MeetingStore.cancelPhoto(this,mid,pid,result==RESULT_OK);
            }catch(Exception e){ok=false;try{if(MeetingStore.photoOpen(this,mid,pid))MeetingStore.cancelPhoto(this,mid,pid,true);}catch(Exception ignored){}}
            final boolean good=ok;handler.post(()->{if(!isDestroyed()&&visible){if(!good)toast("Photo could not be attached; any raw bytes stay local.");refresh();}});
        });
    }else if(r==11){final String id=exportMeeting;exportMeeting=null;if(result!=RESULT_OK||data==null||data.getData()==null||!MeetingStore.validId(id))return;final Uri uri=data.getData();perform(()->{try(OutputStream out=getContentResolver().openOutputStream(uri,"w")){if(out==null)throw new IOException();MeetingStore.exportLocal(this,id,out);}},()->toast("Local ZIP exported. It contains private meeting media."),"Export incomplete. Original files remain private.");}}
    private void reviewMeeting(String id,boolean interrupted){
        if(!MeetingStore.validId(id)||CaptureService.running)return;
        final ArrayList<File> files=new ArrayList<>();final ArrayList<String> fileLabels=new ArrayList<>();final ArrayList<String> notes=new ArrayList<>();final String[] selectedStatus={""},selectedTitle={""},selectedAction={""};
        perform(()->{JSONObject m=MeetingStore.load(this,id);String state=m.optString("state");if(interrupted?!"interrupted".equals(state):!"finished".equals(state))throw new IOException();Set<String> known=MeetingStore.committedNames(m);selectedStatus[0]=LivingProductState.delivery(m.optString("delivery"));selectedAction[0]=ProductPreferences.agentEligibility(m.optString("delivery"));selectedTitle[0]=m.optString("title","Meeting");JSONArray items=m.getJSONArray("items");for(int n=0;n<items.length()&&notes.size()<50;n++){JSONObject item=items.getJSONObject(n);if("note".equals(item.optString("kind"))||"highlight".equals(item.optString("kind")))notes.add(item.optString("kind")+" • "+item.optString("text"));}
            for(File f:MeetingStore.localMedia(this,id)){files.add(f);fileLabels.add((f.getName().endsWith(".m4a")?"Listen: ":"Photo: ")+(known.contains(f.getName())?"saved":"unverified partial")+" • "+f.length()+" bytes");}
        },()->{
            String[] options=fileLabels.toArray(new String[0]);AlertDialog.Builder dialog=new AlertDialog.Builder(this).setTitle(interrupted?"Review partial recording (local only)":"Local meeting media").setItems(options,(d,index)->{File chosen=files.get(index);if(chosen.getName().endsWith(".m4a"))play(chosen);else viewPhoto(chosen,fileLabels.get(index));});
            dialog.setNeutralButton("Notes & status",(d,w)->new AlertDialog.Builder(this).setTitle(selectedTitle[0]).setMessage(selectedStatus[0]+"\n"+selectedAction[0]+"\nAgent insights unavailable (no verified returned result).\n\n"+(notes.isEmpty()?"No saved notes.":android.text.TextUtils.join("\n\n",notes)+(notes.size()==50?"\n\nShowing first 50 notes.":""))).setPositiveButton("Back to evidence",(again,which)->reviewMeeting(id,interrupted)).show());
            dialog.setNegativeButton("Back",null);
            if(interrupted)dialog.setPositiveButton("Keep locally",(d,w)->perform(()->MeetingStore.finishInterrupted(this,id),()->toast("Retained locally. Open history to play/export."),"Could not retain meeting."));
            else dialog.setPositiveButton("Export local ZIP",(d,w)->export(id));
            dialog.show();
        },"Unable to read local meeting; original files retained.");
    }
    private void viewPhoto(File file,String label){viewPhoto(file,label,null,0);}
    private void viewPhoto(File file,String label,String mid,long generation){
        java.util.function.BooleanSupplier valid=()->!CaptureService.running&&!CaptureService.launchPending&&(mid==null||currentSelection(mid,generation));
        if(!valid.getAsBoolean())return;
        final android.graphics.Bitmap[] selected={null};
        perform(()->{
            if(!file.isFile()||file.length()<=0||file.length()>30L*1024*1024)throw new IOException("Photo unavailable");
            BitmapFactory.Options b=new BitmapFactory.Options();b.inJustDecodeBounds=true;BitmapFactory.decodeFile(file.getAbsolutePath(),b);
            if(!"image/jpeg".equals(b.outMimeType)||b.outWidth<=0||b.outHeight<=0)throw new IOException("Invalid photo");
            int sample=1;while(Math.max(b.outWidth,b.outHeight)/sample>1024)sample*=2;
            BitmapFactory.Options opts=new BitmapFactory.Options();opts.inSampleSize=sample;selected[0]=BitmapFactory.decodeFile(file.getAbsolutePath(),opts);
            if(selected[0]==null)throw new IOException("Photo unavailable");
        },()->{
            if(!valid.getAsBoolean()){selected[0].recycle();selected[0]=null;return;}
            ImageView image=new ImageView(this);image.setImageBitmap(selected[0]);image.setContentDescription(label+"; exact audio link unavailable");image.setAdjustViewBounds(true);image.setMaxHeight(dp(420));image.setScaleType(ImageView.ScaleType.FIT_CENTER);
            ScrollView wrap=new ScrollView(this);wrap.addView(image);
            AlertDialog dialog=new AlertDialog.Builder(this).setTitle(label).setMessage("Selected local photo. No verified audio link.").setView(wrap).setPositiveButton("Close",null).create();
            if(mid!=null)selectedMediaDialog=dialog;
            dialog.setOnDismissListener(d->{image.setImageDrawable(null);if(selected[0]!=null){selected[0].recycle();selected[0]=null;}if(selectedMediaDialog==dialog)selectedMediaDialog=null;});dialog.show();
        },"Unable to view selected photo; original file retained.",valid,()->{if(selected[0]!=null){selected[0].recycle();selected[0]=null;}});

    }
    private void export(String id){new AlertDialog.Builder(this).setTitle("Export private meeting media?").setMessage("This ZIP includes saved audio, photos, notes and any unverified partial files. Choose a private destination; the app cannot revoke exported copies.").setNegativeButton("Cancel",null).setPositiveButton("Choose destination",(d,w)->chooseExport(id)).show();}
    private void chooseExport(String id){exportMeeting=id;Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/zip").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,"meetkit-"+id+".zip");try{startActivityForResult(i,11);}catch(Exception e){exportMeeting=null;toast("No document picker available.");}}
    private void play(File f){play(f,null,0);}
    private void play(File f,String mid,long selectionTicket){
        if(CaptureService.running||CaptureService.launchPending||(mid!=null&&!currentSelection(mid,selectionTicket))||!playbackActive.compareAndSet(false,true))return;
        int generation=playbackGeneration.incrementAndGet();PLAYBACK.execute(()->{
            if(generation!=playbackGeneration.get()||(mid!=null&&!selectedMediaFence.current(mid,selectionTicket))){playbackActive.set(false);return;}
            try{MediaPlayer p=new MediaPlayer();player=p;p.setDataSource(f.getAbsolutePath());
                p.setOnCompletionListener(done->PLAYBACK.execute(()->{if(player==done)releasePlayer();}));
                p.setOnErrorListener((failed,w,x)->{PLAYBACK.execute(()->{if(player==failed)releasePlayer();});handler.post(()->{if(mid==null||currentSelection(mid,selectionTicket))toast("Media could not be played; raw file retained.");});return true;});
                p.prepare();
                if(generation!=playbackGeneration.get()){releasePlayer();return;}
                if(mid==null)p.start();
                else if(!selectedMediaFence.startIfCurrent(mid,selectionTicket,()->{if(generation==playbackGeneration.get())p.start();})){releasePlayer();}
            }catch(Exception e){releasePlayer();handler.post(()->{if(mid==null||currentSelection(mid,selectionTicket))toast("Media could not be played; raw file retained.");});}
        });
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Local playback").setMessage("Playing selected saved or unverified partial audio; invalid tails may not play.").setPositiveButton("Stop",(d,w)->stopPlayback()).setOnCancelListener(d->stopPlayback()).create();
        if(mid!=null){selectedMediaDialog=dialog;dialog.setOnDismissListener(d->{if(selectedMediaDialog==dialog)selectedMediaDialog=null;stopPlayback();});}
        dialog.show();
    }
    private void stopSelectedMedia(){
        AlertDialog d=selectedMediaDialog;selectedMediaDialog=null;if(d!=null)d.dismiss();stopPlayback();
    }
    private void stopPlayback(){int stopped=playbackGeneration.incrementAndGet();if(playbackActive.get())PLAYBACK.execute(()->{if(stopped==playbackGeneration.get())releasePlayer();});}
    private void releasePlayer(){try{if(player!=null)player.release();}finally{player=null;playbackActive.set(false);}}
}
