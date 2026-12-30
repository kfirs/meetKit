package com.meetmekit.syntheticcamera;

import android.app.Activity;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.util.Base64;
import android.util.AtomicFile;
import android.widget.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/** Synthetic test responder. Never invokes a camera or reads external media.
 * Normal user-like buttons return an Android activity result to the exact product caller.
 * A held output FD deliberately appends fixed public fixture bytes later. */
public final class SyntheticCameraActivity extends Activity {
    static final String PRODUCT="com.inpersonmeetkit.app", AUTHORITY=PRODUCT+".photos";
    static final byte[] LATE="MEETMEKIT_SYNTHETIC_LATE_FD".getBytes(StandardCharsets.US_ASCII);
    private static final String FIXTURE_B64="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";
    static final byte[] JPEG=Base64.decode(FIXTURE_B64,Base64.DEFAULT);
    private Uri output;private String photo;private boolean chosen;private volatile boolean stopped;
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        Intent i=getIntent();
        try{
            if(!PRODUCT.equals(getCallingPackage())||!MediaStore.ACTION_IMAGE_CAPTURE.equals(i.getAction()))throw new IOException();
            output=i.getParcelableExtra(MediaStore.EXTRA_OUTPUT,Uri.class);
            if(output==null||!"content".equals(output.getScheme())||!AUTHORITY.equals(output.getAuthority())||
                    output.getQuery()!=null||output.getFragment()!=null||output.getPathSegments().size()!=2)throw new IOException();
            String mid=output.getPathSegments().get(0);photo=output.getPathSegments().get(1);
            if(!UUID.fromString(mid).toString().equals(mid)||!UUID.fromString(photo).toString().equals(photo)||!Uri.parse("content://"+AUTHORITY+"/"+mid+"/"+photo).equals(output))throw new IOException();
            ClipData clip=i.getClipData();int both=Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
            if(clip==null||clip.getItemCount()!=1||!output.equals(clip.getItemAt(0).getUri())||(i.getFlags()&both)!=both)throw new IOException();
        }catch(Exception invalid){setResult(RESULT_CANCELED);finish();return;}
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(dp(24),dp(24),dp(24),dp(24));setContentView(root);
        TextView label=new TextView(this);label.setText("Synthetic camera fixture only — no hardware camera");label.setTextSize(18);root.addView(label);
        Button save=new Button(this);save.setAllCaps(false);save.setText("Save synthetic photo");save.setMinimumHeight(dp(56));root.addView(save);save.setOnClickListener(v->complete(true));
        Button cancel=new Button(this);cancel.setAllCaps(false);cancel.setText("Cancel synthetic photo with late writer");cancel.setMinimumHeight(dp(56));root.addView(cancel);cancel.setOnClickListener(v->complete(false));
    }
    @Override protected void onStop(){super.onStop();stopped=true;}
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private void complete(boolean accepted){
        if(chosen)return;chosen=true;stopped=false;
        final FixtureLiveness.Token live=FixtureLiveness.begin(accepted);
        if(live==null){setResult(RESULT_CANCELED);finish();return;}
        final Uri exact=output;final String id=photo;final Context c=getApplicationContext();
        ParcelFileDescriptor.AutoCloseOutputStream stream=null;
        try{
            ParcelFileDescriptor fd=getContentResolver().openFileDescriptor(exact,"rw");
            if(fd==null)throw new IOException();
            stream=new ParcelFileDescriptor.AutoCloseOutputStream(fd);
            if(accepted){stream.write(JPEG);stream.flush();stream.getFD().sync();}
        }catch(Exception failure){
            if(stream!=null)try{stream.close();}catch(IOException ignored){}
            setResult(RESULT_CANCELED);finish();return;
        }
        final ParcelFileDescriptor.AutoCloseOutputStream retained=stream;
        // The delayed task uses ONLY the already granted synthetic output FD.
        // No listener, no background service, no camera, no network.
        new Handler(Looper.getMainLooper()).postDelayed(()->{
            if(!FixtureLiveness.afterStop(live,stopped)){
                try{retained.close();}catch(IOException ignored){}return;
            }
            String append="FAILED",closed="FAILED",reopen="UNKNOWN";
            try{retained.write(LATE);retained.flush();retained.getFD().sync();append="OK";}catch(Exception ignored){}
            try{retained.close();closed="OK";}catch(IOException ignored){}
            // Same exact synthetic URI; read-only open attempt, no data read.
            // A null handle or unexpected exception is NOT evidence of denial.
            try(ParcelFileDescriptor probe=c.getContentResolver().openFileDescriptor(exact,"r")){
                if(probe!=null)reopen="OPEN";
            }catch(FileNotFoundException|SecurityException expected){
                if(!"OPEN".equals(reopen))reopen="DENIED";
            }catch(Exception ignored){}
            String status=(accepted?"SAVE":"CANCEL")+"_APPEND_"+append+"_CLOSE_"+closed+"_REOPEN_"+reopen;
            byte[] bounded=status.getBytes(StandardCharsets.US_ASCII);
            if(bounded.length>64)return;
            File target=new File(c.getFilesDir(),"receipt-"+id);
            if(target.exists()||!FixtureLiveness.evidence(live))return;
            AtomicFile receipt=new AtomicFile(target);
            FileOutputStream published=null;
            try{published=receipt.startWrite();published.write(bounded);receipt.finishWrite(published);FixtureLiveness.complete(live);}
            catch(Exception ignored){if(published!=null)receipt.failWrite(published);}
        },accepted?20000:35000);
        setResult(accepted?RESULT_OK:RESULT_CANCELED);
        finish();
    }
}
