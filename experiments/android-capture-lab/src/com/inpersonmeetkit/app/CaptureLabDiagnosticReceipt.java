package com.inpersonmeetkit.app;

import android.content.Context;
import android.util.AtomicFile;
import java.io.*;
import java.util.Arrays;

/** Single bounded app-private last-stopped diagnostic, independent of owner.
 * No raw bytes, IDs, paths, timestamps, user text or arbitrary exceptions. */
final class CaptureLabDiagnosticReceipt {
    private static final Object LOCK=new Object();
    private static File file(Context c){return new File(c.getFilesDir(),"capture-lab-last-diagnostic-v1.txt");}
    private static byte[] readBounded(File dest)throws Exception{
        if(dest.length()>4096||new File(dest.getPath()+".bak").length()>4096||new File(dest.getPath()+".new").length()>4096)throw new IOException("receipt_bound");
        byte[] b=new AtomicFile(dest).readFully();if(b.length>4096)throw new IOException("receipt_bound");return b;
    }
    static boolean save(Context c,CaptureLabSession.Run run,CaptureLabDiagnostics.Outcome outcome,CaptureLabDiagnostics.Durable durable){
        synchronized(LOCK){
            if(CaptureLabSession.current!=run)return false;
            try{
                byte[] data=run.diagnostics.receipt(outcome,durable);
                // Validate even our own serialization before writing.
                CaptureLabDiagnostics.renderReceipt(data);
                File path=file(c);AtomicFile atomic=new AtomicFile(path);FileOutputStream out=atomic.startWrite();
                try{out.write(data);atomic.finishWrite(out);}catch(Exception e){atomic.failWrite(out);throw e;}
                return Arrays.equals(data,readBounded(path));
            }catch(Exception ignored){return false;}
        }
    }
    static String read(Context c){
        synchronized(LOCK){
            try{
                File path=file(c);
                if(!path.exists()&&!new File(path.getPath()+".bak").exists()&&!new File(path.getPath()+".new").exists())return "No stopped diagnostic saved yet.";
                return CaptureLabDiagnostics.renderReceipt(readBounded(path));
            }catch(Exception ignored){return "Last stopped diagnostic unavailable or invalid; no capture data changed.";}
        }
    }
}
