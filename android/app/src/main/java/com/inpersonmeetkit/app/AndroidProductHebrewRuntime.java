package com.inpersonmeetkit.app;

import java.io.IOException;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;

/** Reuses the fixed Sherpa bridge and verified installed pack, never downloads
 * or opens arbitrary model paths. Host owns the setup lease; no app caller. */
final class AndroidProductHebrewRuntime implements LegacyTranscriptWorkerSpike.Runtime {
    private final LocalHebrewModelPack.Pack.VerifiedLease files;
    private final SealedAacPcm.Cancellation stop;
    private boolean leased,healthy=true;
    AndroidProductHebrewRuntime(LocalHebrewModelPack.Pack.VerifiedLease files,SealedAacPcm.Cancellation stop){
        if(files==null||stop==null)throw new IllegalArgumentException("verified_pack_lease_required");this.files=files;this.stop=stop;
    }
    @Override public boolean healthy(){return healthy;}
    @Override public PackLease lease(Selection exact,Gate gate)throws Exception{
        need(!leased&&healthy&&exact.verifiedClosedAudioSet,"native_runtime_unavailable");gate.check();leased=true;
        return new PackLease(){
            boolean closed,engineActive;
            @Override public Engine open(Selection selected,Gate current)throws Exception{
                need(!closed&&!engineActive&&healthy&&selected==exact,"native_scope");current.check();
                engineActive=true;final LocalTranscriptLab.Engine inner;
                try{inner=AndroidPinnedHebrewAsr.openInstalled(files,stop,current::check);}
                catch(Exception|Error e){healthy=false;throw e;}
                return new Engine(){
                    long offset;boolean ended;
                    public void accept(float[] samples)throws Exception{current.check();inner.accept(offset,samples);offset+=samples.length;}
                    public String finish()throws Exception{current.check();return inner.finish().text;}
                    public void close()throws Exception{if(ended)return;try{inner.close();ended=true;engineActive=false;}catch(Exception|Error e){healthy=false;throw e;}}
                    public boolean released(){return ended;}
                };
            }
            @Override public void close()throws Exception{need(!engineActive&&healthy,"native_release_unknown");closed=true;}
            @Override public boolean released(){return closed;}
        };
    }
}
