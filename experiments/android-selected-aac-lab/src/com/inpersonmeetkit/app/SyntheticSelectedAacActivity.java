package com.inpersonmeetkit.app;

import android.app.Activity;
import android.os.Bundle;
import android.os.Build;
import android.view.WindowInsets;
import android.widget.*;
import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.lang.ref.WeakReference;
import java.util.function.BooleanSupplier;
import static com.inpersonmeetkit.app.SelectedFinishedAacLab.*;

/** Permissionless standalone next-wave lab. Fixed known synthetic AAC only; never production meeting storage. */
public final class SyntheticSelectedAacActivity extends Activity {
    private static final String OWNER="f1800000-0000-4000-8000-000000000001",MANIFEST="59dd6c1d36ce02ec14824d075ed9d1de2a738c66d4047af1da77f806f1805a50";
    private static final LabUiOperationFence OPERATIONS=new LabUiOperationFence();
    private static WeakReference<SyntheticSelectedAacActivity> visible=new WeakReference<>(null);
    private final Object ownerToken=new Object();private Object uiEpoch=new Object();
    private static final class Fixture {
        final String name,id,sha;final long bytes;Fixture(String n,String id,String h,long b){name=n;this.id=id;sha=h;bytes=b;}
        Item item()throws Exception{return new Item(id,id+".m4a",sha,bytes);}
    }
    private enum Scenario {
        SHORT("Short synthetic meeting","f1800000-0000-4000-8000-000000000010",new Fixture("short.m4a","f1800000-0000-4000-8000-000000000011","97243abbb19ea7ea29a044575aecde12347133a47c66e1f21bc61c86151177f7",105413)),
        LONG("Long synthetic meeting","f1800000-0000-4000-8000-000000000020",new Fixture("long-a.m4a","f1800000-0000-4000-8000-000000000021","59b5b27431be78c22a1dad5c91d2563f15b8e982782b754657915315c426b438",425644),new Fixture("long-b.m4a","f1800000-0000-4000-8000-000000000022","6186cd20f5cad8d4127e5bd4a2a770d66c48f6f0d7cd5692f3a8f4aaeb7eb6fc",424915)),
        SILENCE("Silence synthetic meeting","f1800000-0000-4000-8000-000000000030",new Fixture("silence.m4a","f1800000-0000-4000-8000-000000000031","4525f85b23ea2dabf3162a67b39140b3eeb9b741c2d9b03be625bbb78e52e1e6",1126)),
        MALFORMED("Malformed synthetic meeting","f1800000-0000-4000-8000-000000000040",new Fixture("malformed.m4a","f1800000-0000-4000-8000-000000000041","c2fd1506c09d5723b429f5d933ba0e82399552f0c5ef104639b80717d12282f3",55));
        final String label,meeting;final Fixture[] originals;Scenario(String l,String m,Fixture...f){label=l;meeting=m;originals=f;}
        Selection selection()throws Exception{List<Item> items=new ArrayList<>();Set<String> allowed=new HashSet<>();for(Fixture f:originals){items.add(f.item());allowed.add(f.sha);}return bindSynthetic(OWNER,meeting,MANIFEST,items,allowed,true,true,true,true,true,"he");}
    }
    private final SyntheticFixtureVersionStore.Authority authority=new SyntheticFixtureVersionStore.Authority();
    private volatile boolean foreground,packVerified;private AtomicBoolean packCancel;private Scenario scenario=Scenario.SHORT;
    private TextView status,selected;private Button install,run,cancel,reopen;private final List<Button> scenarioButtons=new ArrayList<>();
    @Override public void onCreate(Bundle state){super.onCreate(state);LinearLayout body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);body.setPadding(24,24,24,24);ScrollView scroll=new ScrollView(this);scroll.addView(body,new ScrollView.LayoutParams(-1,-2));if(Build.VERSION.SDK_INT>=30)scroll.setOnApplyWindowInsetsListener((v,ins)->{android.graphics.Insets b=ins.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());v.setPadding(b.left,b.top,b.right,b.bottom);return ins;});
        TextView disclaimer=new TextView(this);disclaimer.setText("Synthetic selected finished AAC qualification only. No microphone, Internet, real meetings, user accounts or product activation.");body.addView(disclaimer);
        selected=new TextView(this);selected.setContentDescription("Selected synthetic meeting");body.addView(selected);
        for(Scenario s:Scenario.values()){Button b=button(body,s.label,()->choose(s));scenarioButtons.add(b);}
        install=button(body,"Install verified synthetic model pack",this::installPack);run=button(body,"Transcribe selected synthetic meeting",this::runSelected);cancel=button(body,"Cancel synthetic transcription",this::cancel);reopen=button(body,"Reopen selected synthetic transcript",this::reopen);
        status=new TextView(this);status.setContentDescription("Selected synthetic AAC lab status");status.setText("No inference run. Explicit model install and selected synthetic action required.");body.addView(status);setContentView(scroll);refresh();
    }
    private Button button(LinearLayout layout,String label,Runnable action){Button b=new Button(this);b.setAllCaps(false);b.setText(label);b.setContentDescription(label);b.setMinimumHeight((int)Math.ceil(48*getResources().getDisplayMetrics().density));b.setMinHeight((int)Math.ceil(48*getResources().getDisplayMetrics().density));b.setOnClickListener(v->action.run());layout.addView(b,new LinearLayout.LayoutParams(-1,-2));return b;}
    @Override protected void onResume(){super.onResume();foreground=true;visible=new WeakReference<>(this);refresh();}
    private void invalidateUi(){foreground=false;uiEpoch=new Object();authority.cancel();if(packCancel!=null)packCancel.set(true);if(OPERATIONS.busy()&&status!=null)status.setText("Operation interrupted. Explicitly reopen the selected synthetic transcript after cleanup.");if(visible.get()==this)visible.clear();}
    @Override protected void onPause(){invalidateUi();super.onPause();}
    @Override protected void onDestroy(){invalidateUi();super.onDestroy();}
    private void choose(Scenario chosen){if(!foreground||OPERATIONS.busy())return;authority.cancel();scenario=chosen;status.setText("Selected synthetic finished meeting. No inference started.");refresh();}
    private void refresh(){if(selected==null||isDestroyed())return;selected.setText(scenario.label);boolean idle=foreground&&!OPERATIONS.busy();for(Button b:scenarioButtons)b.setEnabled(idle);install.setEnabled(idle&&!SelectedAacPinnedRuntime.poisoned());run.setEnabled(idle&&packVerified&&!SelectedAacPinnedRuntime.poisoned());reopen.setEnabled(idle);cancel.setEnabled(foreground&&OPERATIONS.busy());}
    private void cancel(){if(!foreground||!OPERATIONS.busy())return;authority.cancel();if(packCancel!=null)packCancel.set(true);status.setText("Cancel requested. Waiting for synthetic worker cleanup.");refresh();}
    private File childDir(File dir,String name)throws Exception{need(dir!=null&&dir.isDirectory()&&!Files.isSymbolicLink(dir.toPath())&&dir.getCanonicalFile().equals(dir.getAbsoluteFile()),"private_fixture_dir");need(name.matches("[a-z0-9-]{1,64}"),"invalid_private_dir");File f=new File(dir,name);need(!Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f.getAbsoluteFile()),"private_fixture_dir");if(!f.isDirectory())need(f.mkdir(),"private_fixture_dir");return f;}
    private File root()throws Exception{return getNoBackupFilesDir().getCanonicalFile();}
    private SyntheticFixtureVersionStore store()throws Exception{return new SyntheticFixtureVersionStore(childDir(root(),"synthetic-results"));}
    private LabUiOperationFence.Lease begin(){return foreground&&!isDestroyed()?OPERATIONS.begin(ownerToken,uiEpoch,scenario):null;}
    private void finishUI(LabUiOperationFence.Lease lease,String message,BooleanSupplier admissible,boolean packReady){
        // Worker never clears BUSY or writes UI. Only exact completion on the
        // main thread releases the process slot and can publish a current receipt.
        runOnUiThread(()->{if(!OPERATIONS.complete(lease))return;SyntheticSelectedAacActivity current=visible.get();
            if(current==null||!current.foreground||current.isDestroyed())return;
            if(current==this&&lease.current(ownerToken,uiEpoch,scenario)){
                boolean allowed=admissible.getAsBoolean();String result=message;
                if(!allowed)result=LabUiOperationFence.canceledMessage(message);
                if(allowed&&packReady)packVerified=true;status.setText(result);
            }else current.status.setText("Previous operation ended. Explicitly reopen the selected synthetic transcript.");
            current.refresh();
        });
    }
    private void installPack(){if(SelectedAacPinnedRuntime.poisoned())return;LabUiOperationFence.Lease operation=begin();if(operation==null)return;AtomicBoolean stop=new AtomicBoolean();packCancel=stop;packVerified=false;status.setText("Explicitly verifying bundled synthetic pack...");refresh();new Thread(()->{String message="LAB_SELECTED_PACK_HELD";try{LocalHebrewModelPack.Pack p=LocalHebrewModelPack.Pack.pinned(root(),OWNER);org.json.JSONObject result=p.importPack("he",true,name->getAssets().open("models/"+name),tenant->OWNER.equals(tenant)&&foreground&&!stop.get(),()->!foreground||stop.get());need("verified".equals(result.getString("state"))&&foreground&&!stop.get(),"pack_unavailable");message="LAB_SELECTED_PACK_VERIFIED";}catch(Exception|LinkageError ignored){if(stop.get())message="LAB_SELECTED_CANCELED";}finally{finishUI(operation,message,()->foreground&&!stop.get(),"LAB_SELECTED_PACK_VERIFIED".equals(message));}},"synthetic-pack").start();}
    private File fixtureDir(Scenario chosen,Selection s,Gate gate)throws Exception{File dir=childDir(childDir(root(),"synthetic-inputs"),chosen.meeting);for(Fixture f:chosen.originals){check(s,gate);File exact=new File(dir,f.id+".m4a");need(exact.getCanonicalFile().equals(exact.getAbsoluteFile())&&!Files.isSymbolicLink(exact.toPath()),"fixture_path");if(!exact.exists()){
            File temp=File.createTempFile("fixture-",".tmp",dir);try{MessageDigest d=MessageDigest.getInstance("SHA-256");long count=0;try(InputStream in=getAssets().open("aac/"+f.name);FileOutputStream out=new FileOutputStream(temp)){byte[] b=new byte[65536];for(;;){check(s,gate);int n=in.read(b);if(n<0)break;need(n>0&&count+n<=f.bytes,"fixture_size");count+=n;d.update(b,0,n);out.write(b,0,n);}out.getFD().sync();}need(count==f.bytes&&hex(d.digest()).equals(f.sha),"fixture_digest");check(s,gate);need(!exact.exists(),"fixture_collision");Files.move(temp.toPath(),exact.toPath(),StandardCopyOption.ATOMIC_MOVE);}finally{Files.deleteIfExists(temp.toPath());}
        }need(exact.isFile()&&exact.length()==f.bytes,"fixture_size");}return dir;}
    private String display(Result result,String kind){StringBuilder b=new StringBuilder(kind).append('\n').append("Frames: ").append(result.frames).append('\n').append("Segments: ").append(result.segments.size()).append('\n').append("Version: ").append(result.key);for(Segment s:result.segments)b.append('\n').append("Segment frames: ").append(s.frames).append('\n').append(s.text);return b.toString();}
    private void runSelected(){if(!packVerified||SelectedAacPinnedRuntime.poisoned())return;LabUiOperationFence.Lease operation=begin();if(operation==null)return;Scenario chosen=scenario;final Selection s;try{s=chosen.selection();authority.select(s);}catch(Exception held){finishUI(operation,"LAB_SELECTED_HELD",()->true,false);return;}Gate gate=x->foreground&&authority.current(x);status.setText("LAB_SELECTED_PROCESSING");refresh();new Thread(()->{String msg="LAB_SELECTED_HELD";Result result=null;try{check(s,gate);SyntheticFixtureVersionStore versions=store();Result prior=versions.reopen(s,authority);if(prior!=null){result=prior;msg=display(prior,"LAB_SELECTED_ALREADY_READY");}else{File dir=fixtureDir(chosen,s,gate);LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(root(),OWNER);result=SelectedFinishedAacLab.run(s,dir,gate,new SelectedAacPinnedRuntime(pack),AndroidSelectedAacDecoder::decode,(exact,current,proposed)->{check(exact,current);return versions.commit(exact,authority,proposed);});msg=display(result,"LAB_SELECTED_RESULT");}}
        catch(InterruptedIOException canceled){msg="LAB_SELECTED_CANCELED";}catch(Exception|LinkageError held){if(!gate.current(s))msg="LAB_SELECTED_CANCELED";}finally{if(SelectedAacPinnedRuntime.poisoned())msg="LAB_SELECTED_RESTART_REQUIRED";else if(result!=null&&!gate.current(s))msg="LAB_SELECTED_COMMITTED_BEFORE_CANCEL_REOPEN_EXPLICITLY";finishUI(operation,msg,()->gate.current(s),false);}},"synthetic-selected-aac").start();}
    private void reopen(){LabUiOperationFence.Lease operation=begin();if(operation==null)return;Scenario chosen=scenario;final Selection s;try{s=chosen.selection();authority.select(s);}catch(Exception held){finishUI(operation,"LAB_SELECTED_HELD",()->true,false);return;}refresh();new Thread(()->{String msg="LAB_SELECTED_REOPEN_HELD";try{Result result=store().reopen(s,authority);if(!foreground||!authority.current(s))msg="LAB_SELECTED_CANCELED";else msg=result==null?"LAB_SELECTED_NO_READY_VERSION":display(result,"LAB_SELECTED_REOPEN");}catch(Exception held){}finally{finishUI(operation,msg,()->foreground&&authority.current(s),false);}},"synthetic-selected-reopen").start();}
}
