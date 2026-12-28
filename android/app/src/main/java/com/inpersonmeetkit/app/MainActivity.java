package com.inpersonmeetkit.app;
import android.Manifest;import android.app.*;import android.content.*;import android.content.pm.PackageManager;import android.graphics.Color;import android.net.Uri;import android.os.*;import android.provider.MediaStore;import android.text.InputType;import android.view.*;import android.widget.*;import org.json.*;import java.io.File;

public class MainActivity extends Activity {
    private final Handler handler=new Handler(Looper.getMainLooper());private LinearLayout layout;private TextView status,recent;
    private EditText title,endpoint,token,note;private CheckBox consent,share;private Button start,pause,photo,mark,saveNote,finish,saveConfig;
    private String pendingMeeting,pendingPhoto;private boolean sending;
    private long lastCommand=0;
    @Override public void onCreate(Bundle b){super.onCreate(b);
        if(b!=null){pendingMeeting=b.getString("pendingMeeting");pendingPhoto=b.getString("pendingPhoto");}
        ScrollView scroll=new ScrollView(this);layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);layout.setPadding(28,36,28,28);layout.setBackgroundColor(Color.rgb(246,249,250));scroll.addView(layout);setContentView(scroll);
        TextView header=label("inPersonMeetKit");header.setTextSize(26);header.setTextColor(Color.rgb(17,55,67));
        label("A private meeting record • audio, photos and notes");
        status=label("Ready");status.setTextSize(20);
        title=field("Meeting title",false);title.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(240)});consent=new CheckBox(this);consent.setText("Everyone agrees to recording and photos");layout.addView(consent);
        share=new CheckBox(this);share.setText("Automatically upload this meeting to the selected private server");layout.addView(share);
        endpoint=field("HTTPS server origin (optional)",false);token=field("Writer token (never displayed or sent except to this server)",true);token.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});
        endpoint.setText(getSharedPreferences("upload-config",0).getString("origin",""));
        saveConfig=button("Save private server setup",()->saveConfig());
        start=button("Start meeting",()->startMeeting());
        pause=button("Pause / resume",()->toggle());photo=button("Take photo",()->camera());mark=button("Mark important moment",()->add("highlight","Important moment"));
        note=field("Quick note",false);note.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});saveNote=button("Save note",()->{if(!note.getText().toString().trim().isEmpty()){add("note",note.getText().toString().trim());note.setText("");}});
        finish=button("Finish meeting",()->finishMeeting());
        button("Retry approved deliveries",()->{for(JSONObject m:MeetingStore.list(this))if(m.optString("delivery").startsWith("blocked"))try{MeetingStore.delivery(this,m.getString("meeting_id"),"pending");}catch(Exception ignored){}UploadJob.schedule(this);toast("Retry scheduled when connected");});
        label("Recent meetings");recent=label("");
        refresh();
    }
    @Override protected void onStart(){super.onStart();handler.post(tick);UploadJob.schedule(this);}
    @Override protected void onStop(){super.onStop();handler.removeCallbacks(tick);}
    @Override protected void onSaveInstanceState(Bundle b){super.onSaveInstanceState(b);b.putString("pendingMeeting",pendingMeeting);b.putString("pendingPhoto",pendingPhoto);}
    private final Runnable tick=new Runnable(){public void run(){refresh();handler.postDelayed(this,500);}};
    private TextView label(String s){TextView v=new TextView(this);v.setText(s);v.setTextSize(16);v.setPadding(0,8,0,8);layout.addView(v);return v;}
    private EditText field(String hint,boolean secret){EditText v=new EditText(this);v.setHint(hint);v.setSingleLine(true);v.setInputType(secret?InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD:InputType.TYPE_CLASS_TEXT);v.setSaveEnabled(false);layout.addView(v);return v;}
    private Button button(String text,Runnable r){Button b=new Button(this);b.setText(text);b.setAllCaps(false);b.setMinHeight((int)(48*getResources().getDisplayMetrics().density));b.setOnClickListener(v->r.run());layout.addView(b);return b;}
    private void toast(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
    private void refresh(){
        String id=MeetingStore.active(this);boolean active=!id.isEmpty(),live=CaptureService.running;String state="";
        if(active)try{JSONObject m=MeetingStore.load(this,id);state=m.optString("state");if(!live&&System.currentTimeMillis()-lastCommand>3000&&!state.equals("interrupted")){MeetingStore.state(this,id,"interrupted");state="interrupted";}status.setText(state.toUpperCase(java.util.Locale.ROOT)+" • "+m.optString("title")+" • "+m.getJSONArray("items").length()+" saved items");}catch(Exception e){status.setText("Meeting data unavailable. Local files retained.");}
        else status.setText("Ready");
        boolean ready=System.currentTimeMillis()-lastCommand>700;
        start.setEnabled(!active&&ready);title.setEnabled(!active);consent.setEnabled(!active);share.setEnabled(!active);endpoint.setEnabled(!active);token.setEnabled(!active);saveConfig.setEnabled(!active);
        pause.setEnabled(active&&live&&ready&&(state.equals("recording")||state.equals("paused"))&&pendingPhoto==null);pause.setText(state.equals("paused")?"Resume recording":"Pause for break");
        boolean capture=active&&live&&ready&&state.equals("recording")&&pendingPhoto==null;photo.setEnabled(capture);mark.setEnabled(capture);saveNote.setEnabled(capture);note.setEnabled(capture);
        finish.setEnabled(active&&ready&&pendingPhoto==null);finish.setText(state.equals("interrupted")?"Finish interrupted meeting locally":"Finish meeting");
        if(!CaptureService.failure.isEmpty())status.setText(status.getText()+"\n"+CaptureService.failure);
        StringBuilder s=new StringBuilder();for(JSONObject m:MeetingStore.list(this)){if(s.length()>2000)break;s.append(m.optString("title")).append(" • ").append(m.optString("delivery",m.optString("state"))).append("\n");}recent.setText(s.toString());
    }
    private void startMeeting(){
        if(!consent.isChecked()){toast("Ask everyone for consent before starting.");return;}
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},1);return;}
        if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},2);return;}
        try{
            String name=title.getText().toString().trim();if(name.isEmpty())name="Meeting";
            boolean auto=share.isChecked();String origin="",key="";if(auto){
                android.content.SharedPreferences config=getSharedPreferences("upload-config",0);
                origin=config.getString("origin","");key=config.getString("key","");
                if(origin.isEmpty()||key.isEmpty()||!UploadJob.endpoint(endpoint.getText().toString()).equals(origin)||!token.getText().toString().isEmpty()){toast("Save the private server setup before opting in.");return;}
                Secrets.get(this,key);
            }
            JSONObject j=MeetingStore.create(this,name,origin,key,auto);String id=j.getString("meeting_id");MeetingStore.active(this,id);token.setText("");consent.setChecked(false);share.setChecked(false);command("start");
        }catch(Exception e){toast("Cannot start. Check HTTPS server, token and available storage.");}
        refresh();
    }
    private void saveConfig(){
        try{
            String origin=UploadJob.endpoint(endpoint.getText().toString());String candidate=token.getText().toString().trim();
            android.content.SharedPreferences config=getSharedPreferences("upload-config",0);
            if(candidate.isEmpty()&&origin.equals(config.getString("origin",""))&&!config.getString("key","").isEmpty()){toast("Private server already saved.");return;}
            if(candidate.isEmpty()){toast("A writer token is required when setting or changing the server.");return;}
            new AlertDialog.Builder(this).setTitle("Save server for future meetings?").setMessage("Only meetings you independently select for automatic upload will be sent to "+origin+". Existing meeting destinations won't change.").setNegativeButton("Cancel",null).setPositiveButton("Save",(d,w)->{try{String k=Secrets.put(this,candidate);if(!config.edit().putString("origin",origin).putString("key",k).commit())throw new java.io.IOException();endpoint.setText(origin);token.setText("");toast("Private server saved.");}catch(Exception ignored){toast("Could not save server.");}}).show();
        }catch(Exception e){toast("Enter a valid HTTPS server and writer token.");}
    }
    @Override public void onRequestPermissionsResult(int r,String[] p,int[] grant){super.onRequestPermissionsResult(r,p,grant);if(grant.length>0&&grant[0]==PackageManager.PERMISSION_GRANTED)toast("Permission granted. Tap Start meeting.");else toast("Microphone and visible recording notification required.");}
    private void command(String action){String id=MeetingStore.active(this);if(id.isEmpty())return;lastCommand=System.currentTimeMillis();Intent i=new Intent(this,CaptureService.class).setAction(action).putExtra("meeting",id);if(action.equals("start")||action.equals("resume"))startForegroundService(i);else startService(i);refresh();}
    private void toggle(){try{JSONObject j=MeetingStore.load(this,MeetingStore.active(this));command(j.optString("state").equals("paused")?"resume":"pause");}catch(Exception e){toast("Could not change recording state.");}}
    private void add(String kind,String text){try{String id=MeetingStore.active(this);JSONObject j=MeetingStore.load(this,id);if(j.optString("state").equals("recording"))MeetingStore.addText(this,id,kind,text);refresh();}catch(Exception e){toast("Could not save note.");}}
    private void finishMeeting(){String id=MeetingStore.active(this);if(id.isEmpty())return;
        if(!CaptureService.running){new AlertDialog.Builder(this).setTitle("Keep partial meeting locally?").setMessage("Recording was interrupted. Completed segments and raw files are retained. This meeting will not be automatically uploaded.").setNegativeButton("Cancel",null).setPositiveButton("Keep locally",(d,w)->{try{JSONObject j=MeetingStore.load(this,id);j.put("automatic_upload",false);MeetingStore.save(this,j);MeetingStore.finish(this,id);MeetingStore.active(this,"");refresh();}catch(Exception e){toast("Could not finish meeting.");}}).show();return;}
        command("finish");
    }
    private void camera(){
        try{pendingMeeting=MeetingStore.active(this);pendingPhoto=MeetingStore.id();File f=MeetingStore.asset(this,pendingMeeting,pendingPhoto+".jpg");if(!f.createNewFile())throw new Exception();
            Uri uri=Uri.parse("content://com.inpersonmeetkit.app.photos/"+pendingMeeting+"/"+pendingPhoto);
            Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT,uri);i.setClipData(ClipData.newRawUri("Meeting photo",uri));i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION|Intent.FLAG_GRANT_READ_URI_PERMISSION);startActivityForResult(i,10);
        }catch(Exception e){pendingMeeting=null;pendingPhoto=null;toast("Camera unavailable; audio continues.");}refresh();
    }
    @Override protected void onActivityResult(int r,int result,Intent data){super.onActivityResult(r,result,data);if(r==10&&pendingPhoto!=null){
        Uri uri=Uri.parse("content://com.inpersonmeetkit.app.photos/"+pendingMeeting+"/"+pendingPhoto);revokeUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        try{File f=MeetingStore.asset(this,pendingMeeting,pendingPhoto+".jpg");if(result==RESULT_OK&&f.length()>0)MeetingStore.add(this,pendingMeeting,MeetingStore.media(pendingPhoto,"photo",f,MeetingStore.now()));else if(f.length()==0)f.delete();}
        catch(Exception e){toast("Photo could not be added; local file retained.");}finally{pendingMeeting=null;pendingPhoto=null;refresh();}
    }}
}
