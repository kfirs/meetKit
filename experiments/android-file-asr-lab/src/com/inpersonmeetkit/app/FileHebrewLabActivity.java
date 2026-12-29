package com.inpersonmeetkit.app;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.WindowInsets;
import android.view.ViewGroup;
import android.os.Build;
import android.widget.*;
import java.io.File;
import java.util.concurrent.atomic.AtomicBoolean;

/** Separate permissionless synthetic test app. No capture/agent/real audio. */
public final class FileHebrewLabActivity extends Activity {
    private static final AtomicBoolean BUSY=new AtomicBoolean();private volatile boolean visible;private AtomicBoolean canceled;
    private TextView status;private Button start,stop;private final Handler main=new Handler(Looper.getMainLooper());
    private final Runnable refresh=new Runnable(){public void run(){if(!visible||isDestroyed())return;start.setEnabled(!BUSY.get()&&!PinnedFileRecognizer.poisoned());if(BUSY.get())main.postDelayed(this,500);}};
    @Override public void onCreate(Bundle state){super.onCreate(state);LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(24,24,24,24);ScrollView scroll=new ScrollView(this);scroll.addView(root,new ScrollView.LayoutParams(-1,-2));if(Build.VERSION.SDK_INT>=30)scroll.setOnApplyWindowInsetsListener((v,ins)->{android.graphics.Insets b=ins.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());v.setPadding(b.left,b.top,b.right,b.bottom);return ins;});status=new TextView(this);status.setContentDescription("Synthetic Hebrew lab status");status.setText("Synthetic Hebrew file-backed lab only. Runtime unqualified. No microphone/network or real meetings. Explicitly stage the verified four-file local pack and test one bundled synthetic clip.");root.addView(status);start=new Button(this);start.setAllCaps(false);start.setText("Stage pack and run synthetic Hebrew probe");start.setContentDescription("Start synthetic Hebrew file probe");start.setMinHeight((int)Math.ceil(48*getResources().getDisplayMetrics().density));root.addView(start);stop=new Button(this);stop.setText("Cancel synthetic probe");stop.setMinHeight((int)Math.ceil(48*getResources().getDisplayMetrics().density));root.addView(stop);stop.setEnabled(false);setContentView(scroll);start.setOnClickListener(v->runProbe());stop.setOnClickListener(v->{if(canceled!=null)canceled.set(true);});}
    @Override protected void onResume(){super.onResume();visible=true;main.removeCallbacks(refresh);main.post(refresh);}
    @Override protected void onPause(){visible=false;main.removeCallbacks(refresh);if(canceled!=null)canceled.set(true);super.onPause();}
    private void runProbe(){if(!visible||PinnedFileRecognizer.poisoned()||!BUSY.compareAndSet(false,true))return;AtomicBoolean request=new AtomicBoolean();canceled=request;start.setEnabled(false);stop.setEnabled(true);status.setText("Verifying private model pack…");
        new Thread(()->{String message="Synthetic file probe unavailable; no result claimed.";try{
            File root=getNoBackupFilesDir().getCanonicalFile();LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(root,FileHebrewProbe.TENANT);
            FileHebrewProbe.Gate gate=()->visible&&!request.get();LocalHebrewModelPack.Owner owner=tenant->FileHebrewProbe.TENANT.equals(tenant)&&gate.allowed();SealedAacPcm.Cancellation cancel=()->!gate.allowed();
            long packStart=SystemClock.elapsedRealtime();pack.importPack("he",true,name->getAssets().open("models/"+name),owner,cancel);long packMs=SystemClock.elapsedRealtime()-packStart;
            FileHebrewProbe.Pack pinned=new FileHebrewProbe.Pack(){public boolean isPinned(){return pack.matches(FileHebrewProbe.TENANT,false);}public FileHebrewProbe.Lease acquire(FileHebrewProbe.Gate current)throws Exception{
                LocalHebrewModelPack.Pack.VerifiedLease lease=pack.lease(t->owner.current(t)&&current.allowed(),()->!current.allowed());return new FileHebrewProbe.Lease(){public File exactFile(String name)throws Exception{return lease.exactFile(name);}public void close()throws Exception{lease.close();}};
            }};
            long nativeStart=SystemClock.elapsedRealtime();FileHebrewProbe.Result result=FileHebrewProbe.runPinned(pinned,"he",true,getAssets().open("fixtures/hebrew.wav"),gate,PinnedFileRecognizer::open);
            long nativeMs=SystemClock.elapsedRealtime()-nativeStart;message="LAB_SYNTHETIC_FILE_RESULT\nFrames: "+result.frames+"\nPackMs: "+packMs+"\nNativeMs: "+nativeMs+"\n"+result.transcript;
        }catch(Exception|LinkageError held){/* bounded public status only; no paths/exception payloads */}
        finally{BUSY.set(false);String result=PinnedFileRecognizer.poisoned()?"Native cleanup or initialization unconfirmed. Process restart required; no result claimed.":message;runOnUiThread(()->{if(visible&&!request.get()&&!isDestroyed())status.setText(result);else if(visible&&!isDestroyed())status.setText("Canceled; no result claimed.");if(!isDestroyed()){start.setEnabled(visible&&!PinnedFileRecognizer.poisoned());stop.setEnabled(false);}});}},"file-hebrew-fixture").start();}
}
