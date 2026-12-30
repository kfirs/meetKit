package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;
import static com.inpersonmeetkit.app.LocalTranscriptLabTest.*;

final class LocalInstalledHebrewJobTest {
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("installed-hebrew-host");
        try{
            LocalTranscriptVersions.Store store=new LocalTranscriptVersions.Store(root.toFile());store.initialize();
            LocalTranscriptVersions.Store.SettingsOwner owner=t->t.equals(u(1));
            AtomicBoolean stop=new AtomicBoolean();
            Map<String,byte[]> raw=new LinkedHashMap<>();
            for(String name:new String[]{"encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"})raw.put(name,new byte[]{1,2,3});
            JSONArray pins=new JSONArray();for(Map.Entry<String,byte[]> e:raw.entrySet())pins.put(new JSONObject().put("name",e.getKey()).put("sha256",hash(e.getValue())).put("bytes",e.getValue().length));
            LocalHebrewModelPack.Pack pack=LocalHebrewModelPack.Pack.hostFixture(root.toFile(),u(1),new JSONObject().put("files",pins));
            pack.importPack("he",true,n->new ByteArrayInputStream(raw.get(n)),owner::currentOwner,()->false);
            LocalHebrewModelPack.Pack other=LocalHebrewModelPack.Pack.hostFixture(root.toFile(),u(9),new JSONObject().put("files",pins));
            File media=root.resolve("media").toFile();check(media.mkdir());
            Files.write(new File(media,u(11)+".m4a").toPath(),DUMMY);Files.write(new File(media,u(31)+".m4a").toPath(),DUMMY);
            Selection s=fixture(2);check(!LocalInstalledHebrewJob.availability("he").getBoolean("start_available"));
            denied("pinned_private_runtime_unavailable",LocalInstalledHebrewJob::requireInstalledRuntime);
            JSONObject he=OfflineProcessingOptions.describe("he").getJSONArray("choices").getJSONObject(0);
            check(!he.getBoolean("runtime_available")&&"native_runtime_unavailable".equals(he.getString("runtime_status"))&&!he.getBoolean("start_available"));
            LocalInstalledHebrewJob.InstalledFactory fake=(files,cancel)->new Fake();
            denied("language_unqualified",()->LocalInstalledHebrewJob.runHostFixture(s,store,media,pack,owner,x->true,stop::get,true,fake,decoder(),false));
            store.selectLanguage(u(1),"he",true,owner);
            denied("explicit_processing_request_required",()->LocalInstalledHebrewJob.runHostFixture(s,store,media,pack,owner,x->true,stop::get,false,fake,decoder(),false));
            denied("host_fixture_required",()->LocalInstalledHebrewJob.runHostFixture(s,store,media,other,owner,x->true,stop::get,true,fake,decoder(),false));
            denied("model_owner_required",()->LocalInstalledHebrewJob.runHostFixture(s,store,media,pack,x->false,x->true,stop::get,true,fake,decoder(),false));
            denied("local_authority_unavailable",()->LocalInstalledHebrewJob.runHostFixture(s,store,media,pack,owner,x->false,stop::get,true,fake,decoder(),false));
            final LocalHebrewModelPack.Pack.VerifiedLease[] held={null};
            Fake proof=new Fake(){
                @Override public void accept(long off,float[] mono)throws Exception{super.accept(off,mono);check("busy".equals(pack.inspect(owner::currentOwner,()->false).getString("state")));}
                @Override public void close(){super.close();try{check("busy".equals(pack.inspect(owner::currentOwner,()->false).getString("state")));}catch(Exception e){throw new AssertionError(e);}}
            };
            JSONObject ready=LocalInstalledHebrewJob.runHostFixture(s,store,media,pack,owner,x->true,stop::get,true,(files,cancel)->{
                held[0]=files;check(files.exactFile("tokens.txt").length()==3);
                denied("invalid_model_filename",()->files.exactFile("../bad"));
                denied("model_pack_busy",()->pack.remove(true,owner::currentOwner,()->false));return proof;
            },decoder(),false);
            check("READY".equals(ready.getString("state"))&&proof.frames==48000&&proof.closes==1);
            denied("model_lease_closed",()->held[0].exactFile("tokens.txt"));
            check("present_unverified".equals(pack.inspect(owner::currentOwner,()->false).getString("state")));
            Selection failed=fixture(4);
            denied("transcript_processing_failed",()->LocalInstalledHebrewJob.runHostFixture(failed,store,media,pack,owner,x->true,stop::get,true,(files,cancel)->{throw new UnsatisfiedLinkError("private");},decoder(),false));
            check("FAILED".equals(state(store,failed).getString("state"))&&!state(store,failed).has("payload"));
            check("present_unverified".equals(pack.inspect(owner::currentOwner,()->false).getString("state")));
            Selection fatal=fixture(8);AssertionError original=new AssertionError("synthetic factory fatal");
            try{
                LocalInstalledHebrewJob.runHostFixture(fatal,store,media,pack,owner,x->true,stop::get,true,(files,cancel)->{throw original;},decoder(),false);
                throw new AssertionError("fatal factory incorrectly accepted");
            }catch(AssertionError actual){check(actual==original);}
            check("present_unverified".equals(pack.inspect(owner::currentOwner,()->false).getString("state")));
            JSONObject abandoned=state(store,fatal);check("RUNNING".equals(abandoned.getString("state"))&&!abandoned.has("payload"));
            denied("explicit_recovery_retry_required",()->LocalInstalledHebrewJob.runHostFixture(fatal,store,media,pack,owner,x->true,stop::get,true,fake,decoder(),false));
            check("INTERRUPTED".equals(store.recoverAbandoned(fatal,x->true,()->false).getString("state")));
            check("READY".equals(LocalInstalledHebrewJob.runHostFixture(fatal,store,media,pack,owner,x->true,stop::get,true,fake,decoder(),true).getString("state")));
            Selection changed=fixture(5);
            Fake flip=new Fake(){
                @Override public void accept(long off,float[] mono)throws Exception{super.accept(off,mono);store.selectLanguage(u(1),"en",true,owner);}
            };
            denied("local_authority_unavailable",()->LocalInstalledHebrewJob.runHostFixture(changed,store,media,pack,owner,x->true,stop::get,true,(files,cancel)->flip,decoder(),false));
            check(!state(store,changed).has("payload")&&flip.closes==1);
            store.selectLanguage(u(1),"he",true,owner);
            Selection canceled=fixture(6);Fake cancel=new Fake(stop,null);
            denied("transcript_cancelled",()->LocalInstalledHebrewJob.runHostFixture(canceled,store,media,pack,owner,x->true,stop::get,true,(files,flag)->cancel,decoder(),false));
            check("CANCELLED".equals(state(store,canceled).getString("state"))&&!state(store,canceled).has("payload")&&cancel.closes==1);
            stop.set(false);check("present_unverified".equals(pack.inspect(owner::currentOwner,()->false).getString("state")));
            System.out.println("LocalInstalledHebrewJob: "+checks+" checks, synthetic fixture injection only; no native inference.");
        }finally{try(java.util.stream.Stream<Path> files=Files.walk(root)){files.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(IOException e){}});}}
    }
}
