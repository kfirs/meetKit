package com.inpersonmeetkit.app;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.BitmapFactory;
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

public class MainActivity extends Activity {
    private static final ExecutorService IO=Executors.newSingleThreadExecutor();
    private static final ExecutorService PLAYBACK=Executors.newSingleThreadExecutor();
    private static final ExecutorService RECONCILE=Executors.newSingleThreadExecutor();
    private static final AtomicBoolean operation=new AtomicBoolean();
    private final Handler handler=new Handler(Looper.getMainLooper());
    private LinearLayout layout;private TextView status,recent;
    private EditText title,endpoint,token,note;private CheckBox consent,share;private Button start,pause,photo,mark,saveNote,finish,saveConfig,retry,history,review,resolvePhoto,demo;
    private String pendingMeeting,pendingPhoto,exportMeeting;
    private boolean visible,refreshing;private String activeId="",activeState="",activePhotoId="";private long nextHistory=0,lastCommand=0;
    private int historyLimit=20;private List<JSONObject> meetings=Collections.emptyList();
    private static final AtomicBoolean playbackActive=new AtomicBoolean();
    private static final AtomicInteger playbackGeneration=new AtomicInteger();private static MediaPlayer player; // playback worker only

    @Override public void onCreate(Bundle b){super.onCreate(b);
        if(b!=null){pendingMeeting=b.getString("pendingMeeting");pendingPhoto=b.getString("pendingPhoto");exportMeeting=b.getString("exportMeeting");}
        ScrollView scroll=new ScrollView(this);layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);layout.setPadding(28,36,28,28);layout.setBackgroundColor(Color.rgb(246,249,250));scroll.addView(layout);setContentView(scroll);
        TextView header=label("inPersonMeetKit");header.setTextSize(26);header.setTextColor(Color.rgb(17,55,67));
        label("A private meeting record • audio, photos and notes");status=label("Loading local meetings…");status.setTextSize(20);
        title=field("Meeting title",false);title.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(240)});consent=new CheckBox(this);consent.setText("Everyone agrees to recording and photos");layout.addView(consent);
        share=new CheckBox(this);share.setText("Automatically upload this meeting to the selected private server");layout.addView(share);
        endpoint=field("HTTPS server origin (optional)",false);token=field("Writer token (never displayed or sent except to this server)",true);token.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});
        endpoint.setText(getSharedPreferences("upload-config",0).getString("origin",""));
        saveConfig=button("Save private server setup",this::saveConfig);start=button("Start meeting",this::startMeeting);
        pause=button("Pause / resume",this::toggle);photo=button("Take photo",this::camera);mark=button("Mark important moment",()->add("highlight","Important moment"));
        note=field("Quick note",false);note.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});saveNote=button("Save note",()->{String value=note.getText().toString().trim();if(!value.isEmpty())add("note",value);});
        finish=button("Finish meeting",this::finishMeeting);review=button("Review interrupted local media",()->reviewMeeting(activeId,true));
        resolvePhoto=button("Resolve pending photo locally",this::resolvePendingPhoto);
        retry=button("Retry approved deliveries",this::retryDeliveries);
        label("Recent meetings");recent=label("");history=button("Open local meeting history",this::history);
        demo=button("Explore Living Meeting demo · no recording",()->{if(activeId.isEmpty()&&!CaptureService.running&&!CaptureService.launchPending&&!operation.get())startActivity(new Intent(this,LivingMeetingDemoActivity.class));});
        controls(false,false,"",false);
    }
    @Override protected void onStart(){super.onStart();visible=true;handler.post(tick);RECONCILE.execute(()->UploadJob.reconcile(getApplicationContext()));}
    @Override protected void onStop(){super.onStop();visible=false;handler.removeCallbacks(tick);stopPlayback();}
    @Override protected void onSaveInstanceState(Bundle b){super.onSaveInstanceState(b);b.putString("pendingMeeting",pendingMeeting);b.putString("pendingPhoto",pendingPhoto);b.putString("exportMeeting",exportMeeting);}
    private final Runnable tick=new Runnable(){public void run(){if(visible){refresh();handler.postDelayed(this,800);}}};
    private TextView label(String s){TextView v=new TextView(this);v.setText(s);v.setTextSize(16);v.setPadding(0,8,0,8);layout.addView(v);return v;}
    private EditText field(String hint,boolean secret){EditText v=new EditText(this);v.setHint(hint);v.setSingleLine(true);v.setInputType(secret?InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD:InputType.TYPE_CLASS_TEXT);v.setSaveEnabled(false);layout.addView(v);return v;}
    private Button button(String text,Runnable r){Button b=new Button(this);b.setText(text);b.setAllCaps(false);b.setMinHeight((int)(48*getResources().getDisplayMetrics().density));b.setOnClickListener(v->r.run());layout.addView(b);return b;}
    private void toast(String s){if(!isDestroyed())Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
    private void controls(boolean active,boolean live,String state,boolean ready){
        start.setEnabled(!active&&ready);title.setEnabled(!active&&ready);consent.setEnabled(!active&&ready);share.setEnabled(!active&&ready);endpoint.setEnabled(!active&&ready);token.setEnabled(!active&&ready);saveConfig.setEnabled(!active&&ready);
        boolean microphoneActive=live&&MeetingStore.validId(CaptureService.microphoneMeeting);
        // Pause is a safety control, not a normal edit action: photo/UI operations
        // never gate stopping an actual microphone. Resume remains gated.
        pause.setEnabled(microphoneActive||(active&&live&&ready&&state.equals("paused")&&pendingPhoto==null&&activePhotoId.isEmpty()));
        pause.setText(microphoneActive?"Pause microphone":state.equals("paused")?"Resume recording":"Pause microphone");
        boolean capture=active&&live&&ready&&state.equals("recording")&&pendingPhoto==null&&activePhotoId.isEmpty();photo.setEnabled(capture);mark.setEnabled(capture);saveNote.setEnabled(capture);note.setEnabled(capture);
        finish.setEnabled(active&&ready&&(state.equals("interrupted")||(pendingPhoto==null&&activePhotoId.isEmpty()&&(state.equals("recording")||state.equals("paused")))));
        finish.setText(state.equals("interrupted")?"Review & keep interrupted meeting locally":"Finish meeting");
        review.setEnabled(active&&ready&&!live&&state.equals("interrupted"));
        resolvePhoto.setEnabled(active&&ready&&live&&state.equals("paused")&&!microphoneActive&&!activePhotoId.isEmpty());
        history.setEnabled(ready&&!live);retry.setEnabled(ready);demo.setEnabled(ready&&!active&&!live);
    }
    /** Never parse history or block on the metadata lock on the UI thread. At most one refresh outstanding. */
    private void refresh(){
        if(!visible||refreshing||operation.get())return;refreshing=true;
        final boolean readHistory=SystemClock.elapsedRealtime()>=nextHistory;final int limit=historyLimit;
        IO.execute(()->{
            String id="",state="",photoId="",display="Ready";List<JSONObject> latest=null;boolean ok=true;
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
                if(readHistory)latest=MeetingStore.recent(this,limit);
            }catch(Exception e){ok=false;display="Meeting data unavailable. Local files retained.";}
            final String rid=id,rs=state,rp=photoId,rd=display;final List<JSONObject> rl=latest;final boolean good=ok;
            handler.post(()->{
                refreshing=false;if(isDestroyed()||!visible)return;
                activeId=rid;activeState=rs;activePhotoId=rp;
                if(pendingPhoto!=null&&(!pendingPhoto.equals(rp)||!rid.equals(pendingMeeting))){pendingPhoto=null;pendingMeeting=null;}
                status.setText(rd+(CaptureService.failure.isEmpty()?"":"\n"+CaptureService.failure));
                boolean ready=good&&!operation.get()&&!CaptureService.busy&&!CaptureService.launchPending&&SystemClock.elapsedRealtime()-lastCommand>300;
                controls(!rid.isEmpty(),CaptureService.running,rs,ready);
                if(rl!=null){meetings=rl;nextHistory=SystemClock.elapsedRealtime()+5000;StringBuilder s=new StringBuilder();for(JSONObject m:rl){if(s.length()>2000)break;s.append(m.optString("title")).append(" • ").append(m.optString("delivery",m.optString("state"))).append("\n");}recent.setText(s.toString());}
            });
        });
    }
    interface Work {void run()throws Exception;}
    private void perform(Work work,Runnable success,String error){
        if(!operation.compareAndSet(false,true))return;controls(!activeId.isEmpty(),CaptureService.running,activeState,false);
        IO.execute(()->{boolean ok=true;try{work.run();}catch(Exception e){ok=false;}final boolean good=ok;handler.post(()->{
            operation.set(false);nextHistory=0;
            if(!isDestroyed()&&visible){if(good&&success!=null)success.run();else if(!good)toast(error);refresh();}
        });});
    }
    private void startMeeting(){
        if(!consent.isChecked()){toast("Ask everyone for consent before starting.");return;}
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},1);return;}
        if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},2);return;}
        NotificationManager notifications=getSystemService(NotificationManager.class);NotificationChannel channel=notifications.getNotificationChannel("record");
        if(!notifications.areNotificationsEnabled()||(channel!=null&&channel.getImportance()==NotificationManager.IMPORTANCE_NONE)){toast("Enable visible recording notifications before starting.");return;}
        if(playbackActive.get()){toast("Stop local playback before starting a recording.");return;}
        if(operation.get()||CaptureService.running||CaptureService.launchPending||!activeId.isEmpty())return;
        String name=title.getText().toString().trim();final String meetingTitle=name.isEmpty()?"Meeting":name;
        final boolean auto=share.isChecked();final String enteredOrigin=endpoint.getText().toString();final boolean tokenEntered=!token.getText().toString().isEmpty();
        final String[] id={""};CaptureService.launchPending=true;
        if(!operation.compareAndSet(false,true)){CaptureService.launchPending=false;return;}
        controls(false,false,"",false);
        IO.execute(()->{
            try{
                String origin="",key="";if(auto){SharedPreferences config=getSharedPreferences("upload-config",0);origin=config.getString("origin","");key=config.getString("key","");
                    if(origin.isEmpty()||key.isEmpty()||!UploadJob.endpoint(enteredOrigin).equals(origin)||tokenEntered)throw new IOException("Save private server setup first");Secrets.get(this,key);}
                id[0]=MeetingStore.create(this,meetingTitle,origin,key,auto).getString("meeting_id");
            }catch(Exception ignored){}
            handler.post(()->{
                operation.set(false);nextHistory=0;
                if(id[0].isEmpty()||!visible||isDestroyed()){
                    CaptureService.launchPending=false;if(!id[0].isEmpty())IO.execute(()->{try{MeetingStore.interrupt(this,id[0]);}catch(Exception ignored){}});
                    if(visible)toast("Could not start; check server setup, permissions and storage.");refresh();return;
                }
                activeId=id[0];activeState="starting";token.setText("");consent.setChecked(false);share.setChecked(false);command("start");
            });
        });
    }
    private void saveConfig(){
        try{
            String origin=UploadJob.endpoint(endpoint.getText().toString());String candidate=token.getText().toString().trim();SharedPreferences config=getSharedPreferences("upload-config",0);
            if(candidate.isEmpty()&&origin.equals(config.getString("origin",""))&&!config.getString("key","").isEmpty()){toast("Private server already saved.");return;}
            if(candidate.isEmpty()){toast("A writer token is required when setting or changing the server.");return;}
            new AlertDialog.Builder(this).setTitle("Save server for future meetings?").setMessage("Only meetings you independently select for automatic upload will be sent to "+origin+". Existing meeting destinations won't change.").setNegativeButton("Cancel",null).setPositiveButton("Save",(dialog,w)->perform(()->{String k=Secrets.put(this,candidate);if(!config.edit().putString("origin",origin).putString("key",k).commit())throw new IOException();},()->{endpoint.setText(origin);token.setText("");toast("Private server saved.");},"Could not save server.")).show();
        }catch(Exception e){toast("Enter a valid HTTPS server and writer token.");}
    }
    @Override public void onRequestPermissionsResult(int r,String[] p,int[] grant){super.onRequestPermissionsResult(r,p,grant);if(grant.length>0&&grant[0]==PackageManager.PERMISSION_GRANTED)toast("Permission granted. Tap Start meeting.");else toast("Microphone and visible recording notification required.");}
    private void command(String action){command(action,activeId);}
    private void command(String action,String id){
        if(!MeetingStore.validId(id)||!visible)return;lastCommand=SystemClock.elapsedRealtime();controls(true,CaptureService.running,activeState,false);
        Intent i=new Intent(this,CaptureService.class).setAction(action).putExtra("meeting",id);
        try{if(action.equals("start"))startForegroundService(i);else startService(i);}
        catch(Exception e){CaptureService.launchPending=false;toast("Capture command failed; retained local files.");if(!CaptureService.running)IO.execute(()->{try{MeetingStore.interrupt(this,id);}catch(Exception ignored){}});}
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
            final boolean good=ok;handler.post(()->{nextHistory=0;if(!isDestroyed()&&visible){if(!good)toast("Photo could not be attached; any raw bytes stay local.");refresh();}});
        });
    }else if(r==11){final String id=exportMeeting;exportMeeting=null;if(result!=RESULT_OK||data==null||data.getData()==null||!MeetingStore.validId(id))return;final Uri uri=data.getData();perform(()->{try(OutputStream out=getContentResolver().openOutputStream(uri,"w")){if(out==null)throw new IOException();MeetingStore.exportLocal(this,id,out);}},()->toast("Local ZIP exported. It contains private meeting media."),"Export incomplete. Original files remain private.");}}
    private void history(){
        final List<JSONObject> snapshot=meetings;ArrayList<String> labels=new ArrayList<>(),ids=new ArrayList<>();
        for(JSONObject m:snapshot)if("finished".equals(m.optString("state"))){labels.add(m.optString("title")+" • "+m.optString("delivery"));ids.add(m.optString("meeting_id"));}
        labels.add("Load more meetings");new AlertDialog.Builder(this).setTitle("Local meeting history").setItems(labels.toArray(new String[0]),(d,which)->{
            if(which==ids.size()){historyLimit=Math.min(historyLimit+20,1000);nextHistory=0;refresh();toast("Loading more meetings; open history again.");}else reviewMeeting(ids.get(which),false);
        }).setNegativeButton("Close",null).show();
    }
    private void reviewMeeting(String id,boolean interrupted){
        if(!MeetingStore.validId(id)||CaptureService.running)return;
        final ArrayList<File> files=new ArrayList<>();final ArrayList<String> fileLabels=new ArrayList<>();
        perform(()->{JSONObject m=MeetingStore.load(this,id);String state=m.optString("state");if(interrupted?!"interrupted".equals(state):!"finished".equals(state))throw new IOException();Set<String> known=MeetingStore.committedNames(m);
            for(File f:MeetingStore.localMedia(this,id)){files.add(f);fileLabels.add((f.getName().endsWith(".m4a")?"Listen: ":"Photo: ")+(known.contains(f.getName())?"saved":"unverified partial")+" • "+f.length()+" bytes");}
        },()->{
            String[] options=fileLabels.toArray(new String[0]);AlertDialog.Builder dialog=new AlertDialog.Builder(this).setTitle(interrupted?"Review partial recording (local only)":"Local meeting media").setItems(options,(d,index)->{File chosen=files.get(index);if(chosen.getName().endsWith(".m4a"))play(chosen);else toast("Photo retained; include it in the local ZIP export.");});
            dialog.setNegativeButton("Back",null);
            if(interrupted)dialog.setPositiveButton("Keep locally",(d,w)->perform(()->MeetingStore.finishInterrupted(this,id),()->toast("Retained locally. Open history to play/export."),"Could not retain meeting."));
            else dialog.setPositiveButton("Export local ZIP",(d,w)->export(id));
            dialog.show();
        },"Unable to read local meeting; original files retained.");
    }
    private void export(String id){new AlertDialog.Builder(this).setTitle("Export private meeting media?").setMessage("This ZIP includes saved audio, photos, notes and any unverified partial files. Choose a private destination; the app cannot revoke exported copies.").setNegativeButton("Cancel",null).setPositiveButton("Choose destination",(d,w)->chooseExport(id)).show();}
    private void chooseExport(String id){exportMeeting=id;Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/zip").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,"meetkit-"+id+".zip");try{startActivityForResult(i,11);}catch(Exception e){exportMeeting=null;toast("No document picker available.");}}
    private void play(File f){if(CaptureService.running||!playbackActive.compareAndSet(false,true))return;int generation=playbackGeneration.incrementAndGet();PLAYBACK.execute(()->{
        if(generation!=playbackGeneration.get()){playbackActive.set(false);return;}
        try{MediaPlayer p=new MediaPlayer();player=p;p.setDataSource(f.getAbsolutePath());p.setOnCompletionListener(done->PLAYBACK.execute(()->{if(player==done)releasePlayer();}));p.setOnErrorListener((failed,w,x)->{PLAYBACK.execute(()->{if(player==failed)releasePlayer();});handler.post(()->toast("Media could not be played; raw file retained."));return true;});p.prepare();if(generation==playbackGeneration.get())p.start();else releasePlayer();}
        catch(Exception e){releasePlayer();handler.post(()->toast("Media could not be played; raw file retained."));}
    });new AlertDialog.Builder(this).setTitle("Local playback").setMessage("Playing selected saved or unverified partial audio; invalid tails may not play.").setPositiveButton("Stop",(d,w)->stopPlayback()).setOnCancelListener(d->stopPlayback()).show();}
    private void stopPlayback(){playbackGeneration.incrementAndGet();PLAYBACK.execute(this::releasePlayer);}
    private void releasePlayer(){try{if(player!=null)player.release();}finally{player=null;playbackActive.set(false);}}
}
