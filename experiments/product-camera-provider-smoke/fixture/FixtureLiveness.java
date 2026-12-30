package com.meetmekit.syntheticcamera;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Same-package TEST-ONLY runner. Does not open media, obtain UI automation,
 * adopt shell identity, or start any component. Keeps only a bounded test alive. */
public final class FixtureLiveness extends Instrumentation {
    private static final String PACKAGE="com.meetmekit.syntheticcamera";
    private static final Object LOCK=new Object();
    static final class Generation {
        final Context context; final CountDownLatch finished=new CountDownLatch(1);
        boolean active=true; int completed=0; Token outstanding;
        final long expires=SystemClock.elapsedRealtime()+450000;
        Generation(Context c){context=c;}
    }
    static final class Token {
        final Generation generation; final boolean save; final long due; boolean callbackAdmitted,evidenced;
        Token(Generation g,boolean s){generation=g;save=s;due=SystemClock.elapsedRealtime()+(s?20000:35000);}
    }
    private static Generation current;
    @Override public void onCreate(Bundle args){super.onCreate(args);start();}
    @Override public void onStart(){
        Generation g=null;boolean completed=false;
        try{
            super.onStart(); Context c=getTargetContext();
            if(!PACKAGE.equals(c.getPackageName())||!PACKAGE.equals(getContext().getPackageName()))return;
            synchronized(LOCK){if(current!=null)return;g=new Generation(c.getApplicationContext());current=g;}
            if(!publish(g.context,"liveness-state","READY"))return;
            completed=g.finished.await(450,TimeUnit.SECONDS);
            synchronized(LOCK){completed=completed&&current==g&&g.completed==2&&g.outstanding==null;}
        }catch(InterruptedException e){Thread.currentThread().interrupt();}
        finally{
            try{
                if(g!=null){synchronized(LOCK){g.active=false;if(current==g)current=null;}
                    completed=publish(g.context,"liveness-state",completed?"COMPLETE":"TIMED_OUT")&&completed;}
            }finally{finish(completed?Activity.RESULT_OK:Activity.RESULT_CANCELED,new Bundle());}
        }
    }
    static Token begin(boolean save){synchronized(LOCK){
        Generation g=current;
        if(g==null||!g.active||g.outstanding!=null||g.completed!=(save?0:1)||SystemClock.elapsedRealtime()>=g.expires-40000)return null;
        if(!publish(g.context,"liveness-state","ACTIVE"))return null;
        Token t=new Token(g,save);g.outstanding=t;return t;
    }}
    static boolean afterStop(Token t,boolean stopped){synchronized(LOCK){
        if(!stopped||t==null||current!=t.generation||!current.active||current.outstanding!=t||t.callbackAdmitted||SystemClock.elapsedRealtime()<t.due||SystemClock.elapsedRealtime()>=current.expires)return false;
        t.callbackAdmitted=true;return true;
    }}
    static boolean evidence(Token t){synchronized(LOCK){
        if(t==null||current!=t.generation||!current.active||current.outstanding!=t||!t.callbackAdmitted||t.evidenced||SystemClock.elapsedRealtime()>=current.expires)return false;
        t.evidenced=publish(current.context,t.save?"liveness-save":"liveness-cancel","ACTIVE_AFTER_STOP");return t.evidenced;
    }}
    static void complete(Token t){synchronized(LOCK){
        if(t==null||current!=t.generation||!current.active||current.outstanding!=t||!t.evidenced)return;
        current.outstanding=null;if(++current.completed==2)current.finished.countDown();
    }}
    private static boolean publish(Context c,String name,String value){
        byte[] bytes=value.getBytes(StandardCharsets.US_ASCII);
        if(bytes.length>32||!name.matches("liveness-(state|save|cancel)"))return false;
        AtomicFile file=new AtomicFile(new File(c.getFilesDir(),name));FileOutputStream out=null;
        try{out=file.startWrite();out.write(bytes);file.finishWrite(out);return true;}
        catch(IOException|RuntimeException e){if(out!=null)file.failWrite(out);return false;}
    }
}
