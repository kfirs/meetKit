package com.inpersonmeetkit.app;

import android.content.Context;
import android.os.Looper;

/** Existing real capture exclusion, no new microphone admission path. */
final class AndroidProductHebrewCaptureLease implements ProductHebrewExecution.CaptureLease {
    private final Context app;private final LocalAudioProcessingGate.Lease lease;
    AndroidProductHebrewCaptureLease(Context c)throws Exception{
        if(Looper.myLooper()==Looper.getMainLooper())throw new IllegalStateException("dedicated_worker_required");
        app=c.getApplicationContext();lease=LocalAudioProcessingGate.begin(app,true);
    }
    public boolean fast(){return LocalAudioProcessingGate.currentFast(lease);}
    public boolean current()throws Exception{return LocalAudioProcessingGate.current(app,lease);}
    public void cancel(){LocalAudioProcessingGate.cancel(lease);}
    public void claim()throws Exception{LocalAudioProcessingGate.claimPublication(app,lease);}
    public void release(boolean verified)throws Exception{LocalAudioProcessingGate.release(lease,verified);}
}
