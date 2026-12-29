package com.inpersonmeetkit.app;

import android.app.Activity;
import android.os.Bundle;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.*;
import java.security.MessageDigest;
import java.util.Arrays;

/** Isolated fixture-only decoder probe; no recording, permissions or network. */
public final class CodecProbeActivity extends Activity {
    private static final String FIXTURE_HASH="43a585b6d5adc0aadb5f75a8f7315f3eca82528dc38d47eba901dd3cbd3e1e77";
    private volatile String phase="FIXTURE",result="CODEC_RUNNING";
    private volatile CaptureLabDiagnostics diag=new CaptureLabDiagnostics();
    private TextView status,details;
    private final android.os.Handler ui=new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable refresh=new Runnable(){public void run(){
        status.setText(result);details.setText("Probe phase: "+phase+"\n"+diag.display());
        if("CODEC_RUNNING".equals(result))ui.postDelayed(this,250);
    }};
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);layout.setPadding(16,16,16,16);
        status=new TextView(this);status.setTextSize(24);details=new TextView(this);layout.addView(status);layout.addView(details);setContentView(layout);
        ui.post(refresh);new Thread(this::probe,"synthetic-aac-file-validation").start();
    }
    @Override protected void onDestroy(){ui.removeCallbacks(refresh);super.onDestroy();}
    private static void need(boolean value)throws IOException{if(!value)throw new IOException("synthetic_probe_hold");}
    private static String sha(byte[] data)throws Exception{
        StringBuilder b=new StringBuilder();for(byte x:MessageDigest.getInstance("SHA-256").digest(data))b.append(String.format(java.util.Locale.ROOT,"%02x",x&255));return b.toString();
    }
    private byte[] fixture()throws Exception{
        try(InputStream in=getAssets().open("synthetic-silence.m4a");ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] buf=new byte[4096];int n;while((n=in.read(buf))!=-1){out.write(buf,0,n);need(out.size()<=65536);}
            byte[] b=out.toByteArray();need(FIXTURE_HASH.equals(sha(b)));return b;
        }
    }
    private CanonicalCaptureLifecycle.Validation check(byte[] bytes)throws Exception{
        File f=File.createTempFile("synthetic-aac-", ".m4a", getCacheDir());
        try{
            try(FileOutputStream out=new FileOutputStream(f)){out.write(bytes);}
            // No alternate decode implementation: exact test recorder validator.
            return new CaptureLabValidator(diag).validate(f,"audio");
        }finally{if(!f.delete())throw new IOException("synthetic_probe_cleanup");}
    }
    private void reject(byte[] data)throws Exception{
        diag=new CaptureLabDiagnostics();
        try{check(data);}catch(Exception expected){
            // Only validated failure counts; cleanup or arbitrary harness
            // failures may not turn the negative test into a pass.
            String phase=diag.brief();need(!"synthetic_probe_cleanup".equals(expected.getMessage())&&phase.startsWith("First hold: AAC_"));return;
        }
        throw new IOException("synthetic_probe_accepted_invalid");
    }
    private void probe(){
        try{
            byte[] b=fixture();
            phase="VALID_FIXTURE";
            CanonicalCaptureLifecycle.Validation r=check(b);
            need(r.verified&&"audio/mp4".equals(r.mime)&&r.durationMs>=11800&&r.durationMs<=12200);
            phase="MALFORMED";reject(new byte[32]);
            phase="TRUNCATED";reject(Arrays.copyOf(b,b.length/2));
            phase="COMPLETE";result="CODEC_PASS";
        }catch(Exception failure){result="CODEC_HOLD";}
        finally{ui.post(refresh);}
    }
}
