package com.inpersonmeetkit.app;

import android.content.Context;

/** Existing descriptor and private manifest gates; never installs or activates
 * the test identity. Called off the UI only. */
final class AndroidProductLocalCaptureSource implements ProductLocalCaptureProof.Source {
    private final Context context;
    AndroidProductLocalCaptureSource(Context c){context=c.getApplicationContext();}
    @Override public boolean current(ProductLocalAudioWitness w,boolean hashBytes)throws Exception{
        String mid=w.original.meeting;w.verifyManifest(LegacyAudioProvenance.rawForProduct(context,mid));
        if(!LegacyAudioSealPlatform.current(context,mid,w.ordered,hashBytes))return false;
        w.verifyManifest(LegacyAudioProvenance.rawForProduct(context,mid));return true;
    }
}
