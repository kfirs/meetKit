package com.inpersonmeetkit.app;

import android.app.Activity;
import android.content.*;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import java.io.*;
import java.util.Objects;
import java.util.HashMap;
import java.util.Map;
import org.json.JSONObject;
import java.util.concurrent.Executor;

/**
 * Local-only companion binding. Creating it does not activate camera or mic.
 * The UI must supply its existing canonical worker and an explicit foreground
 * launcher; Activity results are routed by exact, non-reused request code.
 */
final class AndroidCanonicalCompanion implements CanonicalCaptureLifecycle.Camera {
    interface Launcher {
        /** On main thread. Return false only if no launch occurred. Recheck owner and foreground first. */
        boolean launch(Intent intent,int requestCode,String meeting)throws Exception;
    }
    interface Completion {void finished(String meeting,boolean saved,boolean recoveryRequired);}
    private static final int FLAGS=Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
    private final Context context;private final NativeTimeline.Clock clock;private final Executor worker;
    private final Handler main=new Handler(Looper.getMainLooper());private volatile Launcher launcher;private volatile Completion completion;
    private CanonicalCaptureLifecycle lifecycle;private Pending pending;
    private final Map<String,CanonicalPhotoStaging.RetentionTicket> neverExposed=new HashMap<>();
    private static final class Pending{
        final CanonicalCaptureLifecycle.Photo ticket;final CanonicalPhotoStaging.RetentionTicket retention;final File stage;final Uri uri;final int code;boolean resultAccepted;
        Pending(CanonicalCaptureLifecycle.Photo ticket,CanonicalPhotoStaging.RetentionTicket retention,Uri uri,int code){this.ticket=ticket;this.retention=retention;this.stage=retention.file;this.uri=uri;this.code=code;}
    }
    AndroidCanonicalCompanion(Context context,NativeTimeline.Clock clock,Executor worker){this.context=context.getApplicationContext();this.clock=Objects.requireNonNull(clock);this.worker=Objects.requireNonNull(worker);}
    synchronized void bind(CanonicalCaptureLifecycle lifecycle){if(this.lifecycle!=null&&this.lifecycle!=lifecycle)throw new IllegalStateException("companion_already_bound");this.lifecycle=Objects.requireNonNull(lifecycle);}
    void setUi(Launcher launcher,Completion completion){this.launcher=launcher;this.completion=completion;}
    /** Worker-only; local owner action. No capture hardware or upload is initiated. */
    void note(String meeting,String text,boolean ownerForeground,boolean userRequested)throws Exception{
        if(!ownerForeground||!userRequested||text==null||text.trim().isEmpty()||text.length()>4000)throw new IOException("invalid_owner_note");
        lifecycle.note(meeting,text);
    }
    void highlight(String meeting,String label,boolean ownerForeground,boolean userRequested)throws Exception{
        if(!ownerForeground||!userRequested||label==null||label.trim().isEmpty()||label.length()>240)throw new IOException("invalid_owner_highlight");
        lifecycle.bookmark(meeting,label);
    }
    private synchronized int nextCode()throws IOException{
        SharedPreferences p=context.getSharedPreferences("canonical-camera-request-v1",Context.MODE_PRIVATE);
        int n=p.getInt("next",0x6000);if(n<0x6000||n>0x7ffe||!p.edit().putInt("next",n+1).commit())throw new IOException("camera_request_codes_unavailable");return n;
    }
    @Override public void preflight(String meeting)throws Exception{
        CanonicalPhotoStaging.admit(lifecycle.companionMediaRoot(),File::getUsableSpace);
    }
    private static String key(String meeting,String photo){return meeting+":"+photo;}
    private synchronized boolean proof(String meeting,String photo){
        CanonicalPhotoStaging.RetentionTicket p=neverExposed.get(key(meeting,photo));return p!=null&&p.cleanupAvailable();
    }
    /** Worker only, explicit owner-selected meeting. Results contain IDs and bounded metadata, never paths. */
    JSONObject reviewStages(String meeting,int beforeSequence,boolean ownerForeground,boolean ownerSelected)throws Exception{
        if(!ownerForeground||!ownerSelected)throw new IOException("camera_review_requires_owner");
        return CanonicalStageReview.page(lifecycle.companionMediaRoot(),meeting,lifecycle.companionView(meeting),beforeSequence,this::proof);
    }
    JSONObject reviewStage(String meeting,String photo,boolean ownerForeground,boolean ownerSelected)throws Exception{
        if(!ownerForeground||!ownerSelected)throw new IOException("camera_review_requires_owner");
        return CanonicalStageReview.selected(lifecycle.companionMediaRoot(),meeting,photo,lifecycle.companionView(meeting),this::proof);
    }
    synchronized void cleanupStage(String meeting,String photo,boolean ownerForeground,boolean ownerSelected,boolean ownerConfirmed)throws Exception{
        if(!ownerConfirmed||!reviewStage(meeting,photo,ownerForeground,ownerSelected).getBoolean("cleanup_available"))throw new IOException("camera_cleanup_unavailable");
        CanonicalPhotoStaging.RetentionTicket p=neverExposed.get(key(meeting,photo));
        if(p==null||!p.file.equals(CanonicalPhotoStaging.stage(lifecycle.companionMediaRoot(),meeting,photo)))throw new IOException("camera_cleanup_unavailable");
        p.cleanup(true);neverExposed.remove(key(meeting,photo));
    }
    @Override public synchronized void request(CanonicalCaptureLifecycle.Photo ticket)throws Exception{
        if(lifecycle==null||pending!=null)throw new IOException("camera_unavailable");
        preflight(ticket.meeting);int code=nextCode();CanonicalPhotoStaging.RetentionTicket stage=CanonicalPhotoStaging.allocateTicket(ticket.file,ticket.photo);
        Uri uri=new Uri.Builder().scheme("content").authority(context.getPackageName()+".canonical-photos").appendPath(ticket.meeting).appendPath(ticket.photo).build();
        Pending p=new Pending(ticket,stage,uri,code);pending=p;
        if(!main.post(()->launch(p))){pending=null;throw new IOException("camera_dispatch_unavailable");}
    }
    private void launch(Pending p){
        synchronized(this){if(pending!=p||p.resultAccepted)return;}
        Launcher l=launcher;if(l==null){complete(p,false,true);return;}
        try{
            p.retention.beforeProvider(); // irreversible before any URI grant
            CanonicalPhotoProvider.register(p.uri,p.stage);
            Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT,p.uri);
            i.setClipData(ClipData.newRawUri("Meeting photo",p.uri));i.addFlags(FLAGS);
            if(!l.launch(i,p.code,p.ticket.meeting))complete(p,false,true);
        }catch(Exception e){complete(p,false,false);} // launch state uncertain
    }
    /** Main-thread Activity result; duplicate/stale codes never touch the next ticket. */
    boolean onActivityResult(int requestCode,int resultCode){
        Pending p;synchronized(this){p=pending;if(p==null||p.code!=requestCode||p.resultAccepted)return false;}
        complete(p,resultCode==Activity.RESULT_OK,resultCode==Activity.RESULT_CANCELED);return true;
    }
    /** Explicit recovery after camera result is lost. Caller must first confirm the microphone is paused. */
    boolean resolveMissingResult(String meeting,boolean ownerForeground,boolean confirmed){
        Pending p;synchronized(this){p=pending;if(p==null||p.resultAccepted||!p.ticket.meeting.equals(meeting)||!ownerForeground||!confirmed||lifecycle.microphoneActive())return false;}
        complete(p,false,false);return true;
    }
    private void complete(Pending p,boolean saved,boolean knownCancel){
        synchronized(this){if(pending!=p||p.resultAccepted)return;p.resultAccepted=true;}
        long callback=clock.elapsedMs();
        // Revocation cannot forcibly close an already-open external FD; keep it
        // away from the canonical file and copy bounded bytes only on callback.
        CanonicalPhotoProvider.clear(p.uri);boolean revoked=true;
        try{context.revokeUriPermission(p.uri,FLAGS);}catch(Exception e){revoked=false;}
        final boolean safeCallback=revoked;
        try{worker.execute(()->finalizePhoto(p,saved&&safeCallback,knownCancel&&safeCallback,callback));}
        catch(RuntimeException e){notifyUi(p,false,true);} // no worker available: durable pending event requires recovery
    }
    private void finalizePhoto(Pending p,boolean saved,boolean knownCancel,long callback){
        boolean committed=false,recovery=false;
        try{
            if(saved){
                try{CanonicalPhotoStaging.copyExact(p.stage,p.ticket.file);}
                catch(Exception failure){
                    // Leave both files untouched; canonical interruption retains
                    // the partial object and blocks seal until explicit recovery.
                    lifecycle.photoResult(p.ticket,false,false,callback);throw failure;
                }
                lifecycle.photoResult(p.ticket,true,false,callback);committed=true;
                // Retain the external stage even after exact commit. URI revocation and
                // result callback do not prove the camera closed an already-open FD.
            }else{
                boolean empty=knownCancel&&p.stage.isFile()&&p.stage.length()==0&&p.ticket.file.length()==0&&CanonicalPhotoStaging.safe(p.stage);
                if(!empty&&p.stage.isFile()&&p.stage.length()>0&&p.ticket.file.length()==0){
                    try{CanonicalPhotoStaging.copyExact(p.stage,p.ticket.file);}catch(Exception ignored){/* preserve both */}
                }
                lifecycle.photoResult(p.ticket,false,empty,callback);
                if(empty){
                    p.retention.afterCanceled();
                    // Only never-registered in-process tickets can become eligible.
                    synchronized(this){if(p.retention.cleanupAvailable()&&neverExposed.size()<CanonicalPhotoStaging.MAX_STAGES)neverExposed.put(key(p.ticket.meeting,p.ticket.photo),p.retention);}
                }
                // A canceled empty stage can still receive bytes through an open
                // external FD. Retain it, even if the journal records cancellation.
                // No raw staging file is automatically unlinked by this adapter.
            }
        }catch(Exception failure){recovery=true;}
        finally{
            // This receipt is an observation only: open external handles can
            // still modify staging. Never delete or modify the stage here.
            try{CanonicalPhotoStaging.retainAfterCallback(p.stage);}catch(IOException missing){recovery=true;}
            synchronized(this){if(pending==p)pending=null;}notifyUi(p,committed,recovery);
        }
    }
    private void notifyUi(Pending p,boolean saved,boolean recovery){Completion c=completion;if(c!=null)main.post(()->c.finished(p.ticket.meeting,saved,recovery));}
    /** JPEG format/size validation suitable for the canonical lifecycle's photo port. */
    static CanonicalCaptureLifecycle.Validation validateJpeg(File f)throws Exception{
        if(!CanonicalPhotoStaging.safe(f)||!f.isFile()||f.length()<4||f.length()>CanonicalPhotoStaging.MAX_BYTES)throw new IOException("invalid_photo");
        try(RandomAccessFile in=new RandomAccessFile(f,"r")){
            if(in.readUnsignedShort()!=0xffd8)throw new IOException("invalid_jpeg");in.seek(in.length()-2);if(in.readUnsignedShort()!=0xffd9)throw new IOException("invalid_jpeg_end");
        }
        BitmapFactory.Options bounds=new BitmapFactory.Options();bounds.inJustDecodeBounds=true;BitmapFactory.decodeFile(f.getPath(),bounds);
        if(!"image/jpeg".equals(bounds.outMimeType)||bounds.outWidth<=0||bounds.outHeight<=0||(long)bounds.outWidth*bounds.outHeight>20_000_000L)throw new IOException("invalid_photo_dimensions");
        Bitmap bitmap=BitmapFactory.decodeFile(f.getPath());if(bitmap==null)throw new IOException("photo_decode_failed");bitmap.recycle();
        return new CanonicalCaptureLifecycle.Validation("image/jpeg",0,true);
    }
}
