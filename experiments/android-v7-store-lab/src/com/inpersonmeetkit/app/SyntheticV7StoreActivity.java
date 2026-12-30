package com.inpersonmeetkit.app;
import android.app.Activity;
import android.os.Bundle;
import android.os.Build;
import android.view.WindowInsets;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.lang.ref.WeakReference;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptAdmissionSpike.*;
import static com.inpersonmeetkit.app.V7SyntheticFixture.*;

/** Permissionless fixed fixture lab. Never uses real device data or product authority. */
public final class SyntheticV7StoreActivity extends Activity {
 private static final LabUiOperationFence OPS=new LabUiOperationFence();
 private static final LegacyTranscriptAdmissionSpike ADMISSION=new LegacyTranscriptAdmissionSpike();
 private static final Object STORE_MONITOR=new Object();
 private static WeakReference<SyntheticV7StoreActivity> visible=new WeakReference<>(null);
 private final Object owner=new Object();private Object epoch=new Object();
 private volatile AtomicBoolean stop,cancelIntent;
 private volatile JobToken currentJob;
 private volatile boolean foreground,packVerified,terminalPoison;
 private Scenario scenario=Scenario.SHORT;
 private TextView status,selected;private Button install,run,cancel,reopen;
 private final List<Button> choices=new ArrayList<>();
 @Override public void onCreate(Bundle b){super.onCreate(b);LinearLayout body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);body.setPadding(20,12,20,12);ScrollView scroll=new ScrollView(this);scroll.addView(body,new ScrollView.LayoutParams(-1,-2));if(Build.VERSION.SDK_INT>=30)scroll.setOnApplyWindowInsetsListener((v,ins)->{android.graphics.Insets i=ins.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());v.setPadding(i.left,i.top,i.right,i.bottom);return ins;});
  TextView warning=new TextView(this);warning.setText("V7 offline synthetic store laboratory. No microphone, camera, Internet, real meetings or product authority.");body.addView(warning);
  selected=new TextView(this);selected.setContentDescription("Selected synthetic meeting");body.addView(selected);
  for(Scenario s:Scenario.values())choices.add(button(body,s.label,()->{if(foreground&&!OPS.busy()){scenario=s;status.setText("Synthetic fixture selected; no inference started.");refresh();}}));
  install=button(body,"Install verified synthetic model pack",this::installPack);run=button(body,"Transcribe selected synthetic meeting",()->execute(false));cancel=button(body,"Cancel synthetic transcription",this::cancel);reopen=button(body,"Reopen selected synthetic transcript",()->execute(true));
  status=new TextView(this);status.setContentDescription("Selected synthetic AAC lab status");status.setText("No run. Explicit selection and verified pack required.");body.addView(status);setContentView(scroll);refresh();
 }
 private Button button(LinearLayout body,String text,Runnable action){Button b=new Button(this);b.setAllCaps(false);b.setText(text);b.setContentDescription(text);int h=(int)Math.ceil(48*getResources().getDisplayMetrics().density);b.setMinimumHeight(h);b.setMinHeight(h);b.setOnClickListener(v->action.run());body.addView(b,new LinearLayout.LayoutParams(-1,-2));return b;}
 @Override protected void onResume(){super.onResume();foreground=true;visible=new WeakReference<>(this);refresh();}
 private void revoke(){foreground=false;epoch=new Object();requestStop();if(visible.get()==this)visible.clear();}
 @Override protected void onPause(){revoke();super.onPause();}
 @Override protected void onDestroy(){revoke();super.onDestroy();}
 private void requestStop(){AtomicBoolean s=stop;if(s!=null)s.set(true);/* Worker gate observes stop; do not block UI on final commit monitor. */}
 private void cancel(){if(foreground&&OPS.busy()){AtomicBoolean explicit=cancelIntent;if(explicit!=null)explicit.set(true);requestStop();status.setText("Cancel requested. Waiting for cleanup.");refresh();}}
 private void refresh(){if(selected==null||isDestroyed())return;selected.setText(scenario.label);boolean idle=foreground&&!OPS.busy()&&!terminalPoison&&!ADMISSION.restartRequired();for(Button b:choices)b.setEnabled(idle);install.setEnabled(idle);run.setEnabled(idle&&packVerified);reopen.setEnabled(idle);cancel.setEnabled(foreground&&OPS.busy());}
 private boolean allowed(AtomicBoolean s){return foreground&&!s.get();}
 private LabUiOperationFence.Lease begin(){return foreground&&!isDestroyed()&&!ADMISSION.restartRequired()?OPS.begin(owner,epoch,scenario):null;}
 private void post(LabUiOperationFence.Lease op,String text){runOnUiThread(()->{if(visible.get()==this&&foreground&&OPS.busy()&&op.current(owner,epoch,scenario)&&!stop.get())status.setText(text);});}
 private void finish(LabUiOperationFence.Lease op,AtomicBoolean s,String message,boolean packReady){runOnUiThread(()->{
  if(!OPS.complete(op))return;SyntheticV7StoreActivity current=visible.get();if(current==null||!current.foreground||current.isDestroyed())return;
  if(current==this&&op.current(owner,epoch,scenario)){String result=allowed(s)?message:message.equals("LAB_SELECTED_CANCELED_VERIFIED")?message:message.startsWith("LAB_SELECTED_RESULT\n")||message.equals("LAB_SELECTED_COMMITTED_BEFORE_CANCEL_REOPEN_EXPLICITLY")?"LAB_SELECTED_COMMITTED_BEFORE_CANCEL_REOPEN_EXPLICITLY":"LAB_SELECTED_CANCEL_UNVERIFIED";if(allowed(s)&&packReady)packVerified=true;status.setText(result);}else current.status.setText("Previous operation ended; explicitly reselect.");
  current.refresh();
 });}
 private File root()throws Exception{return getNoBackupFilesDir().getCanonicalFile();}
 private void installPack(){LabUiOperationFence.Lease op=begin();if(op==null)return;AtomicBoolean s=new AtomicBoolean();stop=s;cancelIntent=new AtomicBoolean();packVerified=false;status.setText("Verifying bundled synthetic pack...");refresh();new Thread(()->{
  String msg="LAB_SELECTED_HELD";try{LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(root(),OWNER);org.json.JSONObject r=pack.importPack("he",true,name->getAssets().open("models/"+name),tenant->OWNER.equals(tenant)&&allowed(s),()->!allowed(s));need("verified".equals(r.getString("state"))&&allowed(s),"pack_unavailable");msg="LAB_SELECTED_PACK_VERIFIED";}
  catch(Exception|LinkageError error){if(!allowed(s))msg="LAB_SELECTED_CANCELED";}finally{finish(op,s,msg,"LAB_SELECTED_PACK_VERIFIED".equals(msg));}
 },"v7-synthetic-pack").start();}
 private String display(Result r,String kind){StringBuilder b=new StringBuilder(kind).append('\n').append("Frames: ").append(r.frames).append('\n').append("Segments: ").append(r.ordered.size()).append('\n').append("Version: ").append(r.key);for(Segment x:r.ordered)b.append('\n').append("Segment frames: ").append(x.frames).append('\n').append(x.text);return b.toString();}
 private void execute(boolean readOnly){LabUiOperationFence.Lease op=begin();if(op==null)return;AtomicBoolean s=new AtomicBoolean(),explicitCancel=new AtomicBoolean();stop=s;cancelIntent=explicitCancel;Scenario chosen=scenario;status.setText("LAB_SELECTED_PROCESSING");refresh();new Thread(()->{
  String msg="LAB_SELECTED_HELD"; LegacyTranscriptStoreAdapterSpike adapter=null; JobToken job=null; Result result=null;boolean workerEntered=false;
  try{
   Prepared data=prepare(root(),chosen,name->getAssets().open(name));
   if(chosen==Scenario.MALFORMED){need(chosen.syntheticWitness()==null&&data.absent(),"malformed_scope");msg=readOnly?"LAB_SELECTED_NO_READY_VERSION":"LAB_SELECTED_MALFORMED_NO_CLOSED_PROOF";return;}
   SealHolder witness=new SealHolder(chosen.syntheticWitness());
   adapter=new LegacyTranscriptStoreAdapterSpike(STORE_MONITOR,data.inputRoot,data.resultsRoot,p->allowed(s)&&p.installation.equals(OWNER)&&p.meeting.equals(chosen.meeting)?witness.seal:null);
   boolean verified=packVerified;if(readOnly)verified="verified".equals(LocalHebrewModelPack.Pack.pinned(root(),OWNER).verifyInstalled(tenant->OWNER.equals(tenant)&&allowed(s),()->!allowed(s)).getString("state"));
   Permit p=adapter.select(OWNER,chosen.meeting,true,allowed(s),verified);TrustedAuthority auth=adapter.authority(p);Selection exact=adapter.selection(p);Source source=adapter.source(p,exact);LegacyTranscriptSidecarSpike side=adapter.sidecar(p);
   if(readOnly){result=LegacyTranscriptWorkerSpike.reopen(exact,p,auth,source,side);msg=result==null?"LAB_SELECTED_NO_READY_VERSION":display(result,"LAB_SELECTED_REOPEN");return;}
   need(packVerified&&allowed(s)&&data.absent(),"fresh_selected_version_required");
   job=ADMISSION.begin(exact,p,auth,true);currentJob=job;
   LegacyAndroidAacDecoderSpike nativeDecoder=new LegacyAndroidAacDecoderSpike();LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.pinned(root(),OWNER);LegacyPinnedRuntimeSpike nativeRuntime=new LegacyPinnedRuntimeSpike(pack);
   // First actual long scenario attempt blocks at first native PCM callback
   // until explicit Cancel tap. Retry uses identical source and no barrier.
   final boolean barrier=chosen==Scenario.LONG&&firstLong.getAndSet(false);AtomicBoolean arrived=new AtomicBoolean();
   V7UnknownCleanupProof unknown=new V7UnknownCleanupProof();V7CancelBarrierProof cancelProof=new V7CancelBarrierProof();final JobToken runJob=job;
   Decoder decoder=new Decoder(){public boolean released(){return nativeDecoder.released();}public Decoded decode(FileInputStream fd,long bytes,Selection selected,Gate gate,Pcm out)throws Exception{Decoded observed=nativeDecoder.decode(fd,bytes,selected,gate,(offset,pcm)->{
    if(barrier&&arrived.compareAndSet(false,true)){cancelProof.entered();post(op,"LAB_SELECTED_NATIVE_CANCEL_READY");long end=System.nanoTime()+30_000_000_000L;
     while(!s.get()&&System.nanoTime()<end)Thread.sleep(25);
     boolean timely=System.nanoTime()<end;cancelProof.canceled(explicitCancel.get(),s.get(),timely);
     need(explicitCancel.get()&&s.get()&&timely,"cancel_barrier_timeout_or_not_explicit");
     ADMISSION.cancel(runJob);gate.check();throw new IOException("cancel_gate_not_acknowledged");}out.accept(offset,pcm);
   });if(chosen==Scenario.UNKNOWN)unknown.decoded(observed,chosen.parts[0].frames,nativeDecoder.released());return observed;}};
   AtomicBoolean injected=new AtomicBoolean();
   LegacyTranscriptWorkerSpike.Runtime runtime=nativeRuntime;
   if(chosen==Scenario.UNKNOWN||barrier)runtime=new LegacyTranscriptWorkerSpike.Runtime(){public boolean healthy(){return nativeRuntime.healthy();}public PackLease lease(Selection selection,Gate gate)throws Exception{
    PackLease real=nativeRuntime.lease(selection,gate);return new PackLease(){
     public Engine open(Selection ex,Gate g)throws Exception{
      Engine engine=real.open(ex,g);need(engine!=null,"unknown_fixture_engine_missing");if(chosen==Scenario.UNKNOWN)unknown.opened();else cancelProof.opened();
      return new Engine(){public void accept(float[] samples)throws Exception{engine.accept(samples);}public String finish()throws Exception{String transcript=engine.finish();if(chosen==Scenario.UNKNOWN)unknown.finished(transcript);return transcript;}public void close()throws Exception{engine.close();if(chosen==Scenario.UNKNOWN)unknown.engineClosed(engine.released());else cancelProof.engineClosed(engine.released());}public boolean released(){return engine.released();}};
     }
     public void close()throws Exception{real.close();if(chosen==Scenario.UNKNOWN)unknown.packClosed(real.released());else cancelProof.packClosed(real.released());}
     public boolean released(){return real.released()&&!(chosen==Scenario.UNKNOWN&&unknown.withhold());}
    };
   }};
   TrustedAuthority finalAuth=auth;
   if(chosen==Scenario.CHANGED)finalAuth=new TrustedAuthority(){
    public Snapshot current(Permit candidate)throws Exception{return auth.current(candidate);}
    public boolean currentLease(JobToken token)throws Exception{return auth.currentLease(token);}
    public <T>T withCurrent(Selection selected,Permit candidate,CurrentWork<T> work)throws Exception{return auth.withCurrent(selected,candidate,pinned->{
     need(nativeDecoder.released()&&ADMISSION.nativeReleased(currentJob),"mutation_before_release");File f=new File(data.input,chosen.parts[0].id+".m4a");try(RandomAccessFile io=new RandomAccessFile(f,"rw")){need(io.length()==chosen.parts[0].bytes,"fixture_size");int one=io.read();need(one>=0,"fixture_byte");io.seek(0);io.write(one^1);io.getFD().sync();}injected.set(true);return work.run(pinned);
    });}
   };
   try{workerEntered=true;result=LegacyTranscriptWorkerSpike.run(job,p,ADMISSION,finalAuth,source,decoder,runtime,side);msg=display(result,"LAB_SELECTED_RESULT");}
   catch(Exception rejected){
    if(chosen==Scenario.CHANGED&&injected.get()&&data.absent()&&nativeDecoder.released()&&!ADMISSION.processing()&&"commit_unknown_explicit_reopen_required".equals(rejected.getMessage())&&rejected.getCause()!=null&&"descriptor_digest".equals(rejected.getCause().getMessage()))msg="LAB_SELECTED_MUTATION_NO_READY";
    else if(chosen==Scenario.UNKNOWN&&unknown.report(rejected,nativeDecoder.released(),nativeRuntime.healthy(),data.absent(),ADMISSION.restartRequired())){terminalPoison=true;msg="LAB_SELECTED_UNVERIFIED_CLEANUP_NO_READY";}
    else if(barrier&&arrived.get()&&explicitCancel.get()&&s.get()&&cancelProof.report(rejected,nativeDecoder.released(),nativeRuntime.healthy(),data.absent(),!ADMISSION.processing()))msg="LAB_SELECTED_CANCELED_VERIFIED";
    else throw rejected;
   }
  }catch(Exception|LinkageError failed){if(!allowed(s)&&job==null)msg="LAB_SELECTED_CANCELED";}
  finally{if(job!=null&&!workerEntered){ADMISSION.cancel(job);try{ADMISSION.retireUnstarted(job);}catch(Exception unverified){msg="LAB_SELECTED_HELD";}}currentJob=null;if(adapter!=null)adapter.invalidate();if(ADMISSION.restartRequired()&&!terminalPoison)msg="LAB_SELECTED_RESTART_REQUIRED";if(result!=null&&!allowed(s)&&!readOnly)msg="LAB_SELECTED_COMMITTED_BEFORE_CANCEL_REOPEN_EXPLICITLY";finish(op,s,msg,false);}
 },"v7-synthetic-store").start();}
 private final AtomicBoolean firstLong=new AtomicBoolean(true);
 private static final class SealHolder{final VerifiedAudioCompletionSpike.Seal seal;SealHolder(VerifiedAudioCompletionSpike.Seal s){seal=s;}}
}
