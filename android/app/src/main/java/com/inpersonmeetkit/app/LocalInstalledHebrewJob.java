package com.inpersonmeetkit.app;

import org.json.JSONObject;
import java.io.IOException;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;

/** Private installed-pack handoff to the existing durable transcript job.
 * Production runtime remains unavailable: the capture application has no
 * pinned Sherpa AAR/JNI or qualified file-backed runtime. No activation flag
 * is exposed to callers. Host injection accepts only host test selections
 * and host fixture packs; no real capture or native result is fabricated. */
final class LocalInstalledHebrewJob {
    interface InstalledFactory {
        Engine open(LocalHebrewModelPack.Pack.VerifiedLease files,SealedAacPcm.Cancellation stop)throws Exception;
    }
    static JSONObject availability(String selected)throws Exception{
        if(selected!=null)OfflineProcessingOptions.validateLanguage(selected);
        return new JSONObject().put("language",selected==null?JSONObject.NULL:selected)
                .put("state","he".equals(selected)?"native_runtime_unavailable":"language_unqualified")
                .put("start_available",false).put("real_meeting_processing_available",false);
    }
    /** Integration boundary only, no store mutation on unavailable runtime. */
    static void requireInstalledRuntime()throws IOException{
        throw new IOException("pinned_private_runtime_unavailable");
    }
    private static Authority scopedAuthority(Selection selection,LocalTranscriptVersions.Store store,
            LocalTranscriptVersions.Store.SettingsOwner owner,Authority current){
        return candidate->candidate==selection&&owner!=null&&owner.currentOwner(selection.tenant)
                &&"he".equals(store.selectedLanguage(selection.tenant,owner))
                &&current!=null&&current.current(selection);
    }
    static JSONObject runHostFixture(Selection selection,LocalTranscriptVersions.Store store,java.io.File media,
            LocalHebrewModelPack.Pack pack,LocalTranscriptVersions.Store.SettingsOwner owner,
            Authority current,SealedAacPcm.Cancellation stop,boolean explicitOwnerRequest,
            InstalledFactory runtime,SegmentDecoder decoder,boolean explicitRetry)throws Exception{
        require(explicitOwnerRequest,"explicit_processing_request_required");
        require(selection!=null&&!selection.realLabFixture&&pack!=null&&pack.matches(selection.tenant,true),"host_fixture_required");
        require(store!=null&&runtime!=null&&decoder!=null&&stop!=null,"invalid_lab_request");
        require(owner!=null&&owner.currentOwner(selection.tenant),"model_owner_required");
        require("he".equals(store.selectedLanguage(selection.tenant,owner)),"language_unqualified");
        Authority scoped=scopedAuthority(selection,store,owner,current);
        authorize(selection,scoped,stop);
        return LocalTranscriptLab.process(selection,store,media,scoped,stop,jobStop->{
            authorize(selection,scoped,jobStop);
            LocalHebrewModelPack.Pack.VerifiedLease files=pack.lease(
                    tenant->selection.tenant.equals(tenant)&&scoped.current(selection),jobStop);
            Engine engine=null;boolean handedOff=false;Throwable failure=null;
            try{
                authorize(selection,scoped,jobStop);
                engine=runtime.open(files,jobStop);
                require(engine!=null,"asr_engine_unavailable");
                authorize(selection,scoped,jobStop);
                Engine leased=new LeasedEngine(engine,files,selection,scoped,jobStop);
                handedOff=true;
                return leased;
            }catch(LinkageError error){
                IOException unavailable=new IOException("pinned_private_runtime_unavailable");
                failure=unavailable;
                throw unavailable;
            }catch(Exception|Error error){
                failure=error;
                throw error;
            }finally{
                if(!handedOff){
                    // Even unexpected fatal factory exits must release the
                    // private model lease. Preserve the original failure;
                    // cleanup cannot make a failed attempt successful.
                    try{
                        if(engine!=null)engine.close();
                    }catch(Exception|Error cleanup){
                        if(failure!=null&&cleanup!=failure)failure.addSuppressed(cleanup);
                        else if(failure==null)throw cleanup;
                    }finally{
                        try{files.close();}
                        catch(Exception|Error cleanup){
                            if(failure!=null&&cleanup!=failure)failure.addSuppressed(cleanup);
                            else if(failure==null)throw cleanup;
                        }
                    }
                }
            }
        },decoder,explicitRetry);
    }
    private static final class LeasedEngine implements Engine {
        private final Engine engine;private final LocalHebrewModelPack.Pack.VerifiedLease files;
        private final Selection selection;private final Authority authority;private final SealedAacPcm.Cancellation stop;
        private boolean closed;
        LeasedEngine(Engine engine,LocalHebrewModelPack.Pack.VerifiedLease files,Selection s,Authority a,SealedAacPcm.Cancellation stop){
            this.engine=engine;this.files=files;selection=s;authority=a;this.stop=stop;
        }
        @Override public void accept(long offset,float[] mono)throws Exception{
            require(!closed,"model_lease_closed");authorize(selection,authority,stop);
            try{engine.accept(offset,mono);}catch(LinkageError e){throw new IOException("pinned_private_runtime_unavailable");}
            authorize(selection,authority,stop);
        }
        @Override public RawResult finish()throws Exception{
            require(!closed,"model_lease_closed");authorize(selection,authority,stop);
            RawResult result;try{result=engine.finish();}catch(LinkageError e){throw new IOException("pinned_private_runtime_unavailable");}
            authorize(selection,authority,stop);return result;
        }
        @Override public void close()throws Exception{
            if(closed)return;closed=true;
            try{engine.close();}catch(LinkageError e){throw new IOException("pinned_private_runtime_unavailable");}
            finally{files.close();}
        }
    }
}
