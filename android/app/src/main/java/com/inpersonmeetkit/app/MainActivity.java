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
import android.view.WindowInsets;
import android.view.WindowManager;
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
    private static final ExecutorService TRANSCRIPTION=Executors.newSingleThreadExecutor();
    private static final ExecutorService PLAYBACK=Executors.newSingleThreadExecutor();
    private static final ExecutorService RECONCILE=Executors.newSingleThreadExecutor();
    private static final AtomicBoolean operation=new AtomicBoolean();
    private final Handler handler=new Handler(Looper.getMainLooper());
    private LinearLayout layout,root,capturePanel,meetingsPanel,agentsPanel,historyRows,setupPanel,captureActions,navigation;private TextView status,recent,finishFeedbackView,captureIndicator;
    private final HistoryFocusEpoch historyFocus=new HistoryFocusEpoch();
    private LivingCaptureOrb captureOrb;private FrameLayout orbFrame;private LinearLayout hero,heroCopy,captureFooter,noteEntry;private TextView heroHeading,elapsedValue,elapsedCaption;private LinearLayout evidenceChipGroup;private final TextView[] evidenceChipViews=new TextView[3];private final MeetingElapsedDisplay elapsedDisplay=new MeetingElapsedDisplay();private ScrollView scroll;private Button captureNav,meetingsNav,agentsNav;private int tab=0;private String historySignature="";
    private static final int BG=0xff0f0e15, SURFACE=0xff252230, INK=0xfff8f1ea, MUTED=0xffd7cedf, AMBER=0xffffa24e;
    private EditText title,endpoint,token,note;private CheckBox consent,share;private Button start,pause,photo,mark,addNote,saveNote,finish,saveConfig,retry,history,review,resolvePhoto;
    private String pendingMeeting,pendingPhoto,exportMeeting,noteDraftMeeting="";private int pendingPhotoRequest;private long cameraForegroundEpoch;
    private LegacyStartGesture startGesture;private LegacyStartGesture.Tap pendingStartTap;private boolean captureForeground;
    private String finishRequestId="",finishFeedback="";private long finishRequestAt;private boolean finishAwaiting,finishTerminal,finishFeedbackHiddenForStart;
    private boolean visible,refreshing;private String activeId="",activeState="",activePhotoId="";private long lastCommand=0;
    // Disposable journeytest overlay only: no fixture agent route in standard package.
    private LinearLayout debugPanelHost;private TextView debugJourneyStatus;private Button debugChoose,debugConnect;
    private LegacyTranscriptWorkerSpike.Result debugTranscript;private SelectedTranscriptProjection debugProjection;
    private LegacyTranscriptProductCoordinator.Request debugRequest;private DebugJourneyAgentBinding.Session debugSession;
    private AlertDialog debugSelectDialog;private long debugJourneyEpoch;
    private LegacyTranscriptProductCoordinator.Request transcriptRequest;private TextView transcriptStatus,modelStatus;private Button transcriptStart,transcriptReopen,transcriptCancel,modelInstall;
    private LinearLayout meetingList,selectedPanel,selectedRows;private TextView selectedHeading,selectedStatus,selectedRange,selectedAgentStatus,selectedTransferDetail;
    private Button selectedPrev,selectedNext,selectedRefresh,selectedExport;
    private String selectedMeeting="";private long selectionGeneration=0;private final SelectedMediaFence selectedMediaFence=new SelectedMediaFence();
    private String pendingSelectedRefresh="";private AlertDialog selectedMediaDialog;private LegacySelectedMeeting selectedDetail;private int selectedPage=0;
    private int historyPage=0;private List<JSONObject> meetings=Collections.emptyList();private boolean historyTruncated;
    private long historyRequest=0,historyLoaded=-1;private Button previousPage,nextPage;
    private TextView uploadDestination,uploadChoiceSummary,headerPrivacy;private LinearLayout uploadDetails;private Button uploadToggle;private boolean idlePrivacyVerified;private String verifiedOrigin="",verifiedKey="",consentedOrigin="",consentedKey="";
    private boolean uploadVerified;
    private ProductPreferences savedPreferences=ProductPreferences.empty(),draftPreferences=ProductPreferences.empty();
    private TextView preferenceSummary,preferenceHelp;private EditText agentName;private Button addAgent,removeAgent,savePreferences;
    private Button agentChoice,languageChoice;private AlertDialog preferenceChoiceDialog;
    private static final AtomicBoolean playbackActive=new AtomicBoolean();
    private static final AtomicInteger playbackGeneration=new AtomicInteger();private static MediaPlayer player; // playback worker only
    private LocalPlaybackSession localPlayback; // main thread only

    @Override public void onCreate(Bundle b){super.onCreate(b);
        if(b!=null){pendingMeeting=b.getString("pendingMeeting");pendingPhoto=b.getString("pendingPhoto");pendingPhotoRequest=b.getInt("pendingPhotoRequest",0);exportMeeting=b.getString("exportMeeting");finishRequestId=b.getString("finishRequestId","");finishRequestAt=b.getLong("finishRequestAt");finishFeedback=b.getString("finishFeedback","");finishAwaiting=b.getBoolean("finishAwaiting");finishTerminal=b.getBoolean("finishTerminal");finishFeedbackHiddenForStart=b.getBoolean("finishFeedbackHiddenForStart");}
        scroll=new ScrollView(this);scroll.setFillViewport(true);
        root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(dp(16),dp(2),dp(16),dp(16));root.setBackgroundColor(BG);root.setLayoutDirection(View.LAYOUT_DIRECTION_LOCALE);scroll.addView(root);
        LinearLayout shell=new LinearLayout(this);shell.setOrientation(LinearLayout.VERTICAL);shell.setBackgroundColor(BG);shell.setLayoutDirection(View.LAYOUT_DIRECTION_LOCALE);
        layout=shell;captureIndicator=label("Mic status: checking");captureIndicator.setTextSize(14);captureIndicator.setTextColor(AMBER);captureIndicator.setGravity(android.view.Gravity.CENTER);captureIndicator.setPadding(dp(8),dp(4),dp(8),dp(4));captureIndicator.setVisibility(View.GONE);identify(captureIndicator,"capture_indicator");
        captureFooter=new LinearLayout(this);captureFooter.setOrientation(LinearLayout.HORIZONTAL);captureFooter.setBaselineAligned(false);captureFooter.setPadding(dp(8),dp(3),dp(8),dp(3));layout=captureFooter;pause=pagingButton("Pause microphone",this::toggle);subtle(pause);pauseAction(pause);pause.setMinimumHeight(dp(60));pause.setMinHeight(dp(60));LinearLayout.LayoutParams pauseGap=(LinearLayout.LayoutParams)pause.getLayoutParams();pauseGap.setMarginEnd(dp(8));pause.setLayoutParams(pauseGap);pause.setVisibility(View.GONE);finish=pagingButton("Finish meeting",this::finishMeeting);recordAction(finish);finish.setVisibility(View.GONE);captureFooter.setVisibility(View.GONE);
        shell.addView(scroll,new LinearLayout.LayoutParams(-1,0,1f));shell.addView(captureFooter,new LinearLayout.LayoutParams(-1,-2));layout=shell;
        finishFeedbackView=label("");finishFeedbackView.setTextSize(14);finishFeedbackView.setPadding(dp(12),dp(6),dp(12),dp(6));LinearLayout.LayoutParams receiptInsets=new LinearLayout.LayoutParams(-1,-2);receiptInsets.setMargins(dp(12),dp(3),dp(12),dp(3));finishFeedbackView.setLayoutParams(receiptInsets);finishFeedbackView.setBackground(card(0xff252230,0xff59456d));finishFeedbackView.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);showFinishFeedback(finishFeedback);
        navigation=new LinearLayout(this);navigation.setOrientation(LinearLayout.HORIZONTAL);navigation.setBaselineAligned(false);navigation.setPadding(dp(8),dp(4),dp(8),dp(3));navigation.setBackgroundColor(0xff191520);shell.addView(navigation,new LinearLayout.LayoutParams(-1,-2));setContentView(shell);
        // targetSDK35 edge-to-edge: keep the persistent controls and scroll viewport
        // inside system bars/cutout, including the visible IME when editing notes.
        if(Build.VERSION.SDK_INT>=35){
            getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            shell.setOnApplyWindowInsetsListener((view,insets)->{
                android.graphics.Insets safe=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
                view.setPadding(safe.left,safe.top,safe.right,safe.bottom);return insets;
            });
            shell.requestApplyInsets();
        }
        layout=root;LinearLayout brand=new LinearLayout(this);brand.setGravity(android.view.Gravity.CENTER_VERTICAL);brand.setOrientation(LinearLayout.HORIZONTAL);root.addView(brand,new LinearLayout.LayoutParams(-1,-2));
        ImageView logo=new ImageView(this);int logoId=getResources().getIdentifier("meetmekit_launcher","drawable",getPackageName());if(logoId!=0)logo.setImageResource(logoId);logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);brand.addView(logo,new LinearLayout.LayoutParams(dp(30),dp(30)));layout=brand;TextView header=heading("MeetMeKit");header.setTextSize(19);header.setPadding(dp(5),dp(3),0,dp(3));headerPrivacy=new TextView(this);headerPrivacy.setText("Checking");headerPrivacy.setTextSize(12);headerPrivacy.setTextColor(MUTED);headerPrivacy.setGravity(android.view.Gravity.END|android.view.Gravity.CENTER_VERTICAL);headerPrivacy.setPadding(dp(8),0,0,0);brand.addView(headerPrivacy,new LinearLayout.LayoutParams(0,-2,1));identify(headerPrivacy,"capture_privacy_badge");layout=root;
        layout=navigation;captureNav=navButton("Capture",()->showTab(0,true));meetingsNav=navButton("Meetings",()->showTab(1,true));agentsNav=navButton("Settings",()->showTab(2,true));layout=root;
        capturePanel=panel();layout=capturePanel;hero=new LinearLayout(this);hero.setOrientation(LinearLayout.HORIZONTAL);hero.setGravity(android.view.Gravity.CENTER_VERTICAL);capturePanel.addView(hero,new LinearLayout.LayoutParams(-1,-2));orbFrame=new FrameLayout(this);hero.addView(orbFrame,new LinearLayout.LayoutParams(dp(88),dp(88)));captureOrb=new LivingCaptureOrb(this);orbFrame.addView(captureOrb,new FrameLayout.LayoutParams(-1,-1));elapsedValue=new TextView(this);elapsedValue.setText(MeetingElapsedDisplay.UNKNOWN);elapsedValue.setTextColor(INK);elapsedValue.setTextSize(26);elapsedValue.setTypeface(android.graphics.Typeface.DEFAULT,android.graphics.Typeface.BOLD);elapsedValue.setGravity(android.view.Gravity.CENTER);elapsedValue.setMaxLines(1);elapsedValue.setPadding(dp(36),0,dp(36),0);if(Build.VERSION.SDK_INT>=26)elapsedValue.setAutoSizeTextTypeUniformWithConfiguration(14,26,1,android.util.TypedValue.COMPLEX_UNIT_SP);elapsedValue.setVisibility(View.GONE);orbFrame.addView(elapsedValue,new FrameLayout.LayoutParams(-1,-1));identify(elapsedValue,"capture_elapsed");heroCopy=new LinearLayout(this);heroCopy.setOrientation(LinearLayout.VERTICAL);heroCopy.setPaddingRelative(dp(12),0,0,0);hero.addView(heroCopy,new LinearLayout.LayoutParams(0,-2,1));layout=heroCopy;heroHeading=heading("Living meeting");elapsedCaption=compactLabel("Meeting elapsed (includes breaks)");elapsedCaption.setGravity(android.view.Gravity.CENTER);elapsedCaption.setVisibility(View.GONE);
        status=label("Checking local capture…");status.setTextSize(14);status.setTextColor(MUTED);status.setPadding(0,dp(2),0,dp(4));status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);evidenceChipGroup=new LinearLayout(this);evidenceChipGroup.setOrientation(LinearLayout.HORIZONTAL);evidenceChipGroup.setGravity(android.view.Gravity.CENTER);evidenceChipGroup.setBaselineAligned(false);heroCopy.addView(evidenceChipGroup,new LinearLayout.LayoutParams(-1,-2));
        for(int i=0;i<evidenceChipViews.length;i++){TextView chip=new TextView(this);chip.setTextSize(13);chip.setTextColor(INK);chip.setGravity(android.view.Gravity.CENTER);chip.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);chip.setPadding(dp(5),dp(4),dp(5),dp(4));chip.setBackground(card(0xff292030,i==0?0xffa66b46:0xff72568d));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);lp.setMargins(dp(3),dp(2),dp(3),dp(2));evidenceChipGroup.addView(chip,lp);chip.setVisibility(View.GONE);evidenceChipViews[i]=chip;}evidenceChipGroup.setVisibility(View.GONE);
        layout=capturePanel;setupPanel=section();layout=setupPanel;title=field("Meeting title (optional)",false);title.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(240)});consent=new CheckBox(this);consent.setText("Everyone agrees to recording and photos");styleCheck(consent);layout.addView(consent);
        uploadChoiceSummary=compactLabel("Upload off · stays on this device");uploadChoiceSummary.setTextColor(MUTED);start=button("Start meeting",this::startMeeting);recordAction(start);LinearLayout.LayoutParams startGap=(LinearLayout.LayoutParams)start.getLayoutParams();startGap.bottomMargin=dp(8);start.setLayoutParams(startGap);
        uploadToggle=button("Upload options",this::toggleUploadDetails);uploadToggle.setTextSize(14);uploadToggle.setContentDescription("Upload options, collapsed");uploadToggle.setBackgroundTintList(null);uploadToggle.setBackground(card(0xff211927,0xff55415f));uploadToggle.setTextColor(INK);identify(uploadToggle,"capture_upload_options");
        uploadDetails=new LinearLayout(this);uploadDetails.setOrientation(LinearLayout.VERTICAL);setupPanel.addView(uploadDetails);uploadDetails.setVisibility(View.GONE);layout=uploadDetails;uploadDestination=compactLabel("No verified private server. This meeting stays local.");
        uploadDestination.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        share=new CheckBox(this);share.setText("Allow automatic upload for this meeting");styleCheck(share);share.setSaveEnabled(false);layout.addView(share);
        share.setOnCheckedChangeListener((v,checked)->{
            consentedOrigin=checked&&uploadVerified?verifiedOrigin:"";consentedKey=checked&&uploadVerified?verifiedKey:"";
            if(checked&&!uploadVerified)share.setChecked(false);showUploadChoice();
        });
        preferenceSummary=compactLabel("");preferenceSummary.setTextColor(MUTED);layout=setupPanel;
        Button meetingInfo=button("Meeting info",()->new AlertDialog.Builder(this).setTitle("About recording").setMessage((Build.VERSION.SDK_INT<29?"Recording requires Android 10 or later.":"Pause for breaks. Segments are limited to 60 minutes or 64 MB.")+"\n\nOnly start when everyone agrees to recording and photos.\nThe decorative recording ring is not an audio-level display.").setPositiveButton("Close",null).show());subtle(meetingInfo);
        layout=capturePanel;captureActions=new LinearLayout(this);captureActions.setOrientation(LinearLayout.VERTICAL);captureActions.setPadding(0,dp(4),0,dp(4));capturePanel.addView(captureActions,new LinearLayout.LayoutParams(-1,-2));layout=captureActions;LinearLayout momentActions=paging();layout=momentActions;photo=momentAction("Take photo","photo",this::camera);addNote=momentAction("Add note","note",this::openNoteDraft);mark=momentAction("Mark important moment","highlight",()->add("highlight","Important moment"));layout=captureActions;
        noteEntry=section();layout=noteEntry;note=field("Quick note",false);note.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});saveNote=button("Save note",()->{String submitted=note.getText().toString(),value=submitted.trim();if(!value.isEmpty()&&canOpenNote(noteDraftMeeting))add("note",value,submitted);});noteEntry.setVisibility(View.GONE);
        layout=captureActions;review=button("Review interrupted local media",()->reviewMeeting(activeId,true));
        resolvePhoto=button("Resolve pending photo locally",this::resolvePendingPhoto);
        meetingsPanel=panel();meetingList=new LinearLayout(this);meetingList.setOrientation(LinearLayout.VERTICAL);meetingsPanel.addView(meetingList);layout=meetingList;heading("Previous meetings");recent=label("Loading your local meetings…");recent.setTextColor(MUTED);historyRows=new LinearLayout(this);historyRows.setOrientation(LinearLayout.VERTICAL);layout.addView(historyRows);
        LinearLayout historyPaging=paging();layout=historyPaging;previousPage=pagingButton("Previous page",()->changeHistoryPage(-1));nextPage=pagingButton("Next page",()->changeHistoryPage(1));layout=meetingList;pageControls(previousPage,nextPage,false,false);
        history=button("Refresh local meetings",this::requestHistory);subtle(history);
        label("Saved on this device. Agent insights are not available yet.").setTextColor(MUTED);
        selectedPanel=new LinearLayout(this);selectedPanel.setOrientation(LinearLayout.VERTICAL);meetingsPanel.addView(selectedPanel);selectedPanel.setVisibility(View.GONE);layout=selectedPanel;
        // Keep local actions before evidence; adapt to narrow/large-font screens
        // without clipping text or reducing either 48dp touch target.
        boolean compactDetail=DetailLayoutPolicy.compactRows(getResources().getConfiguration().screenWidthDp,getResources().getConfiguration().fontScale);
        LinearLayout detailActions=historyPair(compactDetail);layout=detailActions;
        Button back=button("Back to previous meetings",this::closeSelectedMeeting);subtle(back);identify(back,"history_back");historyPairChild(back,compactDetail,true);
        selectedExport=button("Export local ZIP",()->{if(selectedDetail!=null&&currentSelection(selectedDetail.id,selectionGeneration)&&!operation.get())export(selectedMeeting);});subtle(selectedExport);historyPairChild(selectedExport,compactDetail,false);selectedExport.setEnabled(false);
        layout=selectedPanel;selectedHeading=heading("Selected meeting");selectedHeading.setTextSize(20);selectedHeading.setPadding(0,dp(5),0,dp(3));
        selectedStatus=compactLabel("");selectedStatus.setPadding(0,dp(2),0,dp(3));selectedStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout evidenceHeader=historyPair(compactDetail);layout=evidenceHeader;
        TextView evidenceTitle=heading("Original evidence");evidenceTitle.setTextSize(18);evidenceTitle.setPadding(0,dp(3),0,dp(3));historyPairChild(evidenceTitle,compactDetail,true);
        selectedRange=compactLabel("");selectedRange.setTextSize(13);selectedRange.setPadding(0,dp(3),0,dp(3));historyPairChild(selectedRange,compactDetail,false);selectedRange.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        layout=selectedPanel;selectedRows=new LinearLayout(this);selectedRows.setOrientation(LinearLayout.VERTICAL);selectedPanel.addView(selectedRows);
        LinearLayout evidencePaging=paging();layout=evidencePaging;selectedPrev=pagingButton("Previous evidence page",()->changeEvidencePage(-1));selectedNext=pagingButton("Next evidence page",()->changeEvidencePage(1));layout=selectedPanel;pageControls(selectedPrev,selectedNext,false,false);
        compactLabel("Labels do not verify media bytes; open an item to review it.").setTextColor(MUTED);selectedRefresh=button("Refresh selected meeting",()->loadSelectedMeeting(selectedMeeting,false));subtle(selectedRefresh);
        heading("Transcript");transcriptStatus=label("Unavailable — no verified transcript for this legacy record.");
        if(LegacyTranscriptProductCoordinator.available(this)){
            transcriptStart=button("Transcribe saved audio (Hebrew)",()->requestTranscript(false));primary(transcriptStart);
            transcriptReopen=button("Reopen verified Hebrew transcript",()->requestTranscript(true));subtle(transcriptReopen);
            transcriptCancel=button("Cancel local transcription",this::cancelTranscript);subtle(transcriptCancel);transcriptCancel.setEnabled(false);
        }
        heading("Agent review");selectedAgentStatus=compactLabel("");selectedAgentStatus.setTextColor(MUTED);selectedTransferDetail=compactLabel("");selectedTransferDetail.setTextColor(MUTED);
        Button send=button("Send to agent",()->{});identify(send,"agent_unavailable");send.setEnabled(false);
        if(DebugJourneyAgentBinding.enabled(this)){
            heading("Synthetic agent journey test");debugJourneyStatus=compactLabel("Select exact saved transcript segments after local transcription.");
            debugChoose=button("Choose transcript segments for test agent",this::chooseDebugSegments);debugChoose.setEnabled(false);
            debugConnect=button("Open synthetic agent pairing",this::connectDebugAgent);debugConnect.setEnabled(false);
            Button disconnect=button("Close test agent session",this::retireDebugJourney);subtle(disconnect);
            debugPanelHost=new LinearLayout(this);debugPanelHost.setOrientation(LinearLayout.VERTICAL);selectedPanel.addView(debugPanelHost,new LinearLayout.LayoutParams(-1,-2));
        }

        agentsPanel=panel();layout=agentsPanel;heading("Settings");compactLabel("No verified agent connection is available here yet. Names stay on this device; no sharing is granted.").setTextColor(MUTED);layout=section();TextView agentsTitle=heading("Agents");agentsTitle.setTextSize(18);agentsTitle.setPadding(0,dp(3),0,dp(3));
        agentName=field("Add agent display name",false);agentName.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(ProductPreferences.MAX_NAME)});
        addAgent=button("Add named agent",this::addAgentPreference);subtle(addAgent);
        compactLabel("Preferred agent");agentChoice=preferenceChoiceButton(()->openPreferenceChoice(true));
        removeAgent=button("Remove selected name",this::removeAgentPreference);
        compactLabel("Preferred transcript language");languageChoice=preferenceChoiceButton(()->openPreferenceChoice(false));
        savePreferences=button("Save agent and language preferences",this::saveProductPreferences);primary(savePreferences);
        preferenceHelp=compactLabel("");preferenceHelp.setTextColor(MUTED);
        if(LegacyTranscriptProductCoordinator.available(this)){
            modelStatus=compactLabel("Hebrew local test model: installation not checked.");modelInstall=button("Install Hebrew offline model (72.3 MB)",this::requestModelInstall);
            compactLabel("Install explicitly before recording. Saving preferences never sends meeting data.").setTextColor(MUTED);
        }else compactLabel("No offline processing can start yet. Saving preferences does not download models, start transcription or send any meeting.").setTextColor(MUTED);
        savedPreferences=ProductPreferences.decode(getSharedPreferences("product-display-preferences",0).getString("v1",""));draftPreferences=savedPreferences;
        bindProductPreferences();
        layout=agentsPanel;layout=section();heading("Private server (existing upload path)");label("Upload is separate from agent delivery. You choose it for each meeting.").setTextColor(MUTED);
        endpoint=field("HTTPS server origin (optional)",false);token=field("Writer token (never displayed or sent except to this server)",true);token.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});
        endpoint.setText(getSharedPreferences("upload-config",0).getString("origin",""));
        android.text.TextWatcher edits=new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence s,int a,int c,int f){}
            public void onTextChanged(CharSequence s,int st,int before,int count){invalidateUploadConsent();}
            public void afterTextChanged(android.text.Editable e){}
        };endpoint.addTextChangedListener(edits);token.addTextChangedListener(edits);
        saveConfig=button("Save private server setup",this::saveConfig);retry=button("Retry approved deliveries",this::retryDeliveries);
        identify(pause,"capture_pause");identify(finish,"capture_finish");identify(finishFeedbackView,"finish_saved_receipt");identify(status,"capture_status");identify(start,"capture_start");identify(photo,"capture_photo");identify(mark,"capture_mark");identify(addNote,"capture_add_note");identify(note,"capture_note");identify(saveNote,"capture_save_note");identify(title,"capture_title");identify(consent,"capture_consent");identify(share,"capture_upload_consent");identify(captureNav,"nav_capture");identify(meetingsNav,"nav_meetings");identify(agentsNav,"nav_settings");identify(history,"history_refresh");identify(recent,"history_list_state");identify(selectedRefresh,"history_selected_refresh");identify(previousPage,"history_prev");identify(nextPage,"history_next");identify(selectedHeading,"history_selected_heading");identify(selectedRange,"history_evidence_range");identify(selectedPrev,"history_evidence_prev");identify(selectedNext,"history_evidence_next");identify(agentName,"settings_agent_name");identify(addAgent,"settings_agent_add");identify(removeAgent,"settings_agent_remove");identify(preferenceSummary,"capture_preference_summary");identify(preferenceHelp,"settings_language_availability");identify(languageChoice,"settings_language");identify(agentChoice,"settings_agent_choice");identify(savePreferences,"settings_save_preferences");identify(endpoint,"settings_origin");identify(token,"settings_token");identify(saveConfig,"settings_save_server");identify(selectedExport,"history_export");
        layout=root;showTab(0,false);
        controls(false,false,"",false);
    }
    @Override protected void onStart(){super.onStart();visible=true;idlePrivacyVerified=false;headerPrivacy.setText("Checking");verifiedOrigin="";verifiedKey="";invalidateUploadConsent();handler.post(tick);RECONCILE.execute(()->UploadJob.reconcile(getApplicationContext()));}
    @Override protected void onResume(){super.onResume();captureForeground=true;}
    @Override protected void onPause(){captureForeground=false;cameraForegroundEpoch++;captureOrb.stop();if(pendingStartTap!=null)pendingStartTap.revoke();if(startGesture!=null)startGesture.revoke();super.onPause();}
    @Override protected void onStop(){super.onStop();cancelTranscript();visible=false;dismissPreferenceChoice();captureOrb.stop();historyFocus.advance();if(pendingStartTap!=null)pendingStartTap.revoke();if(startGesture!=null)startGesture.revoke();handler.removeCallbacks(tick);if(!selectedMeeting.isEmpty())closeSelectedMeeting();else stopSelectedMedia();}
    @Override protected void onDestroy(){dismissPreferenceChoice();stopSelectedMedia();super.onDestroy();}
    @Override protected void onSaveInstanceState(Bundle b){super.onSaveInstanceState(b);b.putString("pendingMeeting",pendingMeeting);b.putString("pendingPhoto",pendingPhoto);b.putInt("pendingPhotoRequest",pendingPhotoRequest);b.putString("exportMeeting",exportMeeting);b.putString("finishRequestId",finishRequestId);b.putLong("finishRequestAt",finishRequestAt);b.putString("finishFeedback",finishFeedback);b.putBoolean("finishAwaiting",finishAwaiting);b.putBoolean("finishTerminal",finishTerminal);b.putBoolean("finishFeedbackHiddenForStart",finishFeedbackHiddenForStart);}
    private final Runnable tick=new Runnable(){public void run(){if(visible){refresh();handler.postDelayed(this,800);}}};
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private GradientDrawable card(int fill,int border){GradientDrawable d=new GradientDrawable();d.setColor(fill);d.setCornerRadius(dp(16));d.setStroke(dp(1),border);return d;}
    private GradientDrawable gradientCard(int top,int bottom,int border){GradientDrawable d=new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,new int[]{top,bottom});d.setCornerRadius(dp(16));d.setStroke(dp(1),border);return d;}
    private LinearLayout panel(){LinearLayout p=new LinearLayout(this);p.setOrientation(LinearLayout.VERTICAL);p.setPadding(0,dp(12),0,0);root.addView(p,new LinearLayout.LayoutParams(-1,-2));return p;}
    private TextView label(String s){TextView v=new TextView(this);v.setText(s);v.setTextSize(16);v.setTextColor(INK);v.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);v.setPadding(0,dp(8),0,dp(8));layout.addView(v);return v;}
    private TextView compactLabel(String s){TextView v=label(s);v.setTextSize(14);v.setPadding(0,dp(4),0,dp(4));return v;}
    private LinearLayout paging(){LinearLayout p=new LinearLayout(this);p.setOrientation(LinearLayout.HORIZONTAL);p.setBaselineAligned(false);layout.addView(p,new LinearLayout.LayoutParams(-1,-2));return p;}
    private Button pagingButton(String s,Runnable r){Button b=new Button(this);b.setText(s);styleButton(b);b.setTextSize(14);b.setOnClickListener(v->r.run());layout.addView(b,new LinearLayout.LayoutParams(0,-1,1));return b;}
    private void pageControls(Button previous,Button next,boolean hasPrevious,boolean hasNext){previous.setEnabled(hasPrevious);next.setEnabled(hasNext);((View)previous.getParent()).setVisibility(hasPrevious||hasNext?View.VISIBLE:View.GONE);}
    private TextView heading(String s){TextView v=label(s);v.setTextSize(22);v.setTypeface(android.graphics.Typeface.DEFAULT,android.graphics.Typeface.BOLD);if(Build.VERSION.SDK_INT>=28)v.setAccessibilityHeading(true);return v;}
    private void styleCheck(CheckBox box){box.setTextColor(INK);box.setTextSize(16);box.setMinHeight(dp(48));box.setButtonTintList(android.content.res.ColorStateList.valueOf(AMBER));}
    private void showTab(int requested,boolean refreshNow){
        if(tab!=requested)cancelTranscript();
        if(requested!=0&&LivingProductState.mustShowCapture(!activeId.isEmpty(),CaptureService.running,CaptureService.launchPending))requested=0;
        if((requested!=1||refreshNow)&&!selectedMeeting.isEmpty())closeSelectedMeeting();
        dismissPreferenceChoice();historyFocus.advance();if(tab!=requested)cameraForegroundEpoch++;tab=requested;headerPrivacy.setVisibility(tab==0?View.VISIBLE:View.GONE);capturePanel.setVisibility(tab==0?View.VISIBLE:View.GONE);meetingsPanel.setVisibility(tab==1?View.VISIBLE:View.GONE);agentsPanel.setVisibility(tab==2?View.VISIBLE:View.GONE);
        captureNav.setSelected(tab==0);meetingsNav.setSelected(tab==1);agentsNav.setSelected(tab==2);navGlyph(captureNav,"capture",tab==0);navGlyph(meetingsNav,"meetings",tab==1);navGlyph(agentsNav,"settings",tab==2);
        captureNav.setContentDescription("Capture"+(tab==0?", selected":""));meetingsNav.setContentDescription("Meetings"+(tab==1?", selected":""));agentsNav.setContentDescription("Settings, Agents"+(tab==2?", selected":""));
        if(tab==1&&refreshNow)requestHistory();
        long focusEpoch=historyFocus.snapshot();int shownTab=tab;
        scroll.post(()->{if(visible&&!isDestroyed()&&tab==shownTab&&historyFocus.current(focusEpoch))scroll.scrollTo(0,0);});
    }
    private Button preferenceChoiceButton(Runnable open){
        Button choice=button("",open);subtle(choice);choice.setTextSize(16);
        choice.setGravity(android.view.Gravity.START|android.view.Gravity.CENTER_VERTICAL);
        choice.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);choice.setPaddingRelative(dp(12),dp(4),dp(12),dp(4));
        choice.setMinHeight(dp(48));choice.setMinimumHeight(dp(48));
        int arrow=getResources().getIdentifier("preference_chevron","drawable",getPackageName());
        choice.setCompoundDrawablesRelativeWithIntrinsicBounds(0,0,arrow,0);choice.setCompoundDrawablePadding(dp(8));
        return choice;
    }
    private boolean canChoosePreference(){
        return visible&&captureForeground&&!isDestroyed()&&tab==2&&activeId.isEmpty()&&!CaptureService.running&&!CaptureService.launchPending&&!operation.get()&&savePreferences.isEnabled();
    }
    private void dismissPreferenceChoice(){
        AlertDialog previous=preferenceChoiceDialog;preferenceChoiceDialog=null;if(previous!=null)previous.dismiss();
    }
    private void openPreferenceChoice(boolean agent){
        if(!canChoosePreference()||preferenceChoiceDialog!=null)return;
        final PreferenceChoices choices=new PreferenceChoices(draftPreferences,agent);
        int theme=getResources().getIdentifier("MeetMeKitPreferenceDialogTheme","style",getPackageName());
        AlertDialog.Builder builder=new AlertDialog.Builder(this,theme).setTitle(agent?"Choose preferred agent":"Choose transcript language");
        Context context=builder.getContext();
        final int viewport=getWindow().getDecorView().getHeight()>0?getWindow().getDecorView().getHeight():getResources().getDisplayMetrics().heightPixels;
        final int limit=Math.max(dp(120),viewport/2);
        ScrollView choicesScroll=new ScrollView(context){
            @Override protected void onMeasure(int widthSpec,int heightSpec){
                int available=View.MeasureSpec.getMode(heightSpec)==View.MeasureSpec.UNSPECIFIED?limit:Math.min(limit,View.MeasureSpec.getSize(heightSpec));
                super.onMeasure(widthSpec,View.MeasureSpec.makeMeasureSpec(Math.max(0,available),View.MeasureSpec.AT_MOST));
            }
        };
        identify(choicesScroll,"settings_choice_list");
        LinearLayout rows=new LinearLayout(context);rows.setOrientation(LinearLayout.VERTICAL);rows.setLayoutDirection(View.LAYOUT_DIRECTION_LOCALE);rows.setPadding(dp(12),dp(4),dp(12),dp(4));choicesScroll.addView(rows);
        AlertDialog dialog=builder.setView(choicesScroll).setNegativeButton("Cancel",null).create();
        for(PreferenceChoices.Option option:choices.options){
            Button row=new Button(context);row.setText(option.label);styleButton(row);subtle(row);row.setTextSize(16);row.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);row.setGravity(android.view.Gravity.START|android.view.Gravity.CENTER_VERTICAL);
            row.setPaddingRelative(dp(12),dp(6),dp(12),dp(6));row.setMinimumHeight(dp(48));row.setMinHeight(dp(48));
            row.setContentDescription(option.description());row.setSelected(option.selected);
            if(option.selected){row.setBackground(card(0xff3b304d,0xffd5aef5));row.setTextColor(INK);}
            identify(row,agent?"settings_agent_option":"settings_language_option");
            LinearLayout.LayoutParams params=new LinearLayout.LayoutParams(-1,-2);params.bottomMargin=dp(4);rows.addView(row,params);
            row.setOnClickListener(v->{
                if(preferenceChoiceDialog!=dialog||!canChoosePreference()){dialog.dismiss();return;}
                ProductPreferences chosen=choices.choose(draftPreferences,option);
                if(chosen!=null){draftPreferences=chosen;bindProductPreferences();}
                dialog.dismiss();
            });
        }
        preferenceChoiceDialog=dialog;
        dialog.setOnDismissListener(d->{if(preferenceChoiceDialog==dialog)preferenceChoiceDialog=null;});
        dialog.show();Button cancel=dialog.getButton(AlertDialog.BUTTON_NEGATIVE);
        cancel.setAllCaps(false);cancel.setText("Cancel");cancel.setContentDescription("Cancel");cancel.setMinHeight(dp(48));cancel.setMinimumHeight(dp(48));cancel.setMinWidth(dp(64));cancel.setMinimumWidth(dp(64));identify(cancel,"settings_choice_cancel");
    }
    private void bindProductPreferences(){
        String agent=PreferenceChoices.agentLabel(draftPreferences.selected),language=ProductPreferences.languageLabel(draftPreferences.language);
        agentChoice.setText(agent);agentChoice.setContentDescription("Preferred agent: "+agent);
        languageChoice.setText(language);languageChoice.setContentDescription("Preferred transcript language: "+language);
        updatePreferenceHelp();showSavedPreference();
    }
    private ProductPreferences currentPreferenceDraft(){return draftPreferences;}
    private void updatePreferenceHelp(){
        try{ProductPreferences current=currentPreferenceDraft();preferenceHelp.setText(ProductPreferences.languageAvailability(current.language)+" No verified agent connection.");
            removeAgent.setVisibility(current.selected.isEmpty()?View.GONE:View.VISIBLE);removeAgent.setEnabled(!current.selected.isEmpty()&&savePreferences.isEnabled()&&!operation.get()&&activeId.isEmpty());
        }catch(Exception ignored){removeAgent.setEnabled(false);removeAgent.setVisibility(View.GONE);}
    }
    private void showSavedPreference(){
        preferenceSummary.setText((savedPreferences.selected.isEmpty()?"Agent preference: No default (local only)":"Agent preference: "+savedPreferences.selected+" (not connected)")+"\nTranscript language preference: "+ProductPreferences.languageLabel(savedPreferences.language)+(LegacyTranscriptProductCoordinator.available(this)?". Hebrew model requires explicit install and selection.":". Processing is unavailable."));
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
        pageControls(previousPage,nextPage,false,false);refresh();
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
            layout=historyRows;layout=section();TextView name=label(m.optString("title","Meeting"));name.setTextSize(18);name.setTextColor(INK);name.setTypeface(android.graphics.Typeface.DEFAULT,android.graphics.Typeface.BOLD);name.setCompoundDrawablesRelativeWithIntrinsicBounds(new MeetingGlyph("meetings",dp(22),AMBER),null,null,null);name.setCompoundDrawablePadding(dp(8));compactLabel("Started: "+FinishUiOutcome.localWhen(m.optString("started_at"),java.time.ZoneId.systemDefault(),Locale.getDefault())).setTextColor(MUTED);TextView deliveryBadge=compactLabel(LivingProductState.delivery(m.optString("delivery")));LinearLayout.LayoutParams badgeParams=new LinearLayout.LayoutParams(-2,-2);badgeParams.bottomMargin=dp(8);deliveryBadge.setLayoutParams(badgeParams);deliveryBadge.setPadding(dp(9),dp(3),dp(9),dp(3));deliveryBadge.setBackground(card(0xff211929,0xff59456d));deliveryBadge.setTextColor(MUTED);
            Button open=button("Open meeting",()->loadSelectedMeeting(mid,true));subtle(open);identify(open,"history_row");open.setContentDescription("Open meeting: "+m.optString("title","Meeting"));
        }
        recent.setText(data.isEmpty()?"No finished meetings in the loaded local list.":(data.size()<=LivingProductState.PAGE_SIZE?data.size()+(data.size()==1?" meeting":" meetings"):"Meetings "+(from+1)+"–"+to+" of "+data.size())+(historyTruncated?" · older records may not be included":""));
        pageControls(previousPage,nextPage,historyPage>0,to<data.size());layout=previous;
    }
    private void closeSelectedMeeting(){
        cancelTranscript();if(transcriptStatus!=null)transcriptStatus.setText("No verified transcript loaded.");
        historyFocus.advance();selectedMediaFence.invalidate();stopSelectedMedia();pendingSelectedRefresh="";selectedMeeting="";selectedDetail=null;selectedPage=0;
        selectedRows.removeAllViews();selectedHeading.setText("Selected meeting");selectedStatus.setText("");selectedRange.setText("");selectedAgentStatus.setText("");selectedTransferDetail.setText("");selectedPanel.setVisibility(View.GONE);meetingList.setVisibility(View.VISIBLE);
        if(tab==1)revealHistoryTarget(recent,()->visible&&!isDestroyed()&&tab==1&&selectedMeeting.isEmpty());
    }
    @Override public void onBackPressed(){if(tab==1&&!selectedMeeting.isEmpty()){closeSelectedMeeting();return;}super.onBackPressed();}
    private void loadSelectedMeeting(String mid,boolean resetPage){
        if(!MeetingStore.validId(mid)||tab!=1||!activeId.isEmpty()||CaptureService.running||CaptureService.launchPending)return;
        historyFocus.advance();selectedMediaFence.invalidate();stopSelectedMedia();
        cancelTranscript();if(transcriptStatus!=null)transcriptStatus.setText("No verified transcript loaded.");selectedMeeting=mid;selectedDetail=null;if(resetPage)selectedPage=0;long generation=selectedMediaFence.open(mid);selectionGeneration=generation;
        pendingSelectedRefresh="";
        meetingList.setVisibility(View.GONE);selectedPanel.setVisibility(View.VISIBLE);selectedRows.removeAllViews();
        selectedHeading.setText("Loading selected meeting…");selectedStatus.setText("");selectedRange.setText("");selectedAgentStatus.setText("");selectedTransferDetail.setText("");pageControls(selectedPrev,selectedNext,false,false);selectedExport.setEnabled(false);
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

    private void retireDebugJourney(){
        debugJourneyEpoch++;if(debugSelectDialog!=null){debugSelectDialog.dismiss();debugSelectDialog=null;}
        if(debugRequest!=null){debugRequest.cancel();debugRequest=null;}
        if(debugSession!=null){DebugJourneyAgentBinding.Session old=debugSession;debugSession=null;old.close();}
        if(debugPanelHost!=null)debugPanelHost.removeAllViews();debugTranscript=null;debugProjection=null;
        if(debugChoose!=null)debugChoose.setEnabled(false);if(debugConnect!=null)debugConnect.setEnabled(false);
        if(debugJourneyStatus!=null)debugJourneyStatus.setText("Test agent session closed. Reopen verified local transcript to select segments.");
    }
    private void chooseDebugSegments(){
        if(debugChoose==null||debugTranscript==null||debugRequest!=null||debugSession!=null||!currentSelection(selectedMeeting,selectionGeneration))return;
        LegacyTranscriptWorkerSpike.Result result=debugTranscript;ArrayList<LegacyTranscriptWorkerSpike.Segment> rows=new ArrayList<>();ArrayList<String> labels=new ArrayList<>();int n=0;
        for(LegacyTranscriptWorkerSpike.Segment row:result.ordered){n++;if(!row.text.trim().isEmpty()){rows.add(row);labels.add("Saved audio segment "+n+" · "+row.frames/16000+" seconds");}}
        if(rows.isEmpty()){debugJourneyStatus.setText("No nonempty transcript segments available");return;}
        boolean[] choices=new boolean[rows.size()];String mid=selectedMeeting;long generation=selectionGeneration,epoch=debugJourneyEpoch;
        debugSelectDialog=new AlertDialog.Builder(this).setTitle("Choose transcript segments (synthetic test only)").setMultiChoiceItems(labels.toArray(new String[0]),choices,(d,index,checked)->choices[index]=checked)
            .setNegativeButton("Cancel",null).setPositiveButton("Prepare selected text",(d,w)->{
                if(!currentSelection(mid,generation)||epoch!=debugJourneyEpoch||debugTranscript!=result)return;
                ArrayList<String> ids=new ArrayList<>();for(int i=0;i<choices.length;i++)if(choices[i])ids.add(rows.get(i).id);
                if(ids.isEmpty()){debugJourneyStatus.setText("Choose at least one segment. Nothing shared.");return;}
                prepareDebugProjection(result,ids,mid,generation,epoch);
            }).create();debugSelectDialog.setOnDismissListener(d->debugSelectDialog=null);debugSelectDialog.show();
    }
    private void prepareDebugProjection(LegacyTranscriptWorkerSpike.Result result,List<String> ids,String mid,long generation,long epoch){
        LegacyTranscriptProductCoordinator.Request req=new LegacyTranscriptProductCoordinator.Request();debugRequest=req;debugProjection=null;debugChoose.setEnabled(false);debugConnect.setEnabled(false);debugJourneyStatus.setText("Verifying exact selected text…");
        TRANSCRIPTION.execute(()->{
            SelectedTranscriptProjection p=null;LegacyTranscriptProductCoordinator.HeldRead checked=null;
            try{checked=LegacyTranscriptProductCoordinator.openSelectedRead(getApplicationContext(),mid,result.key,ids,req);SelectedTranscriptProjection candidate=checked.selected();if(checked.current(candidate)&&req.current()){DebugJourneyAgentBinding.stage(getApplicationContext(),candidate);p=candidate;}}catch(Exception rejected){p=null;}
            SelectedTranscriptProjection projection=p;LegacyTranscriptProductCoordinator.HeldRead displayLease=checked;
            handler.post(()->{try{if(debugRequest!=req)return;debugRequest=null;if(!req.current()||debugJourneyEpoch!=epoch||!currentSelection(mid,generation))return;
                boolean ready=projection!=null&&displayLease!=null&&displayLease.publicationAllowed();debugChoose.setEnabled(true);debugProjection=ready?projection:null;debugConnect.setEnabled(ready);
                debugJourneyStatus.setText(!ready?"Selected text unavailable. Nothing shared.":"Exact selected text ready for synthetic pairing. Nothing shared. Selection version: "+projection.version);
            }finally{if(displayLease!=null)TRANSCRIPTION.execute(()->{try{displayLease.close();}catch(Exception ignored){}});}});
        });
    }

    private void connectDebugAgent(){
        if(debugProjection==null||debugRequest!=null||debugSession!=null||!currentSelection(selectedMeeting,selectionGeneration))return;
        final SelectedTranscriptProjection p=debugProjection;final long epoch=debugJourneyEpoch,generation=selectionGeneration;final String mid=selectedMeeting;
        LegacyTranscriptProductCoordinator.Request req=new LegacyTranscriptProductCoordinator.Request();debugRequest=req;debugChoose.setEnabled(false);debugConnect.setEnabled(false);debugJourneyStatus.setText("Verifying synthetic pairing and selected text…");
        TRANSCRIPTION.execute(()->{DebugJourneyAgentBinding.Session candidate=null;try{candidate=DebugJourneyAgentBinding.Session.open(getApplicationContext(),p,req,TRANSCRIPTION);}catch(Exception rejected){}
            DebugJourneyAgentBinding.Session verified=candidate;handler.post(()->{
                if(debugRequest!=req||!req.current()||debugJourneyEpoch!=epoch||!currentSelection(mid,generation)){if(verified!=null)verified.close();return;}
                debugRequest=null;if(verified==null){debugJourneyStatus.setText("Synthetic pairing unavailable. No sharing granted.");debugConnect.setEnabled(true);debugChoose.setEnabled(true);return;}
                debugSession=verified;debugJourneyStatus.setText("Exact synthetic test pairing verified. Explicit consent required.");debugPanelHost.removeAllViews();
                debugPanelHost.addView(verified.attach(this,()->debugSession==verified&&debugJourneyEpoch==epoch&&currentSelection(mid,generation)),new LinearLayout.LayoutParams(-1,-2));
            });
        });
    }
    private void cancelTranscript(){
        retireDebugJourney();
        LegacyTranscriptProductCoordinator.Request current=transcriptRequest;
        if(current!=null){current.cancel();if(transcriptStatus!=null)transcriptStatus.setText("Cancellation requested; native cleanup pending.");}
    }
    private void requestModelInstall(){
        if(!visible||isDestroyed()||tab!=2||transcriptRequest!=null||operation.get())return;
        new AlertDialog.Builder(this).setTitle("Install Hebrew offline model?").setMessage("Verify and install the bundled 72.3 MB Hebrew model on this device. No network transfer. This is an isolated test build; existing recordings have no retroactive completion proof.")
          .setNegativeButton("Cancel",null).setPositiveButton("Install",(d,w)->{
            if(!visible||isDestroyed()||tab!=2||transcriptRequest!=null)return;
            LegacyTranscriptProductCoordinator.Request req=new LegacyTranscriptProductCoordinator.Request();transcriptRequest=req;
            modelInstall.setEnabled(false);modelStatus.setText("Verifying model files…");
            TRANSCRIPTION.execute(()->{boolean ok=false;try{LegacyTranscriptProductCoordinator.installBundledPack(getApplicationContext(),req);ok=true;}catch(Exception|LinkageError unavailable){}
                boolean success=ok;handler.post(()->{if(transcriptRequest!=req)return;transcriptRequest=null;if(isDestroyed())return;modelInstall.setEnabled(true);
                    if(visible&&tab==2)modelStatus.setText(success&&req.current()?"Hebrew offline model verified. Record a new meeting.":"Model install not verified. Retry explicitly.");});});
          }).show();
    }
    private void requestTranscript(boolean reopen){
        if(selectedDetail==null||transcriptRequest!=null||operation.get()||playbackActive.get()||!currentSelection(selectedMeeting,selectionGeneration))return;
        retireDebugJourney();String mid=selectedMeeting;long generation=selectionGeneration;
        if(reopen){beginTranscript(mid,generation,true);return;}
        new AlertDialog.Builder(this).setTitle("Transcribe saved audio locally in Hebrew?").setMessage("Only this finished meeting's verified saved audio is processed on this device. Notes, photos and retained camera files are excluded. No agent transfer.")
          .setNegativeButton("Cancel",null).setPositiveButton("Transcribe",(d,w)->beginTranscript(mid,generation,false)).show();
    }
    private void beginTranscript(String mid,long generation,boolean reopen){
        if(transcriptRequest!=null||!currentSelection(mid,generation)||playbackActive.get()||operation.get())return;
        LegacyTranscriptProductCoordinator.Request req=new LegacyTranscriptProductCoordinator.Request();transcriptRequest=req;
        transcriptStart.setEnabled(false);transcriptReopen.setEnabled(false);transcriptCancel.setEnabled(true);
        transcriptStatus.setText(reopen?"Verifying saved transcript…":"Processing verified saved audio…");
        TRANSCRIPTION.execute(()->{
            LegacyTranscriptWorkerSpike.Result r=null;boolean ok=false,claimed=false;LegacyTranscriptProductCoordinator.VerifiedDisplay checked=null;
            try{r=LegacyTranscriptProductCoordinator.execute(getApplicationContext(),mid,req,reopen);ok=true;claimed=req.publicationClaimed();
                if(r!=null&&req.current()){checked=LegacyTranscriptProductCoordinator.openDisplay(getApplicationContext(),mid,r.key,req);r=checked.result;}
            }catch(Exception|LinkageError unavailable){if(checked==null&&r==null)claimed=req.publicationClaimed();ok=false;}
            LegacyTranscriptWorkerSpike.Result result=r;boolean success=ok,publicationClaimed=claimed;LegacyTranscriptProductCoordinator.VerifiedDisplay displayLease=checked;
            handler.post(()->{try{if(transcriptRequest!=req)return;transcriptRequest=null;if(isDestroyed())return;
                transcriptStart.setEnabled(true);transcriptReopen.setEnabled(true);transcriptCancel.setEnabled(false);
                if(!currentSelection(mid,generation))return;
                if(!req.current()){
                    transcriptStatus.setText(publicationClaimed?"Cancellation arrived after the publication claim. Reopen explicitly to verify the saved outcome.":"Canceled before new publication. No new transcript version was saved.");return;
                }
                if(!success){transcriptStatus.setText("Transcript unavailable. Verify model installation and a new normal-Finish recording. Retry explicitly.");return;}
                if(result==null){transcriptStatus.setText("No verified transcript version saved.");return;}
                if(displayLease==null||!displayLease.publicationAllowed()){transcriptStatus.setText("Result selection changed; reopen explicitly.");return;}
                StringBuilder display=new StringBuilder("Verified saved-audio result (Hebrew) · local only\nSource integrity verified. Transcription may be inaccurate and covers only these saved audio segments, not necessarily the whole meeting.\n");
                display.append("Transcript version: ").append(result.key).append("\n");
                for(LegacyTranscriptWorkerSpike.Segment row:result.ordered)
                    display.append("\nSaved audio segment · ").append(row.frames/16000).append(" seconds\n").append(row.text.isEmpty()?"No speech transcribed":row.text).append("\n");
                transcriptStatus.setText(display.toString());if(debugChoose!=null){debugTranscript=result;debugChoose.setEnabled(true);debugJourneyStatus.setText("Verified local transcript ready. Select nonempty segments for the synthetic test agent.");}
            }finally{if(displayLease!=null)TRANSCRIPTION.execute(()->{try{displayLease.close();}catch(Exception ignored){}});}});
        });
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
        selectedStatus.setText("Finished local record\n"+FinishUiOutcome.localTiming(m.started,m.finished,java.time.ZoneId.systemDefault(),Locale.getDefault())+
            "\n"+LivingProductState.delivery(m.delivery));
        selectedAgentStatus.setText("Agent review unavailable");selectedTransferDetail.setText(m.transferExplanation()+"\n"+m.agentExplanation());
        selectedExport.setEnabled(true);renderEvidence();
    }
    private void renderEvidence(){
        LegacySelectedMeeting m=selectedDetail;if(m==null)return;
        selectedPage=LegacySelectedMeeting.page(selectedPage,m.rows.size());
        int from=selectedPage*LegacySelectedMeeting.PAGE,to=Math.min(m.rows.size(),from+LegacySelectedMeeting.PAGE);
        selectedRows.removeAllViews();LinearLayout before=layout;layout=selectedRows;
        for(int i=from;i<to;i++){
            layout=selectedRows;LinearLayout timeline=new LinearLayout(this);timeline.setOrientation(LinearLayout.HORIZONTAL);timeline.setBaselineAligned(false);selectedRows.addView(timeline,new LinearLayout.LayoutParams(-1,-2));LegacySelectedMeeting.Row r=m.rows.get(i);TextView typeGlyph=new TextView(this);typeGlyph.setGravity(android.view.Gravity.TOP|android.view.Gravity.CENTER_HORIZONTAL);typeGlyph.setPadding(0,dp(8),0,0);typeGlyph.setCompoundDrawablesWithIntrinsicBounds(null,new MeetingGlyph(r.kind,dp(21),AMBER),null,null);typeGlyph.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);GradientDrawable rail=new GradientDrawable();rail.setColor(0xff5f4867);typeGlyph.setBackground(new android.graphics.drawable.InsetDrawable(rail,dp(13),dp(38),dp(13),0));timeline.addView(typeGlyph,new LinearLayout.LayoutParams(dp(28),-1));LinearLayout body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);body.setPaddingRelative(dp(6),0,0,0);timeline.addView(body,new LinearLayout.LayoutParams(0,-2,1));layout=body;layout=evidenceSection();String meta=r.label+" · "+FinishUiOutcome.localWhen(r.time,java.time.ZoneId.systemDefault(),Locale.getDefault());TextView rowKind=compactLabel(meta+(r.text.isEmpty()?"":"\n"+r.text));android.text.SpannableString styled=new android.text.SpannableString(rowKind.getText());styled.setSpan(new android.text.style.ForegroundColorSpan(AMBER),0,meta.length(),0);rowKind.setText(styled);
            if(r.playable()){String action="audio".equals(r.kind)?"Listen to local audio":"View local photo";
                Button open=button(action,()->openSelectedMedia(m.id,r));subtle(open);open.setMinimumHeight(dp(48));open.setMinHeight(dp(48));identify(open,"audio".equals(r.kind)?"audio_play":"photo_view");open.setContentDescription(action+", "+r.label+", "+r.time);
            }
        }
        layout=before;selectedRange.setText(m.rows.isEmpty()?"No local evidence recorded.":"Evidence "+(from+1)+"–"+to+" of "+m.rows.size()+(m.truncated?" (additional entries omitted)":""));
        pageControls(selectedPrev,selectedNext,selectedPage>0,to<m.rows.size());
    }
    private void openSelectedMedia(String mid,LegacySelectedMeeting.Row row){
        long generation=selectionGeneration;if(!currentSelection(mid,generation)||operation.get())return;
        final File[] found={null};
        perform(()->{LegacySelectedMeeting current=new LegacySelectedMeeting(mid,MeetingStore.load(this,mid),MeetingStore.localMedia(this,mid));
            for(LegacySelectedMeeting.Row r:current.rows)if(row.sameMedia(r)){found[0]=MeetingStore.asset(this,mid,r.filename);break;}
            if(found[0]==null)throw new IOException("Evidence changed");
        },()->{if(!currentSelection(mid,generation))return;
            if("audio".equals(row.kind))play(found[0],mid,generation,row.saved);else viewPhoto(found[0],row.label,mid,generation,row.saved);
        },"Evidence changed or became unavailable. Refresh selected meeting.",()->currentSelection(mid,generation),()->{});
    }
    private void toggleUploadDetails(){boolean open=uploadDetails.getVisibility()!=View.VISIBLE;uploadDetails.setVisibility(open?View.VISIBLE:View.GONE);uploadToggle.setContentDescription("Upload options, "+(open?"expanded":"collapsed"));}
    private void showUploadChoice(){
        // Display-only; exact checked state/origin/key gates remain in startMeeting.
        String message=share.isChecked()&&uploadVerified?"Upload selected · "+verifiedOrigin:"Upload off · stays on this device";if(!message.contentEquals(uploadChoiceSummary.getText()))uploadChoiceSummary.setText(message);if(idlePrivacyVerified&&activeId.isEmpty()&&!CaptureService.running&&!CaptureService.launchPending&&!operation.get()){String privacy=share.isChecked()&&uploadVerified?"Upload chosen":"Local only";if(!privacy.contentEquals(headerPrivacy.getText()))headerPrivacy.setText(privacy);}
    }
    private void invalidateUploadConsent(){
        uploadVerified=false;share.setChecked(false);consentedOrigin="";consentedKey="";share.setEnabled(false);
        uploadDestination.setText("Checking private server. This meeting stays local unless you opt in.");showUploadChoice();
    }
    private void refreshUploadConsent(String origin,String key,boolean credentialsValid,boolean ready){
        SharedPreferences config=getSharedPreferences("upload-config",0);
        boolean current=credentialsValid&&LivingProductState.uploadMatches(origin,key,config.getString("origin",""),config.getString("key",""),endpoint.getText().toString(),!token.getText().toString().isEmpty());
        if(!current||!origin.equals(verifiedOrigin)||!key.equals(verifiedKey)){share.setChecked(false);consentedOrigin="";consentedKey="";}
        verifiedOrigin=origin;verifiedKey=key;uploadVerified=current;
        String message=current?"Automatic upload destination: "+origin:"No matching verified private server. This meeting stays local; review Settings.";
        if(!message.contentEquals(uploadDestination.getText()))uploadDestination.setText(message);
        share.setEnabled(current&&ready&&activeId.isEmpty()&&!CaptureService.running&&!CaptureService.launchPending);showUploadChoice();
    }
    private void identify(View view,String name){int id=getResources().getIdentifier(name,"id",getPackageName());if(id!=0)view.setId(id);if("history_row".equals(name)||"audio_play".equals(name)||"photo_view".equals(name))view.setSaveFromParentEnabled(false);}
    private LinearLayout historyPair(boolean horizontal){LinearLayout group=new LinearLayout(this);group.setOrientation(horizontal?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);group.setBaselineAligned(false);group.setGravity(android.view.Gravity.CENTER_VERTICAL);layout.addView(group,new LinearLayout.LayoutParams(-1,-2));return group;}
    private void historyPairChild(View child,boolean horizontal,boolean first){LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(horizontal?0:-1,-2,horizontal?1f:0f);if(horizontal){lp.setMarginStart(dp(first?0:4));lp.setMarginEnd(dp(first?4:0));}else if(!first)lp.topMargin=dp(4);child.setLayoutParams(lp);}
    private LinearLayout evidenceSection(){LinearLayout group=new LinearLayout(this);group.setOrientation(LinearLayout.VERTICAL);group.setPadding(dp(10),dp(6),dp(10),dp(6));group.setBackground(card(SURFACE,0xff4b405d));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,dp(4),0,dp(4));layout.addView(group,lp);return group;}
    private LinearLayout section(){LinearLayout group=new LinearLayout(this);group.setOrientation(LinearLayout.VERTICAL);group.setPadding(dp(14),dp(12),dp(14),dp(12));group.setBackground(card(SURFACE,0xff4b405d));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,dp(8),0,dp(8));layout.addView(group,lp);return group;}
    private android.content.res.ColorStateList tint(int normal,int disabled,int selected){return new android.content.res.ColorStateList(new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{android.R.attr.state_selected},new int[]{}},new int[]{disabled,selected,normal});}
    private void styleButton(Button b){b.setTextColor(tint(INK,0xffa9a0b6,0xff17121e));b.setBackgroundTintList(tint(0xff3b304d,0xff272330,0xffc6b2f2));b.setAllCaps(false);b.setTextSize(16);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));}
    private void primary(Button b){b.setBackgroundTintList(tint(AMBER,0xff392c35,AMBER));b.setTextColor(tint(BG,0xffa9a0b6,BG));}
    private Button momentAction(String text,String glyph,Runnable action){Button b=pagingButton(text,action);subtle(b);b.setTextSize(13);b.setMinHeight(dp(64));b.setMinimumHeight(dp(64));b.setPadding(dp(5),dp(6),dp(5),dp(6));b.setCompoundDrawablesWithIntrinsicBounds(null,new MeetingGlyph(glyph,dp(20),INK),null,null);b.setCompoundDrawablePadding(dp(3));LinearLayout.LayoutParams lp=(LinearLayout.LayoutParams)b.getLayoutParams();lp.setMargins(dp(3),0,dp(3),0);b.setLayoutParams(lp);return b;}
    private boolean canOpenNote(String owner){return visible&&captureForeground&&!isDestroyed()&&addNote.isEnabled()&&MeetingStore.validId(owner)&&owner.equals(activeId)&&CaptureService.running&&owner.equals(CaptureService.notificationMeeting)&&owner.equals(CaptureService.microphoneMeeting)&&!CaptureService.inputUnconfirmed&&"recording".equals(activeState);}
    private void openNoteDraft(){String owner=activeId;if(!canOpenNote(owner))return;
        if(!noteDraftMeeting.equals(owner)&&note.length()>0){new AlertDialog.Builder(this).setTitle("Previous unsaved note").setMessage("This draft belongs to an earlier meeting and will not be attached here. Discard it to open a new note.").setNegativeButton("Cancel",null).setPositiveButton("Discard draft",(d,w)->{if(canOpenNote(owner)){note.setText("");showNoteDraft(owner);}}).show();return;}
        showNoteDraft(owner);}
    private void showNoteDraft(String owner){if(!canOpenNote(owner))return;noteDraftMeeting=owner;noteEntry.setVisibility(View.VISIBLE);note.post(()->{if(!canOpenNote(owner)||!noteDraftMeeting.equals(owner)||!note.isEnabled()||!note.isShown())return;note.requestFocus();note.requestRectangleOnScreen(new Rect(0,0,note.getWidth(),note.getHeight()),false);});}
    private void subtle(Button b){b.setBackgroundTintList(null);b.setBackground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x33d5aef5),card(0xff211929,0xff55415f),null));b.setTextColor(tint(INK,0xffa9a0b6,INK));b.setTextSize(14);}
    private void recordAction(Button b){b.setMinimumHeight(dp(60));b.setMinHeight(dp(60));b.setTextSize(19);b.setTypeface(android.graphics.Typeface.DEFAULT,android.graphics.Typeface.BOLD);android.graphics.drawable.StateListDrawable fill=new android.graphics.drawable.StateListDrawable();fill.addState(new int[]{-android.R.attr.state_enabled},card(0xff392c35,0xff57434d));fill.addState(new int[]{},gradientCard(0xffffba77,0xfff58a31,0xffffb36e));b.setBackgroundTintList(null);b.setBackground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x3317121e),fill,null));b.setTextColor(tint(BG,0xffa9a0b6,BG));}
    private void pauseAction(Button b){
        android.graphics.drawable.StateListDrawable fill=new android.graphics.drawable.StateListDrawable();fill.addState(new int[]{-android.R.attr.state_enabled},card(0xff211929,0xff55415f));fill.addState(new int[]{},gradientCard(0xff3c2d4c,0xff211929,0xff88679c));b.setBackground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x33d5aef5),fill,null));
    }
    private void navGlyph(Button b,String kind,boolean chosen){b.setCompoundDrawablesWithIntrinsicBounds(null,new MeetingGlyph(kind,dp(20),chosen?0xffd5aef5:MUTED),null,null);}
    private Button navButton(String text,Runnable r){Button b=new Button(this);b.setText(text);styleButton(b);b.setTextSize(12);b.setMinHeight(dp(52));b.setMinimumHeight(dp(52));b.setPadding(dp(4),dp(4),dp(4),dp(4));b.setCompoundDrawablePadding(dp(2));android.graphics.drawable.StateListDrawable bg=new android.graphics.drawable.StateListDrawable();bg.addState(new int[]{android.R.attr.state_selected},card(0xff2e2338,0xff59456d));bg.addState(new int[]{},card(0xff191520,0xff191520));b.setBackgroundTintList(null);b.setBackground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x33d5aef5),bg,null));b.setTextColor(tint(MUTED,0xff81758c,0xffe4c7fa));b.setOnClickListener(v->r.run());LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-1,1);lp.setMargins(dp(3),0,dp(3),0);layout.addView(b,lp);return b;}
    private EditText field(String hint,boolean secret){EditText v=new EditText(this);v.setHint(hint);v.setContentDescription(hint);v.setTextColor(INK);v.setHintTextColor(MUTED);v.setSingleLine(true);v.setInputType(secret?InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD:InputType.TYPE_CLASS_TEXT);v.setSaveEnabled(false);v.setMinimumHeight(dp(48));v.setPadding(dp(12),dp(10),dp(12),dp(10));v.setBackground(card(0xff17131f,0xff685782));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,dp(5),0,dp(5));layout.addView(v,lp);return v;}
    private Button button(String text,Runnable r){Button b=new Button(this);b.setText(text);styleButton(b);b.setOnClickListener(v->r.run());layout.addView(b);return b;}
    private void toast(String s){if(!isDestroyed())Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
    private void updateCaptureHero(boolean active){
        int size=dp(active?160:88);if(orbFrame.getLayoutParams().width!=size){hero.setOrientation(active?LinearLayout.VERTICAL:LinearLayout.HORIZONTAL);hero.setGravity(active?android.view.Gravity.CENTER_HORIZONTAL:android.view.Gravity.CENTER_VERTICAL);orbFrame.setLayoutParams(new LinearLayout.LayoutParams(size,size));heroCopy.setLayoutParams(active?new LinearLayout.LayoutParams(-1,-2):new LinearLayout.LayoutParams(0,-2,1));heroCopy.setPaddingRelative(active?0:dp(12),0,0,0);heroCopy.setGravity(active?android.view.Gravity.CENTER_HORIZONTAL:android.view.Gravity.START);captureOrb.reserveCentre(active);heroHeading.setVisibility(active?View.GONE:View.VISIBLE);status.setTextSize(active?13:14);elapsedCaption.setTextSize(active?12:14);if(!active){noteEntry.setVisibility(View.GONE);if(uploadDetails.getVisibility()==View.VISIBLE)toggleUploadDetails();}}
        elapsedValue.setVisibility(active?View.VISIBLE:View.GONE);elapsedCaption.setVisibility(active?View.VISIBLE:View.GONE);if(!active){elapsedValue.setText(MeetingElapsedDisplay.UNKNOWN);showEvidenceChips("");}
    }
    private void showEvidenceChips(String confirmed){
        String[] labels=EvidenceChipPresentation.labels(confirmed);
        for(int i=0;i<evidenceChipViews.length;i++){TextView chip=evidenceChipViews[i];if(i<labels.length){if(!labels[i].contentEquals(chip.getText()))chip.setText(labels[i]);chip.setVisibility(View.VISIBLE);}else{if(chip.length()!=0)chip.setText("");chip.setVisibility(View.GONE);}}
        evidenceChipGroup.setVisibility(labels.length==0?View.GONE:View.VISIBLE);
    }
    private void controls(boolean active,boolean live,String state,boolean ready){
        boolean mustCapture=LivingProductState.mustShowCapture(active,live,CaptureService.launchPending);
        boolean lockNavigation=mustCapture||operation.get();if(mustCapture&&idlePrivacyVerified){idlePrivacyVerified=false;headerPrivacy.setText("Checking");}
        if(mustCapture&&tab!=0)showTab(0,false);meetingsNav.setEnabled(!lockNavigation);agentsNav.setEnabled(!lockNavigation);
        // Only presentation visibility changes; all existing action gates remain below.
        captureIndicator.setVisibility(mustCapture?View.VISIBLE:View.GONE);updateCaptureHero(mustCapture);captureFooter.setVisibility(mustCapture?View.VISIBLE:View.GONE);navigation.setVisibility(mustCapture?View.GONE:View.VISIBLE);setupPanel.setVisibility(mustCapture?View.GONE:View.VISIBLE);captureActions.setVisibility(mustCapture?View.VISIBLE:View.GONE);
        review.setVisibility(state.equals("interrupted")?View.VISIBLE:View.GONE);resolvePhoto.setVisibility(activePhotoId.isEmpty()&&pendingPhoto==null?View.GONE:View.VISIBLE);
        start.setEnabled(!active&&!live&&ready&&Build.VERSION.SDK_INT>=29);title.setEnabled(!active&&ready);consent.setEnabled(!active&&ready);share.setEnabled(!active&&ready&&uploadVerified);endpoint.setEnabled(!active&&ready);token.setEnabled(!active&&ready);saveConfig.setEnabled(!active&&ready);
        boolean microphoneActive=live&&MeetingStore.validId(CaptureService.microphoneMeeting);
        // Pause is a safety control, not a normal edit action: photo/UI operations
        // never gate stopping an actual microphone. Resume remains gated.
        pause.setVisibility(active||microphoneActive?View.VISIBLE:View.GONE);
        pause.setEnabled(microphoneActive||(active&&live&&ready&&state.equals("paused")&&pendingPhoto==null&&activePhotoId.isEmpty()));
        String pauseLabel=microphoneActive?"Pause microphone":state.equals("paused")?"Resume recording":"Pause microphone";
        if(!pauseLabel.contentEquals(pause.getText()))pause.setText(pauseLabel);
        boolean capture=active&&live&&ready&&state.equals("recording")&&pendingPhoto==null&&activePhotoId.isEmpty();photo.setEnabled(capture);mark.setEnabled(capture);boolean noteReady=capture&&MeetingStore.validId(activeId)&&activeId.equals(CaptureService.notificationMeeting)&&activeId.equals(CaptureService.microphoneMeeting)&&!CaptureService.inputUnconfirmed;if(!noteDraftMeeting.equals(activeId)&&noteEntry.getVisibility()==View.VISIBLE)noteEntry.setVisibility(View.GONE);addNote.setEnabled(noteReady);saveNote.setEnabled(noteReady);note.setEnabled(noteReady);
        finish.setVisibility(active?View.VISIBLE:View.GONE);
        boolean finishing=finishAwaiting||state.equals("finishing");
        finish.setEnabled(!finishing&&active&&ready&&((state.equals("interrupted")&&!live)||(pendingPhoto==null&&activePhotoId.isEmpty()&&(state.equals("recording")||state.equals("paused")))));
        String finishLabel=finishing?"Finishing — please wait":state.equals("interrupted")?"Review & keep interrupted meeting locally":"Finish meeting";
        if(!finishLabel.contentEquals(finish.getText()))finish.setText(finishLabel);
        review.setEnabled(active&&ready&&!live&&state.equals("interrupted"));
        resolvePhoto.setEnabled(active&&ready&&live&&state.equals("paused")&&!microphoneActive&&!activePhotoId.isEmpty());
        history.setEnabled(ready&&!live);retry.setEnabled(ready);
        boolean editable=!active&&!live&&ready;
        addAgent.setEnabled(editable);agentName.setEnabled(editable);agentChoice.setEnabled(editable);languageChoice.setEnabled(editable);savePreferences.setEnabled(editable);
        removeAgent.setVisibility(!draftPreferences.selected.isEmpty()?View.VISIBLE:View.GONE);removeAgent.setEnabled(editable&&!draftPreferences.selected.isEmpty());if(!editable)dismissPreferenceChoice();
    }
    /** Never parse history or block on the metadata lock on the UI thread. At most one refresh outstanding. */
    private void refresh(){
        if(!visible||refreshing||operation.get())return;refreshing=true;
        final String requestedFinish=finishTerminal?"":finishRequestId;final long requestedFinishAt=finishRequestAt;
        final long request=historyRequest;final boolean readHistory=tab==1&&historyLoaded!=request;
        final String previousOrigin=verifiedOrigin,previousKey=verifiedKey;final boolean previousVerified=uploadVerified;
        IO.execute(()->{
            String id="",state="",photoId="",display="Ready",origin="",key="",finishState="",persistedStart="",evidenceText="",privacyState="",captureTitle="";List<JSONObject> latest=null;boolean ok=true,truncated=false,credentialValid=false;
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
                        persistedStart=m.optString("started_at");captureTitle=m.optString("title","Meeting");Object upload=m.opt("automatic_upload");privacyState=upload instanceof Boolean?((Boolean)upload?"Upload approved":"Local only"):"Status unknown";JSONArray evidence=m.getJSONArray("items");if(evidence.length()<=1000){int photos=0,notes=0,marks=0;boolean complete=true;for(int i=0;i<evidence.length();i++){JSONObject item=evidence.optJSONObject(i);if(item==null){complete=false;break;}String kind=item.optString("kind");if("photo".equals(kind))photos++;else if("note".equals(kind))notes++;else if("highlight".equals(kind))marks++;else if(!"audio".equals(kind)){complete=false;break;}}evidenceText=complete?photos+" photos · "+notes+" notes · "+marks+" highlights":evidence.length()+" saved items";}else evidenceText=evidence.length()+" saved items";
                        display=state.toUpperCase(Locale.ROOT)+" • "+m.optString("title")+" • "+evidence.length()+" saved items"+(photoId.isEmpty()?"":"\nPhoto pending — pause microphone any time; return from camera or resolve locally after pausing.");
                    }
                }
                if(id.isEmpty()&&CaptureOwnership.provisionedOrRequired(this)&&CaptureOwnership.current(this).mode==CaptureOwnership.Mode.CANONICAL){ok=false;display="Another local capture requires review. New recording is blocked."; }
                if(MeetingStore.validId(requestedFinish)){try{finishState=MeetingStore.load(this,requestedFinish).optString("state");}catch(Exception unavailable){finishState="unavailable";}}
                if(readHistory){
                    List<JSONObject> loaded=MeetingStore.recent(this,LivingProductState.HISTORY_CAP+1);
                    truncated=loaded.size()>LivingProductState.HISTORY_CAP;latest=new ArrayList<>();
                    for(int i=0;i<Math.min(loaded.size(),LivingProductState.HISTORY_CAP);i++){JSONObject row=loaded.get(i);
                        if("finished".equals(row.optString("state"))&&MeetingStore.validId(row.optString("meeting_id")))latest.add(new JSONObject().put("meeting_id",row.optString("meeting_id")).put("title",row.optString("title","Meeting")).put("started_at",row.optString("started_at")).put("delivery",row.optString("delivery")));
                    }
                }
            }catch(Exception e){ok=false;display="Meeting data unavailable. Local files retained.";}
            final String rid=id,rs=state,rp=photoId,rd=display,rf=finishState,rstart=persistedStart,revidence=evidenceText,rprivacy=privacyState,rtitle=captureTitle;final List<JSONObject> rl=latest;final boolean good=ok,cut=truncated,checked=credentialValid;final String savedOrigin=origin,savedKey=key;
            handler.post(()->{
                refreshing=false;if(isDestroyed()||!visible)return;
                activeId=rid;activeState=rs;activePhotoId=rp;
                if(pendingPhoto!=null&&(!pendingPhoto.equals(rp)||!rid.equals(pendingMeeting))){pendingPhoto=null;pendingMeeting=null;pendingPhotoRequest=0;}
                // A new, exact, admitted recorder supersedes old Finish feedback. Dispatch alone does not.
                if(!finishRequestId.isEmpty()&&!finishRequestId.equals(rid)&&"recording".equals(rs)&&good&&CaptureService.running&&!CaptureService.inputUnconfirmed&&rid.equals(CaptureService.microphoneMeeting)){
                    finishRequestId="";finishRequestAt=0;finishAwaiting=false;finishTerminal=false;finishFeedbackHiddenForStart=false;showFinishFeedback("");
                }
                if(!requestedFinish.isEmpty()&&requestedFinish.equals(finishRequestId)&&requestedFinishAt==finishRequestAt&&!finishTerminal){
                    String outcome=FinishUiOutcome.evaluate(rf,CaptureService.running,CaptureService.busy,CaptureService.launchPending,MeetingStore.validId(CaptureService.microphoneMeeting),SystemClock.elapsedRealtime()-requestedFinishAt);
                    if(!outcome.isEmpty()){
                        // Timeout/unavailable is a presentation result, NOT a terminal receipt.
                        // Keep the exact request ticket and keep polling for late durable completion.
                        finishAwaiting=false;
                        finishTerminal=FinishUiOutcome.terminal(rf,CaptureService.running,CaptureService.busy,CaptureService.launchPending,MeetingStore.validId(CaptureService.microphoneMeeting));
                        showFinishFeedback(outcome);
                    }
                }
                String captureStatus=(CaptureService.inputUnconfirmed?"Microphone status unconfirmed · Pause available":LivingProductState.captureStatus(rs,MeetingStore.validId(CaptureService.microphoneMeeting),good))+"\n"+rd+(CaptureService.failure.isEmpty()?"":"\n"+CaptureService.failure)+CaptureDiagnostic.line(CaptureService.failureReason);
                // A metadata poll with identical text must not re-announce the live region.
                boolean friendlyIdle=good&&rid.isEmpty()&&rd.equals("Ready")&&!CaptureService.running&&!CaptureService.launchPending&&!CaptureService.busy&&!CaptureService.inputUnconfirmed&&!MeetingStore.validId(CaptureService.microphoneMeeting)&&CaptureService.notificationMeeting.isEmpty()&&!operation.get()&&CaptureService.failure.isEmpty()&&CaptureService.failureReason==CaptureDiagnostic.Code.NONE;
                idlePrivacyVerified=friendlyIdle;
                // Same already-observed status, shortened only for the persistent footer/header.
                String micBadge=ProductCaptureIndicator.fromObserved(captureStatus,!good||!CaptureService.failure.isEmpty()||CaptureService.failureReason!=CaptureDiagnostic.Code.NONE);
                if(!micBadge.contentEquals(captureIndicator.getText()))captureIndicator.setText(micBadge);
                String observedOwner=CaptureService.notificationMeeting;if(!friendlyIdle){String privacy=good&&MeetingStore.validId(rid)&&rid.equals(observedOwner)&&!rprivacy.isEmpty()?rprivacy:"Status unknown";if(!privacy.contentEquals(headerPrivacy.getText()))headerPrivacy.setText(privacy);}boolean exactLive=CaptureService.running&&"recording".equals(rs)&&MeetingStore.validId(rid)&&rid.equals(CaptureService.microphoneMeeting)&&rid.equals(observedOwner);boolean uncertain=!good||CaptureService.inputUnconfirmed||!CaptureService.failure.isEmpty()||CaptureService.failureReason!=CaptureDiagnostic.Code.NONE||operation.get()||CaptureService.busy||CaptureService.launchPending||finishAwaiting||SystemClock.elapsedRealtime()-lastCommand<=300;captureOrb.display(captureStatus,exactLive,uncertain,visible&&captureForeground&&tab==0);
                boolean exactPause=CaptureService.running&&"paused".equals(rs)&&MeetingStore.validId(rid)&&rid.equals(observedOwner)&&!MeetingStore.validId(CaptureService.microphoneMeeting);String shownStatus=friendlyIdle?"Ready · no meeting recording":captureStatus;boolean cleanActiveCopy=!uncertain&&(exactLive||exactPause)&&captureStatus.startsWith((exactLive?"Microphone recording":"Paused · microphone off")+"\n")&&captureStatus.split("\n",-1).length==2;if(cleanActiveCopy){String title=rtitle.replace('\n',' ').replace('\r',' ');shownStatus=(exactLive?"Microphone recording":"Paused · microphone off")+"\n"+LegacySelectedMeeting.limited(title,80);}if(!shownStatus.contentEquals(status.getText()))status.setText(shownStatus);String elapsed=good?elapsedDisplay.observe(rid,rstart,System.currentTimeMillis(),SystemClock.elapsedRealtime(),!uncertain&&(exactLive||exactPause)):MeetingElapsedDisplay.UNKNOWN;if(!elapsed.contentEquals(elapsedValue.getText()))elapsedValue.setText(elapsed);String elapsedDescription="Meeting elapsed (includes breaks): "+(MeetingElapsedDisplay.UNKNOWN.equals(elapsed)?"unavailable":elapsed);if(!elapsedDescription.contentEquals(elapsedValue.getContentDescription()==null?"":elapsedValue.getContentDescription()))elapsedValue.setContentDescription(elapsedDescription);String chips=!uncertain&&(exactLive||exactPause)?revidence:"";showEvidenceChips(chips);
                boolean ready=good&&!operation.get()&&!CaptureService.busy&&!CaptureService.launchPending&&SystemClock.elapsedRealtime()-lastCommand>300;
                controls(!rid.isEmpty(),CaptureService.running,rs,ready);
                refreshUploadConsent(savedOrigin,savedKey,checked,ready);
                if(readHistory&&request==historyRequest&&tab==1){
                    historyLoaded=request;
                    if(rl!=null&&good){meetings=rl;historyTruncated=cut;renderHistory(rl);}
                    else{meetings=Collections.emptyList();historyRows.removeAllViews();historySignature="";recent.setText("Meeting history unavailable. Local files retained.");pageControls(previousPage,nextPage,false,false);}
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
        if(!LocalAudioProcessingGate.cancelBeforeCapture()){toast("Local transcription is stopping. Tap Start again after cleanup.");return;}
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
        if(!MeetingStore.validId(id)||!visible)return;cameraForegroundEpoch++;lastCommand=SystemClock.elapsedRealtime();controls(true,CaptureService.running,activeState,false);
        Intent i=new Intent(this,CaptureService.class).setAction(action).putExtra("meeting",id);
        if("pause".equals(action)||"finish".equals(action))i.putExtra("generation",CaptureService.commandGeneration);
        if("start".equals(action)||"resume".equals(action)){
            if(!captureForeground){CaptureService.launchPending=false;refresh();return;}
            if(startGesture!=null)startGesture.revoke();LegacyStartGesture.Tap tap="start".equals(action)?originalTap:new LegacyStartGesture.Tap(SystemClock.elapsedRealtime());startGesture=CaptureService.stageGesture(id,action,tap);
            if(startGesture==null){CaptureService.preDispatchFailure(CaptureDiagnostic.Code.FOREGROUND_GESTURE_UNAVAILABLE);CaptureService.launchPending=false;toast("Recording request expired or release unavailable. Review local state before retrying.");refresh();return;}
            i.putExtra("generation",startGesture.generation);
        }
        try{if(action.equals("start")){startForegroundService(i);finishFeedbackHiddenForStart=true;showFinishFeedback(finishFeedback);}else startService(i);
            if("finish".equals(action)){finishRequestId=id;finishRequestAt=SystemClock.elapsedRealtime();finishAwaiting=true;finishTerminal=false;finishFeedbackHiddenForStart=false;showFinishFeedback("Finish requested. Saving may take a moment. Check microphone status.");}
        }
        catch(Exception e){if(startGesture!=null)startGesture.revoke();if("start".equals(action)||"resume".equals(action))CaptureService.preDispatchFailure(CaptureDiagnostic.Code.FOREGROUND_START_REJECTED);CaptureService.launchPending=false;toast("Capture command failed; retained local files.");if(!CaptureService.running)IO.execute(()->{try{MeetingStore.interrupt(this,id);}catch(Exception ignored){}});}
        refresh();
    }
    private void toggle(){
        String actualMic=CaptureService.microphoneMeeting;if(MeetingStore.validId(actualMic)){captureOrb.stop();command("pause",actualMic);return;}
        if(CaptureService.running&&!CaptureService.busy&&"paused".equals(activeState)&&activePhotoId.isEmpty()&&pendingPhoto==null)command("resume");
    }
    private void add(String kind,String text){add(kind,text,null);}
    private void add(String kind,String text,String submittedRaw){String id=activeId;perform(()->{JSONObject m=MeetingStore.load(this,id);if(!"recording".equals(m.optString("state")))throw new IOException();MeetingStore.addText(this,id,kind,text);},()->{if(kind.equals("note"))completeSavedNote(id,submittedRaw);},"Could not save note.");}
    private boolean exactNoteRecording(String owner){return MeetingStore.validId(owner)&&owner.equals(activeId)&&CaptureService.running&&"recording".equals(activeState)&&owner.equals(CaptureService.notificationMeeting)&&owner.equals(CaptureService.microphoneMeeting)&&!CaptureService.inputUnconfirmed;}
    private void completeSavedNote(String owner,String submittedRaw){
        if(!NoteDraftPresentation.matches(owner,activeId,noteDraftMeeting,submittedRaw,note.getText().toString()))return;
        // The journal append returned success and the identical submitted draft is still current.
        note.setText("");if(!NoteDraftPresentation.mayCollapse(exactNoteRecording(owner),visible&&captureForeground&&!isDestroyed(),tab==0))return;
        if(getCurrentFocus()==note&&note.getWindowToken()!=null){android.view.inputmethod.InputMethodManager ime=getSystemService(android.view.inputmethod.InputMethodManager.class);try{if(ime!=null)ime.hideSoftInputFromWindow(note.getWindowToken(),0);}catch(RuntimeException ignored){/* best-effort only */}note.clearFocus();}
        noteEntry.setVisibility(View.GONE);scroll.post(()->{if(NoteDraftPresentation.mayCollapse(exactNoteRecording(owner),visible&&captureForeground&&!isDestroyed(),tab==0)&&owner.equals(noteDraftMeeting)&&note.length()==0&&noteEntry.getVisibility()==View.GONE)scroll.scrollTo(0,0);});
    }
    private void showFinishFeedback(String message){
        finishFeedback=message;if(finishFeedbackView==null)return;
        if(!message.contentEquals(finishFeedbackView.getText()))finishFeedbackView.setText(message);
        finishFeedbackView.setVisibility(message.isEmpty()||finishFeedbackHiddenForStart?View.GONE:View.VISIBLE);
    }
    private void finishMeeting(){
        if(activeId.isEmpty()||finishAwaiting)return;
        if(!CaptureService.running){reviewMeeting(activeId,true);return;}
        if("interrupted".equals(activeState)){toast("Release the microphone before reviewing this interrupted meeting.");return;}
        captureOrb.stop();command("finish");
    }
    private void retryDeliveries(){perform(()->{for(JSONObject m:MeetingStore.list(this))if(m.optString("delivery").startsWith("blocked")&&m.optBoolean("automatic_upload")&&"finished".equals(m.optString("state"))&&!m.optBoolean("recovery_required")){String id=m.getString("meeting_id");UploadJob.retryBlocked(this,id);}UploadJob.reconcile(this);},()->toast("Retry scheduled when connected."),"Could not schedule retries.");}
    private void camera(){
        final String meeting=activeId,generation=CaptureService.commandGeneration;final long epoch=cameraForegroundEpoch;
        new AlertDialog.Builder(this).setTitle("Take photo and keep meeting local?")
            .setMessage("The camera source is retained privately until safe cleanup is available. Taking a photo disables automatic upload for this meeting. Your saved photo is a separate copy.")
            .setNegativeButton("Cancel",null).setPositiveButton("Take photo (local only)",(d,w)->{
                awaitPhotoOwnerFocus(meeting,generation,epoch,SystemClock.elapsedRealtime()+750);
            }).show();
    }
    private void awaitPhotoOwnerFocus(String meeting,String generation,long epoch,long deadline){
        if(!visible||!captureForeground||isDestroyed()||tab!=0||epoch!=cameraForegroundEpoch||
                !meeting.equals(activeId)||!"recording".equals(activeState)||!generation.equals(CaptureService.commandGeneration)||
                !meeting.equals(CaptureService.microphoneMeeting)||!meeting.equals(CaptureService.notificationMeeting)||
                !CaptureService.running||CaptureService.busy||CaptureService.inputUnconfirmed||CaptureService.launchPending||
                finishAwaiting||!CaptureService.failure.isEmpty()||CaptureService.failureReason!=CaptureDiagnostic.Code.NONE)return;
        if(hasWindowFocus()){
            if(photo.isEnabled()&&SystemClock.elapsedRealtime()<=deadline)launchCamera(meeting);
            return;
        }
        // Native confirmation's own dismissal may return focus one event later.
        // Only observe; no tap, no grant, no admission until positive owner focus.
        if(SystemClock.elapsedRealtime()<deadline)handler.postDelayed(()->awaitPhotoOwnerFocus(meeting,generation,epoch,deadline),40);
    }
    private boolean photoLaunchCurrent(String meeting,String generation,long epoch,String photoId,boolean durable){
        boolean conflict=pendingPhoto!=null||!activePhotoId.isEmpty()&&!photoId.equals(activePhotoId);
        return LegacyCameraAdmission.eligible(meeting,generation,epoch,activeId,activeState,
                CaptureService.microphoneMeeting,CaptureService.notificationMeeting,CaptureService.commandGeneration,cameraForegroundEpoch,
                visible&&captureForeground&&!isDestroyed()&&hasWindowFocus(),tab==0,CaptureService.running,
                CaptureService.busy||CaptureService.launchPending||CaptureService.inputUnconfirmed||finishAwaiting||!CaptureService.failure.isEmpty()||CaptureService.failureReason!=CaptureDiagnostic.Code.NONE,
                durable,conflict);
    }
    private void launchCamera(String meeting){
        final String id=MeetingStore.id(),generation=CaptureService.commandGeneration;
        final long epoch=cameraForegroundEpoch;final int[] request={0};final boolean[] durable={false};
        if(!visible||!captureForeground||isDestroyed()||tab!=0||!meeting.equals(activeId)||!"recording".equals(activeState)||!MeetingStore.validId(generation))return;
        perform(()->{
            request[0]=MeetingStore.openPhoto(this,meeting,id);
            durable[0]=MeetingStore.photoLaunchReady(this,meeting,id,request[0]);
            if(!durable[0])throw new IOException("Camera request stale");
        },()->{
            // This runs on the app main looper immediately before granting/launching.
            // A Pause/Finish or new recorder generation invalidates the admission,
            // as does any onPause/onResume epoch; keep the journal locally recoverable.
            if(!photoLaunchCurrent(meeting,generation,epoch,id,durable[0]))return;
            try{pendingMeeting=meeting;pendingPhoto=id;pendingPhotoRequest=request[0];activePhotoId=id;Uri uri=photoUri(meeting,id);
                Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT,uri);i.setClipData(ClipData.newRawUri("Meeting photo",uri));i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION|Intent.FLAG_GRANT_READ_URI_PERMISSION);startActivityForResult(i,request[0]);
            }catch(Exception e){pendingMeeting=null;pendingPhoto=null;pendingPhotoRequest=0;revokeUriPermission(photoUri(meeting,id),Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);IO.execute(()->{try{MeetingStore.cancelPhoto(this,meeting,id,request[0]);}catch(Exception ignored){}});toast("Camera unavailable. Source retained locally; no automatic upload.");}
        },"Camera unavailable. Pause to resolve any pending photo.",
           ()->photoLaunchCurrent(meeting,generation,epoch,id,durable[0]),()->{});
    }
    private static Uri photoUri(String meeting,String photo){return Uri.parse("content://com.inpersonmeetkit.app.journeytest.photos/"+meeting+"/"+photo);}
    private void resolvePendingPhoto(){
        final String meeting=activeId,id=activePhotoId;if(!MeetingStore.validId(meeting)||!MeetingStore.validId(id))return;
        if(FoundationPolicy.pauseAvailable(meeting,CaptureService.microphoneMeeting)||!"paused".equals(activeState)){toast("Pause microphone before resolving the pending photo.");return;}
        new AlertDialog.Builder(this).setTitle("Recover unfinished photo locally?")
            .setMessage("Close the camera first. If its result was lost, keep any raw bytes locally. This meeting will not be automatically uploaded. A late camera result cannot attach after recovery.")
            .setNegativeButton("Cancel",null).setPositiveButton("Keep local only",(d,w)->{
                revokeUriPermission(photoUri(meeting,id),Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                if(id.equals(pendingPhoto)){pendingPhoto=null;pendingMeeting=null;pendingPhotoRequest=0;}
                perform(()->MeetingStore.resolvePhotoAfterPause(this,meeting,id),()->toast("Unverified photo retained locally. Automatic upload disabled."),"Photo changed; refresh the meeting.");
            }).show();
    }
    @Override protected void onActivityResult(int r,int result,Intent data){super.onActivityResult(r,result,data);if(MeetingStore.cameraRequest(r)&&r==pendingPhotoRequest&&pendingPhoto!=null){
        final String mid=pendingMeeting,pid=pendingPhoto;pendingMeeting=null;pendingPhoto=null;pendingPhotoRequest=0;
        Uri uri=photoUri(mid,pid);revokeUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        IO.execute(()->{
            boolean ok=true;try{
                if(result==RESULT_OK)MeetingStore.closePhoto(this,mid,pid,r,AndroidCanonicalCompanion::validateJpeg);
                else MeetingStore.cancelPhoto(this,mid,pid,r);
            }catch(Exception e){ok=false;try{MeetingStore.cancelPhoto(this,mid,pid,r);}catch(Exception ignored){}}
            final boolean good=ok;handler.post(()->{if(!isDestroyed()&&visible){toast(good?"Camera source retained privately; meeting stays local.":"Photo could not be attached; source retained locally.");refresh();}});
        });
    }else if(r==11){final String id=exportMeeting;exportMeeting=null;if(result!=RESULT_OK||data==null||data.getData()==null||!MeetingStore.validId(id))return;final Uri uri=data.getData();perform(()->{try(OutputStream out=getContentResolver().openOutputStream(uri,"w")){if(out==null)throw new IOException();MeetingStore.exportLocal(this,id,out);}},()->toast("Local ZIP exported. It contains private meeting media."),"Export incomplete. Original files remain private.");}}
    private void reviewMeeting(String id,boolean interrupted){
        if(!MeetingStore.validId(id)||CaptureService.running)return;
        final ArrayList<File> files=new ArrayList<>();final ArrayList<String> fileLabels=new ArrayList<>();final ArrayList<Boolean> savedMedia=new ArrayList<>();final ArrayList<String> notes=new ArrayList<>();final String[] selectedStatus={""},selectedTitle={""},selectedAction={""};
        perform(()->{JSONObject m=MeetingStore.load(this,id);String state=m.optString("state");if(interrupted?!"interrupted".equals(state):!"finished".equals(state))throw new IOException();Set<String> known=MeetingStore.committedNames(m);selectedStatus[0]=LivingProductState.delivery(m.optString("delivery"));selectedAction[0]=ProductPreferences.agentEligibility(m.optString("delivery"));selectedTitle[0]=m.optString("title","Meeting");JSONArray items=m.getJSONArray("items");for(int n=0;n<items.length()&&notes.size()<50;n++){JSONObject item=items.getJSONObject(n);if("note".equals(item.optString("kind"))||"highlight".equals(item.optString("kind")))notes.add(item.optString("kind")+" • "+item.optString("text"));}
            for(File f:MeetingStore.localMedia(this,id)){files.add(f);savedMedia.add(known.contains(f.getName()));fileLabels.add((f.getName().endsWith(".m4a")?"Listen: ":"Photo: ")+(known.contains(f.getName())?"saved":"unverified partial")+" • "+f.length()+" bytes");}
        },()->{
            String[] options=fileLabels.toArray(new String[0]);AlertDialog.Builder dialog=new AlertDialog.Builder(this).setTitle(interrupted?"Review partial recording (local only)":"Local meeting media").setItems(options,(d,index)->{File chosen=files.get(index);if(chosen.getName().endsWith(".m4a"))play(chosen,null,0,savedMedia.get(index));else viewPhoto(chosen,fileLabels.get(index),null,0,savedMedia.get(index));});
            dialog.setNeutralButton("Notes & status",(d,w)->new AlertDialog.Builder(this).setTitle(selectedTitle[0]).setMessage(selectedStatus[0]+"\n"+selectedAction[0]+"\nAgent insights unavailable (no verified returned result).\n\n"+(notes.isEmpty()?"No saved notes.":android.text.TextUtils.join("\n\n",notes)+(notes.size()==50?"\n\nShowing first 50 notes.":""))).setPositiveButton("Back to evidence",(again,which)->reviewMeeting(id,interrupted)).show());
            dialog.setNegativeButton("Back",null);
            if(interrupted)dialog.setPositiveButton("Keep locally",(d,w)->perform(()->MeetingStore.finishInterrupted(this,id),()->toast("Retained locally. Open history to play/export."),"Could not retain meeting."));
            else dialog.setPositiveButton("Export local ZIP",(d,w)->export(id));
            dialog.show();
        },"Unable to read local meeting; original files retained.");
    }
    private void viewPhoto(File file,String label,String mid,long generation,boolean saved){
        java.util.function.BooleanSupplier valid=()->visible&&!isDestroyed()&&!CaptureService.running&&!CaptureService.launchPending&&(mid==null||currentSelection(mid,generation));
        if(!valid.getAsBoolean())return;
        final android.graphics.Bitmap[] selected={null};
        perform(()->{
            selected[0]=LocalMediaViewer.decodePhoto(file);
        },()->{
            if(!valid.getAsBoolean()){selected[0].recycle();selected[0]=null;return;}
            ImageView image=new ImageView(this);image.setImageBitmap(selected[0]);image.setContentDescription(label);image.setAdjustViewBounds(true);
            int visibleHeight=getWindow().getDecorView().getHeight();if(visibleHeight<=0)visibleHeight=getResources().getDisplayMetrics().heightPixels;
            image.setMaxHeight(Math.min(dp(420),Math.max(1,visibleHeight/2)));image.setScaleType(ImageView.ScaleType.FIT_CENTER);identify(image,"photo_image");
            ScrollView wrap=new ScrollView(this);wrap.addView(image);
            AlertDialog dialog=new AlertDialog.Builder(this).setTitle(label).setMessage(saved?"Saved local photo":"Unverified partial photo. Original retained.").setView(wrap).setPositiveButton("Close",null).create();
            selectedMediaDialog=dialog;
            dialog.setOnDismissListener(d->{image.setImageDrawable(null);if(selected[0]!=null){selected[0].recycle();selected[0]=null;}if(selectedMediaDialog==dialog)selectedMediaDialog=null;});dialog.show();Button close=dialog.getButton(AlertDialog.BUTTON_POSITIVE);
            close.setAllCaps(false);close.setText("Close");close.setContentDescription("Close");close.setMinHeight(dp(48));close.setMinimumHeight(dp(48));close.setMinWidth(dp(64));close.setMinimumWidth(dp(64));identify(close,"photo_close");
        },"Unable to view selected photo; original file retained.",valid,()->{if(selected[0]!=null){selected[0].recycle();selected[0]=null;}});

    }
    private void export(String id){new AlertDialog.Builder(this).setTitle("Export private meeting media?").setMessage("This ZIP includes saved audio, photos, notes and available unverified partial files. Unverified camera sources with uncertain ownership are retained on this device and are not included. Choose a private destination; the app cannot revoke exported copies.").setNegativeButton("Cancel",null).setPositiveButton("Choose destination",(d,w)->chooseExport(id)).show();}
    private void chooseExport(String id){exportMeeting=id;Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/zip").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,"meetkit-"+id+".zip");try{startActivityForResult(i,11);}catch(Exception e){exportMeeting=null;toast("No document picker available.");}}
    private void play(File f,String mid,long selectionTicket,boolean saved){
        if(!visible||isDestroyed()||CaptureService.running||CaptureService.launchPending||
                (mid!=null&&!currentSelection(mid,selectionTicket))||!playbackActive.compareAndSet(false,true))return;
        int generation=playbackGeneration.incrementAndGet();
        LocalPlaybackSession session=new LocalPlaybackSession(f,mid,selectionTicket,generation,saved);
        localPlayback=session;
        try{session.open();}catch(RuntimeException failure){session.close();toast("Unable to open local audio. Original retained.");}
    }
    /** Session owns all view callbacks on main, all player calls on serialized PLAYBACK.
     * Reservation remains active until the actual native player was released. */
    private final class LocalPlaybackSession {
        final File file;final String mid;final long selection;final int generation;final boolean saved;
        volatile boolean closed;boolean ready; // ready is worker-only
        LocalPlaybackPanel panel;AlertDialog dialog;
        final Runnable poll=()->pollPlayer();
        LocalPlaybackSession(File file,String mid,long selection,int generation,boolean saved){
            this.file=file;this.mid=mid;this.selection=selection;this.generation=generation;this.saved=saved;
        }
        boolean owner(){return !closed&&generation==playbackGeneration.get()&&!CaptureService.running&&!CaptureService.launchPending&&
                (mid==null||selectedMediaFence.current(mid,selection));}
        boolean uiOwner(){return localPlayback==this&&visible&&!isDestroyed()&&owner()&&(mid==null||currentSelection(mid,selection));}
        void open(){
            panel=new LocalPlaybackPanel(MainActivity.this,saved,()->command("play",0),()->command("pause",0),()->close(),p->command("seek",p));
            dialog=new AlertDialog.Builder(MainActivity.this).setTitle("Local playback").setView(panel.view()).setNegativeButton("Close",null).create();
            selectedMediaDialog=dialog;dialog.setOnDismissListener(d->close());dialog.show();Button closeButton=dialog.getButton(AlertDialog.BUTTON_NEGATIVE);
            closeButton.setAllCaps(false);closeButton.setText("Close");closeButton.setContentDescription("Close");closeButton.setMinHeight(dp(48));closeButton.setMinimumHeight(dp(48));closeButton.setMinWidth(dp(64));closeButton.setMinimumWidth(dp(64));identify(closeButton,"playback_close");
            PLAYBACK.execute(()->prepare());
        }
        void prepare(){
            if(!owner())return;
            try{
                if(!file.isFile()||file.length()<=0||java.nio.file.Files.isSymbolicLink(file.toPath()))throw new IOException("Audio unavailable");
                MediaPlayer p=new MediaPlayer();player=p;p.setDataSource(file.getAbsolutePath());
                p.setOnCompletionListener(done->PLAYBACK.execute(()->{if(owner()&&player==done&&ready)publishSnapshot();}));
                p.setOnErrorListener((failed,w,x)->{PLAYBACK.execute(()->{if(owner()&&player==failed)failure();});return true;});
                p.prepare();
                if(!owner())return;ready=true;publishSnapshot();
            }catch(Exception failure){if(owner())failure();}
        }
        void command(String action,int position){
            if(!uiOwner())return;
            // Only explicit UI actions are admitted; all actual player state is
            // checked again on the worker before any playback or seek.
            PLAYBACK.execute(()->{
                if(!owner()||!ready||player==null)return;
                try{
                    MediaPlayer p=player;
                    if("play".equals(action)){
                        if(!p.isPlaying()){
                            if(mid==null){if(owner())p.start();}
                            else if(!selectedMediaFence.startIfCurrent(mid,selection,()->{if(owner())p.start();}))return;
                        }
                    }else if("pause".equals(action)){if(p.isPlaying())p.pause();}
                    else if("seek".equals(action)){
                        int duration=p.getDuration();if(duration<=0||position<0||position>duration)return;p.seekTo(position);
                    }else return;
                    publishSnapshot();
                }catch(Exception failure){if(owner())failure();}
            });
        }
        void pollPlayer(){
            if(!uiOwner()){close();return;}
            PLAYBACK.execute(()->{if(owner()&&ready&&player!=null)publishSnapshot();});
        }
        void publishSnapshot(){
            if(!owner()||!ready||player==null)return;
            int duration=-1,position=-1;boolean playing;
            try{playing=player.isPlaying();}catch(Exception failed){failure();return;}
            try{duration=player.getDuration();}catch(Exception ignored){}
            try{position=player.getCurrentPosition();}catch(Exception ignored){}
            LocalMediaPresentation.Playback state=new LocalMediaPresentation.Playback(true,playing,position,duration,duration>0,false);
            handler.post(()->{if(!uiOwner())return;panel.render(state);handler.removeCallbacks(poll);handler.postDelayed(poll,500);});
        }
        void failure(){
            ready=false;try{if(player!=null)player.release();player=null;}catch(Exception ignored){/* retain uncertain native reservation for explicit close */}
            // Keep reservation until dialog closes; don't allow capture with a
            // stale player callback even if prepare/play failed.
            handler.post(()->{if(uiOwner()){handler.removeCallbacks(poll);panel.render(new LocalMediaPresentation.Playback(false,false,-1,-1,false,true));}});
        }
        void close(){
            if(closed)return;closed=true;
            handler.removeCallbacks(poll);if(panel!=null)panel.close();
            if(localPlayback==this)localPlayback=null;
            if(selectedMediaDialog==dialog)selectedMediaDialog=null;
            if(dialog!=null&&dialog.isShowing())dialog.dismiss();
            if(playbackGeneration.compareAndSet(generation,generation+1)){
                PLAYBACK.execute(()->{
                    ready=false;
                    try{if(player!=null)player.release();player=null;playbackActive.set(false);}
                    catch(Exception uncertain){handler.post(()->{if(visible&&!isDestroyed())toast("Playback release unconfirmed. Restart the app before recording.");});}
                });
            }
        }
    }
    private void stopSelectedMedia(){
        AlertDialog d=selectedMediaDialog;selectedMediaDialog=null;if(d!=null)d.dismiss();stopPlayback();
    }
    private void stopPlayback(){LocalPlaybackSession active=localPlayback;if(active!=null)active.close();}
}
