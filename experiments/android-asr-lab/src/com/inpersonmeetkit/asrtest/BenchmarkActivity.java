package com.inpersonmeetkit.asrtest;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.*;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import com.k2fsa.sherpa.onnx.FeatureConfig;
import com.k2fsa.sherpa.onnx.OnlineModelConfig;
import com.k2fsa.sherpa.onnx.OnlineRecognizer;
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig;
import com.k2fsa.sherpa.onnx.OnlineStream;
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig;

/** Isolated synthetic-only benchmark; no permissions, network, microphone, recorder or agent. */
public final class BenchmarkActivity extends Activity {
    private static final AtomicBoolean BUSY=new AtomicBoolean(false);
    private final AtomicBoolean cancel=new AtomicBoolean(false);
    private static final int RATE=16000,CHUNK=20480,TOTAL_SAMPLES=2700*RATE;
    private final Handler main=new Handler(Looper.getMainLooper());
    private Button quick,longRun,stop;private TextView progress,results;
    private volatile boolean leaving;
    private final Runnable busyPoll=new Runnable(){public void run(){if(!leaving&&!isDestroyed()){buttons();main.postDelayed(this,700);}}};
    private JSONObject metadata;

    @Override public void onCreate(Bundle b){super.onCreate(b);
        ScrollView scroll=new ScrollView(this);LinearLayout page=new LinearLayout(this);page.setOrientation(LinearLayout.VERTICAL);page.setPadding(dp(20),dp(18),dp(20),dp(28));page.setBackgroundColor(0xff161420);scroll.addView(page,new ScrollView.LayoutParams(-1,-2));setContentView(scroll);
        add(page,label("MEETKIT · OFFLINE ASR LAB",14,0xffefbcff,true),10);
        add(page,label("Can your phone transcribe Hebrew?",28,0xffffeee4,true),12);
        add(page,label("Experimental, separate app. Only three bundled synthetic Piper speech clips. No microphone, internet, real recording or account.",16,0xffc4b9ce,false),14);
        try{metadata=new JSONObject(new String(readAsset("benchmark.json",65536),StandardCharsets.UTF_8));}
        catch(Exception e){metadata=null;}
        add(page,label("Hebrew Zipformer2 · INT8 · 66M parameters\nModel assets: 72,316,960 bytes (69 MiB)\nsherpa-onnx 2.0.4 · CPU · four threads · arm64 only",15,0xfff8d7a3,true),12);
        quick=button("Start 3-clip benchmark",()->run(false));add(page,quick,8);
        longRun=button("Start 45-min synthetic load test",()->new android.app.AlertDialog.Builder(this).setTitle("Optional sustained test").setMessage("Runs 45 minutes of synthetic audio workload as a repeated mixed-language clip. Actual processing time is unknown. Keep the app visible; stops if you leave the screen or press Cancel. No microphone or real audio.").setNegativeButton("Back",null).setPositiveButton("Start test",(d,w)->run(true)).show());add(page,longRun,8);
        stop=button("Cancel benchmark",()->{cancel.set(true);progress.setText("Cancel requested; current native decode step must finish.");});add(page,stop,10);
        progress=label(metadata==null?"Unable to load fixture manifest.":"Ready · select a benchmark.",16,0xffb4e6bb,true);add(page,progress,12);
        results=label("Actual results will appear here. RTF = processing seconds ÷ audio seconds. Smaller is faster. Sampled PSS is not peak/battery usage. These are synthetic fixtures, not real-meeting qualification.",16,0xfff0e7f4,false);results.setTextIsSelectable(true);add(page,results,14);
        add(page,label("Attribution: thewh1teagle / ivrit.ai Zipformer model, CC BY 4.0; sherpa-onnx Apache 2.0; Piper Noa / ReNikud CC BY 4.0. Detailed notices bundled with this app.",12,0xffc4b9ce,false),0);
        add(page,button("Model and license notices",()->{try{new android.app.AlertDialog.Builder(this).setTitle("Notices").setMessage(new String(readAsset("NOTICES.txt",65536),StandardCharsets.UTF_8)).setPositiveButton("Close",null).show();}catch(Exception ignored){new android.app.AlertDialog.Builder(this).setMessage("Notices unavailable").setPositiveButton("Close",null).show();}}),8);buttons();
    }
    @Override protected void onResume(){super.onResume();leaving=false;buttons();main.removeCallbacks(busyPoll);main.post(busyPoll);}
    @Override protected void onStop(){leaving=true;main.removeCallbacks(busyPoll);cancel.set(true);getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);super.onStop();}
    @Override protected void onDestroy(){cancel.set(true);main.removeCallbacksAndMessages(null);super.onDestroy();}
    private int dp(int x){return Math.round(x*getResources().getDisplayMetrics().density);}
    private TextView label(String s,int size,int color,boolean bold){TextView t=new TextView(this);t.setText(s);t.setTextSize(size);t.setTextColor(color);t.setLineSpacing(dp(3),1f);if(bold)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);return t;}
    private void add(LinearLayout p,TextView v,int bottom){LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(bottom);p.addView(v,lp);}
    private Button button(String s,Runnable r){Button b=new Button(this);b.setText(s);b.setAllCaps(false);b.setMinimumHeight(dp(52));b.setOnClickListener(v->r.run());return b;}
    private void buttons(){boolean busy=BUSY.get();quick.setEnabled(!busy&&metadata!=null);longRun.setEnabled(!busy&&metadata!=null);stop.setEnabled(busy);}
    private void ui(Runnable r){if(!leaving&&!isDestroyed())main.post(()->{if(!leaving&&!isDestroyed())r.run();});}
    private void check()throws InterruptedException{
        if(cancel.get()||leaving)throw new InterruptedException("Cancelled");
        if(Build.VERSION.SDK_INT>=29&&((PowerManager)getSystemService(POWER_SERVICE)).getCurrentThermalStatus()>=PowerManager.THERMAL_STATUS_SEVERE)
            throw new InterruptedException("Stopped: severe device thermal status");
    }
    private void run(boolean sustained){
        if(metadata==null||!BUSY.compareAndSet(false,true))return;
        cancel.set(false);buttons();getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);results.setText("");
        progress.setText("Checking bundled model and clips…");
        new Thread(()->execute(sustained),"offline-asr-test").start();
    }
    private static String ms(double seconds){return String.format(Locale.ROOT,"%.3f s",seconds);}
    private static String ratio(double v){return String.format(Locale.ROOT,"%.3f",v);}
    private static double seconds(long nanos){return (SystemClock.elapsedRealtimeNanos()-nanos)/1e9;}
    private static String pss(){long kib=Debug.getPss();return kib>0?String.format(Locale.ROOT,"%.1f MiB sampled process PSS",kib/1024.0):"Process PSS unavailable";}
    private void append(String text){ui(()->results.append(text+"\n\n"));}
    private void execute(boolean sustained){
        OnlineRecognizer recognizer=null;String completion="Benchmark complete.";
        try{
            check();long verifyStart=SystemClock.elapsedRealtimeNanos();
            JSONObject models=metadata.getJSONObject("models");Iterator<String> names=models.keys();
            while(names.hasNext()){String name=names.next();JSONObject m=models.getJSONObject(name);verify("models/"+name,m.getString("sha256"),m.getLong("bytes"));check();}
            JSONArray fixtures=metadata.getJSONArray("fixtures");
            for(int i=0;i<fixtures.length();i++){JSONObject item=fixtures.getJSONObject(i);verify(item.getString("path"),item.getString("sha256"),-1);check();}
            append("Bundled SHA-256 checks passed · "+ms(seconds(verifyStart))+"\nRevision "+metadata.getString("model_revision"));
            ui(()->progress.setText("Loading local model…"));check();
            OnlineTransducerModelConfig trans=new OnlineTransducerModelConfig();
            trans.setEncoder("models/encoder.int8.onnx");trans.setDecoder("models/decoder.int8.onnx");trans.setJoiner("models/joiner.int8.onnx");
            OnlineModelConfig model=new OnlineModelConfig();model.setTransducer(trans);model.setTokens("models/tokens.txt");model.setModelType("zipformer2");model.setProvider("cpu");model.setNumThreads(4);
            OnlineRecognizerConfig config=new OnlineRecognizerConfig();config.setModelConfig(model);config.setFeatConfig(new FeatureConfig());config.setDecodingMethod("greedy_search");
            long init=SystemClock.elapsedRealtimeNanos();recognizer=new OnlineRecognizer(getAssets(),config);append("Model initialization · "+ms(seconds(init))+" · "+pss());check();
            if(!sustained){
                for(int i=0;i<fixtures.length();i++){JSONObject item=fixtures.getJSONObject(i);String name=item.getString("name");ui(()->progress.setText("Processing "+name+" sample…"));
                    float[] audio=pcm(item.getString("path"));long start=SystemClock.elapsedRealtimeNanos();String transcript=decode(recognizer,audio,audio.length);
                    double elapsed=seconds(start),duration=audio.length/(double)RATE;
                    append(name.toUpperCase(Locale.ROOT)+" · "+ms(duration)+" audio\nExpected: "+item.getString("reference")+"\nActual: "+transcript+"\nElapsed "+ms(elapsed)+" · RTF "+ratio(elapsed/duration)+" · "+pss());check();
                }
            }else{
                JSONObject item=fixtures.getJSONObject(2);float[] audio=pcm(item.getString("path"));
                int done=0,loops=0;long start=SystemClock.elapsedRealtimeNanos();String last="";
                while(done<TOTAL_SAMPLES){check();int n=Math.min(audio.length,TOTAL_SAMPLES-done);last=decode(recognizer,audio,n);done+=n;loops++;double elapsed=seconds(start),duration=done/(double)RATE;
                    final String msg=String.format(Locale.ROOT,"Synthetic audio %.1f / 45 min · RTF %.3f · %d loops",duration/60,elapsed/duration,loops);
                    ui(()->progress.setText(msg));if(loops%10==0)append(msg+" · "+pss());
                }
                append("45 minutes synthetic audio processed · "+loops+" independent stream loops\nElapsed "+ms(seconds(start))+" · RTF "+ratio(seconds(start)/2700)+"\nLast loop (may be partial): "+last+"\n"+pss()+"\nNo continuous 45-minute recording or natural speech qualification.");
            }
        }catch(InterruptedException e){completion=e.getMessage()+". Any incomplete result is not qualified.";}
        catch(Throwable t){completion="Stopped: local runtime error ("+t.getClass().getSimpleName()+"). No result claimed."; }
        finally{if(recognizer!=null)try{recognizer.release();}catch(Throwable ignored){}BUSY.set(false);String done=completion;ui(()->{getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);progress.setText(done);buttons();});}
    }
    private String decode(OnlineRecognizer r,float[] audio,int limit)throws Exception{
        OnlineStream stream=r.createStream("");
        try{
            for(int off=0;off<limit;off+=CHUNK){check();stream.acceptWaveform(Arrays.copyOfRange(audio,off,Math.min(limit,off+CHUNK)),RATE);while(r.isReady(stream)){check();r.decode(stream);}}
            stream.acceptWaveform(new float[24000],RATE);stream.inputFinished();while(r.isReady(stream)){check();r.decode(stream);}
            check();return r.getResult(stream).getText();
        }finally{stream.release();}
    }
    private byte[] readAsset(String path,int max)throws IOException{try(InputStream in=getAssets().open(path);ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){if(out.size()+n>max)throw new IOException("Asset too large");out.write(buf,0,n);}return out.toByteArray();}}
    private void verify(String path,String expected,long size)throws Exception{
        MessageDigest digest=MessageDigest.getInstance("SHA-256");long total=0;
        try(InputStream in=getAssets().open(path)){byte[] buf=new byte[65536];int n;while((n=in.read(buf))!=-1){check();digest.update(buf,0,n);total+=n;}}
        StringBuilder hex=new StringBuilder();for(byte b:digest.digest())hex.append(String.format(Locale.ROOT,"%02x",b&255));
        if(!hex.toString().equals(expected)||(size>=0&&total!=size))throw new IOException("Asset integrity check failed");
    }
    private static int u16(byte[] x,int p){return (x[p]&255)|((x[p+1]&255)<<8);}
    private static long u32(byte[] x,int p){return ((long)u16(x,p))|((long)u16(x,p+2)<<16);}
    private static String tag(byte[] x,int p){return new String(x,p,4,StandardCharsets.US_ASCII);}
    private float[] pcm(String path)throws Exception{
        byte[] x=readAsset(path,2*1024*1024);if(x.length<44||!tag(x,0).equals("RIFF")||!tag(x,8).equals("WAVE"))throw new IOException("WAV header");
        boolean format=false;for(int p=12;p+8<=x.length;){String name=tag(x,p);long n=u32(x,p+4);int base=p+8;if(n>x.length-base)throw new IOException("WAV length");
            if(name.equals("fmt ")){if(n<16||u16(x,base)!=1||u16(x,base+2)!=1||u32(x,base+4)!=RATE||u16(x,base+14)!=16)throw new IOException("WAV format");format=true;}
            if(name.equals("data")){if(!format||n==0||n%2!=0)throw new IOException("WAV data");float[] values=new float[(int)(n/2)];for(int i=0;i<values.length;i++)values[i]=(short)u16(x,base+i*2)/32768f;return values;}
            p=base+(int)n+(int)(n&1);
        }throw new IOException("Missing WAV data");
    }
}
